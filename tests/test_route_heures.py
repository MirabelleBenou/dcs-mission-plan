"""Les heures réelles d'une route, leurs cadenas, le rouge (Route Planner et Datacard Generator).
Sans navigateur (node, sur le bloc extrait de route_timing_block.build_block()) : les règles R3 et R4 sur un petit jeu de points écrit ici (des points de l'équateur : la distance d'une branche
est le rayon fois l'écart de longitude, calculée ici à part) : avant, entre et après les heures fixes, tenu à 5 s, rouge et son facteur, minuit, une vitesse de branche, le pivot unique, les messages.
Au navigateur (le shell construit, chromium, aucun réseau ; 1 280 × 800 à la souris et 412 × 915 au doigt) : au Route Planner, taper une heure, le cadenas, un tronçon rouge et son bandeau, la confirmation
d'export ; au Datacard Generator, une ligne d'Horaires liée (saisie, cadenas, saisie sur place), la colonne TOS, la même route qu'au Route Planner. Les contrôles passent par le DOM, jamais par une capture."""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_mise_en_page, attendre_outil, attendre_rp, attendre_shell, exemple, cadre_export  # noqa: E402
from route_timing_block import build_block  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
R = 6371.0088


# ---------------------------------------------------------------------------------------------------- le bloc, sans navigateur
def node(js):
    """Exécute `js` (le bloc commun chargé) sous node ; rend ce que `out` a reçu, en JSON."""
    prog = build_block() + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def eq_points(lons, **extra):
    """Des points sur l'équateur : branche i = R × écart de longitude (radians), sans autre formule."""
    pts = [{'lat': 0, 'lon': lo} for lo in lons]
    for k, v in extra.items():
        i, f = int(k[1:]), None
        pts[i].update(v)
    return pts


LONS = [0, 0.5, 1.2, 1.5, 2.3, 2.5]                  # des branches de 55,6 à 89 km
LEG_KM = [R * math.radians(b - a) for a, b in zip(LONS, LONS[1:])]


def el_at(speeds):
    out, s = [0.0], 0.0
    for km, v in zip(LEG_KM, speeds):
        s += km / v * 3600
        out.append(s)
    return out


def hms(s):
    n = int(math.floor(s + 0.5)) % 86400
    return '%02d:%02d:%02d' % (n // 3600, n // 60 % 60, n % 60)


def secs(h):
    a = [int(x) for x in h.split(':')]
    return a[0] * 3600 + a[1] * 60 + a[2]


def calc(points, gs=220, margin=15):
    return node('const p = %s; const T = rtmCompute(p, %s, %s); out({ t: T.t, el: T.el, has: T.has, fixed: T.fixed, lock: T.lock, red: T.red, amb: T.amb, km: T.km, sec: T.sec, clock: T.t.map(x => x === null ? null : rtmClock(x)) });' % (json.dumps(points), gs, margin))


@needs_node
def test_without_a_time_nothing_is_fixed_and_the_elapsed_times_are_the_sum_of_the_legs():
    r = calc(eq_points(LONS))
    ex = el_at([220] * 5)
    assert r['has'] is False and r['t'] == [None] * 6 and r['red'] == [None] * 6
    assert all(abs(a - b) < 1e-6 for a, b in zip(r['el'], ex)) and abs(r['km'] - sum(LEG_KM)) < 1e-9 and abs(r['sec'] - ex[-1]) < 1e-6


@needs_node
def test_before_between_and_after_the_fixed_times():
    ex = el_at([220] * 5)
    # un pivot au point 2 : avant, il se déduit ; après, il se prolonge
    p = eq_points(LONS); p[2]['t'] = '10:00:00'
    r = calc(p)
    assert r['has'] is True and r['fixed'] == [False, False, True, False, False, False] and r['lock'] == [False] * 6 and r['red'] == [None] * 6
    for i in range(6):
        assert r['clock'][i] == hms(36000 + (ex[i] - ex[2]))
    assert r['clock'][2] == '10:00:00'
    # deux heures fixes tenues : les points entre elles suivent la première, la seconde garde sa valeur
    p = eq_points(LONS); p[0].update(t='09:00:00', tLock=True); p[4].update(t='%s' % hms(32400 + ex[4]), tLock=True)
    r = calc(p)
    assert r['red'] == [None] * 6 and r['lock'] == [True, False, False, False, True, False]
    for i in range(5):
        assert r['clock'][i] == hms(32400 + ex[i])
    assert r['clock'][5] == hms(32400 + ex[5])                            # après la dernière : elle se prolonge


@needs_node
def test_a_fixed_time_holds_to_five_seconds_and_turns_red_beyond_with_its_factor():
    ex = el_at([220] * 5)
    base = 32400 + ex[4]
    for off in (5, -5, 5.9, 6.5, -6.5, 120):
        p = eq_points(LONS); p[0].update(t='09:00:00', tLock=True); p[4].update(t=hms(base + off), tLock=True)
        besoin = secs(hms(base + off)) - 32400
        want = abs(ex[4] - besoin) > 5                     # l'écart se juge sur les secondes entières posées : on recalcule ici avec ce que le point porte
        far = want and abs(ex[4] / besoin - 1) * 100 > 1
        r = calc(p, margin=1)                              # la marge de 1 % : rouge « marge » dès que |f − 1| dépasse 1 % (en deçà, c'est l'orange : tests/test_route_vitesses.py)
        assert (r['red'][4] is not None) == far, (off, r['red'][4], ex[4] - besoin)
        if far:
            assert r['red'][4]['a'] == 0 and r['red'][4]['why'] == 'm' and abs(r['red'][4]['f'] - ex[4] / besoin) < 1e-9 and abs(r['red'][4]['besoin'] - besoin) < 1e-9
            assert r['clock'][4] == hms(base + off)                       # b garde sa valeur
        assert all(x is None for k, x in enumerate(r['red']) if k != 4)
    assert far                                             # le dernier cas (120 s) est bien rouge à 1 %


@needs_node
def test_a_zero_need_is_red_without_a_factor_and_midnight_wraps():
    p = eq_points(LONS); p[0].update(t='09:00:00', tLock=True); p[3].update(t='09:00:00', tLock=True)
    r = calc(p)
    assert r['red'][3] is not None and r['red'][3]['f'] is None and r['red'][3]['besoin'] == 0 and r['red'][3]['why'] == '0' and r['amb'] == [None] * 6
    ex = el_at([220] * 5)
    p = eq_points(LONS); p[0].update(t='23:50:00', tLock=True)
    r = calc(p)
    assert r['clock'][0] == '23:50:00' and r['clock'][5] == hms(85800 + ex[5]) and r['t'][5] > 86400 and r['clock'][5].startswith('01:')


@needs_node
def test_a_leg_speed_changes_the_elapsed_times_and_the_message_names_a_common_speed_only():
    p = eq_points(LONS); p[2]['gs'] = 300; p[0].update(t='09:00:00', tLock=True); p[4].update(t='09:30:00', tLock=True)
    ex = el_at([220, 300, 220, 220, 220])
    r = calc(p, margin=1)
    assert all(abs(a - b) < 1e-6 for a, b in zip(r['el'], ex))
    prog = """const p = %s; const T = rtmCompute(p, 220, 1);
      const o = { t: (k, v) => k + '|' + [v.p, v.h, v.n, v.v, v.a, v.b, v.r].join('|'), speedText: x => Math.round(x) + ' km/h', fr: false, name: k => 'P' + k, margin: 1 };
      out(T.red.map((r, i) => r ? rtmRedMsg(p, T, i, o) : null));"""
    m = node(prog % json.dumps(p))[4]
    assert m['text'].startswith('t.red.m|P4|09:30:00|') and m['text'].split('|')[4] == ''              # vitesses différentes de a à b : pas de vitesse commune
    assert '|P0|P4|' in m['text'] and m['text'].endswith('|' + hms(32400 + ex[4]))
    p[2].pop('gs')
    m = node(prog % json.dumps(p))[4]
    ex = el_at([220] * 5)
    f = ex[4] / 1800
    assert m['text'].startswith('t.red.m|P4|09:30:00|') and m['n'] == ('+' if f > 1 else '−') + str(max(1, abs(round((f - 1) * 100)))) + '%'
    assert '|%d km/h|' % round(220 * f) in m['text'] and m['text'].endswith('|' + hms(32400 + ex[4]))


@needs_node
def test_typing_locking_and_unlocking_follow_the_rules():
    r = node("""
      const mk = () => [0, 0.5, 1.2, 1.5].map(l => ({ lat: 0, lon: l }));
      const st = p => p.map(q => [q.t || null, q.tLock === true]);
      const log = [];
      let p = mk();
      rtmType(p, 1, rtmParse('9:30')); log.push(st(p));                       // un pivot : « 9:30 » se lit hh:mm:00
      rtmType(p, 3, rtmParse('10:00:00')); log.push(st(p));                   // un autre point non verrouillé : il devient le pivot, l'ancien perd son heure
      rtmLock(p, 3, rtmCompute(p, 220)); log.push(st(p));                     // verrouiller : l'heure affichée, avec le verrou
      rtmType(p, 1, rtmParse('09:40:00')); log.push(st(p));                   // taper ailleurs : nouveau pivot, le verrouillé ne bouge pas
      rtmType(p, 3, rtmParse('10:05:00')); log.push(st(p));                   // taper sur le verrouillé : valeur changée, verrou gardé, pivot intact
      rtmLock(p, 2, rtmCompute(p, 220)); log.push(st(p));                     // verrouiller un point qui n'a pas d'heure fixe : son heure affichée
      rtmUnlock(p, 3); log.push(st(p));                                       // déverrouiller : il y a d'autres heures fixes, son heure part
      rtmUnlock(p, 2); log.push(st(p));
      rtmType(p, 1, null); log.push(st(p));                                   // vider
      p = mk(); rtmType(p, 0, 3600); rtmLock(p, 0, rtmCompute(p, 220)); rtmUnlock(p, 0); log.push(st(p));       // la seule heure fixe : déverrouillée, elle reste, le point devient le pivot
      p = mk(); log.push(rtmLock(p, 0, rtmCompute(p, 220)));                  // sans heure : rien à verrouiller
      out(log);""")
    off = [None, False]
    assert r[0] == [off, ['09:30:00', False], off, off]
    assert r[1] == [off, off, off, ['10:00:00', False]]
    assert r[2] == [off, off, off, ['10:00:00', True]]
    assert r[3] == [off, ['09:40:00', False], off, ['10:00:00', True]]
    assert r[4] == [off, ['09:40:00', False], off, ['10:05:00', True]]
    assert r[5][2][1] is True and r[5][2][0] is not None and r[5][1] == ['09:40:00', False] and r[5][3] == ['10:05:00', True]
    assert r[6][3] == off and r[6][2][1] is True
    assert r[7][2] == off and r[7][1] == ['09:40:00', False]
    assert r[8] == [off, off, off, off]
    assert r[9] == [['01:00:00', False], off, off, off]
    assert r[10] is False


@needs_node
def test_the_entries_and_the_stored_fields_are_read_strictly():
    r = node("""out([['9:5', '09:5:7', '9:05:07', '23:59:59', '24:00', '12:60', '1:2:3:4', 'abc', ' 7:30 ', '12:30:60', ''].map(rtmParse),
      ['09:05:07', '9:05:07', '24:00:00', '12:60:00', 12, null].map(rtmValid),
      (() => { const d = {}; rtmRead({ t: '09:05:07', tLock: true }, d); const e = {}; rtmRead({ t: 'bad', tLock: true }, e); const f = {}; rtmRead({ tLock: true }, f); return [d, e, f]; })(),
      [rtmClockMin(0), rtmClockMin(29.4), rtmClockMin(30), rtmClockMin(86399.6), rtmClock(-1), rtmClock(86400.4)]]);""")
    assert r[0] == [9 * 3600 + 5 * 60, 9 * 3600 + 5 * 60 + 7, 9 * 3600 + 5 * 60 + 7, 86399, None, None, None, None, 7 * 3600 + 30 * 60, None, None]
    assert r[1] == [True, False, False, False, False, False]
    assert r[2] == [{'t': '09:05:07', 'tLock': True}, {}, {}]
    assert r[3] == ['00:00', '00:00', '00:01', '00:00', '23:59:59', '00:00:00']


# ---------------------------------------------------------------------------------------------------- le navigateur
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w, h, touch=False, lang='fr'):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in ('mc', 'fl'):
        exemple(pg, g)
    css = '.toast, #toast, [class*="toast"] { display: none !important; }'
    pg.add_style_tag(content=css)
    return pg


def open_rp(pg):
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    fr = attendre_rp(pg)
    attendre_mise_en_page(fr)
    fr.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    return fr


def open_dg(pg):
    pg.evaluate("() => MP_OPEN_MODULE('dg')")
    fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout", "l'aperçu de l'exemple mesuré", delai=30000)
    fr.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    return fr


def nav_open(fr, touch=False):
    """La section Navigation montrée : l'onglet Nav. quand la barre d'onglets est affichée, sinon la section dépliée"""
    if fr.evaluate("() => { const b = document.getElementById('tab-bar'); return !!b && getComputedStyle(b).display !== 'none'; }"):
        fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"nav\"]').click()")
        attendre(fr, "document.body.dataset.activeTab === 'nav'", "l'onglet Nav. ouvert")
    else:
        fr.evaluate("() => { const d = document.querySelector('#panel > .ed-section[data-section=\"nav\"]'); if (d.dataset.open !== 'true') d.querySelector('.ed-head').click(); }")
        attendre(fr, "document.querySelector('#panel > .ed-section[data-section=\"nav\"]').dataset.open === 'true'", 'la section Navigation dépliée')


def route_open(fr):
    """L'onglet Route montré (l'heure et son cadenas se saisissent sous chaque point) : l'onglet Route quand la barre d'onglets est affichée, sinon rien à faire"""
    if fr.evaluate("() => { const b = document.getElementById('tab-bar'); return !!b && getComputedStyle(b).display !== 'none'; }"):
        fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"route\"]').click()")
        attendre(fr, "document.body.dataset.activeTab === 'route'", "l'onglet Route ouvert")


def tm_type(fr, pg, i, text, enter=True):
    nav_open(fr)                                                          # le temps du point se touche à la Navigation : il ouvre le champ du bloc, dans l'onglet Route
    fr.locator('#nav-body [data-tm="%d"]' % i).click()
    attendre(fr, "document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === String(arg)", 'le champ du point %d (onglet Route) ouvert, le focus dedans' % i, arg=i, lu='[document.activeElement.className, document.activeElement.dataset.tmi]')
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text) if text else pg.keyboard.press('Backspace')
    if enter:
        pg.keyboard.press('Enter')
        attendre(fr, 'PTT.i === -1', 'la saisie validée')


def set_margin(fr, v):
    nav_open(fr)                                                          # la marge est dans la Navigation
    fr.locator('#mg-def').fill(str(v))
    fr.locator('#mg-def').press('Tab')                                    # un chiffre de 1 à 5 attend la suite : il s'écrit en quittant le champ
    attendre(fr, 'S.speedMargin === arg', 'la marge à %s' % v, arg=v, lu='S.speedMargin')


def tm_lock(fr, i):
    route_open(fr)
    fr.locator('#pts [data-tl="%d"]' % i).click()
    nav_open(fr)                                                          # et la Navigation reste l'onglet montré, comme avant


PTS = "() => S.points.map(p => [p.t || null, p.tLock === true])"
NAVT = "() => [...document.querySelectorAll('#nav-body td.nm .tm-t')].map(e => e.textContent)"
MAPT = "() => [...document.querySelectorAll('.wp-time')].map(e => e.textContent)"
OFF = [None, False]


@needs_pw
def test_route_planner_typing_locking_and_the_map_follow_each_other_with_a_mouse(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    nav_open(fr)
    before = fr.evaluate("() => document.getElementById('nav-total').textContent")
    assert before == '154 km · 00+41+55' and fr.evaluate("() => document.querySelectorAll('#nav-body .tm-lock').length") == 0       # sans heure : aucun cadenas
    tm_type(fr, pg, 4, '10:17')                                           # « hh:mm » se lit hh:mm:00 ; taper ne verrouille pas
    assert fr.evaluate(PTS) == [OFF, OFF, OFF, OFF, ['10:17:00', False], OFF]
    assert fr.evaluate(NAVT) == ['09:45:24', '09:53:37', '10:06:29', '10:11:35', '10:17:00', '10:27:19'] == fr.evaluate(MAPT)
    assert fr.evaluate("() => document.getElementById('nav-total').textContent") == '154 km · 00+41+55 · arrivée 10:27:19'
    tm_lock(fr, 4)
    assert fr.evaluate(PTS)[4] == ['10:17:00', True]
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-body .tm-lock')].map(b => b.hasAttribute('aria-pressed') + '|' + b.getAttribute('aria-label') + '|' + b.title)")[4] == 'false|Déverrouiller l’heure|Déverrouiller l’heure'
    assert fr.evaluate("() => document.querySelectorAll('.wp-time svg').length") == 1                      # un cadenas fermé devant l'heure verrouillée seulement
    # une saisie illisible ne s'écrit pas, Échap non plus ; vider retire l'heure
    tm_type(fr, pg, 2, '25:99')
    assert fr.evaluate(PTS)[2] == OFF
    tm_type(fr, pg, 2, '10:00:00', enter=False)
    pg.keyboard.press('Escape')
    attendre(fr, 'PTT.i === -1', 'la saisie abandonnée')
    assert fr.evaluate(PTS)[2] == OFF
    tm_type(fr, pg, 2, '10:00:00')                                        # le pivot : le point 4 verrouillé garde son heure
    assert fr.evaluate(PTS) == [OFF, OFF, ['10:00:00', False], OFF, ['10:17:00', True], OFF]
    tm_type(fr, pg, 2, '')
    assert fr.evaluate(PTS) == [OFF, OFF, OFF, OFF, ['10:17:00', True], OFF]
    tm_lock(fr, 4)                                                        # la seule heure fixe : elle reste, le point devient le pivot
    assert fr.evaluate(PTS)[4] == ['10:17:00', False]
    # le temps sous un point de la carte ouvre le champ au tableau ; les heures suivent un point déplacé
    fr.locator('.wp-time').nth(1).click()
    attendre(fr, "document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === '1'", "le champ du point 1 (onglet Route) ouvert par la carte", lu='[document.activeElement.className, document.activeElement.dataset.tmi]')
    pg.keyboard.press('Escape')
    fr.evaluate("() => { const m = ptMarkers[2]; const q = m.getLatLng(); m.setLatLng([q.lat + 0.05, q.lng]); m.fire('drag'); }")
    assert fr.evaluate(NAVT) == fr.evaluate(MAPT) and fr.evaluate(NAVT)[4] == '10:17:00'
    assert pg.errs == []


RED_FR = 'KARAVOSTASI à 10:14:00 intenable : il faudrait +9 % (240 km/h) d’AKROTIRI à KARAVOSTASI, au-delà de la marge de ±1 %. Aux vitesses de la route : 10:16:36.'
RED_EN = 'KARAVOSTASI at 10:14:00 cannot be met: it would take +9% (240 km/h) from AKROTIRI to KARAVOSTASI, beyond the ±1% margin. At the route’s speeds: 10:16:36.'


@needs_pw
@pytest.mark.parametrize('lang,msg', [('fr', RED_FR), ('en', RED_EN)])
def test_route_planner_red_time_banner_and_pastille(browser, lang, msg):
    pg = shell(browser, 1280, 800, lang=lang)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45')
    tm_lock(fr, 0)
    tm_type(fr, pg, 4, '10:14')
    tm_lock(fr, 4)
    set_margin(fr, 1)                                                     # +9 % tient dans la marge de 15 : la marge à 1 le garde rouge
    assert fr.evaluate(PTS) == [['09:45:00', True], OFF, OFF, OFF, ['10:14:00', True], OFF]
    assert fr.evaluate("() => document.getElementById('nav-red').textContent") == msg
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-red b')].map(e => e.textContent)") == [msg.split('\u202f:' if lang == 'fr' else ': ')[0], '+9\u202f%' if lang == 'fr' else '+9%']
    assert fr.evaluate("() => document.getElementById('nav-red').hidden") is False and fr.evaluate("() => document.querySelectorAll('#nav-red > div').length") == 1
    assert fr.evaluate(NAVT) == ['09:45:00', '09:53:13', '10:06:05', '10:11:11', '10:14:00⚠', '10:24:19'] and fr.evaluate(MAPT)[4] == '10:14:00⚠'
    assert fr.evaluate("() => document.getElementById('nav-total').textContent").endswith('10:24:19')
    # la pastille est celle de la variable commune, texte blanc, dans les quatre thèmes ; une seule heure rouge
    for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):
        fr.evaluate("(t) => { document.body.dataset.theme = t; }", th)
        css = fr.evaluate("() => { const a = getComputedStyle(document.querySelector('.tm-t.red')), b = getComputedStyle(document.querySelector('.wp-time.red')); return [a.backgroundColor, a.color, b.backgroundColor, b.color, document.querySelectorAll('.tm-t.red').length, document.querySelectorAll('.wp-time.red').length]; }")
        assert css == ['rgb(192, 57, 43)', 'rgb(255, 255, 255)', 'rgb(192, 57, 43)', 'rgb(255, 255, 255)', 1, 1], th
    # relâcher la vitesse : plus de rouge, plus de bandeau
    fr.evaluate("() => { S.points[4].t = rtmClock(35100 + timing().h.el[4]); renderNav(); drawRoute(); }")
    assert fr.evaluate("() => [document.getElementById('nav-red').hidden, document.querySelectorAll('.tm-t.red').length]") == [True, 0]
    assert pg.errs == []


@needs_pw
def test_route_planner_export_asks_before_a_red_time_and_carries_plain_times(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '10:14'); tm_lock(fr, 4); set_margin(fr, 1)
    fr.evaluate("""() => { window.__shots = []; window.html2canvas = function (el, o) {
      window.__shots.push([...document.querySelectorAll('.wp-time')].map(e => ({ html: e.innerHTML, cls: e.className, bg: getComputedStyle(e).backgroundColor, svg: e.querySelectorAll('svg').length })));
      return Promise.reject(new Error('banc')); }; }""")
    cadre_export(fr, True)
    fr.evaluate('() => { expGo(); }')
    attendre(fr, "!document.getElementById('ui-confirm').hidden", 'la confirmation affichée')
    assert fr.evaluate("() => [document.getElementById('ui-confirm-title').textContent, document.getElementById('ui-confirm-ok').textContent, document.getElementById('ui-confirm-cancel').textContent]") == \
        ['Une heure verrouillée n’est pas tenue (KARAVOSTASI). Exporter quand même ?', 'Exporter', 'Annuler']
    assert fr.evaluate('() => window.__shots.length') == 0
    fr.locator('#ui-confirm-cancel').click()                              # « Annuler » n'exporte pas
    attendre(fr, "document.getElementById('ui-confirm').hidden", 'la confirmation fermée')
    assert fr.evaluate('() => window.__shots.length') == 0 and fr.evaluate('() => EXP.on') is True
    fr.evaluate('() => { expGo(); }')
    attendre(fr, "!document.getElementById('ui-confirm').hidden", 'la confirmation affichée')
    fr.locator('#ui-confirm-ok').click()
    attendre(fr, 'window.__shots.length === 1', "le rendu parti (html2canvas appelé)")
    shot = fr.evaluate('() => window.__shots[0]')
    assert len(shot) == 6 and all(s['svg'] == 0 and '⚠' not in s['html'] and 'red' not in s['cls'] and s['bg'] != 'rgb(192, 57, 43)' for s in shot)      # ni cadenas, ni ⚠, ni couleur
    attendre(fr, 'EXP.busy === false', "l'export terminé (le banc l'a fait échouer)")
    assert fr.evaluate("() => [document.querySelectorAll('.wp-time.red').length, document.querySelectorAll('.wp-time svg').length]") == [1, 2]     # l'écran retrouve ses cadenas et son rouge
    # sans heure rouge, pas de question
    fr.evaluate("() => { S.points[4].t = rtmClock(35100 + timing().h.el[4]); renderNav(); drawRoute(); window.__shots.length = 0; expGo(); }")
    attendre(fr, 'window.__shots.length === 1', "le rendu parti sans question")
    assert fr.evaluate("() => document.getElementById('ui-confirm').hidden") is True
    assert pg.errs == []


def geom(fr, sel):
    return fr.evaluate("(s) => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return { t: r.top, b: r.bottom, h: r.height, w: r.width, l: r.left }; })", sel)


@needs_pw
def test_route_planner_at_the_finger_on_a_phone_field_and_padlock_are_44_px_and_aligned(browser):
    pg = shell(browser, 412, 915, touch=True)
    fr = open_rp(pg)
    nav_open(fr, touch=True)
    tm_type(fr, pg, 3, '10:11:35')
    tm_lock(fr, 3)
    nav_open(fr, touch=True)                                              # le cadenas de la Navigation se mesure dans l'onglet Nav.
    locks = geom(fr, '#nav-body .tm-lock')
    assert len(locks) == 6 and all(abs(g['w'] - 44) < 0.6 and abs(g['h'] - 44) < 0.6 for g in locks)
    tx = geom(fr, '#nav-body .tm-t')
    assert all(abs(((a['t'] + a['b']) - (b['t'] + b['b'])) / 2) < 1 for a, b in zip(tx, locks))             # le temps et son cadenas : même axe
    fr.locator('#nav-body [data-tm="1"]').click()
    attendre(fr, 'document.activeElement.classList.contains("pt-t") && document.activeElement.dataset.tmi === "1"', 'le champ du point 1 (onglet Route) ouvert')
    inp, lk = geom(fr, '#pts .pt-t[data-tmi="1"]')[0], geom(fr, '#pts [data-tl="1"]')[0]
    assert abs(inp['h'] - lk['h']) < 0.6 and abs((inp['t'] + inp['b']) / 2 - (lk['t'] + lk['b']) / 2) < 1 and abs(lk['w'] - 44) < 0.6
    assert fr.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#pts .pt-t')).fontSize)") == 16
    pg.keyboard.press('Escape')
    # toucher l'heure sous un point de la carte : l'onglet Nav. et le champ
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"map\"]').click()")       # au téléphone, la carte a son onglet
    attendre(fr, "document.body.dataset.activeTab === 'map'", "l'onglet Carte")
    attendre_mise_en_page(fr)
    k = free_wp_time(fr)
    x, y = wp_center(fr, k)
    pg.touchscreen.tap(x, y)                                              # un vrai toucher sur l'heure de la carte
    attendre(fr, "document.body.dataset.activeTab === 'route' && document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === String(arg)", "l'onglet Route et le champ du point ouverts", arg=k, lu='[document.body.dataset.activeTab, document.activeElement.className]')
    assert pg.errs == []


def wp_center(fr, k):
    b = fr.locator('.wp-time').nth(k).bounding_box()
    return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2


def free_wp_time(fr):
    """Le rang d'un .wp-time visible que rien ne couvre (lui ou son enfant au centre) ; une boîte de branche, le point ou l'heure d'un autre repère qui en couvre un n'est pas exigé, mais jamais un autre élément, ni son icône seule."""
    r = fr.evaluate("""() => [...document.querySelectorAll('.wp-time')].map((e, k) => {
      const b = e.getBoundingClientRect(); if (!b.width || !b.height) return [k, 'hidden'];
      const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
      if (top && (top === e || e.contains(top))) return [k, top.closest('svg') ? 'icon' : 'own'];
      const t = top && top.closest('.wp-time');
      if (t && t !== e) return [k, 'time'];      /* l'heure d'un autre repère */
      return [k, top && top.closest('[class*=lb-]') ? 'legbox' : (top && top.classList.contains('wp-dot') && !e.parentElement.contains(top) ? 'dot' : 'other:' + (top ? top.className : ''))];       /* la boîte d'une branche, le point (opaque) ou l'heure d'un autre repère */
    })""")
    assert not [x for x in r if x[1].startswith('other') or x[1] == 'icon'], r
    own = [x[0] for x in r if x[1] == 'own']
    assert own, r
    return own[0]


@needs_pw
def test_route_planner_a_real_click_on_the_map_time_opens_its_field_and_the_field_is_plain(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 4, '10:17'); tm_lock(fr, 4)
    k = free_wp_time(fr)
    x, y = wp_center(fr, k)
    pg.mouse.click(x, y)                                                  # un vrai clic de souris au centre
    attendre(fr, "document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === String(arg)", 'le champ du point ouvert par la carte', arg=k, lu='[document.activeElement.className, document.activeElement.dataset.tmi]')
    # le champ : aucun inputmode (les claviers numériques n'ont pas de « : »), un nom accessible « Heure de <point> »
    assert fr.evaluate("() => { const e = document.activeElement; return [e.hasAttribute('inputmode'), e.getAttribute('aria-label'), S.points[+e.dataset.tmi].name]; }")[0:1] == [False]
    lab = fr.evaluate("() => [document.activeElement.getAttribute('aria-label'), S.points[+document.activeElement.dataset.tmi].name]")
    assert lab[0] == 'Heure de ' + lab[1]
    pg.keyboard.press('Escape')
    assert pg.errs == []


@needs_pw
def test_route_planner_retyping_the_displayed_time_makes_it_the_pivot_and_no_padlock_without_times(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    nav_open(fr)
    assert fr.evaluate("() => document.querySelectorAll('#nav-body .tm-lock, .wp-time svg').length") == 0
    tm_type(fr, pg, 0, '09:45')
    assert fr.evaluate("() => document.querySelectorAll('#nav-body .tm-lock').length") == 6                          # dès la première heure
    shown = fr.evaluate(NAVT)[1]
    tm_type(fr, pg, 1, shown)                                              # retaper à l'identique l'heure affichée du point 1 : il devient le pivot
    assert fr.evaluate(PTS) == [OFF, [shown, False], OFF, OFF, OFF, OFF]
    # ouvrir et valider sans rien taper : rien ne change
    fr.locator('#nav-body [data-tm="3"]').click()
    attendre(fr, "document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === '3'", 'le champ du point 3 (onglet Route) ouvert')
    pg.keyboard.press('Enter')
    attendre(fr, 'PTT.i === -1', 'la saisie validée')
    assert fr.evaluate(PTS) == [OFF, [shown, False], OFF, OFF, OFF, OFF]
    # une route lue avec plusieurs heures sans verrou ne garde que le pivot du plus petit rang
    got = fr.evaluate("""() => readPoints([{ lat: 34.5, lon: 32.5, t: '09:00:00' }, { lat: 34.6, lon: 32.6, t: '09:10:00', tLock: true }, { lat: 34.7, lon: 32.7, t: '09:20:00' }, { lat: 34.8, lon: 32.8, t: '09:30:00', tLock: true }]).points.map(p => [p.t || null, p.tLock === true])""")
    assert got == [['09:00:00', False], ['09:10:00', True], [None, False], ['09:30:00', True]]
    assert pg.errs == []


@needs_node
def test_the_french_elision_is_before_vowels_and_h_but_not_y_and_names_are_never_read_as_patterns():
    def msg(a):
        return node("""const p = [{ lat: 0, lon: 0, t: '09:00:00', tLock: true }, { lat: 0, lon: 0.5 }, { lat: 0, lon: 1.0, t: '09:20:00', tLock: true }];
          const T = rtmCompute(p, 220);
          const o = { t: (k, v) => 'X de ' + v.a + ' à ' + v.b + '|', speedText: x => '', fr: true, name: k => k === 0 ? %s : 'Z' };
          out(rtmRedMsg(p, T, 2, o).text);""" % json.dumps(a))
    assert msg('Alpha') == 'X d’Alpha à Z|' and msg('hotel') == 'X d’hotel à Z|' and msg('Écho') == 'X d’Écho à Z|' and msg('Yankee') == 'X de Yankee à Z|'
    assert msg('Kilo') == 'X de Kilo à Z|'
    assert msg('Ao$&b$1') == 'X d’Ao$&b$1 à Z|'
    r = node("""const mk = () => [0, 0.5, 1.2, 1.5].map(l => ({ lat: 0, lon: l }));
      const p = mk(); p[0].t = '09:00:00'; p[1].t = '09:10:00'; p[2].t = '09:20:00'; p[2].tLock = true; p[3].t = '09:30:00';
      rtmOnePivot(p); out(p.map(q => [q.t || null, q.tLock === true]));""")
    assert r == [['09:00:00', False], [None, False], ['09:20:00', True], [None, False]]


# ---------------------------------------------------------------------------------------------------- le Datacard Generator
SETROUTE = "() => JSON.stringify(rwReadSet().routes[rwReadSet().active].points.map(p => [p.t || null, p.tLock === true]))"
DGT_ = "() => { const rt = dgRTcalc(curCard()); return rt.tm.t.map(x => x === null ? null : rtmClock(x)); }"
TIMES_ROWS = "() => [...document.querySelectorAll('#preview section[data-block=\"times\"] .dc-trow')].map(r => r.textContent)"


def dg_label(fr, i, text):
    """Le libellé horaire du point i, tapé dans la Navigation du Datacard Generator : il s'écrit dans la route (sortie du champ)"""
    dg_show(fr, 'nav')
    f = fr.locator('#editor [data-ntl="%d"]' % i)
    f.scroll_into_view_if_needed()
    f.click()
    f.fill(text)
    f.press('Tab')
    attendre(fr, "(rwReadSet().routes[rwReadSet().active].points[arg[0]].tl || '') === arg[1]", 'le point %d porte le libellé %r' % (i, text), arg=[i, text], lu="rwReadSet().routes[rwReadSet().active].points.map(p => p.tl || '')")


def dg_pick(fr, i, k):
    """La ligne i d'Horaires suit le point k − 1 de la route : le point prend le libellé de la ligne (la règle de dgLabelTimes) ; Décollage et RTB sont reliés d'office (pas de champ de libellé)"""
    lab = fr.evaluate("(i) => rtmTlFromTag(curCard().times[i].label)", i)
    if fr.locator('#editor [data-ntl="%d"]' % (k - 1)).count():
        dg_label(fr, k - 1, lab)
    pid = fr.evaluate("(k) => dgRTcalc(curCard()).pts[k - 1].pid", k)
    attendre(fr, "curCard().times[arg[0]].pid === arg[1]", 'la ligne %d suit le point choisi' % i, arg=[i, pid], lu='curCard().times[arg[0]].pid')


def dg_type(fr, pg, path, text):
    f = fr.locator('#editor [data-path="%s"]' % path)
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text)
    pg.keyboard.press('Tab')


def dg_show(fr, sec):
    """La section de l'éditeur montrée : son onglet quand la barre d'onglets est affichée, et le volet ouvert"""
    fr.evaluate("""(sec) => {
      const bar = document.getElementById('tab-bar');
      if (bar && getComputedStyle(bar).display !== 'none') {
        const tab = Object.keys(DG_TAB_SECTIONS).find(k => DG_TAB_SECTIONS[k].indexOf(sec) >= 0);
        const b = bar.querySelector('[data-tab="' + tab + '"]'); if (b) b.click();
      }
      const d = document.querySelector('#ed-sections > details.ed-section[data-section="' + sec + '"]'); if (d) d.open = true; }""", sec)


def times_section(fr):
    dg_show(fr, 'nav')                                                    # les heures sont dans la Navigation


@needs_pw
def test_datacard_times_rows_follow_the_route_with_the_same_times_as_the_route_planner(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 4, '10:17'); tm_lock(fr, 4)
    rp_times = fr.evaluate(NAVT)
    rp_route = fr.evaluate("() => JSON.stringify(S.points.map(p => [p.t || null, p.tLock === true]))")
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", "la route liée a des heures au Datacard Generator")
    assert dg.evaluate(DGT_) == rp_times                                      # les mêmes heures à la seconde
    assert dg.evaluate(SETROUTE) == rp_route
    # « Décollage » et RTB sont reliés d'office : Décollage au point 0, RTB au dernier point ; les autres lignes restent libres
    assert dg.evaluate("() => { const pts = dgRTcalc(curCard()).pts; return curCard().times.map(x => 'pid' in x ? x.pid === pts[0].pid || (x.pid === pts[pts.length - 1].pid ? 'last' : false) : null); }") == [None, True, None, None, 'last']
    assert dg.evaluate(TIMES_ROWS)[1] == 'Décollage09:45:24' and dg.evaluate(TIMES_ROWS)[0] == 'Mise en route09:30'
    # les lignes IP, TOT, RTB suivent les points 3, 4, 5 : l'heure se calcule
    for i, k in ((2, 4), (3, 5), (4, 6)):
        dg_pick(dg, i, k)
    assert dg.evaluate(TIMES_ROWS) == ['Mise en route09:30', 'Décollage09:45:24', 'IP10:11:35', 'TOT10:17:00', 'RTB10:27:19']
    assert dg.evaluate("() => curCard().times.map(x => x.value)") == ['09:30', '09:45', '10:11', '10:17', '10:27']              # « value » reste ce qu'elle était
    assert dg.evaluate("() => [document.querySelector('#editor [data-path=\"times.0.value\"]').value].concat([0, 3, 4, 5].map(i => document.querySelector('#editor [data-path=\"nav.' + i + '.tos\"]').value))") == ['09:30', '09:45:24', '10:11:35', '10:17:00', '10:27:19']
    # la colonne TOS se calcule à la minute ; une ligne propre reste ce qu'elle était
    assert dg.evaluate("() => [...document.querySelectorAll('#preview table.dc-nav tbody tr')].map(r => r.children[r.children.length - 1].textContent)")[:6] == ['09:45', '09:54', '10:06', '10:12', '10:17', '10:27']
    # taper l'heure d'une ligne liée (éditeur) : le point reçoit l'heure, pas « value »
    times_section(dg)
    dg_type(dg, pg, 'nav.3.tos', '10:12:30')
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].t === '10:12:30'", 'le point 3 porte 10:12:30', lu=SETROUTE.replace('() => ', ''))
    assert dg.evaluate("() => curCard().times[2].value") == '10:11' and dg.evaluate(SETROUTE) == '[[null,false],[null,false],[null,false],["10:12:30",false],["10:17:00",true],[null,false]]'
    # le cadenas de la ligne verrouille l'heure affichée ; le Route Planner relit la même route
    dg.locator('#editor [data-tnl="3"]').click()
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].tLock === true", 'le point 3 verrouillé')
    assert dg.evaluate("() => document.querySelector('#editor [data-tnl=\"3\"]').getAttribute('aria-pressed') + '|' + document.querySelector('#editor [data-tnl=\"3\"]').getAttribute('aria-label')") == 'true|Déverrouiller l’heure'
    dg_route = dg.evaluate(SETROUTE)
    fr = open_rp(pg)
    attendre(fr, "S.points[3].tLock === true", 'le Route Planner a relu la route', lu=PTS.replace('() => ', ''))
    assert json.dumps(fr.evaluate(PTS)).replace(' ', '') .count('10:12:30') == 1 and json.loads(dg_route) == [[a, b] for a, b in fr.evaluate("() => S.points.map(p => [p.t || null, p.tLock === true])")]
    assert [x.replace('\u26a0', '') for x in fr.evaluate(NAVT)] == dg.evaluate(DGT_)
    # le libellé vidé dans la Navigation : la ligne IP se détache (un horaire suit son libellé), garde son libellé et l'heure qu'avait son point, et passe sous « Autres horaires »
    dg = open_dg(pg)
    j = dg.evaluate("() => { const c = curCard(); return c.nav.findIndex(l => l.pid === c.times[2].pid); }")
    assert j >= 0
    dg_label(dg, j, '')
    assert dg.evaluate("() => curCard().times[2].pid") in (None, '') and dg.evaluate(TIMES_ROWS)[2] == 'IP10:12:30'
    assert pg.errs == []


@needs_pw
def test_datacard_no_padlock_without_times_a_retyped_shown_time_is_a_pivot_and_in_place_equals_the_editor(browser):
    pg = shell(browser, 1280, 860)
    dg = open_dg(pg)
    assert dg.evaluate("() => dgRTcalc(curCard()) !== null && dgRTcalc(curCard()).tm.has") is False
    dg_pick(dg, 2, 4)
    dg_pick(dg, 3, 5)
    assert dg.evaluate("() => [document.querySelectorAll('#editor [data-tnl]').length, document.querySelectorAll('#editor [data-tnl]:not([disabled])').length]") == [6, 0]              # aucune heure dans la route : six cadenas, tous grisés
    assert dg.evaluate("() => [document.querySelector('#editor input[data-ntl=\"3\"]').getAttribute('aria-label'), t('tm.lbl')]") == ['Libellé horaire', 'Libellé horaire']
    assert dg.evaluate("() => document.querySelector('#editor input[data-path=\"nav.3.tos\"]').getAttribute('placeholder')") == 'hh:mm:ss'
    times_section(dg)
    dg_type(dg, pg, 'nav.3.tos', '10:17')                                    # la première heure de la route : le cadenas paraît
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].t === '10:17:00'", 'le point 3 porte 10:17:00', lu=SETROUTE.replace('() => ', ''))
    assert dg.evaluate("() => document.querySelectorAll('#editor [data-tnl]:not([disabled])').length") == 6       # la route a des heures : le cadenas de chaque point s'ouvre
    shown = dg.evaluate("() => document.querySelector('#editor input[data-path=\"nav.4.tos\"]').value")      # l'heure calculée du point 4, à la seconde
    dg_type(dg, pg, 'nav.4.tos', shown)                                      # retapée à l'identique : le point 4 devient le pivot, le point 3 perd la sienne
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[4].t === arg", 'le point 4 porte l\'heure retapée', arg=shown, lu=SETROUTE.replace('() => ', ''))
    got = json.loads(dg.evaluate(SETROUTE))
    assert got[4] == [shown, False] and got[3] == [None, False]
    # la saisie sur place : la même chose que dans l'éditeur, même retapée à l'identique
    shown3 = dg.evaluate("() => document.querySelector('#editor input[data-path=\"nav.3.tos\"]').value")
    tv = '#preview section[data-block="times"] .dc-trow:nth-child(3) .dc-tv'
    dg.locator(tv).click()
    attendre(dg, '!!DGE.ed && !!document.activeElement.closest(".dge-ed")', 'la saisie sur place ouverte')
    pg.keyboard.press('Control+A'); pg.keyboard.type(shown3); pg.keyboard.press('Enter')
    attendre(dg, "!DGE.ed && rwReadSet().routes[rwReadSet().active].points[3].t === arg", 'la saisie sur place retapée a posé le pivot', arg=shown3, lu=SETROUTE.replace('() => ', ''))
    got = json.loads(dg.evaluate(SETROUTE))
    assert got[3] == [shown3, False] and got[4] == [None, False]
    assert pg.errs == []


@needs_pw
def test_datacard_a_route_read_from_a_file_keeps_its_branch_speeds_and_a_single_pivot(browser):
    pg = shell(browser, 1280, 860)
    dg = open_dg(pg)
    pts = [{'name': 'A', 'lat': 34.60, 'lon': 32.60, 't': '09:00:00'}, {'name': 'B', 'lat': 34.65, 'lon': 32.70, 'gs': 300, 't': '09:10:00'},
           {'name': 'C', 'lat': 34.70, 'lon': 32.80, 'gs': -5, 'tLock': True, 't': '09:20:00'}, {'name': 'D', 'lat': 34.75, 'lon': 32.90, 't': '09:30:00'}]
    o = dg.evaluate("(pts) => routeFromObject({ format: ROUTE_FORMAT, name: 'x', points: pts }).points.map(p => [p.gs === undefined ? null : p.gs, p.t || null, p.tLock === true])", pts)
    assert o == [[None, '09:00:00', False], [300, None, False], [None, '09:20:00', True], [None, None, False]]
    dg.evaluate("(pts) => dgEnterRoute({ name: 'gs', rid: '', points: pts.map(p => Object.assign({}, p)) })", [dict(p, gs=p.get('gs', 0) or 0) if i == 0 else p for i, p in enumerate(pts)])
    r = dg.evaluate("() => { const r = rwReadSet().routes.find(x => x.name === 'gs'); return r ? r.points.map(p => [p.gs === undefined ? null : p.gs, p.t || null, p.tLock === true]) : null; }")
    assert r == [[None, '09:00:00', False], [300, None, False], [None, '09:20:00', True], [None, None, False]]
    assert pg.errs == []


@needs_pw
def test_datacard_in_place_entry_on_a_linked_row_goes_to_the_point_and_an_unchanged_value_writes_nothing(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 4, '10:17')
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", 'la route a des heures')
    dg_pick(dg, 2, 4)
    before = dg.evaluate(SETROUTE)
    tv = '#preview section[data-block="times"] .dc-trow:nth-child(3) .dc-tv'
    dg.locator(tv).click()
    attendre(dg, '!!DGE.ed && !!document.activeElement.closest(".dge-ed")', 'la saisie sur place ouverte')
    pg.keyboard.press('Enter')                                              # rien tapé : rien n'est écrit (le point ne devient pas le pivot)
    attendre(dg, '!DGE.ed', 'la saisie validée')
    assert dg.evaluate(SETROUTE) == before and dg.evaluate("() => curCard().times[2].value") == '10:11'
    dg.locator(tv).click()
    attendre(dg, '!!DGE.ed && !!document.activeElement.closest(".dge-ed")', 'la saisie sur place ouverte')
    pg.keyboard.press('Control+A'); pg.keyboard.type('10:10:00'); pg.keyboard.press('Enter')
    attendre(dg, "!DGE.ed && rwReadSet().routes[rwReadSet().active].points[3].t === '10:10:00'", 'la saisie sur place est allée au point 3', lu=SETROUTE.replace('() => ', ''))
    assert dg.evaluate(SETROUTE) == '[[null,false],[null,false],[null,false],["10:10:00",false],[null,false],[null,false]]'           # le pivot a changé de point
    assert dg.evaluate("() => curCard().times[2].value") == '10:11' and dg.evaluate(TIMES_ROWS)[2] == 'IP10:10:00'
    assert pg.errs == []


@needs_pw
def test_datacard_tos_field_is_computed_typed_locked_and_a_moved_point_keeps_its_time(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", 'la route a des heures')
    assert dg.evaluate("() => curCard().nav.map(l => l.tos)") == ['', '', '', '', '', '']                     # rien n'est stocké à la ligne
    dg_show(dg, 'nav')
    tosall = dg.evaluate("() => [...document.querySelectorAll('#editor [data-path$=\".tos\"]')].map(e => e.value)")
    assert tosall == dg.evaluate(DGT_) and [x[:5] for x in tosall][:1] == ['09:45'] and all(len(x) == 8 for x in tosall)      # les heures de la route, à la seconde
    assert dg.evaluate("() => document.querySelectorAll('#editor [data-tnl]').length") == 6
    dg_type(dg, pg, 'nav.3.tos', '10:11')                                                                     # retaper l'heure affichée (10:11) fait le pivot : 10:11:00
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].t === '10:11:00'", 'retaper l\'heure affichée pose 10:11:00', lu=SETROUTE.replace('() => ', ''))
    dg_type(dg, pg, 'nav.3.tos', '10:12')                                                                     # « hh:mm » pose hh:mm:00 sur le point : le pivot
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].t === '10:12:00'", 'le point 3 porte 10:12:00', lu=SETROUTE.replace('() => ', ''))
    assert dg.evaluate("() => curCard().nav[3].tos") == '' and dg.evaluate(SETROUTE) == '[["09:45:00",true],[null,false],[null,false],["10:12:00",false],[null,false],[null,false]]'
    tosv = dg.evaluate("() => [...document.querySelectorAll('#editor [data-path$=\".tos\"]')].map(e => e.value)")
    assert tosv[0] == '09:45:00' and tosv[3] == '10:12:00' and len(tosv) == 6
    dg.locator('#editor [data-tnl="3"]').click()
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[3].tLock === true", 'le point 3 verrouillé')
    # le point déplacé au DG garde son heure : sa coordonnée change, son t et son tLock restent
    pid = dg.evaluate("() => curCard().nav[3].pid")
    old = dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points[3]")
    dg_type(dg, pg, 'nav.3.coord', dg.evaluate("() => toMGRS(rwReadSet().routes[rwReadSet().active].points[3].lat + 0.01, rwReadSet().routes[rwReadSet().active].points[3].lon)"))
    attendre(dg, "Math.abs(rwReadSet().routes[rwReadSet().active].points[3].lat - arg) > 0.005", 'le point 3 a sa nouvelle coordonnée', arg=old['lat'], lu="rwReadSet().routes[rwReadSet().active].points[3].lat")
    p = dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points[3]")
    assert abs(p['lat'] - (old['lat'] + 0.01)) < 0.001
    assert p['t'] == '10:12:00' and p['tLock'] is True and p['pid'] == pid
    # la route relue (copie de route d'un fichier) garde ses heures : l'objet lu par le Datacard Generator
    got = dg.evaluate("() => { const o = routeFromObject({ format: ROUTE_FORMAT, name: 'x', points: [{ name: 'A', lat: 1, lon: 2, t: '09:00:00', tLock: true }, { name: 'B', lat: 1, lon: 3, t: 'bad', tLock: true }, { name: 'C', lat: 1, lon: 4 }] }); return o.points.map(p => [p.t || null, p.tLock === true]); }")
    assert got == [['09:00:00', True], [None, False], [None, False]]
    assert pg.errs == []


@needs_pw
def test_datacard_red_time_is_a_pastille_on_screen_and_never_in_the_exports(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '10:14'); tm_lock(fr, 4); set_margin(fr, 1)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.red.some(r => !!r)", 'un tronçon rouge au Datacard Generator')
    dg_pick(dg, 3, 5)                                                       # la ligne TOT suit le point 4 (KARAVOSTASI)
    assert dg.evaluate("() => [document.querySelectorAll('#preview .tm-red').length, [...document.querySelectorAll('#preview .tm-red')].map(e => e.textContent)]") == [2, ['10:14:00⚠', '10:14⚠']]
    assert dg.evaluate("() => getComputedStyle(document.querySelector('#preview .tm-red')).backgroundColor") == 'rgb(192, 57, 43)'
    assert dg.evaluate("() => document.querySelectorAll('#editor [data-nav-red]').length") == 1
    msg = dg.evaluate("() => document.querySelector('#editor [data-nav-red]').textContent")
    assert msg == RED_FR                                                     # le même texte qu'au Route Planner
    assert dg.evaluate("() => document.querySelectorAll('#editor .pt-tm input.pt-t.red').length") >= 1
    # les exports : la page reconstruite n'a ni pastille, ni ⚠ ; la confirmation avant, « Annuler » n'exporte pas
    html = dg.evaluate("() => allExportPages().map(p => p.html).join('')")
    assert 'tm-red' not in html and '⚠' not in html and 'tm-warn' not in html and '10:14:00' in html and '>10:14<' in html
    dg.evaluate("() => { window.__png = []; window.renderPageToPng = function (html) { window.__png.push(html); return Promise.resolve(new Blob(['x'], { type: 'image/png' })); }; }")
    dg.evaluate('() => openExportModal()')
    dg.evaluate("() => { window.__go = dgExportGo({ fmt: 'png', page: 'all', name: 'essai' }); }")
    attendre(dg, "!document.getElementById('ui-confirm').hidden", 'la confirmation affichée')
    assert dg.evaluate("() => document.getElementById('ui-confirm-title').textContent") == 'Une heure verrouillée n’est pas tenue (KARAVOSTASI). Exporter quand même ?'
    assert dg.evaluate("() => document.getElementById('ui-confirm-ok').textContent") == 'Exporter'
    dg.locator('#ui-confirm-cancel').click()
    attendre(dg, "document.getElementById('ui-confirm').hidden", 'la confirmation fermée')
    assert dg.evaluate('() => window.__png.length') == 0
    dg.evaluate("() => { window.__go = dgExportGo({ fmt: 'png', page: 'all', name: 'essai' }); }")
    attendre(dg, "!document.getElementById('ui-confirm').hidden", 'la confirmation affichée')
    dg.locator('#ui-confirm-ok').click()
    attendre(dg, 'window.__png.length > 0', 'le rendu PNG parti')
    pngs = dg.evaluate('() => window.__png.join("")')
    assert 'tm-red' not in pngs and '⚠' not in pngs
    dg.evaluate("() => { DGX.print = null; fillPrintRoot(); }")
    pr = dg.evaluate("() => document.getElementById('print-root').innerHTML")
    assert 'tm-red' not in pr and '⚠' not in pr and '10:14:00' in pr
    dg.evaluate('() => clearPrintRoot()')
    assert dg.evaluate("() => document.querySelectorAll('#preview .tm-red').length") == 2                       # l'écran garde sa pastille
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1280, 800, False), (412, 915, True)])
def test_datacard_time_line_padlock_and_tos_field_are_aligned_at_two_widths(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0); tm_type(fr, pg, 4, '10:14'); tm_lock(fr, 4); set_margin(fr, 1)       # un tronçon rouge au point 4
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", 'la route a des heures')
    dg_pick(dg, 3, 5)                                                       # le point 4 prend le libellé TGT
    times_section(dg)
    dg.evaluate("() => document.querySelector('#editor [data-tnl=\"4\"]').scrollIntoView({ block: 'center' })")
    lk = geom(dg, '#editor [data-tnl="4"]')[0]
    tos = geom(dg, '#editor [data-path="nav.4.tos"]')[0]
    lab = geom(dg, '#editor [data-ntl="4"]')[0]
    side = 44 if touch else 34
    assert abs(lk['w'] - side) < 0.6 and abs(lk['h'] - side) < 0.6                                          # le cadenas du bloc commun : 34 px à la souris, 44 au doigt
    assert tos['h'] >= (43.9 if touch else 37.9) and abs((tos['t'] + tos['b']) / 2 - (lk['t'] + lk['b']) / 2) < 1.5      # le champ d'heure et le cadenas : même axe
    if w < 520:                                                                                              # sous 520 px : deux rangées, Heure et cadenas sur la première, le libellé dessous
        assert abs(tos['t'] - lk['t']) < 1.5 + (tos['h'] - lk['h']) / 2 and lab['t'] >= lk['b'] - 1 and lab['w'] >= 48 and lab['h'] >= (43.9 if touch else 37.9)
    else:
        assert abs((lab['t'] + lab['b']) / 2 - (lk['t'] + lk['b']) / 2) < 1.5 and lab['w'] >= 48 and lab['h'] >= (43.9 if touch else 37.9)
    assert tos['l'] >= -0.5 and lab['l'] + lab['w'] <= w + 0.5 and lk['l'] + lk['w'] <= w + 0.5
    # une heure de la Navigation ne se coupe jamais (libre, liée, rouge)
    cut = dg.evaluate("() => [...document.querySelectorAll('#editor .pt-tm input.pt-t')].map(e => [e.dataset.path, e.scrollWidth, e.clientWidth, e.classList.contains('red')])")
    assert cut and all(sw <= cw for _, sw, cw, _r in cut) and any(r for *_x, r in cut), cut
    # la ligne Position et la ligne d'heure : une rangée sous le point, dans le cadre
    rows = dg.evaluate("() => [...document.querySelectorAll('#editor .pt-pos, #editor .pt-tm')].map(e => [e.scrollWidth, e.clientWidth])")
    assert rows and all(sw <= cw for sw, cw in rows), rows
    assert pg.errs == []
