"""Plusieurs objets au même endroit de la carte du Route Planner : la liste « n au même endroit. Lequel ? ».
Au navigateur (le shell construit, chromium, aucun réseau ; 390 × 844 au doigt et 1 366 × 800 à la souris), sur la route d'exemple (à son ouverture : le point 4 sur les références A, B et C,
les points 2 et 5 au même lieu, le point 0 sur l'aérodrome d'Akrotiri). Les contrôles passent par le DOM, jamais par une capture."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_mise_en_page, cadre_export  # noqa: E402
from test_rp_etiquettes_pose import browser, needs_pw  # noqa: E402,F401
from test_rp_etiquettes_pose import open_rp as open_rp_commun  # noqa: E402

SIZES = [pytest.param(390, 844, True, id='phone'), pytest.param(1366, 800, False, id='desktop')]
NNBSP = '\u202f'

# la liste ouverte : son titre, ses lignes (symbole, nom, droite), sa place et celle de la carte ; null sans liste
PANEL = """() => {
  const p = document.getElementById('lq-panel');
  if (!p) return null;
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  return { title: p.querySelector('.lq-title').textContent, n: document.querySelectorAll('#lq-panel').length, rings: document.querySelectorAll('.lq-ring').length,
    role: p.querySelector('.lq-rows').getAttribute('role'), label: p.querySelector('.lq-rows').getAttribute('aria-label'), x: p.querySelector('.lq-x').getAttribute('aria-label'), xbox: box(p.querySelector('.lq-x')),
    rows: [...p.querySelectorAll('.lq-opt')].map(r => ({ role: r.getAttribute('role'), sym: r.querySelector('.lq-ico').firstElementChild ? (r.querySelector('.lq-ico').firstElementChild.getAttribute('class') || r.querySelector('.lq-ico').firstElementChild.tagName) : '',
      mark: r.querySelector('.lq-ico').textContent, name: r.querySelector('.lq-nm').textContent, right: r.querySelector('.lq-r').textContent, h: r.getBoundingClientRect().height })),
    box: box(p), map: box(map.getContainer()), cls: p.className };
}"""
WORK = "() => JSON.stringify([S.points, S.refs, localStorage.getItem('route_state_v1'), localStorage.getItem('route_set_v1'), localStorage.getItem('route_layers_v1')])"
# le centre (dans le cadre de l'outil) d'un élément de la carte, et ce qui est dessus
CENTRE = """(js) => { const e = eval(js); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }"""
DOT = "ptMarkers[%d].getElement().querySelector('.wp-dot')"
NAME = "ptMarkers[%d].getElement().querySelector('.wp-name')"
TIME = "ptMarkers[%d].getElement().querySelector('.wp-time')"
REF = "refGroup.getLayers()[%d].getElement().querySelector('.rf-dot')"
REFNAME = "refGroup.getLayers()[%d].getElement().querySelector('.wp-name')"


def open_rp(br, w, h, touch):
    """Le banc commun, sans le bandeau « fond de carte indisponible » : les tuiles sont bloquées, il finit par s'afficher en haut de la carte et prendrait un toucher."""
    pg, fr = open_rp_commun(br, w, h, touch)
    fr.add_style_tag(content='#fallback { display: none !important; }')
    return pg, fr


def at(pg, fr, js, dx=0, dy=0):
    """Le point de la page du centre de l'élément que rend `js`, décalé de (dx, dy)."""
    c = fr.evaluate(CENTRE, js)
    assert c, js
    off = pg.query_selector('#iframe-rp').bounding_box()
    return off['x'] + c[0] + dx, off['y'] + c[1] + dy


def press(pg, fr, touch, xy):
    """Un toucher ou un clic. Deux touchers au même endroit à moins de 300 ms sont un double toucher (en mode Lire il zoome) : celui-ci vient plus tard."""
    last = getattr(pg, 'last_press', None)
    if last and abs(last[0] - xy[0]) < 40 and abs(last[1] - xy[1]) < 40:
        pg.wait_for_timeout(600)       # délai voulu : deux gestes distincts, pas un double toucher ni un double clic
    pg.last_press = xy
    (pg.touchscreen.tap if touch else pg.mouse.click)(*xy)


def panel(fr):
    return fr.evaluate(PANEL)


def empty_spot(pg, fr):
    """Un point de la page où la carte est nue : ni repère, ni boîte, ni contrôle."""
    c = fr.evaluate("""() => { const m = map.getContainer().getBoundingClientRect();
      const around = [[0, 0]]; [24, 44].forEach(r => { for (let k = 0; k < 8; k++) around.push([r * Math.cos(k * Math.PI / 4), r * Math.sin(k * Math.PI / 4)]); });
      for (let y = m.top + m.height * 0.3; y < m.bottom - 80; y += 23) for (let x = m.left + 70; x < m.right - 70; x += 17) {
        if (around.every(d => document.elementFromPoint(x + d[0], y + d[1]) === map.getContainer())) return [x, y];       /* au doigt, le navigateur prend un repère voisin : rien à 44 px */
      } return null; }""")
    assert c, 'aucune place nue sur la carte'
    off = pg.query_selector('#iframe-rp').bounding_box()
    return off['x'] + c[0], off['y'] + c[1]


def opened(fr):
    attendre(fr, "!!document.getElementById('lq-panel')", 'la liste ouverte')
    return panel(fr)


def closed(fr):
    attendre(fr, "!document.getElementById('lq-panel') && !document.querySelector('.lq-ring')", 'la liste et son anneau fermés')


def pick(pg, fr, touch, k):
    press(pg, fr, touch, at(pg, fr, "document.querySelectorAll('#lq-panel .lq-opt')[%d]" % k))
    closed(fr)


def mode(fr, m):
    fr.evaluate("(m) => document.querySelector('#tapmode [data-tap=\"' + m + '\"]').click()", m)
    attendre(fr, 'tapMode === arg', 'le mode de la carte', arg=m, lu='tapMode')
    attendre_mise_en_page(fr)


def sel(fr):
    return fr.evaluate('() => [sel, selR]')


def names(p):
    return [(r['mark'], r['name'], r['right']) for r in p['rows']]


def end(pg):
    assert pg.errs == [], pg.errs
    pg.context.close()


# ---------- 1 · le point 4 et les trois références ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_cluster_of_point_4_lists_its_objects_and_the_chosen_reference_alone_is_selected(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    before = fr.evaluate(WORK)
    press(pg, fr, touch, at(pg, fr, DOT % 4))
    p = opened(fr)
    time4 = fr.evaluate("() => ptMarkers[4].getElement().querySelector('.wp-time').textContent")
    want = [('4', 'KARAVOSTASI', time4), ('A', 'ÎLE PETRA', 'Référence'), ('B', 'PONT KARAVOSTASI', 'Référence'), ('C', 'SA-9 SUSPECT', 'Référence')]
    if not touch:
        want = [want[0], want[2]]       # à la souris : seuls les symboles sous le pointeur
    assert names(p) == want, p
    assert p['title'] == '%d au même endroit. Lequel%s?' % (len(want), NNBSP) == p['label'] and p['x'] == 'Fermer' and p['n'] == 1 and p['rings'] == 1, p
    assert p['role'] == 'menu' and all(r['role'] == 'menuitem' and r['h'] >= 48 for r in p['rows']) and p['xbox']['w'] == 44 and p['xbox']['h'] == 44, p
    assert p['rows'][0]['sym'].startswith('wp-dot') and p['rows'][-1]['sym'].startswith('rf-dot'), p
    assert sel(fr) == [-1, -1] and fr.evaluate(WORK) == before                       # ouvrir ne choisit rien
    pick(pg, fr, touch, [r['mark'] for r in p['rows']].index('B'))
    attendre(fr, 'selR === 1', 'la référence B choisie', lu='[sel, selR]')
    assert sel(fr) == [-1, 1] and fr.evaluate(WORK) == before
    assert fr.evaluate("() => document.querySelectorAll('#map .rf-dot.sel').length + document.querySelectorAll('#map .wp-dot.sel').length") == 1
    # en anglais : les mêmes lignes, la même liste
    fr.evaluate("() => setLang('en')")
    attendre_mise_en_page(fr)
    press(pg, fr, touch, at(pg, fr, DOT % 4))
    p = opened(fr)
    assert p['title'] == '%d in the same place. Which one?' % len(want) and p['x'] == 'Close' and p['rows'][-1]['right'] == 'Reference', p
    end(pg)


# ---------- 2 · les points 2 et 5, au même lieu ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_two_route_points_in_the_same_place_each_show_their_time(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    press(pg, fr, touch, at(pg, fr, DOT % 5))
    p = opened(fr)
    times = fr.evaluate("() => [2, 5].map(i => ptMarkers[i].getElement().querySelector('.wp-time').textContent)")
    assert times[0] != times[1] and names(p) == [('2', 'POLIS', times[0]), ('5', 'POLIS', times[1])], p
    pick(pg, fr, touch, 0)
    attendre(fr, 'sel === 2', 'le point 2 choisi, sous le point 5', lu='sel')
    assert sel(fr) == [2, -1]
    # un nom vide : la nature et le numéro ; un nom long se coupe, l'heure jamais
    fr.evaluate("() => { S.points[2].name = ''; S.points[5].name = 'W'.repeat(60); drawRoute(); drawRefs(); }")
    attendre_mise_en_page(fr)
    press(pg, fr, touch, at(pg, fr, DOT % 2))
    p = opened(fr)
    assert [r['name'] for r in p['rows']] == ['Point 2', 'W' * 60], p
    assert fr.evaluate("""() => [...document.querySelectorAll('#lq-panel .lq-opt')].map(r => { const n = r.querySelector('.lq-nm'), t = r.querySelector('.lq-r');
        return [n.scrollWidth > n.clientWidth, t.scrollWidth <= t.clientWidth && t.getBoundingClientRect().right <= r.getBoundingClientRect().right]; })""") == [[False, True], [True, True]]
    end(pg)


# ---------- 3 · un objet seul, un nom, une heure : pas de liste ; Entrée n'en ouvre pas non plus ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_lone_object_a_name_or_a_time_act_at_once_and_enter_opens_no_list(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    n = fr.evaluate('() => [S.points.length, S.refs.length]')
    press(pg, fr, touch, at(pg, fr, DOT % 3))
    attendre(fr, 'sel === 3', 'le point 3, seul, choisi d’un geste', lu='sel')
    assert panel(fr) is None
    press(pg, fr, touch, at(pg, fr, NAME % 4))
    attendre(fr, 'sel === 4', 'le point 4 choisi par son nom', lu='sel')
    assert panel(fr) is None
    press(pg, fr, touch, at(pg, fr, REFNAME % 1))
    attendre(fr, 'selR === 1', 'la référence B choisie par son nom', lu='selR')
    assert panel(fr) is None
    fr.evaluate("() => ptMarkers[4].getElement().focus()")
    pg.keyboard.press('Enter')
    attendre_mise_en_page(fr)
    assert panel(fr) is None and fr.evaluate('() => [S.points.length, S.refs.length]') == n
    press(pg, fr, touch, at(pg, fr, TIME % 4))
    attendre(fr, "sel === 4 && document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === '4'", "l'heure touchée ouvre son champ", lu='[sel, document.activeElement.className]')
    assert panel(fr) is None
    end(pg)


# ---------- 4 · à la souris : le symbole lui-même ----------

@needs_pw
def test_with_the_mouse_only_the_symbols_under_the_pointer_count(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    press(pg, fr, False, at(pg, fr, DOT % 4))
    assert [r['mark'] for r in opened(fr)['rows']] == ['4', 'B']
    press(pg, fr, False, at(pg, fr, "document.querySelector('#lq-panel .lq-x')"))
    closed(fr)
    # sur le losange C, hors du disque du point 4 : C seule, tout de suite
    press(pg, fr, False, at(pg, fr, REF % 2, 3, 2))
    attendre(fr, 'selR === 2', 'la référence C choisie d’un clic', lu='[sel, selR]')
    assert panel(fr) is None
    # l'aérodrome sous le point 0 : au centre les deux ; hors de son petit disque mais dans celui du point, le point seul
    press(pg, fr, False, at(pg, fr, DOT % 0))
    assert [r['name'] for r in opened(fr)['rows']] == ['AKROTIRI', 'Akrotiri']
    press(pg, fr, False, at(pg, fr, "document.querySelector('#lq-panel .lq-x')"))
    closed(fr)
    press(pg, fr, False, at(pg, fr, DOT % 0, -10, 0))
    attendre(fr, 'sel === 0', 'le point 0 choisi d’un clic hors de l’aérodrome', lu='[sel, selR]')
    assert panel(fr) is None
    end(pg)


# ---------- 5 · un aérodrome sous un point ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_airfield_row_does_what_a_touch_on_the_airfield_does_in_each_mode(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    n = fr.evaluate('() => [S.points.length, S.refs.length]')
    press(pg, fr, touch, at(pg, fr, DOT % 0))
    p = opened(fr)
    assert [(r['name'], r['right']) for r in p['rows']][1] == ('Akrotiri', 'Aérodrome') and p['rows'][1]['sym'] == 'af-icon af-a', p
    pick(pg, fr, touch, 1)
    attendre(fr, "!document.getElementById('fiche').hidden && document.getElementById('fiche-titre').textContent === 'Akrotiri'", 'la fiche du terrain ouverte en mode Lire')
    assert fr.evaluate('() => [S.points.length, S.refs.length]') == n
    fr.evaluate("() => document.getElementById('fiche-fermer').click()")
    attendre(fr, "document.getElementById('fiche').hidden", 'la fiche fermée')
    mode(fr, 'ref')
    press(pg, fr, touch, at(pg, fr, DOT % 0))
    opened(fr)
    pick(pg, fr, touch, 1)
    attendre(fr, "S.refs.length === arg && S.refs[S.refs.length - 1].name === 'AKROTIRI'", 'une référence au nom de l’aérodrome', arg=n[1] + 1, lu='S.refs.map(p => p.name)')
    mode(fr, 'wp')
    press(pg, fr, touch, at(pg, fr, DOT % 0))
    p = opened(fr)
    pick(pg, fr, touch, [r['name'] for r in p['rows']].index('Akrotiri'))
    attendre(fr, "S.points.length === arg && S.points[S.points.length - 1].name === 'AKROTIRI'", 'un point au nom de l’aérodrome', arg=n[0] + 1, lu='S.points.map(p => p.name)')
    end(pg)


# ---------- 6 · les symboles d'un calque et un point ----------

LAYER = """() => { const q = S.points[3], at = { lat: q.lat, lon: q.lon };
  CF_LAYERS.push({ id: 'lq-essai', name: 'Essai', visible: true, source: { kind: 'drawn', file: '' }, items: [
    Object.assign({ id: 'lq-s', type: 'symbol', name: 'ALPHA', sidc: symSidc('H', 'GPUCI---', '-'), style: 'fill', size: 'm', formation: '' }, at),
    Object.assign({ id: 'lq-p', type: 'point', name: '', kind: 'target', note: '', color: '#c8102e' }, at)] });
  persistLayers(); drawLayers(); }"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_symbol_row_opens_its_sheet_in_read_mode_and_acts_like_an_airfield_elsewhere(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    fr.evaluate(LAYER)
    attendre_mise_en_page(fr)
    n = fr.evaluate('() => S.points.length')
    kind = fr.evaluate("() => symLabel(CF_LAYERS.find(l => l.id === 'lq-essai').items[0].sidc)")
    press(pg, fr, touch, at(pg, fr, DOT % 3))
    p = opened(fr)
    assert [(r['name'], r['right']) for r in p['rows']][1:] == [('ALPHA', kind), ('Cible', '')], p
    assert all(r['sym'] for r in p['rows']), p
    pick(pg, fr, touch, 1)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-f-nm') && document.querySelector('.cf-popup .cf-f-nm').textContent === 'ALPHA'", 'la fiche du symbole ouverte en mode Lire')
    assert fr.evaluate('() => S.points.length') == n
    # la liste ferme la fiche ouverte
    # la fiche ouverte se ferme d'elle-même quand la liste s'ouvre
    fr.evaluate("() => { map.closePopup(); cfGroup.getLayers().find(m => m.lqObj && m.lqObj.ref.id === 'lq-s').openPopup(); }")
    attendre(fr, "!!document.querySelector('.cf-popup')", 'la fiche ouverte')
    attendre_mise_en_page(fr)
    press(pg, fr, touch, at(pg, fr, DOT % 3))
    opened(fr)
    attendre(fr, "!document.querySelector('.cf-popup')", 'la fiche fermée par la liste')
    pg.keyboard.press('Escape')
    closed(fr)
    mode(fr, 'wp')
    press(pg, fr, touch, at(pg, fr, DOT % 3))
    p = opened(fr)
    pick(pg, fr, touch, [r['name'] for r in p['rows']].index('ALPHA'))
    attendre(fr, "S.points.length === arg && S.points[S.points.length - 1].name === 'ALPHA'", 'un point au nom du symbole', arg=n + 1, lu='S.points.map(p => p.name)')
    end(pg)


# ---------- 7 · Dessin, Règle, image pour le briefing ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_no_list_in_draw_mode_ruler_mode_or_the_briefing_image(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    for m in ('draw', 'ruler'):
        mode(fr, m)
        press(pg, fr, touch, at(pg, fr, DOT % 4))
        attendre_mise_en_page(fr)
        assert panel(fr) is None, m
    mode(fr, 'read')
    fr.evaluate('() => expOpen()')
    cadre_export(fr, True)
    attendre_mise_en_page(fr)
    press(pg, fr, touch, at(pg, fr, DOT % 4))
    attendre_mise_en_page(fr)
    assert panel(fr) is None
    end(pg)


# ---------- 8 · chaque façon de fermer ; le clavier ----------

def open_on_4(pg, fr, touch):
    press(pg, fr, touch, at(pg, fr, DOT % 4))
    return opened(fr)


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_every_way_of_closing_chooses_and_writes_nothing(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, 'wp')
    base = fr.evaluate(WORK)
    view = "() => [map.getCenter().lat, map.getCenter().lng, map.getZoom()]"
    home = fr.evaluate(view)

    def unchanged(why, selected=True):
        closed(fr)
        assert fr.evaluate(WORK) == base, why
        if selected:
            assert sel(fr) == [-1, -1], why

    def back_home():
        fr.evaluate("(v) => map.setView([v[0], v[1]], v[2], { animate: false })", home)
        attendre_mise_en_page(fr)

    focus = "() => document.activeElement === map.getContainer()"
    open_on_4(pg, fr, touch)
    press(pg, fr, touch, at(pg, fr, "document.querySelector('#lq-panel .lq-x')"))
    unchanged('×')
    assert fr.evaluate(focus)
    open_on_4(pg, fr, touch)
    pg.keyboard.press('Escape')
    unchanged('Échap')
    assert fr.evaluate(focus)
    # un toucher ailleurs sur la carte : ni point ni référence ; sur un autre repère non plus
    open_on_4(pg, fr, touch)
    spot = empty_spot(pg, fr)       # la liste ouverte : la place est hors d'elle
    press(pg, fr, touch, spot)
    unchanged('toucher dans le vide')
    open_on_4(pg, fr, touch)
    press(pg, fr, touch, at(pg, fr, DOT % 3))       # au-dessus de la liste
    unchanged('toucher sur un autre repère')
    # et le toucher suivant agit à nouveau
    press(pg, fr, touch, spot)
    attendre(fr, 'S.points.length === 7', 'le toucher suivant pose un point', lu='S.points.length')
    fr.evaluate('() => deletePoint(6)')
    fr.evaluate('() => { sel = -1; drawRoute(); drawRefs(); syncRows(); persistState(); }')
    attendre_mise_en_page(fr)
    base = fr.evaluate(WORK)
    for name, js in (('déplacement', 'map.panBy([30, 20], { animate: false })'), ('zoom', 'map.setZoom(map.getZoom() + 1, { animate: false })'),
                     ('fenêtre quittée', "window.dispatchEvent(new Event('blur'))"), ('fenêtre redimensionnée', "window.dispatchEvent(new Event('resize'))")):
        open_on_4(pg, fr, touch)
        fr.evaluate('() => { %s; }' % js)
        unchanged(name)
        back_home()
    # un mode touché ferme et agit
    open_on_4(pg, fr, touch)
    press(pg, fr, touch, at(pg, fr, "document.querySelector('#tapmode [data-tap=ref]')"))
    unchanged('mode')
    attendre(fr, "tapMode === 'ref'", 'le mode Réf.', lu='tapMode')
    mode(fr, 'wp')
    if touch:
        open_on_4(pg, fr, touch)
        press(pg, fr, touch, at(pg, fr, "document.querySelector('#tab-bar [data-tab=route]')"))
        unchanged('onglet')
        assert fr.evaluate("() => document.body.dataset.activeTab") == 'route'
        press(pg, fr, touch, at(pg, fr, "document.querySelector('#tab-bar [data-tab=map]')"))
        attendre(fr, "document.body.dataset.activeTab === 'map'", "l'onglet Carte")
        attendre_mise_en_page(fr)
        back_home()
    # le geste retour du téléphone : un niveau, l'outil reste
    open_on_4(pg, fr, touch)
    attendre(pg, 'NAV.h === 2 && NAV.pending === 0', 'la liste comptée comme un niveau', lu='[NAV.h, NAV.pending]')
    pg.evaluate('() => history.back()')
    unchanged('retour')
    attendre(pg, "NAV.h === 1 && NAV.pending === 0 && activeModule === 'rp'", 'un seul niveau fermé, l’outil reste', lu='[NAV.h, NAV.pending, activeModule]')
    open_on_4(pg, fr, touch)
    fr.evaluate("() => setLang('en')")
    unchanged('langue')
    # la bulle des coordonnées : la liste la ferme
    fr.evaluate("() => coOpen(map.containerPointToLatLng([map.getSize().x / 2, map.getSize().y - 20]))")       # en bas : la bulle ne couvre pas le point 4
    attendre_mise_en_page(fr)
    back_home()                                   # la bulle a pu faire glisser la carte : la vue revient, la bulle reste
    assert fr.evaluate("() => CO.pop !== null")
    open_on_4(pg, fr, touch)
    assert fr.evaluate("() => CO.pop === null && !document.querySelector('.co-popup')")
    assert panel(fr)['n'] == 1
    # au clavier : flèches, Entrée
    rows = "() => [...document.querySelectorAll('#lq-panel .lq-opt')].indexOf(document.activeElement)"
    for key, k in (('ArrowDown', 0), ('ArrowDown', 1), ('End', len(panel(fr)['rows']) - 1), ('ArrowUp', len(panel(fr)['rows']) - 2), ('Home', 0), ('ArrowDown', 1)):
        pg.keyboard.press(key)
        assert fr.evaluate(rows) == k, key
    chosen = panel(fr)['rows'][1]['mark']
    pg.keyboard.press('Enter')
    closed(fr)
    attendre(fr, 'sel >= 0 || selR >= 0', 'la ligne choisie au clavier', lu='[sel, selR]')
    i, j = sel(fr)
    assert chosen == (str(i) if i >= 0 else 'ABCDEFGHIJKL'[j]) and fr.evaluate(focus)
    end(pg)


# ---------- 9 · la liste entière dans la carte, à chaque bord ----------

# la vue est déplacée pour que le point 4 tombe au point (x, y) de la carte
PUT = """([x, y]) => { const p = map.latLngToContainerPoint([S.points[4].lat, S.points[4].lon]); map.panBy([p.x - x, p.y - y], { animate: false }); }"""
INSIDE = """() => { const p = document.getElementById('lq-panel'), m = map.getContainer().getBoundingClientRect(), r = p.getBoundingClientRect(), rows = p.querySelector('.lq-rows');
  const bad = [];
  p.querySelectorAll('.lq-title, .lq-nm, .lq-r').forEach(e => { if (e.textContent && parseFloat(getComputedStyle(e).fontSize) < 12) bad.push('petit ' + e.textContent); });
  p.querySelectorAll('.lq-r').forEach(e => { if (!e.classList.contains('lq-kind') && e.scrollWidth > e.clientWidth) bad.push('coupé ' + e.textContent); });
  p.querySelectorAll('.lq-opt').forEach(o => { const q = o.getBoundingClientRect(), t = o.querySelector('.lq-r').getBoundingClientRect(); if (q.height < 48 || t.right > q.right + 0.5) bad.push('ligne ' + o.textContent); });
  return { inside: r.left >= m.left - 0.5 && r.right <= m.right + 0.5 && r.top >= m.top - 0.5 && r.bottom <= m.bottom + 0.5, box: [r.left, r.top, r.right, r.bottom], map: [m.left, m.top, m.right, m.bottom],
    bad: bad, scroll: rows.scrollHeight - rows.clientHeight, shown: rows.clientHeight, n: rows.children.length }; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(360, 640), (667, 375)])
def test_the_whole_list_stays_inside_the_map_at_every_edge(browser, w, h):
    pg, fr = open_rp(browser, w, h, True)
    fr.evaluate("() => { S.points[4].name = 'M'.repeat(40); S.refs.forEach((p, i) => { p.name = 'W'.repeat(30 + i); }); drawRoute(); drawRefs(); }")
    for lang in ('fr', 'en'):
        fr.evaluate("(l) => setLang(l)", lang)
        attendre_mise_en_page(fr)
        size = fr.evaluate("() => { const s = map.getSize(); return [s.x, s.y]; }")
        bar = fr.evaluate("() => document.getElementById('tapmode').getBoundingClientRect().bottom - map.getContainer().getBoundingClientRect().top")
        places = {'gauche': (18, size[1] * 0.75), 'droite': (size[0] - 18, size[1] * 0.6), 'haut': (size[0] / 2, bar + 24), 'bas': (size[0] / 2, size[1] - 24), 'milieu': (size[0] / 2, size[1] / 2)}
        for where, xy in places.items():
            fr.evaluate(PUT, [round(xy[0]), round(xy[1])])
            attendre_mise_en_page(fr)
            press(pg, fr, True, at(pg, fr, DOT % 4))
            opened(fr)
            r = fr.evaluate(INSIDE)
            assert r['inside'] and r['bad'] == [] and r['n'] == 4, (lang, where, size, r)
            if h > 500:
                assert r['scroll'] <= 0, (lang, where, r)       # quatre lignes : sans défiler
            pg.keyboard.press('Escape')
            closed(fr)
    # huit objets : six lignes au plus sans défiler, les autres en défilant
    fr.evaluate("() => { const p = S.refs[1]; for (let i = 0; i < 4; i++) addRef(p.lat, p.lon, 'R' + i); }")
    fr.evaluate(PUT, [round(size[0] / 2), round(size[1] / 2)])
    attendre_mise_en_page(fr)
    press(pg, fr, True, at(pg, fr, DOT % 4))
    opened(fr)
    r = fr.evaluate(INSIDE)
    row = fr.evaluate("() => document.querySelector('#lq-panel .lq-opt').offsetHeight + 1")
    assert r['inside'] and r['bad'] == [] and r['n'] == 8 and r['scroll'] > 0 and r['shown'] <= 6 * row, (r, row)
    pg.keyboard.press('End')                                                         # au clavier, la dernière ligne est amenée en vue
    assert fr.evaluate("() => { const q = document.activeElement.getBoundingClientRect(), b = document.querySelector('#lq-panel .lq-rows').getBoundingClientRect(); return q.bottom <= b.bottom + 1 && q.top >= b.top - 1; }")
    end(pg)


# ---------- 10 · après un pincement ou un glissé ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_no_list_after_a_drag_or_a_pinch(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    centre = "() => [map.getCenter().lat, map.getCenter().lng]"
    for m in ('read', 'wp'):
        mode(fr, m)
        x, y = at(pg, fr, DOT % 4)
        before = fr.evaluate("(m) => JSON.stringify(m === 'read' ? [map.getCenter().lat, map.getCenter().lng] : S.points.map(p => [p.lat, p.lon]).concat(S.refs.map(p => [p.lat, p.lon])))", m)
        if touch:
            cdp = pg.context.new_cdp_session(pg)
            send = lambda kind, pts: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': a, 'y': b, 'id': i} for i, (a, b) in enumerate(pts)]})
            send('touchStart', [(x, y)])
            for k in range(1, 9):
                send('touchMove', [(x + 8 * k, y + 6 * k)])
            send('touchEnd', [])
        else:
            pg.mouse.move(x, y)
            pg.mouse.down()
            for k in range(1, 9):
                pg.mouse.move(x + 8 * k, y + 6 * k)
            pg.mouse.up()
        attendre(fr, "(arg[0] === 'read' ? JSON.stringify([map.getCenter().lat, map.getCenter().lng]) : JSON.stringify(S.points.map(p => [p.lat, p.lon]).concat(S.refs.map(p => [p.lat, p.lon])))) !== arg[1]",
                 'le glissé a déplacé la carte (mode Lire) ou un repère (mode Point)', arg=[m, before], lu=centre[6:])
        attendre_mise_en_page(fr)
        assert panel(fr) is None, ('glissé', m)
        if m == 'wp':
            fr.evaluate("() => { sel = -1; selR = -1; drawRoute(); drawRefs(); }")
    if touch:
        mode(fr, 'read')
        x, y = at(pg, fr, DOT % 2)
        z = fr.evaluate('() => map.getZoom()')
        send('touchStart', [(x, y)])
        send('touchStart', [(x, y), (x + 40, y + 40)])
        for k in range(1, 9):
            send('touchMove', [(x - 6 * k, y - 6 * k), (x + 40 + 6 * k, y + 40 + 6 * k)])
        send('touchEnd', [])
        attendre(fr, 'map.getZoom() !== arg', 'le pincement a zoomé', arg=z, lu='map.getZoom()')
        attendre_mise_en_page(fr)
        assert panel(fr) is None, 'pincement'
    # le geste suivant, franc, ouvre la liste
    mode(fr, 'read')
    press(pg, fr, touch, at(pg, fr, DOT % 2))
    assert len(opened(fr)['rows']) >= 2
    end(pg)


@needs_pw
def test_a_short_mouse_drag_that_leaves_two_objects_under_the_pointer_opens_no_list(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    x, y = at(pg, fr, DOT % 4, 6, 0)
    centre = "() => JSON.stringify(map.getCenter())"
    before = fr.evaluate(centre)
    pg.mouse.move(x, y)
    pg.mouse.down()
    for k in range(1, 7):
        pg.mouse.move(x + 2 * k, y)
    pg.mouse.up()
    attendre(fr, 'JSON.stringify(map.getCenter()) !== arg', 'le glissé a déplacé la carte', arg=before, lu='map.getCenter()')
    attendre_mise_en_page(fr)
    off = pg.query_selector('#iframe-rp').bounding_box()
    assert fr.evaluate("([x, y]) => lqMarkers().filter(m => lqHit(m, x, y, false)).length", [x - off['x'], y - off['y']]) >= 2, 'il reste deux objets sous le point pressé'
    assert panel(fr) is None
    end(pg)


# ---------- l'objet touché, le symbole touché hors de son dessin, l'hélistation, les calques relus ----------

# un point de la zone du point 4 à plus de 22 px de son centre, avec au moins deux références à 22 px ou moins
CORNER = """() => {
  const mid = e => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const icon = ptMarkers[4].getElement(), c = mid(icon.querySelector('.wp-dot')), refs = refGroup.getLayers().map(m => mid(m.getElement().querySelector('.rf-dot')));
  for (let dy = -30; dy <= 30; dy++) for (let dx = -30; dx <= 30; dx++) {
    const x = c[0] + dx, y = c[1] + dy, e = document.elementFromPoint(x, y);
    if (Math.hypot(dx, dy) > 23 && e && icon.contains(e) && !e.closest('.wp-lbl, .wp-name') && refs.filter(q => Math.hypot(x - q[0], y - q[1]) <= 21).length >= 2) return [x, y];
  }
  return null;
}"""


@needs_pw
def test_the_touched_object_is_always_in_the_list(browser):
    pg, fr = open_rp(browser, 390, 844, True)
    c = fr.evaluate(CORNER)
    assert c, 'aucun coin de la zone du point 4 à plus de 22 px de son centre'
    off = pg.query_selector('#iframe-rp').bounding_box()
    press(pg, fr, True, (off['x'] + c[0], off['y'] + c[1]))
    p = opened(fr)
    marks = [r['mark'] for r in p['rows']]
    assert marks[0] == '4' and len(marks) >= 3 and p['title'].startswith('%d ' % len(marks)), p
    end(pg)


# un petit symbole seul au milieu de la carte, et une cible à côté de lui, là où s'écrit sa désignation : le point à toucher
BESIDE = """() => {
  const box = map.getContainer().getBoundingClientRect();
  const bare = (x, y) => { for (let dx = -72; dx <= 40; dx += 8) for (let dy = -40; dy <= 40; dy += 8) if (document.elementFromPoint(x + dx, y + dy) !== map.getContainer()) return false; return true; };       /* au doigt, le navigateur prend un nom voisin */
  let spot = null;
  for (let y = box.top + box.height * 0.3; !spot && y < box.bottom - 90; y += 11) for (let x = box.left + 90; !spot && x < box.right - 60; x += 13) if (bare(x, y)) spot = [x - box.left, y - box.top];
  const ll = map.containerPointToLatLng(spot);
  const sym = { id: 'lq-d', type: 'symbol', name: 'BRAVO', sidc: symSidc('H', 'GPUCI---', '-'), style: 'fill', size: 's', formation: '', lat: ll.lat, lon: ll.lng };
  const r = symRender(sym, symPx(sym.size)), d = lqBare(sym).ax + 1.5, q = map.latLngToContainerPoint(ll), t = map.containerPointToLatLng([q.x - d, q.y]);
  CF_LAYERS.push({ id: 'lq-essai', name: 'Essai', visible: true, source: { kind: 'drawn', file: '' }, items: [
    { id: 'lq-c', type: 'point', name: '', kind: 'target', note: '', color: '#c8102e', lat: t.lat, lon: t.lng }, sym] });
  persistLayers(); drawLayers();
  const c = map.getContainer().getBoundingClientRect();
  return { x: c.left + q.x - d, y: c.top + q.y, d: d, left: r.ax };
}"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_symbol_touched_on_its_designation_acts_at_once(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, 'wp')
    n = fr.evaluate('() => S.points.length')
    b = fr.evaluate(BESIDE)
    attendre_mise_en_page(fr)
    assert b['d'] <= 22 and b['d'] < b['left'], b       # à moins de 22 px du centre, hors du dessin, dans l'icône
    assert fr.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return cfGroup.getLayers().find(m => m.lqObj && m.lqObj.ref.id === 'lq-d').getElement().contains(e); }", [b['x'], b['y']])
    off = pg.query_selector('#iframe-rp').bounding_box()
    press(pg, fr, touch, (off['x'] + b['x'], off['y'] + b['y']))
    attendre(fr, "S.points.length === arg && S.points[S.points.length - 1].name === 'BRAVO'", 'un point au nom du symbole, d’un geste', arg=n + 1, lu='S.points.map(p => p.name)')
    assert panel(fr) is None
    end(pg)


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_heliport_row_says_heliport(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    name = fr.evaluate("""() => { const a = airfieldsOf(S.theatre).find(a => a[3] === 'h');
        S.points[3].lat = a[1]; S.points[3].lon = a[2]; drawRoute(); drawRefs(); map.setView([a[1], a[2]], 12, { animate: false }); return a[0]; }""")
    attendre_mise_en_page(fr)
    for lang, kind in (('fr', 'Hélistation'), ('en', 'Heliport')):
        fr.evaluate('(l) => setLang(l)', lang)
        attendre_mise_en_page(fr)
        press(pg, fr, touch, at(pg, fr, DOT % 3))
        p = opened(fr)
        assert [r['right'] for r in p['rows'] if r['name'] == name] == [kind], p
        pg.keyboard.press('Escape')
        closed(fr)
    end(pg)


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_layers_changed_in_another_tab_close_the_list(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    fr.evaluate(LAYER)
    attendre_mise_en_page(fr)
    press(pg, fr, touch, at(pg, fr, DOT % 3))
    assert 'ALPHA' in [r['name'] for r in opened(fr)['rows']]
    # ce qu'un autre onglet écrit, puis son évènement « storage »
    fr.evaluate("""() => { const o = JSON.parse(localStorage.getItem('route_layers_v1'));
        o.layers.find(l => l.id === 'lq-essai').items.splice(0, 1); localStorage.setItem('route_layers_v1', JSON.stringify(o));
        window.dispatchEvent(new StorageEvent('storage', { key: 'route_layers_v1' })); }""")
    closed(fr)
    assert fr.evaluate("() => !cfGroup.getLayers().some(m => m.lqObj && m.lqObj.ref.id === 'lq-s')")
    end(pg)


# ---------- la référence choisie passe devant les points ----------

PLACES = "() => JSON.stringify([S.points.map(p => [p.lat, p.lon]), S.refs.map(p => [p.lat, p.lon])])"
ON_TOP = "([x, y]) => { const e = document.elementFromPoint(x, y), i = e && e.closest('.leaflet-marker-icon'); return !i ? '' : i.classList.contains('rf-icon') ? i.querySelector('.rf-dot').textContent : i.querySelector('.wp-dot').textContent; }"


def choose(pg, fr, touch, mark):
    """Toucher l'amas du point 4 et choisir la ligne `mark`."""
    press(pg, fr, touch, at(pg, fr, DOT % 4))
    pick(pg, fr, touch, [r['mark'] for r in opened(fr)['rows']].index(mark))
    attendre_mise_en_page(fr)


def drag(pg, touch, x, y):
    if not touch:
        pg.mouse.move(x, y)
        pg.mouse.down()
        for k in range(1, 9):
            pg.mouse.move(x + 8 * k, y + 6 * k)
        pg.mouse.up()
        return
    cdp = pg.context.new_cdp_session(pg)
    send = lambda kind, pts: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': a, 'y': b, 'id': 0} for a, b in pts]})
    send('touchStart', [(x, y)])
    for k in range(1, 9):
        send('touchMove', [(x + 8 * k, y + 6 * k)])
    send('touchEnd', [])


@needs_pw
@pytest.mark.parametrize('m', ['ref', 'wp'])
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_chosen_reference_is_the_one_a_drag_takes(browser, w, h, touch, m):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, m)
    points, refs = json.loads(fr.evaluate(PLACES))
    x, y = at(pg, fr, DOT % 4)
    choose(pg, fr, touch, 'B')
    attendre(fr, 'selR === 1', 'la référence B choisie', lu='[sel, selR]')
    pg.wait_for_timeout(600)       # délai voulu : le glisser est un geste distinct du toucher qui a choisi
    drag(pg, touch, x, y)
    attendre(fr, 'S.refs[1].lat !== arg', 'la référence B déplacée', arg=refs[1][0], lu='[S.refs[1].lat, S.points[4].lat, sel, selR]')
    attendre_mise_en_page(fr)
    points2, refs2 = json.loads(fr.evaluate(PLACES))
    assert points2 == points and len(refs2) == len(refs) and [r for i, r in enumerate(refs2) if i != 1] == [r for i, r in enumerate(refs) if i != 1]
    assert sel(fr) == [-1, 1]
    end(pg)


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_point_chosen_after_a_reference_comes_back_in_front(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, 'ref')
    off = pg.query_selector('#iframe-rp').bounding_box()
    x, y = at(pg, fr, DOT % 4)
    inner = [x - off['x'], y - off['y']]
    assert fr.evaluate(ON_TOP, inner) == '4'
    choose(pg, fr, touch, 'B')
    assert fr.evaluate(ON_TOP, inner) == 'B', 'la référence choisie devant le point'
    # l'image pour le briefing redessine les références : le repère passé devant n'y entre pas
    assert fr.evaluate("() => bndSkip(refGroup.getLayers()[1].getElement(), { bad: new Set() })")
    choose(pg, fr, touch, '4')
    attendre(fr, 'sel === 4', 'le point 4 choisi par la liste', lu='[sel, selR]')
    assert fr.evaluate(ON_TOP, inner) == '4'
    assert fr.evaluate("() => refGroup.getLayers().every(m => m.options.pane === 'refs')")
    end(pg)


# ---------- le manuel et le journal des versions ----------

def test_the_manual_and_the_changelog_say_it():
    fm = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert 'Quand plusieurs objets sont au même endroit, un toucher ouvre une liste : choisissez le bon.' in fm
    assert 'When several objects are in the same place, a touch opens a list: pick the right one.' in fm
    assert 'Route Planner: touching several objects in the same place opens a short list to pick from.' in (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
