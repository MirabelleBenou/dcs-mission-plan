"""Route Planner (MP-V2.1.0+39) : en mode Lire, les points de route et les références ne se glissent pas ; les autres modes les déplacent ; les boîtes de branche se glissent encore.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), le Route Planner ouvert par le shell ; les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import browser, needs_pw, open_rp  # noqa: E402,F401
from banc_attente import attendre, attendre_mise_en_page, poser_mode, viser  # noqa: E402

LAT, LON = 34.2, 36.0
STATE = "() => ({ pts: S.points.map(p => [p.lat, p.lon]), refs: S.refs.map(p => [p.lat, p.lon]), saved: localStorage.getItem('route_state_v1') })"
# position à l'écran (page du cadre) du centre des marqueurs : point 0, point 1, référence 0, première boîte de branche ; et leur état glissable
SCREEN = """() => {
  const f = document.querySelector('#map').getBoundingClientRect();
  const at = m => { const q = __RP.map.latLngToContainerPoint(m.getLatLng()); return [f.left + q.x, f.top + q.y]; };
  const box = decorGroup.getLayers().filter(l => l.options && l.options.pane === 'legboxes')[0];
  return { p0: at(ptMarkers[0]), p1: at(ptMarkers[1]), r0: at(refGroup.getLayers()[0]), box: box ? at(box) : null,
           drag: [ptMarkers[0].dragging.enabled(), ptMarkers[1].dragging.enabled(), refGroup.getLayers()[0].dragging.enabled(), box ? box.dragging.enabled() : null] };
}"""


def prepare(br, w=1280, h=800):
    """Le Route Planner ouvert par le shell (mode Lire de l'ouverture), deux points de route et une référence, les références affichées, la carte posée dessus."""
    pg, fr = open_rp(br, w=w, h=h)
    viser(fr, LAT, LON, 11 if w >= 600 else 10)      # à 412 px la colonne des commandes de la carte (zoom, loupe, carte pleine) passe sur le point 0 au zoom 11 : le banc part un cran plus loin
    fr.evaluate("""([lat, lon]) => {
        DISP.refs = true;
        S.points = []; S.refs = [];
        addPoint(lat, lon - 0.12); addPoint(lat, lon + 0.12);
        addRef(lat + 0.05, lon);   /* au-dessus de la route : la boîte de la branche est dessous */
        renderAll();
    }""", [LAT, LON])
    attendre(fr, "ptMarkers.length === 2 && refGroup.getLayers().length === 1 && tapMode === 'read'", 'deux points, une référence dessinés, le mode Lire', lu='[ptMarkers.length, refGroup.getLayers().length, tapMode]')
    attendre_mise_en_page(fr)
    return pg, fr


def ecran(pg, fr):
    """Les positions de SCREEN, en coordonnées de la page du shell (le Route Planner est dans un cadre)"""
    s = fr.evaluate(SCREEN)
    b = pg.query_selector('#iframe-rp').bounding_box()
    for k in ('p0', 'p1', 'r0', 'box'):
        if s[k]:
            s[k] = [s[k][0] + b['x'], s[k][1] + b['y']]
    return s


def glisser(pg, xy, dx, dy):
    """Un glisser à la souris du centre d'un marqueur"""
    x, y = xy
    pg.mouse.move(x, y)
    pg.mouse.down()
    for i in range(1, 9):
        pg.mouse.move(x + dx * i / 8, y + dy * i / 8)
    pg.mouse.up()


@needs_pw
def test_in_read_mode_a_route_point_and_a_reference_do_not_move_when_dragged_but_a_leg_box_does(browser):
    pg, fr = prepare(browser)
    s0 = ecran(pg, fr)
    st0 = fr.evaluate(STATE)
    assert s0['drag'][:3] == [False, False, False] and s0['drag'][3] is True and s0['box'] is not None, s0
    # un point de route, puis une référence : glissés en Lire, ni les coordonnées ni l'état gardé ne changent
    for cle in ('p0', 'r0'):
        glisser(pg, s0[cle], 90, 60)
        attendre_mise_en_page(fr)
        assert fr.evaluate(STATE) == st0, cle
    s1 = ecran(pg, fr)
    # le geste passe à la carte, qui se déplace (voulu : en Lire, glisser sur un point déplace la carte) : le point reste au même endroit de la carte,
    # donc les marqueurs la suivent d'un bloc, aucun ne bouge par rapport aux autres
    dx, dy = s1['p1'][0] - s0['p1'][0], s1['p1'][1] - s0['p1'][1]
    for k in ('p0', 'r0'):
        assert abs((s1[k][0] - s0[k][0]) - dx) <= 1 and abs((s1[k][1] - s0[k][1]) - dy) <= 1, (k, s0, s1)
    # une boîte de branche se glisse encore en Lire, et la route ne bouge pas
    box0 = fr.evaluate("() => JSON.stringify(S.points[1].box || null)")
    glisser(pg, s1['box'], 0, -40)
    attendre(fr, "JSON.stringify(S.points[1].box || null) !== arg", 'la boîte de branche rangée (S.points[1].box changé)', lu='JSON.stringify(S.points[1].box || null)', arg=box0)
    st1 = fr.evaluate(STATE)
    assert st1['pts'] == st0['pts'] and st1['refs'] == st0['refs']
    assert fr.evaluate("() => tapMode") == 'read' and pg.errs == []
    pg.context.close()


@needs_pw
def test_in_point_mode_the_same_drag_moves_the_route_point_and_in_ref_mode_the_reference(browser):
    pg, fr = prepare(browser)
    poser_mode(fr, 'wp')
    attendre(fr, "ptMarkers.every(m => m.dragging.enabled()) && refGroup.getLayers().every(m => m.dragging.enabled())", 'points et références glissables en mode Point', lu='[ptMarkers.map(m => m.dragging.enabled()), refGroup.getLayers().map(m => m.dragging.enabled())]')
    s = ecran(pg, fr)
    st0 = fr.evaluate(STATE)
    glisser(pg, s['p0'], 40, 30)
    attendre(fr, "S.points[0].lat !== arg[0] || S.points[0].lon !== arg[1]", 'le point 0 déplacé', lu='S.points[0]', arg=st0['pts'][0])
    st1 = fr.evaluate(STATE)
    assert st1['pts'][0] != st0['pts'][0] and st1['pts'][1] == st0['pts'][1] and st1['refs'] == st0['refs']
    attendre(fr, "ptMarkers.length === 2 && Math.abs(ptMarkers[0].getLatLng().lat - S.points[0].lat) < 1e-6", 'le point 0 redessiné à sa place', lu='[ptMarkers.length, ptMarkers[0].getLatLng()]')
    poser_mode(fr, 'ref')
    s = ecran(pg, fr)
    glisser(pg, s['r0'], -40, 30)
    attendre(fr, "S.refs[0].lat !== arg[0] || S.refs[0].lon !== arg[1]", 'la référence déplacée', lu='S.refs[0]', arg=st1['refs'][0])
    st2 = fr.evaluate(STATE)
    assert st2['refs'][0] != st1['refs'][0] and st2['pts'] == st1['pts']
    # retour en Lire : tout est figé de nouveau, références comprises
    poser_mode(fr, 'read')
    attendre(fr, "ptMarkers.every(m => !m.dragging.enabled()) && refGroup.getLayers().every(m => !m.dragging.enabled())", 'points et références figés en Lire', lu='[ptMarkers.map(m => m.dragging.enabled()), refGroup.getLayers().map(m => m.dragging.enabled())]')
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_references_are_redrawn_at_each_mode_change_even_when_the_display_menu_hides_them(browser):
    pg, fr = prepare(browser)
    fr.evaluate("() => { DISP.refs = false; drawRefs(); }")
    poser_mode(fr, 'ref')                                  # le mode Ref. rend ce qu'il édite (dspReveal) : la référence revient, glissable
    attendre(fr, "refGroup.getLayers().length === 1 && refGroup.getLayers()[0].dragging.enabled()", 'la référence rendue, glissable', lu='[refGroup.getLayers().length, refGroup.getLayers().map(m => m.dragging.enabled())]')
    fr.evaluate("() => { DISP.refs = false; }")            # le menu Affichage les masque de nouveau, sans redessin
    poser_mode(fr, 'read')
    fr.evaluate("() => { DISP.refs = true; drawRefs(); }")  # redessinées sans changer de mode : elles naissent figées
    attendre(fr, "refGroup.getLayers().length === 1 && !refGroup.getLayers()[0].dragging.enabled()", 'la référence figée en Lire', lu='[refGroup.getLayers().length, refGroup.getLayers().map(m => m.dragging.enabled())]')
    pg.context.close()


@needs_pw
def test_touching_a_point_or_a_reference_in_read_mode_selects_it(browser):
    pg, fr = prepare(browser, w=412, h=860)
    # le banc n'a pas de réseau : le bandeau « Fond indisponible » arrive quand le délai des tuiles est écoulé et, sur 412 px, recouvre la référence ; le fond « grille » n'en a pas
    fr.evaluate("() => dspSetBase('grid')")
    attendre(fr, "S.ui.layer === 'grid' && !inFallback && !document.getElementById('fallback').classList.contains('show')", 'le fond grille, sans bandeau de repli', lu="[S.ui.layer, inFallback, document.getElementById('fallback').classList.contains('show')]")
    attendre_mise_en_page(fr)
    s = ecran(pg, fr)
    pg.touchscreen.tap(*s['p1'])
    attendre(fr, 'sel === 1 && selR === -1', 'le point 1 sélectionné', lu='[sel, selR]')
    pg.touchscreen.tap(*ecran(pg, fr)['r0'])
    attendre(fr, 'selR === 0 && sel === -1', 'la référence 0 sélectionnée', lu='[sel, selR]')
    pg.mouse.click(*ecran(pg, fr)['p0'])
    attendre(fr, 'sel === 0 && selR === -1', 'le point 0 sélectionné à la souris', lu='[sel, selR]')
    assert fr.evaluate("() => tapMode") == 'read' and pg.errs == []
    pg.context.close()


def glisser_doigt(pg, xy, dx, dy):
    """Un glisser au doigt (Input.dispatchTouchEvent, session CDP) du centre d'un marqueur"""
    cdp = pg.context.new_cdp_session(pg)
    x, y = xy
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    for i in range(1, 9):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * i / 8, 'y': y + dy * i / 8}]})
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    cdp.detach()


@needs_pw
def test_a_finger_drag_moves_a_route_point_in_point_mode_and_does_not_in_read_mode(browser):
    pg, fr = prepare(browser, w=412, h=860)
    poser_mode(fr, 'wp')
    attendre(fr, "ptMarkers.every(m => m.dragging.enabled())", 'points glissables en mode Point', lu='ptMarkers.map(m => m.dragging.enabled())')
    st0 = fr.evaluate(STATE)
    glisser_doigt(pg, ecran(pg, fr)['p0'], 30, 20)
    # le témoin : en mode Point le doigt déplace le point (sinon le banc ne sait pas glisser au doigt et ce test n'éprouve rien)
    attendre(fr, "S.points[0].lat !== arg[0] || S.points[0].lon !== arg[1]", 'le point 0 déplacé au doigt en mode Point', lu='S.points[0]', arg=st0['pts'][0])
    poser_mode(fr, 'read')
    attendre(fr, "ptMarkers.every(m => !m.dragging.enabled())", 'points figés en Lire', lu='ptMarkers.map(m => m.dragging.enabled())')
    st1 = fr.evaluate(STATE)
    glisser_doigt(pg, ecran(pg, fr)['p0'], 30, 20)
    attendre_mise_en_page(fr)
    assert fr.evaluate(STATE) == st1
    assert pg.errs == []
    pg.context.close()
