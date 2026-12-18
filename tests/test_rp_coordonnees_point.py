"""Les coordonnées d'un point du Route Planner (MP-V2.3.0+5), jouées sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : le banc de test_rp_menaces sert le relief de Syria
(une plaine à 100 m) et les contrôles passent par le DOM, dans le shell. Trois fenêtres : 1 280 x 800 à la souris, 412 x 915 et 360 x 780 tactiles.
Les sections suivent celles du cadrage : la bulle du clic droit (MGRS, DDM, DMS) et sa fermeture, l'altitude du sol, le bandeau du pointeur, le mode Dessin, l'appui long, « Copier » et les textes anglais.

Le toucher : Chromium sans écran ne donne pas « contextmenu » à un appui long (CDP, touchStart tenu 1,2 s : aucun évènement ; synthesizeTapGesture de 1,2 s : aucun), comme Chrome Android le fait de lui-même.
Le banc passe donc par le chemin de Safari mobile, celui de Leaflet : sa poignée tapHold (activée par le test, comme Leaflet l'active sous Safari mobile) reçoit de vrais évènements tactiles (CDP) et
envoie « contextmenu » ; le code du lot n'écoute que « contextmenu » et ne sait pas d'où il vient."""
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_element_stable, attendre_images, attendre_relief_pose, poser_mode, viser  # noqa: E402
from test_rp_menaces import T_LAT, T_LON, browser, display, needs_pw, open_rp, ready, setup, sym, tile_ll  # noqa: E402,F401
from test_rp_profil import tick  # noqa: E402

BULLE = '.co-popup .leaflet-popup-content-wrapper'
LIGNES = "Array.from(document.querySelectorAll('.co-popup .co-row')).map(r => [r.querySelector('.co-k').textContent, r.querySelector('.co-v').textContent, r.querySelector('.co-cp').textContent, r.querySelector('.co-cp').getAttribute('aria-label')])"


def ddm(lat, lon):
    """Degrés et minutes décimales, calculés en entiers : N33°39.072' E036°06.229' (minutes à 3 décimales, arrondi au total)."""
    def un(v, pos, neg, w):
        tot = math.floor(abs(v) * 60000 + 0.5)
        return '%s%0*d°%02d.%03d\'' % (neg if v < 0 else pos, w, tot // 60000, (tot % 60000) // 1000, tot % 1000)
    return un(lat, 'N', 'S', 2) + ' ' + un(lon, 'E', 'W', 3)


def dms(lat, lon):
    def un(v, pos, neg, w):
        tot = math.floor(abs(v) * 3600 + 0.5)
        return '%s%0*d°%02d\'%02d"' % (neg if v < 0 else pos, w, tot // 3600, (tot % 3600) // 60, tot % 60)
    return un(lat, 'N', 'S', 2) + ' ' + un(lon, 'E', 'W', 3)


def carte(fr):
    """Le cadre dans la page et la carte dans le cadre : de quoi viser un pixel de la carte avec pg.mouse."""
    box = fr.frame_element().bounding_box()
    mb = fr.evaluate("(() => { const r = __RP.map.getContainer().getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height }; })()")
    return box, mb


def page_xy(fr, dx, dy):
    box, mb = carte(fr)
    return box['x'] + mb['l'] + dx, box['y'] + mb['t'] + dy


def point_sous(fr, dx, dy):
    """Le point (lat, lon) de la carte sous le pixel (dx, dy) du conteneur de la carte, selon Leaflet."""
    return fr.evaluate("([x, y]) => { const l = __RP.map.containerPointToLatLng([x, y]); return [l.lat, l.lng]; }", [dx, dy])


def bulle(fr):
    return fr.evaluate("(() => { if (!CO.pop) return null; const l = CO.pop.getLatLng(); return [l.lat, l.lng]; })()")


def attendre_bulle(fr, lignes):
    attendre(fr, "document.querySelectorAll('.co-popup .co-row').length === arg", 'la bulle des coordonnées a %d lignes' % lignes,
             lu="document.querySelectorAll('.co-popup .co-row').length", arg=lignes)


def attendre_sans_bulle(fr):
    attendre(fr, "!document.querySelector('.co-popup') && CO.pop === null", 'la bulle des coordonnées est fermée', lu="[!!document.querySelector('.co-popup'), CO.pop === null]")


def clic_droit(pg, fr, dx, dy):
    x, y = page_xy(fr, dx, dy)
    pg.mouse.click(x, y, button='right')


def nb_points(fr):
    return fr.evaluate("S.points.length")


def nav_mgrs_dernier(fr):
    return fr.evaluate("(() => { const rows = Array.from(document.querySelectorAll('#nav-body td.nm')).map(td => td.parentNode); return rows[rows.length - 1].querySelector('td[colspan=\"2\"] .co').textContent; })()")


# ---------- 1 · la bulle du clic droit, en mode Point, sans relief ----------

@needs_pw
def test_right_click_opens_the_bubble_with_three_formats_and_it_closes_without_placing_a_point(browser):
    pg, fr = open_rp(browser)
    poser_mode(fr, 'wp')
    viser(fr, 33.2, 37.6, 10)                                                         # en rase campagne : un clic y pose le point là où il tombe, sans coller à un aérodrome
    assert fr.evaluate("reliefReadable()") is False
    n0 = nb_points(fr)
    box, mb = carte(fr)
    dx, dy = mb['w'] / 2 + 37, mb['h'] / 2 + 61                                    # un point quelconque de la carte
    voulu = point_sous(fr, dx, dy)
    clic_droit(pg, fr, dx, dy)
    attendre_bulle(fr, 3)
    assert fr.evaluate("document.querySelectorAll('.co-popup').length") == 1
    assert fr.evaluate("document.querySelector('.co-popup .co-h').textContent") == 'Coordonnées'
    lat, lon = bulle(fr)
    assert lat == pytest.approx(voulu[0], abs=1e-9) and lon == pytest.approx(voulu[1], abs=1e-9)       # au point sous le pointeur
    lignes = fr.evaluate(LIGNES)
    assert [l[0] for l in lignes] == ['MGRS', 'DDM', 'DMS']
    assert lignes[1][1] == ddm(lat, lon) and lignes[2][1] == dms(lat, lon)
    assert re.fullmatch(r'37S [A-Z]{2} \d{5} \d{5}', lignes[0][1])
    assert [(l[2], l[3]) for l in lignes] == [('Copier', 'Copier MGRS'), ('Copier', 'Copier DDM'), ('Copier', 'Copier DMS')]
    assert fr.evaluate("document.querySelector('.co-cp').getBoundingClientRect().height") == 32
    assert nb_points(fr) == n0                                                       # le clic droit ne pose rien
    pt = fr.evaluate("(l => { const p = __RP.map.latLngToContainerPoint(l); return [p.x, p.y]; })(CO.pop.getLatLng())")
    attendre_element_stable(fr, BULLE)
    # le MGRS de la bulle est celui d'un point de route posé au même endroit : même pixel, la carte n'a pas bougé
    assert pt[0] == pytest.approx(dx, abs=0.01) and pt[1] == pytest.approx(dy, abs=0.01)
    bulle_mgrs = lignes[0][1]
    # un clic sur la carte ferme la bulle et ne pose pas de point
    ailleurs = (mb['w'] / 2 - 120, mb['h'] / 2 + 90)
    x, y = page_xy(fr, *ailleurs)
    pg.mouse.click(x, y)
    attendre_sans_bulle(fr)
    attendre_images(fr, 3)
    assert nb_points(fr) == n0
    # Échap ferme aussi (et ne fait rien d'autre)
    clic_droit(pg, fr, dx, dy)
    attendre_bulle(fr, 3)
    pg.keyboard.press('Escape')
    attendre_sans_bulle(fr)
    assert nb_points(fr) == n0
    # un nouveau geste déplace l'unique bulle
    clic_droit(pg, fr, dx, dy)
    attendre_bulle(fr, 3)
    clic_droit(pg, fr, *ailleurs)
    attendre(fr, "CO.pop && Math.abs(CO.pop.getLatLng().lat - arg[0]) < 1e-6 && Math.abs(CO.pop.getLatLng().lng - arg[1]) < 1e-6", 'la bulle est au second point',
             lu="CO.pop && [CO.pop.getLatLng().lat, CO.pop.getLatLng().lng]", arg=point_sous(fr, *ailleurs))
    assert fr.evaluate("document.querySelectorAll('.co-popup').length") == 1
    # la ✕ ferme
    fr.evaluate("document.querySelector('.co-popup .leaflet-popup-close-button').click()")
    attendre_sans_bulle(fr)
    # un clic gauche au même pixel que le premier clic droit pose un point dont la fiche écrit le même MGRS
    clic_droit(pg, fr, dx, dy)
    attendre_bulle(fr, 3)
    attendre_element_stable(fr, BULLE)
    assert fr.evaluate("CO.pop.getLatLng().lat") == pytest.approx(lat, abs=1e-12)
    pg.keyboard.press('Escape')
    attendre_sans_bulle(fr)
    x, y = page_xy(fr, dx, dy)
    pg.mouse.click(x, y)
    attendre(fr, "S.points.length === arg", 'un point posé par le clic gauche', lu='S.points.length', arg=n0 + 1)
    assert fr.evaluate("S.points[S.points.length - 1].name").startswith('WP')
    assert nav_mgrs_dernier(fr) == bulle_mgrs
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_gesture_works_in_every_touch_mode_but_draw_and_theatre_or_mode_change_closes_the_bubble(browser):
    pg, fr = open_rp(browser)
    viser(fr, T_LAT, T_LON, 10)
    box, mb = carte(fr)
    dx, dy = mb['w'] / 2, mb['h'] / 2 + 50
    for mode in ('wp', 'ref', 'read', 'ruler'):
        poser_mode(fr, mode)
        clic_droit(pg, fr, dx, dy)
        attendre_bulle(fr, 3)
        poser_mode(fr, 'wp' if mode != 'wp' else 'read')            # le changement de mode ferme la bulle
        attendre_sans_bulle(fr)
    poser_mode(fr, 'wp')
    clic_droit(pg, fr, dx, dy)
    attendre_bulle(fr, 3)
    fr.evaluate("setTheatre('Caucasus')")                              # le changement de théâtre la ferme aussi
    attendre_sans_bulle(fr)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_gesture_on_a_marker_a_route_and_a_point_opens_the_bubble_at_the_pointer_not_at_the_object(browser):
    pg, fr = open_rp(browser)
    poser_mode(fr, 'wp')
    viser(fr, T_LAT, T_LON, 10)
    box, mb = carte(fr)
    # deux points de route : un marqueur au centre et un second à l'est ; la route passe entre eux
    cx, cy = mb['w'] / 2, mb['h'] / 2
    a = point_sous(fr, cx, cy)
    b = point_sous(fr, cx + 160, cy)
    fr.evaluate("([a, b]) => { S.points = [a, b].map((p, i) => ({ pid: 'p' + i, name: 'P' + i, lat: p[0], lon: p[1], alt: 30, altRef: 'AGL' })); afterEdit(true); }", [a, b])
    attendre_images(fr, 3)
    n0 = nb_points(fr)
    icone = fr.evaluate("(() => { const r = document.querySelector('.leaflet-marker-icon.wp-icon').getBoundingClientRect(), m = __RP.map.getContainer().getBoundingClientRect(); return [r.left - m.left, r.top - m.top, r.width, r.height]; })()")
    cibles = [(icone[0] + 4, icone[1] + icone[3] / 2), (cx + 80, cy + 1)]               # sur le marqueur, décalé de son centre (la bulle est au pointeur, pas au point de route), puis sur le trait de la route
    sur = fr.evaluate("([x, y]) => { const m = __RP.map.getContainer().getBoundingClientRect(), e = document.elementFromPoint(m.left + x, m.top + y); return !!(e && e.closest('.leaflet-marker-icon')); }", list(cibles[0]))
    assert sur is True, icone
    for dx, dy in cibles:
        voulu = point_sous(fr, dx, dy)
        clic_droit(pg, fr, dx, dy)
        attendre_bulle(fr, 3)
        lat, lon = bulle(fr)
        assert lat == pytest.approx(voulu[0], abs=1e-9) and lon == pytest.approx(voulu[1], abs=1e-9), (dx, dy, voulu, (lat, lon))
        pg.keyboard.press('Escape')
        attendre_sans_bulle(fr)
    assert nb_points(fr) == n0
    assert pg.errs == []
    pg.context.close()


# ---------- 2 · l'altitude du sol ----------

@needs_pw
@pytest.mark.parametrize('lang,etiquette,m,ft', [('fr', 'Alt. sol', '100 m', '328 ft'), ('en', 'Ground', '100 m', '328 ft')])
def test_with_relief_the_bubble_adds_the_ground_elevation_in_the_chosen_unit(browser, lang, etiquette, m, ft):
    pg, fr = open_rp(browser, lang=lang)
    tick(fr, pg, 'relief')
    attendre_relief_pose(fr)
    la, lo = tile_ll(1228, 819, .25, .5)                                # la plaine du banc : 100 m
    viser(fr, la, lo, 11)
    assert fr.evaluate("reliefReadable()") is True
    box, mb = carte(fr)
    clic_droit(pg, fr, mb['w'] / 2, mb['h'] / 2)
    attendre_bulle(fr, 4)
    lignes = fr.evaluate(LIGNES)
    assert [l[0] for l in lignes] == ['MGRS', 'DDM', 'DMS', etiquette]
    assert lignes[3][1] == m
    assert lignes[3][3] == ('Copier ' if lang == 'fr' else 'Copy ') + etiquette
    # l'unité change bulle ouverte : la valeur du sol suit
    display(fr, pg, True)
    fr.evaluate("document.querySelector('#dsp-panel [data-un=\"ft\"]').click()")
    attendre(fr, "S.units.altitude === 'ft'", "l'unité d'altitude est le pied", lu='S.units.altitude')
    display(fr, pg, False)
    attendre(fr, "(document.querySelectorAll('.co-popup .co-v')[3] || {}).textContent === arg", "la valeur du sol de la bulle est en pieds", lu="Array.from(document.querySelectorAll('.co-popup .co-v')).map(e => e.textContent)", arg=ft)
    assert fr.evaluate("document.querySelectorAll('.co-popup .co-row').length") == 4
    # ouverte en pieds : même valeur
    pg.keyboard.press('Escape')
    attendre_sans_bulle(fr)
    clic_droit(pg, fr, mb['w'] / 2, mb['h'] / 2)
    attendre_bulle(fr, 4)
    assert fr.evaluate(LIGNES)[3][1] == ft
    assert pg.errs == []
    pg.context.close()


# ---------- 3 · le bandeau du pointeur ----------

@needs_pw
def test_the_strip_follows_the_mouse_hides_when_it_leaves_and_does_not_cover_the_menaces_box(browser):
    pg, fr = open_rp(browser)
    viser(fr, T_LAT, T_LON, 10)
    box, mb = carte(fr)
    assert fr.evaluate("document.getElementById('co-bar').hidden") is True
    fr.evaluate("""() => { window.__last = null; __RP.map.getContainer().addEventListener('mousemove', ev => { const ll = __RP.map.mouseEventToLatLng(ev); window.__last = [ll.lat, ll.lng]; }, true); }""")
    for dx, dy in ((mb['w'] / 2 - 200, mb['h'] / 2 - 50), (mb['w'] / 2 + 150, mb['h'] / 2 + 120)):
        x, y = page_xy(fr, dx, dy)
        pg.mouse.move(x, y)
        attendre(fr, "(() => { const b = document.getElementById('co-bar'); return !b.hidden && b.textContent === 'MGRS' + toMGRS(window.__last[0], window.__last[1]); })()",
                 'le bandeau donne le MGRS du point survolé', lu="[document.getElementById('co-bar').hidden, document.getElementById('co-bar').textContent, window.__last]")
    assert fr.evaluate("(() => { const r = document.getElementById('co-bar').getBoundingClientRect(), c = __RP.map.getContainer().getBoundingClientRect(); return r.right <= c.right && r.left >= c.left && Math.abs(c.bottom - r.bottom) < 40 && r.left > c.left + c.width / 2; })()") is True       # en bas à droite
    # la carte à l'autre bord de la grille MGRS : hors des bandes, rien (toMGRS vide) ; ici, la sortie de la carte
    pg.mouse.move(2, 2)
    attendre(fr, "document.getElementById('co-bar').hidden === true", 'le bandeau est caché hors de la carte', lu="document.getElementById('co-bar').hidden")
    # les contrôles de la carte ne portent pas de bandeau périmé
    x, y = page_xy(fr, mb['w'] / 2, mb['h'] / 2)
    pg.mouse.move(x, y)
    attendre(fr, "document.getElementById('co-bar').hidden === false", 'le bandeau revient', lu="document.getElementById('co-bar').hidden")
    zx, zy = fr.evaluate("(() => { const r = document.querySelector('.leaflet-control-zoom-in').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    bx, by = fr.frame_element().bounding_box()['x'], fr.frame_element().bounding_box()['y']
    pg.mouse.move(bx + zx, by + zy)
    attendre(fr, "document.getElementById('co-bar').hidden === true", 'le bandeau est caché sur un contrôle de la carte', lu="document.getElementById('co-bar').hidden")
    # une menace active : son cartouche (bas à gauche) et le bandeau (bas à droite) ne se recouvrent pas
    setup(fr, [sym(0, 'sa-8')])
    viser(fr, T_LAT, T_LON, 10)
    pg.mouse.move(x + 10, y + 10)
    attendre(fr, "document.getElementById('co-bar').hidden === false && document.getElementById('rp-thr').hidden === false", 'le bandeau et le cartouche des Menaces sont montrés',
             lu="[document.getElementById('co-bar').hidden, document.getElementById('rp-thr').hidden]")
    attendre_images(fr, 3)
    r = fr.evaluate("""(() => { const a = document.getElementById('co-bar').getBoundingClientRect(), b = document.getElementById('rp-thr').getBoundingClientRect();
        return { bar: [a.left, a.top, a.right, a.bottom], thr: [b.left, b.top, b.right, b.bottom] }; })()""")
    a, b = r['bar'], r['thr']
    assert a[0] >= b[2] or a[2] <= b[0] or a[1] >= b[3] or a[3] <= b[1], r
    assert pg.errs == []
    pg.context.close()


# ---------- 4 · le mode Dessin ----------

@needs_pw
def test_draw_mode_opens_nothing_and_still_keeps_the_browser_menu_off_the_map(browser):
    pg, fr = open_rp(browser, shell=True)
    viser(fr, T_LAT, T_LON, 10)
    poser_mode(fr, 'draw')
    fr.evaluate("""() => { window.__cm = []; document.addEventListener('contextmenu', ev => window.__cm.push(ev.defaultPrevented)); }""")
    box, mb = carte(fr)
    clic_droit(pg, fr, mb['w'] / 2, mb['h'] / 2 + 40)
    attendre(fr, "window.__cm.length === 1", 'le clic droit est arrivé au document', lu='window.__cm')
    attendre_images(fr, 3)
    assert fr.evaluate("[!!document.querySelector('.co-popup'), CO.pop]") == [False, None]
    assert fr.evaluate("window.__cm") == [True]                         # le menu du navigateur ne s'ouvre pas non plus
    assert pg.errs == []
    pg.context.close()


# ---------- 5 · le téléphone ----------

@needs_pw
def test_long_press_on_a_phone_opens_the_bubble_inside_the_map_under_the_top_controls_and_no_strip(browser):
    pg, fr = open_rp(browser, 412, 915)
    assert fr.evaluate("[matchMedia('(hover: none)').matches, matchMedia('(pointer: coarse)').matches]") == [True, True]
    poser_mode(fr, 'wp')
    viser(fr, T_LAT, T_LON, 10)
    fr.evaluate("__RP.map.tapHold.enable()")                           # le chemin de Safari mobile : Leaflet donne « contextmenu » à un appui long (voir l'en-tête)
    box, mb = carte(fr)
    dx, dy = mb['w'] / 2, mb['h'] / 2
    fr.evaluate("""() => { window.__cm = []; document.addEventListener('contextmenu', ev => window.__cm.push([ev.isTrusted, ev.clientX, ev.clientY]), true); }""")
    voulu = point_sous(fr, dx, dy)
    n0 = nb_points(fr)
    x, y = page_xy(fr, dx, dy)
    cdp = pg.context.new_cdp_session(pg)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    attendre(fr, "window.__cm.length === 1", 'un contextmenu porté par un appui long', lu='window.__cm', delai=15000)
    attendre_bulle(fr, 3)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    attendre_images(fr, 3)
    assert fr.evaluate("document.querySelectorAll('.co-popup').length") == 1 and fr.evaluate("CO.pop !== null")       # le relâchement ne ferme rien
    assert nb_points(fr) == n0
    attendre_element_stable(fr, BULLE)
    r = fr.evaluate("""(() => { const b = document.querySelector('.co-popup .leaflet-popup-content-wrapper').getBoundingClientRect(), m = __RP.map.getContainer().getBoundingClientRect();
        const rects = Array.from(document.querySelectorAll('.leaflet-control-zoom, .leaflet-control-search, .rp-full-btn, #tapmode')).filter(e => e.getBoundingClientRect().width > 0).map(e => { const q = e.getBoundingClientRect(); return [e.className || e.id, q.left, q.top, q.right, q.bottom]; });
        return { b: [b.left, b.top, b.right, b.bottom], m: [m.left, m.top, m.right, m.bottom], rects: rects, h: document.querySelector('.co-cp').getBoundingClientRect().height }; })()""")
    b, m = r['b'], r['m']
    assert b[0] >= m[0] and b[2] <= m[2] and b[1] >= m[1] and b[3] <= m[3], r              # entièrement dans la carte
    assert b[0] - m[0] >= 64 - 1 and b[1] - m[1] >= 72 - 1, r                              # sous et à côté des contrôles du haut
    for name, l, t, rr, bb in r['rects']:
        assert b[0] >= rr or b[2] <= l or b[1] >= bb or b[3] <= t, (name, r)
    assert r['h'] == 40                                                                    # 40 px sous « pointer: coarse »
    lat, lon = bulle(fr)
    assert lat == pytest.approx(voulu[0], abs=2e-3) and lon == pytest.approx(voulu[1], abs=2e-3)       # le point touché, à un pixel près (zoom 10 : 0,0014 degré) : CDP arrondit les coordonnées du toucher
    assert fr.evaluate("getComputedStyle(document.getElementById('co-bar')).display") == 'none'     # pas de bandeau sans survol
    assert fr.evaluate("document.getElementById('co-bar').hidden") is True
    assert pg.errs == []
    pg.context.close()


# ---------- 6 · « Copier », et les textes anglais ----------

@needs_pw
@pytest.mark.parametrize('lang,titre,copier,copie', [('fr', 'Coordonnées', 'Copier', 'Copié'), ('en', 'Coordinates', 'Copy', 'Copied')])
def test_copy_writes_the_displayed_value_to_the_clipboard_and_says_copied_then_reverts(browser, lang, titre, copier, copie):
    pg, fr = open_rp(browser, lang=lang)
    pg.context.grant_permissions(['clipboard-read', 'clipboard-write'])
    tick(fr, pg, 'relief')
    attendre_relief_pose(fr)
    la, lo = tile_ll(1228, 819, .25, .5)
    viser(fr, la, lo, 11)
    box, mb = carte(fr)
    clic_droit(pg, fr, mb['w'] / 2, mb['h'] / 2)
    attendre_bulle(fr, 4)
    attendre_element_stable(fr, BULLE)
    assert fr.evaluate("document.querySelector('.co-popup .co-h').textContent") == titre
    lignes = fr.evaluate(LIGNES)
    assert all(l[2] == copier for l in lignes)
    for i, (k, v, _, nom) in enumerate(lignes):
        assert nom == copier + ' ' + k
        bx, by = fr.evaluate("(i => { const r = document.querySelectorAll('.co-popup .co-cp')[i].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })(%d)" % i)
        fb = fr.frame_element().bounding_box()
        pg.mouse.click(fb['x'] + bx, fb['y'] + by)
        attendre(fr, "document.querySelectorAll('.co-popup .co-cp')[arg[0]].textContent === arg[1]", "le bouton %d dit « %s »" % (i, copie),
                 lu="Array.from(document.querySelectorAll('.co-popup .co-cp')).map(e => e.textContent)", arg=[i, copie])
        assert pg.evaluate("navigator.clipboard.readText()") == v                                    # la valeur affichée, telle quelle
        assert fr.evaluate("document.querySelectorAll('.co-popup .co-cp')[%d].classList.contains('ok')" % i) is True
        attendre(fr, "document.querySelectorAll('.co-popup .co-cp')[arg[0]].textContent === arg[1]", "le bouton %d revient à « %s »" % (i, copier),
                 lu="Array.from(document.querySelectorAll('.co-popup .co-cp')).map(e => e.textContent)", arg=[i, copier], delai=5000)
        assert fr.evaluate("document.querySelectorAll('.co-popup .co-cp')[%d].getAttribute('aria-label')" % i) == nom
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_ddm_formatter_rounds_in_total_never_to_sixty_minutes_and_pads_like_the_f10_map(browser):
    pg, fr = open_rp(browser)
    cas = [(33.65120829920498, 36.104164123535156), (33.99999999, 36.49999999), (0.0, 0.0), (-5.5, -7.25), (-0.0001, 179.99999999), (59.99991666, 9.99991666), (33 + 59.9996 / 60, 1 + 59.9994 / 60)]
    for lat, lon in cas:
        got = fr.evaluate("([a, b]) => toDDM(a, b)", [lat, lon])
        assert got == ddm(lat, lon), (lat, lon, got, ddm(lat, lon))
        assert not re.search(r"60\.000", got), got
        assert re.fullmatch(r"[NS]\d{2}°\d{2}\.\d{3}' [EW]\d{3}°\d{2}\.\d{3}'", got), got
    assert fr.evaluate("toDDM(33.65120829920498, 36.104164123535156)") == "N33°39.072' E036°06.250'"
    assert pg.errs == []
    pg.context.close()


# ---------- 7 · la carte étroite : la bulle compacte, valeurs sur deux lignes ----------

CADRE = """(() => { const m = __RP.map.getContainer().getBoundingClientRect(), b = document.querySelector('.co-popup .leaflet-popup-content-wrapper').getBoundingClientRect();
    const bs = Array.from(document.querySelectorAll('.co-popup .co-cp')).map(e => e.getBoundingClientRect());
    return { m: [m.left, m.top, m.right, m.bottom], b: [b.left, b.top, b.right, b.bottom], w: m.width,
             boutons: bs.every(q => q.left >= m.left && q.right <= m.right && q.top >= m.top && q.bottom <= m.bottom),
             compact: !!document.querySelector('.co-popup .co-compact'), p: document.querySelectorAll('.co-popup .co-p').length }; })()"""


@needs_pw
def test_on_a_narrow_map_the_bubble_is_compact_two_line_values_inside_the_map_and_follows_the_map_size(browser):
    pg, fr = open_rp(browser, 360, 780)
    pg.context.grant_permissions(['clipboard-read', 'clipboard-write'])
    tick(fr, pg, 'relief')
    attendre_relief_pose(fr)
    viser(fr, T_LAT, T_LON, 10)
    W = fr.evaluate("__RP.map.getSize().x")
    assert W < 460
    ouvrir = "([x]) => { const s = __RP.map.getSize(); coOpen(__RP.map.containerPointToLatLng([x, s.y * 0.55])); }"
    # 1 et 2 · près du bord gauche, au milieu, près du bord droit : dans la carte, compacte, deux lignes par valeur
    for x in (24, W // 2, W - 24):
        fr.evaluate(ouvrir, [x])
        attendre_bulle(fr, 4)
        attendre_element_stable(fr, BULLE)
        r = fr.evaluate(CADRE)
        b, m = r['b'], r['m']
        assert b[0] >= m[0] and b[2] <= m[2] and b[1] >= m[1] and b[3] <= m[3], (x, r)       # le cadre est entièrement dans la carte
        assert r['boutons'] is True and r['compact'] is True, (x, r)                            # chaque « Copier » aussi
        ll = fr.evaluate("[CO.ll.lat, CO.ll.lng]")
        assert fr.evaluate("document.querySelector('.co-popup .leaflet-popup-content > div').classList.contains('co-compact')") is True
        lignes = fr.evaluate("Array.from(document.querySelectorAll('.co-popup .co-row')).map(r => Array.from(r.querySelectorAll('.co-p')).map(p => p.getBoundingClientRect().top))")
        for i in range(3):
            assert len(lignes[i]) == 2 and lignes[i][1] > lignes[i][0], (i, lignes)          # la seconde moitié sous la première
        assert lignes[3] == []                                                                # le sol : une ligne
        v = fr.evaluate("Array.from(document.querySelectorAll('.co-popup .co-v')).map(e => e.textContent)")
        assert v[:3] == fr.evaluate("([a, b]) => [toMGRS(a, b), toDDM(a, b), toDMS(a, b)]", ll), v          # la valeur d'une ligne
        assert v[1] == ddm(*ll) and v[2] == dms(*ll)
    # 3 · « Copier » de la ligne DDM : la valeur d'une ligne, « Copié » puis « Copier »
    bx, by = fr.evaluate("(() => { const r = document.querySelectorAll('.co-popup .co-cp')[1].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    fb = fr.frame_element().bounding_box()
    pg.mouse.click(fb['x'] + bx, fb['y'] + by)
    attendre(fr, "document.querySelectorAll('.co-popup .co-cp')[1].textContent === 'Copié'", "le bouton DDM dit « Copié »", lu="Array.from(document.querySelectorAll('.co-popup .co-cp')).map(e => e.textContent)")
    assert pg.evaluate("navigator.clipboard.readText()") == v[1]
    attendre(fr, "document.querySelectorAll('.co-popup .co-cp')[1].textContent === 'Copier'", "le bouton DDM revient à « Copier »", lu="Array.from(document.querySelectorAll('.co-popup .co-cp')).map(e => e.textContent)", delai=5000)
    # 4 · la fenêtre s'élargit, bulle ouverte : elle se rouvre au même point, sans .co-compact ; retour à 360 : de nouveau compacte
    pg.set_viewport_size({'width': 900, 'height': 780})
    attendre(fr, "__RP.map.getSize().x >= 460 && !!CO.pop && !document.querySelector('.co-popup .co-compact') && document.querySelectorAll('.co-popup .co-row').length >= 3",
             'la bulle est rouverte sans co-compact', lu="[__RP.map.getSize().x, !!CO.pop, !!document.querySelector('.co-popup .co-compact')]")
    assert fr.evaluate(CADRE)['p'] == 0
    assert fr.evaluate("[CO.ll.lat, CO.ll.lng]") == ll
    assert fr.evaluate("Array.from(document.querySelectorAll('.co-popup .co-v')).map(e => e.textContent)")[:3] == v[:3]
    pg.set_viewport_size({'width': 360, 'height': 780})
    attendre(fr, "__RP.map.getSize().x < 460 && !!CO.pop && !!document.querySelector('.co-popup .co-compact') && document.querySelectorAll('.co-popup .co-row').length >= 3",
             'la bulle est de nouveau compacte', lu="[__RP.map.getSize().x, !!CO.pop, !!document.querySelector('.co-popup .co-compact')]")
    assert fr.evaluate(CADRE)['p'] >= 6 and fr.evaluate("[CO.ll.lat, CO.ll.lng]") == ll
    assert pg.errs == []
    pg.context.close()
