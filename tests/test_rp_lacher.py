"""Lâcher un objet de la carte du Route Planner sur un autre : le clic que le navigateur envoie alors à leur parent commun n'ajoute ni point ni référence.
Au navigateur (le shell construit, chromium, aucun réseau ; 1 366 × 800 à la souris et 390 × 844 au doigt), sur la route d'exemple. Les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_mise_en_page  # noqa: E402
from test_rp_etiquettes_pose import browser, needs_pw  # noqa: E402,F401
from test_rp_lequel import DOT, NAME, REF, at, empty_spot, end, mode, open_rp, press, sel  # noqa: E402

COUNT = "() => [S.points.length, S.refs.length]"
STATE = "() => JSON.stringify([S.points, S.refs])"
RESET = "(t) => { const [p, r] = JSON.parse(t); S.points = p; S.refs = r; sel = selR = -1; afterEdit(true); }"
BOX = "document.querySelectorAll('#map .lb')[0]"
BUTTON = "document.querySelector('#tapmode [data-tap=\"read\"]')"
INFO = "document.querySelector('#map .rp-info')"       # le « i » des crédits, un bouton de la carte
# la place de l'objet glissé, lue dans la route : un point, une référence, la boîte d'une branche
PLACE = {'wp': "(i) => JSON.stringify([S.points[i].lat, S.points[i].lon])",
         'ref': "(i) => JSON.stringify([S.refs[i].lat, S.refs[i].lon])",
         'box': "(i) => JSON.stringify(S.points[i].box || null)"}
# (nom du cas, objet glissé, son rang, son élément, l'élément sous le lâcher ; None : une place nue)
BOX_LEG = "+document.querySelectorAll('#map .lb')[0].dataset.leg"
CASES = [('point 5 sur point 0', 'wp', 5, DOT % 5, DOT % 0),
         ('point 3 sur point 1', 'wp', 3, DOT % 3, DOT % 1),
         ('référence A sur point 1', 'ref', 0, REF % 0, DOT % 1),
         ('point 3 sur le nom du point 1', 'wp', 3, DOT % 3, NAME % 1),
         ('point 3 sur une boîte de branche', 'wp', 3, DOT % 3, BOX),
         ('point 3 sur un bouton de mode', 'wp', 3, DOT % 3, BUTTON),
         ('une boîte sur le point 1', 'box', None, BOX, DOT % 1)]


def drag(pg, fr, src, dst):
    """Un glisser à la souris, du centre de `src` au centre de `dst` (une place nue si None)."""
    a = at(pg, fr, src)
    b = at(pg, fr, dst) if dst else empty_spot(pg, fr)
    pg.mouse.move(*a)
    pg.mouse.down()
    pg.mouse.move(*b, steps=25)
    pg.mouse.up()
    attendre_mise_en_page(fr)


def drop(pg, fr, kind, i, src, dst):
    """Glisse et lâche ; vérifie que l'objet glissé a bien bougé."""
    if kind == 'box':
        i = fr.evaluate('() => ' + BOX_LEG)
    before = fr.evaluate(PLACE[kind], i)
    drag(pg, fr, src, dst)
    assert fr.evaluate(PLACE[kind], i) != before, (kind, i, "l'objet glissé n'a pas bougé")


def reset(fr, state):
    fr.evaluate(RESET, state)
    attendre_mise_en_page(fr)


def click_empty(pg, fr):
    """Un clic dans le vide : un point de plus, un seul."""
    n, r = fr.evaluate(COUNT)
    press(pg, fr, False, empty_spot(pg, fr))
    attendre(fr, 'S.points.length === arg', 'un point de plus', arg=n + 1, lu='S.points.length')
    attendre_mise_en_page(fr)
    assert fr.evaluate(COUNT) == [n + 1, r]


@needs_pw
def test_dropping_an_object_on_another_adds_nothing(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    state = fr.evaluate(STATE)
    wrong = []
    for m in ('wp', 'ref'):
        mode(fr, m)
        for label, kind, i, src, dst in CASES:
            reset(fr, state)
            count = fr.evaluate(COUNT)
            drop(pg, fr, kind, i, src, dst)
            got = [fr.evaluate(COUNT), fr.evaluate('() => tapMode'), fr.evaluate("() => !!document.getElementById('lq-panel')")]
            if got != [count, m, False]:
                wrong.append((m, label, count, got))
    assert wrong == [], wrong
    end(pg)


@needs_pw
def test_the_click_right_after_such_a_drop_acts(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    state = fr.evaluate(STATE)
    mode(fr, 'wp')
    drop(pg, fr, 'wp', 5, DOT % 5, DOT % 0)
    click_empty(pg, fr)
    reset(fr, state)
    drop(pg, fr, 'wp', 5, DOT % 5, DOT % 0)
    count = fr.evaluate(COUNT)
    press(pg, fr, False, at(pg, fr, DOT % 3))
    attendre(fr, 'sel === 3', 'le point 3 choisi', lu='[sel, selR]')
    assert sel(fr) == [3, -1] and fr.evaluate(COUNT) == count and not fr.evaluate("() => !!document.getElementById('lq-panel')")
    end(pg)


@needs_pw
def test_after_a_drop_on_bare_map_the_next_click_adds_a_point(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    mode(fr, 'wp')
    count = fr.evaluate(COUNT)
    drop(pg, fr, 'wp', 3, DOT % 3, None)
    assert fr.evaluate(COUNT) == count
    click_empty(pg, fr)
    end(pg)


@needs_pw
def test_after_a_drop_a_map_button_pressed_with_enter_acts(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    mode(fr, 'wp')
    drop(pg, fr, 'wp', 3, DOT % 3, DOT % 1)
    before = fr.evaluate("() => %s.getAttribute('aria-expanded')" % INFO)
    fr.evaluate('() => %s.focus()' % INFO)
    pg.keyboard.press('Enter')
    attendre(fr, "%s.getAttribute('aria-expanded') !== arg" % INFO, 'les crédits ouverts ou repliés', arg=before, lu="%s.getAttribute('aria-expanded')" % INFO)
    end(pg)


@needs_pw
def test_a_finger_drag_onto_another_point_adds_nothing_and_the_next_tap_acts(browser):
    pg, fr = open_rp(browser, 390, 844, True)
    mode(fr, 'wp')
    count = fr.evaluate(COUNT)
    before = fr.evaluate(PLACE['wp'], 3)
    (x0, y0), (x1, y1) = at(pg, fr, DOT % 3), at(pg, fr, DOT % 1)
    cdp = pg.context.new_cdp_session(pg)
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x0, 'y': y0}]})
    for k in range(1, 26):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x0 + (x1 - x0) * k / 25, 'y': y0 + (y1 - y0) * k / 25}]})
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    attendre_mise_en_page(fr)
    assert fr.evaluate(PLACE['wp'], 3) != before and fr.evaluate(COUNT) == count
    press(pg, fr, True, empty_spot(pg, fr))
    attendre(fr, 'S.points.length === arg', 'un point de plus', arg=count[0] + 1, lu='S.points.length')
    attendre_mise_en_page(fr)
    assert fr.evaluate(COUNT) == [count[0] + 1, count[1]]
    end(pg)
