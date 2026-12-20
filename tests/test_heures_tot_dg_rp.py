"""Une branche sans vitesse, Décollage et RTB figés, la Mise en route, le Jadro grisé (Route Planner, Datacard Generator, Flight Configurator).
Sans navigateur (node, sur le bloc extrait de route_timing_block.build_block(), des points de l'équateur comme test_route_heures.py) : la vitesse par défaut vide, la vitesse qui tient les heures de deux points,
l'erreur d'une branche sans vitesse, les heures absentes, rtmSettle, rtmLockGs, les messages. Au navigateur (un seul lancement, deux fenêtres au plus ; le shell construit, chromium, aucun réseau) :
au Route Planner la colonne VIT. (italique, rouge), son stockage et le bandeau ; au Datacard Generator les rôles, les listes grisées, la Mise en route rouge, les heures absentes et les cartes anciennes ;
au Flight Configurator le poste libre grisé. Les contrôles passent par le DOM, jamais par une capture."""
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
from banc_attente import attendre  # noqa: E402
from test_route_heures import (  # noqa: E402,F401
    LEG_KM, LONS, PTS, R, SETROUTE, TIMES_ROWS, browser, dg_show, dg_type, el_at, eq_points, hms, needs_node, needs_pw, nav_open, node, open_dg, open_rp, shell, tm_lock, tm_type)


def calc(points, gs=0, margin=15):
    """rtmCompute rendu en JSON, avec les nouvelles clés (err, gap) et, par branche, v, sec, auto, err"""
    return node("const p = %s; const T = rtmCompute(p, %s, %s); out({ t: T.t, el: T.el, has: T.has, red: T.red, amb: T.amb, err: T.err, gap: T.gap, sec: T.sec, km: T.km,"
                " legs: T.legs.map(l => l === null ? null : { v: l.v, sec: l.sec, lock: l.lock, auto: l.auto === true, err: l.err === true, v0: l.v0 === undefined ? null : l.v0 }), clock: T.t.map(x => x === null ? null : rtmClock(x)) });" % (json.dumps(points), gs, margin))


def same_as_before(points, gs):
    """rtmCompute de d57c643 (le bloc d'avant ce lot, tests/ancien_route_timing_block.py : sa copie à l'octet) et celui d'aujourd'hui, même route : la sortie en texte, sans les deux clés nouvelles (err, gap)"""
    import ancien_route_timing_block as old
    from route_timing_block import build_block
    tail = "\nconst p = %s; const T = rtmCompute(p, %s, 15); delete T.err; delete T.gap; process.stdout.write(JSON.stringify(T));" % (json.dumps(points), gs)
    outs = []
    for blk in (old.build_block(), build_block()):
        r = subprocess.run(['node', '-e', blk + tail], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        outs.append(r.stdout)
    return outs


def pts4(**fix):
    """quatre points de l'équateur (trois branches) ; fix : p0={...}"""
    return eq_points(LONS[:4], **fix)


# ---------------------------------------------------------------------------------------------------- le bloc, sans navigateur
@needs_node
def test_with_a_default_speed_the_outputs_are_those_of_before_and_nothing_is_in_error():
    ex = el_at([220] * 5)
    r = calc(eq_points(LONS), gs=220)                                          # sans heure
    assert r['has'] is False and r['t'] == [None] * 6 and r['err'] == [None] * 6 and r['gap'] is False and r['red'] == [None] * 6
    assert all(abs(a - b) < 1e-6 for a, b in zip(r['el'], ex)) and abs(r['sec'] - ex[-1]) < 1e-6
    assert all(l['auto'] is False and l['err'] is False and l['v'] == 220 for l in r['legs'][1:])
    p = eq_points(LONS); p[2]['t'] = '10:00:00'                                 # le pivot seul
    r = calc(p, gs=220)
    assert r['err'] == [None] * 6 and r['gap'] is False and r['red'] == [None] * 6 and r['amb'] == [None] * 6
    assert [r['clock'][i] for i in range(6)] == [hms(36000 + (ex[i] - ex[2])) for i in range(6)]
    p = eq_points(LONS); p[0].update(t='09:00:00', tLock=True); p[4].update(t=hms(32400 + ex[4]), tLock=True)       # deux heures verrouillées qui se tiennent
    r = calc(p, gs=220)
    assert r['err'] == [None] * 6 and r['gap'] is False and r['red'] == [None] * 6
    assert [r['clock'][i] for i in range(6)] == [hms(32400 + ex[i]) for i in range(6)]
    p[2]['gs'] = 300                                                            # une vitesse saisie : jamais prise pour une vitesse d'office
    r = calc(p, gs=220)
    assert r['legs'][2]['v'] == 300 and r['legs'][2]['auto'] is False
    # la sortie de rtmCompute est celle de d57c643, caractère pour caractère (JSON.stringify), sur les trois routes : sans heure, un pivot, deux heures verrouillées
    p1 = eq_points(LONS)
    p2 = eq_points(LONS); p2[2]['t'] = '10:00:00'
    p3 = eq_points(LONS); p3[0].update(t='09:00:00', tLock=True); p3[4].update(t=hms(32400 + ex[4]), tLock=True)
    for q in (p1, p2, p3):
        a, b = same_as_before(q, 220)
        assert a == b and '"has"' in a
    import ancien_route_timing_block as old
    if subprocess.run(['git', 'cat-file', '-e', 'd57c643'], cwd=ROOT, capture_output=True).returncode == 0:       # l'historique est là : la copie est bien celle de d57c643
        git = subprocess.run(['git', 'show', 'd57c643:route_timing_block.py'], cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert git.returncode == 0 and git.stdout == Path(old.__file__).read_text(encoding='utf-8')


@needs_node
def test_without_a_default_speed_the_legs_between_two_times_take_one_common_speed_that_meets_the_time():
    p = pts4(p0={'t': '09:00:00'}, p3={'t': '09:10:00', 'tLock': True})
    r = calc(p, gs=0)
    km = LEG_KM[:3]
    v = sum(km) / 600 * 3600
    assert r['gap'] is False and r['err'] == [None] * 4 and r['red'] == [None] * 4 and r['amb'] == [None] * 4
    assert all(l['auto'] is True and l['err'] is False and abs(l['v'] - v) < 1e-6 for l in r['legs'][1:])
    assert abs(secs_of(r['clock'][3]) - 33000) <= 5 and r['clock'][0] == '09:00:00' and r['clock'][3] == '09:10:00'          # l'heure du point 3 est tenue, celle du point 0 aussi
    assert [r['clock'][1], r['clock'][2]] == [hms(32400 + km[0] / v * 3600), hms(32400 + (km[0] + km[1]) / v * 3600)]
    assert abs(r['el'][3] - 600) < 1e-6 and abs(r['sec'] - 600) < 1e-6
    # une vitesse saisie sur la branche 2 : les branches 1 et 3 prennent la vitesse qui reste, la même
    p = pts4(p0={'t': '09:00:00'}, p3={'t': '09:20:00', 'tLock': True}, p2={'gs': 300})
    r = calc(p, gs=0)
    k2 = km[1] / 300 * 3600
    v13 = (km[0] + km[2]) / (1200 - k2) * 3600
    assert r['legs'][2]['auto'] is False and r['legs'][2]['v'] == 300
    assert r['legs'][1]['auto'] is True and r['legs'][3]['auto'] is True and abs(r['legs'][1]['v'] - v13) < 1e-6 and r['legs'][1]['v'] == r['legs'][3]['v']
    assert abs(r['el'][3] - 1200) < 1e-6 and r['gap'] is False and r['red'] == [None] * 4
    # une vitesse déjà écrite d'office (gsAuto) est recalculée, jamais prise pour une saisie
    p = pts4(p0={'t': '09:00:00'}, p3={'t': '09:10:00', 'tLock': True})
    p[1].update(gs=111, gsAuto=True)
    r = calc(p, gs=0)
    assert r['legs'][1]['auto'] is True and abs(r['legs'][1]['v'] - v) < 1e-6
    # l'heure tapée (non verrouillée) compte comme une heure de chaque côté : deux heures sur deux points consécutifs
    p = pts4(p0={'t': '09:00:00', 'tLock': True}, p1={'t': '09:03:00'})
    r = calc(p, gs=0)
    assert r['legs'][1]['auto'] is True and abs(r['legs'][1]['v'] - km[0] / 180 * 3600) < 1e-6 and r['legs'][2]['err'] is True and r['legs'][3]['err'] is True


def secs_of(h):
    a = [int(x) for x in h.split(':')]
    return a[0] * 3600 + a[1] * 60 + a[2]


@needs_node
def test_a_leg_without_a_speed_outside_the_times_is_in_error_and_the_points_not_reached_have_no_time():
    p = pts4(p1={'t': '09:30:00'})                                              # un pivot au point 1, aucune vitesse nulle part
    r = calc(p, gs=0)
    assert r['legs'][1]['err'] is True and r['legs'][2]['err'] is True and r['legs'][3]['err'] is True
    assert all(l['v'] is None and l['sec'] == 0 and l['lock'] is False for l in r['legs'][1:])
    assert r['err'] == [None, {'a': 0, 'b': 1}, {'a': 1, 'b': 2}, {'a': 2, 'b': 3}] and r['gap'] is True
    assert r['t'][0] is None and r['t'][2] is None and r['t'][3] is None and r['clock'][1] == '09:30:00'
    assert r['el'] == [0, None, None, None] and r['sec'] == 0 and abs(r['km'] - sum(LEG_KM[:3])) < 1e-9
    # sans aucune heure : toutes les branches sans vitesse sont en erreur
    r = calc(pts4(), gs=0)
    assert r['has'] is False and r['gap'] is True and r['t'] == [None] * 4 and r['el'] == [0, None, None, None] and [e is not None for e in r['err']] == [False, True, True, True]
    # une vitesse saisie sur la branche qui touche le pivot : on monte tant que les branches ont une vitesse, la première sans vitesse est en erreur
    p = eq_points(LONS); p[3].update(t='09:30:00'); p[3]['gs'] = 300; p[2]['gs'] = 250
    r = calc(p, gs=0)
    assert [l['err'] for l in r['legs'][1:]] == [True, False, False, True, True]
    assert r['t'][0] is None and r['t'][4] is None and r['t'][5] is None and r['t'][1] is not None and r['t'][2] is not None and r['t'][3] == 34200
    t2 = 34200 - LEG_KM[2] / 300 * 3600                                         # le point 2 est atteint en remontant la branche 3 (vitesse 300), le point 1 en remontant la branche 2 (vitesse 250)
    assert abs(r['t'][2] - t2) < 1e-6 and abs(r['t'][1] - (t2 - LEG_KM[1] / 250 * 3600)) < 1e-6
    assert r['el'][1] is None and r['el'][2] is None and r['el'][5] is None and r['err'][1] is not None and r['err'][2] is None and r['err'][4] is not None and r['err'][5] is not None


@needs_node
def test_legs_that_have_a_speed_leave_no_time_for_the_legs_without_one_and_the_tronçon_is_red_v0():
    p = pts4(p0={'t': '09:00:00', 'tLock': True}, p3={'t': '09:00:30', 'tLock': True}, p2={'gs': 100})        # la branche 2 prend déjà 2 800 s : 30 s ne laissent rien
    r = calc(p, gs=0)
    k2 = LEG_KM[1] / 100 * 3600
    assert r['red'][3] is not None and r['red'][3]['why'] == 'v0' and abs(r['red'][3]['L'] - k2) < 1e-6 and r['red'][3]['besoin'] == 30 and r['red'][3]['a'] == 0
    assert r['legs'][1]['err'] is True and r['legs'][3]['err'] is True and r['legs'][2]['err'] is False and r['legs'][1]['v0'] == 3
    assert r['gap'] is True and r['err'] == [None] * 4                           # le tronçon rouge le dit ; aucune ligne « un point n'a pas d'heure » en plus
    assert r['clock'][3] == '09:00:30' and r['t'][1] is None
    msg = node("const p = %s; const T = rtmCompute(p, 0, 15); const o = { t: (k, v) => k + '|' + [v.p, v.h, v.a, v.b, v.d].join('|'), speedText: x => '', fr: true, name: k => 'P' + k };"
               " out(rtmRedMsg(p, T, 3, o));" % json.dumps(p))
    assert msg['text'] == 't.red.v0|P3|09:00:30|P0|P3|%s' % ('%02d:%02d' % (int(k2 + 0.5) // 60, int(k2 + 0.5) % 60))
    # un besoin nul : la même heure aux deux bouts, des branches sans vitesse entre elles
    p = pts4(p0={'t': '09:00:00', 'tLock': True}, p3={'t': '09:00:00', 'tLock': True})
    r = calc(p, gs=0)
    assert r['red'][3]['why'] == 'v0' and r['red'][3]['besoin'] == 0 and r['legs'][2]['err'] is True


@needs_node
def test_a_common_speed_outside_the_possible_speeds_is_red_vx_and_nothing_is_written():
    k = node("out([RTM_V_MIN, RTM_V_MAX]);")
    assert k == [20, 3704]
    lons = [0, 0.05, 0.1, 0.15]                                                 # des branches de 5,6 km
    km = [R * math.radians(y - x) for x, y in zip(lons, lons[1:])][:2]
    # 10:00:00 verrouillée, 21:59:00 au point 2 : 11 h 59, moins de 20 km/h
    p = eq_points(lons, p0={'t': '10:00:00', 'tLock': True}, p2={'t': '21:59:00'})
    r = calc(p, gs=0)
    v = sum(km) / 43140 * 3600
    assert v < 20 and r['red'][2] is not None and r['red'][2]['why'] == 'vx' and r['red'][2]['besoin'] == 43140 and r['red'][2]['a'] == 0
    assert r['legs'][1]['err'] is True and r['legs'][2]['err'] is True and r['legs'][1]['auto'] is False and r['legs'][1]['v0'] == 2 and r['legs'][2]['v0'] == 2
    assert r['gap'] is True and r['err'][1] is None and r['err'][2] is None and r['clock'][2] == '21:59:00' and r['t'][1] is None
    w = node("const p = %s; const T = rtmCompute(p, 0, 15); out(T.red[2].v);" % json.dumps(p))
    assert abs(w - v) < 1e-6
    m = node("const p = %s; const T = rtmCompute(p, 0, 15); const o = { t: (k, v) => k + '|' + [v.p, v.h, v.a, v.b, v.v].join('|'), speedText: x => 'V' + x.toFixed(2), fr: true, name: k => 'P' + k };"
             " out(rtmRedMsg(p, T, 2, o));" % json.dumps(p))
    assert m['text'] == 't.red.vx|P2|21:59:00|P0|P2|V%.2f' % v
    r = node("const p = %s; const a = rtmSettle(p, 0, 15); out([a, p.map(q => [q.gs === undefined, 'gsAuto' in q])]);" % json.dumps(p))
    assert r == [False, [[True, False]] * 4]                                    # rien d'écrit : pas de 1 km/h
    # R à peine au-dessus de 5 s : plus de 3 704 km/h
    p = pts4(p0={'t': '10:00:00', 'tLock': True}, p2={'t': '10:00:10'})
    r = calc(p, gs=0)
    assert r['red'][2]['why'] == 'vx' and r['legs'][1]['err'] is True and r['legs'][2]['err'] is True and sum(LEG_KM[:2]) / 10 * 3600 > 3704
    # une vitesse déduite de 15 km/h : sous le plancher de 20 km/h
    p = pts4(p0={'t': '10:00:00', 'tLock': True}, p2={'t': hms(36000 + sum(LEG_KM[:2]) / 15 * 3600)})
    r = calc(p, gs=0)
    assert r['red'][2]['why'] == 'vx' and r['legs'][1]['err'] is True
    # dans les vitesses possibles : écrite comme avant
    p = pts4(p0={'t': '10:00:00', 'tLock': True}, p2={'t': '10:02:30'})
    r = calc(p, gs=0)
    assert r['red'][2] is None and r['legs'][1]['auto'] is True and abs(r['legs'][1]['v'] - sum(LEG_KM[:2]) / 150 * 3600) < 1e-6 and 1 <= r['legs'][1]['v'] <= 3704


@needs_node
def test_an_earlier_time_is_not_a_midnight_crossing_it_is_red_ord_and_nothing_is_written():
    # le constat : le point 0 à 09:45:00 (tapé), le point 1 verrouillé à 09:00:00, la branche 0 → 1 sans vitesse
    p = pts4(p0={'t': '09:45:00'}, p1={'t': '09:00:00', 'tLock': True})
    r = calc(p, gs=0)
    assert r['red'][1] is not None and r['red'][1]['why'] == 'ord' and r['red'][1]['besoin'] == 83700 and r['red'][1]['a'] == 0
    assert r['legs'][1]['err'] is True and r['legs'][1]['auto'] is False and r['legs'][1]['v0'] == 1 and r['gap'] is True
    m = node("const p = %s; const T = rtmCompute(p, 0, 15); const o = { t: (k, v) => k + '|' + [v.p, v.h, v.a].join('|'), speedText: x => '', fr: true, name: k => 'P' + k }; out(rtmRedMsg(p, T, 1, o));" % json.dumps(p))
    assert m['text'] == 't.red.ord|P1|09:00:00|P0'
    r = node("const p = %s; const a = rtmSettle(p, 0, 15); out([a, p.map(q => [q.gs === undefined, 'gsAuto' in q])]);" % json.dumps(p))
    assert r == [False, [[True, False]] * 4]
    # 12 h pile : encore un passage de minuit possible ; au-delà : une heure antérieure
    r = calc(pts4(p0={'t': '10:00:00', 'tLock': True}, p3={'t': '22:00:00', 'tLock': True}), gs=0)
    assert r['red'][3] is None or r['red'][3]['why'] != 'ord'
    r = calc(pts4(p0={'t': '10:00:00', 'tLock': True}, p3={'t': '22:00:01', 'tLock': True}), gs=0)
    assert r['red'][3]['why'] == 'ord'
    # un vrai passage de minuit reste juste
    r = calc(pts4(p0={'t': '23:50:00', 'tLock': True}, p3={'t': '00:10:00', 'tLock': True}), gs=0)
    assert r['red'] == [None] * 4 and r['gap'] is False


@needs_node
def test_a_leg_without_a_speed_between_two_times_that_cross_midnight_takes_the_speed_over_the_night():
    p = pts4(p0={'t': '23:50:00', 'tLock': True}, p3={'t': '00:10:00', 'tLock': True})
    r = calc(p, gs=0)
    km = LEG_KM[:3]
    v = sum(km) / 1200 * 3600
    assert r['gap'] is False and r['red'] == [None] * 4 and r['err'] == [None] * 4
    assert all(l['auto'] is True and abs(l['v'] - v) < 1e-6 for l in r['legs'][1:]) and abs(r['el'][3] - 1200) < 1e-6
    assert r['clock'][0] == '23:50:00' and r['clock'][3] == '00:10:00'
    assert r['clock'][1] == hms(85800 + km[0] / v * 3600) and r['clock'][2] == hms(85800 + (km[0] + km[1]) / v * 3600)
    assert 0 < (secs_of(r['clock'][1]) - 85800) % 86400 < (secs_of(r['clock'][2]) - 85800) % 86400 < 1200 and secs_of(r['clock'][2]) < 85800          # dans l'ordre de la route, le point 2 est passé minuit


@needs_node
def test_a_route_of_one_point_has_no_leg_so_nothing_is_in_error():
    for gs in (0, 220):
        r = calc([{'lat': 0, 'lon': 0}], gs=gs)
        assert r['gap'] is False and r['err'] == [None] and r['red'] == [None] and r['legs'] == [None] and r['el'] == [0] and r['t'] == [None] and r['has'] is False
        r = calc([{'lat': 0, 'lon': 0, 't': '09:00:00'}], gs=gs)
        assert r['gap'] is False and r['err'] == [None] and r['red'] == [None] and r['clock'] == ['09:00:00'] and r['has'] is True


@needs_node
def test_a_leg_in_error_is_packed_at_the_default_220_when_the_route_has_no_default_speed():
    from route_pack_block import build_block as pack_block
    prog = pack_block() + """
const llToDcs = (th, la, lo) => ({ x: lo * 1000, y: la * 1000 });
const p = { lat: 0, lon: 1, alt: 100, altRef: 'AGL', name: 'X' };
const own = { lat: 0, lon: 1, alt: 100, altRef: 'AGL', name: 'X', gs: 300 };
const src = { lat: 0, lon: 1, alt: 100, altRef: 'AGL', name: 'X', dcs: { raw: { speed: 55, x: 1000, y: 0 }, orig: { lat: 0, lon: 1, alt: 100, altRef: 'AGL', name: 'X', gs: 200 } } };
process.stdout.write(JSON.stringify([packPoint(p, 1, null, 0).speed, packPoint(p, 1, null, undefined).speed, packPoint(p, 1, null, 180).speed, packPoint(own, 1, null, 0).speed, packPoint(src, 2, null, 0).speed, packPoint(p, 0, null, 0).speed]));
"""
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    a = json.loads(r.stdout)
    assert a[0] == 220 / 3.6 and a[1] == 220 / 3.6 and a[2] == 180 / 3.6 and a[3] == 300 / 3.6 and a[4] == 220 / 3.6 and a[5] == 220 / 3.6


@needs_node
def test_settle_writes_a_rounded_speed_and_its_mark_then_removes_them_when_a_default_speed_is_given():
    r = node("""const p = %s; p[0].t = '09:00:00'; p[3].t = '09:10:00'; p[3].tLock = true;
      const a = rtmSettle(p, 0, 15); const first = p.map(q => [q.gs === undefined ? null : q.gs, q.gsAuto === true]);
      const T = rtmCompute(p, 0, 15);
      const b = rtmSettle(p, 0, 15);                                          // une seconde fois : rien ne change
      const c = rtmSettle(p, 220, 15); const after = p.map(q => [q.gs === undefined ? null : q.gs, q.gsAuto === true, 'gsAuto' in q]);
      const q = %s; q[1].gs = 250; q[1].gsLock = true; rtmSettle(q, 220, 15);       // une saisie verrouillée n'est pas touchée
      out({ a: a, first: first, v: T.legs[1].v, b: b, c: c, after: after, typed: [q[1].gs, q[1].gsLock === true, 'gsAuto' in q[1]] });""" % (json.dumps(pts4()), json.dumps(pts4())))
    v = sum(LEG_KM[:3]) / 600 * 3600
    assert r['a'] is True and r['first'] == [[None, False]] + [[round(v), True]] * 3 and r['b'] is False and r['c'] is True
    assert r['after'] == [[None, False, False]] * 4 and r['typed'] == [250, True, False]
    # un point 0 n'est jamais touché ; une vitesse saisie, même avec une marque périmée, garde sa valeur ou part avec elle selon la marque
    r = node("""const p = %s; p[0].t = '09:00:00'; p[0].gs = 5; p[2].gs = 300; p[2].gsAuto = true; p[3].t = '09:10:00';
      rtmSettle(p, 220, 15); out(p.map(q => [q.gs === undefined ? null : q.gs, 'gsAuto' in q]));""" % json.dumps(pts4()))
    assert r == [[5, False], [None, False], [None, False], [None, False]]


@needs_node
def test_locking_the_speed_of_an_auto_leg_makes_it_an_entry_and_nothing_is_written_without_any_speed():
    r = node("""const p = %s; p[1].gs = 321; p[1].gsAuto = true; p[2].gs = 280; p[2].gsAuto = true; p[2].gsLock = true;
      const ok1 = rtmLockGs(p, 1, 0); const ok2 = rtmLockGs(p, 3, 0); const ok3 = rtmLockGs(p, 3, 200); const ok4 = rtmLockGs(p, 0, 200);
      const rd = {}; rtmReadGs({ gs: 300, gsAuto: true, gsLock: true }, rd, 2); const rn = {}; rtmReadGs({ gsAuto: true }, rn, 2); const r0 = {}; rtmReadGs({ gs: 300, gsAuto: true }, r0, 0);
      out({ ok: [ok1, ok2, ok3, ok4], p1: [p[1].gs, p[1].gsLock === true, 'gsAuto' in p[1]], p3: [p[3].gs, p[3].gsLock === true], rd: rd, rn: rn, r0: r0 });""" % json.dumps(pts4()))
    assert r['ok'] == [True, False, True, False] and r['p1'] == [321, True, False] and r['p3'] == [200, True]
    assert r['rd'] == {'gs': 300, 'gsLock': True, 'gsAuto': True} and r['rn'] == {} and r['r0'] == {}
    # sans vitesse par défaut, rien n'est écrit sur la branche sans vitesse
    r = node("const p = %s; const ok = rtmLockGs(p, 2, 0); out([ok, JSON.stringify(p[2])]);" % json.dumps(pts4()))
    assert r[0] is False and json.loads(r[1]) == {'lat': 0, 'lon': LONS[2]}


@needs_node
def test_the_gap_message_names_the_two_points_and_the_apply_leaves_auto_legs_alone():
    p = pts4(p1={'t': '09:30:00'})
    m = node("const p = %s; const T = rtmCompute(p, 0, 15); const o = { t: (k, v) => k + '|' + v.a + '|' + v.b, speedText: x => '', fr: true, name: k => k === 1 ? '' : 'P' + k };"
             " out([rtmGapMsg(p, T, 1, o), rtmGapMsg(p, T, 2, o), rtmRedHtml(rtmGapMsg(p, T, 1, o), s => s)]);" % json.dumps(p))
    assert m[0]['text'] == 't.red.gap|P0|1' and m[1]['text'] == 't.red.gap|1|P2' and m[2] == 't.red.gap|P0|1'       # le rang quand le nom est vide
    r = node("""const p = %s; p[0].t = '09:00:00'; p[3].t = '09:10:00'; p[3].tLock = true;
      const T = rtmCompute(p, 0, 15); out([rtmApply(p, T, 3, x => Math.round(x)), p.map(q => q.gs === undefined)]);""" % json.dumps(pts4()))
    assert r[0] is False and r[1] == [True] * 4                                 # pas de tronçon orange : rien à appliquer


@needs_node
def test_a_leg_without_a_known_speed_draws_no_turn_at_its_arrival():
    from route_turns_block import build_block as turns_block
    import shutil
    import subprocess
    pts = [{'lat': 0, 'lon': 0}, {'lat': 0, 'lon': 0.5}, {'lat': 0.3, 'lon': 0.8}, {'lat': 0.3, 'lon': 1.4}]
    prog = turns_block() + "\nconst p = %s; const a = rtnCompute(p, [null, 220, 220, 220], 30), b = rtnCompute(p, [null, null, 220, 220], 30);" \
        " process.stdout.write(JSON.stringify([a.map(o => o && o.turn), b.map(o => o && o.turn), b[1] && b[1].v]));" % json.dumps(pts)
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    a, b, v = json.loads(r.stdout)
    assert a[1] is True and a[2] is True and b[1] is False and b[2] is True and v == 0       # la branche qui arrive au point 1 n'a pas de vitesse : pas de virage à ce point


# ---------------------------------------------------------------------------------------------------- le navigateur
GSF = "() => [...document.querySelectorAll('#pts .pt-row.pts')].slice(1).map(r => { const e = r.querySelector('input[data-k=\"gs\"]'); return [e.value, e.classList.contains('gs-auto'), e.classList.contains('gs-err'), e.title, e.placeholder]; })"
LOCKS = "() => [...document.querySelectorAll('#pts .pt-row.pts')].slice(1).map(r => { const b = r.querySelector('.gs-lock'); return [b.disabled, b.title]; })"
NONE_TIP = 'Aucune vitesse par défaut\u202f: une branche sans vitesse prend celle qui tient les heures de ses deux points.'
STATE = "() => JSON.parse(localStorage.getItem('route_state_v1')).points.map(p => [p.gs === undefined ? null : p.gs, p.gsAuto === true, p.t || null])"


def keep3(fr):
    """une route de trois points (les trois premiers de l'exemple), toute vitesse retirée"""
    fr.evaluate("() => { S.points.splice(3); S.points.forEach(p => { delete p.gs; delete p.gsLock; delete p.gsAuto; delete p.t; delete p.tLock; }); afterEdit(true); }")
    attendre(fr, 'S.points.length === 3', 'une route de trois points')


@needs_pw
def test_route_planner_and_datacard_a_leg_without_a_speed_the_roles_the_red_start_up_and_the_absent_times(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    nav_open(fr)
    keep3(fr)
    # vider la vitesse par défaut : enregistrée 0, le champ vide, l'infobulle et l'exemple le disent
    fr.locator('#gs-def').fill('')
    attendre(fr, 'S.groundSpeed === 0', 'la vitesse par défaut à 0')
    assert fr.evaluate("() => [document.getElementById('gs-def').value, JSON.parse(localStorage.getItem('route_state_v1')).groundSpeed]") == ['', 0]
    g = fr.evaluate(GSF)
    assert [x[0] for x in g] == ['', ''] and [x[4] for x in g] == ['\u2014', '\u2014'] and [x[2] for x in g] == [True, True]       # sans heure, rien ne donne de vitesse : les deux branches sont en erreur       # lot B : l'exemple d'un champ en erreur est « — » (plus vide)
    assert fr.evaluate(LOCKS) == [[True, NONE_TIP]] * 2                         # rien à verrouiller : les cadenas sont grisés, l'infobulle dit pourquoi
    fr.evaluate("() => { S.points[1].gs = 300; afterEdit(true); }")
    assert fr.evaluate(LOCKS) == [[False, 'Verrouiller la vitesse'], [True, NONE_TIP]]       # une vitesse saisie : son cadenas s'active
    assert fr.evaluate(GSF)[0][3].startswith('Aucune vitesse par défaut\u202f: une branche sans vitesse') and fr.evaluate(GSF)[0][0] == '300'       # une branche à vitesse saisie : l'infobulle du champ vide
    fr.evaluate("() => { delete S.points[1].gs; afterEdit(true); }")
    assert fr.evaluate(LOCKS) == [[True, NONE_TIP]] * 2
    # une heure sans vitesse : la première heure ne tient aucune branche, les deux branches sont en erreur (aucune heure de l'autre côté)
    tm_type(fr, pg, 0, '09:00'); tm_lock(fr, 0)
    assert [x[2] for x in fr.evaluate(GSF)] == [True, True]
    # deux heures, une route de trois points : chaque branche reçoit la même vitesse, écrite dans le point (gsAuto), en italique
    tm_type(fr, pg, 2, '09:30')
    g = fr.evaluate(GSF)
    km = fr.evaluate("() => timing().legs.slice(1).map(l => l.km)")
    v = round(sum(km) / 1800 * 3600)
    assert [x[0] for x in g] == [str(v)] * 2 and [x[1] for x in g] == [True, True] and [x[2] for x in g] == [False, False] and g[0][3] == 'Vitesse calculée pour tenir les heures des deux points.'
    assert fr.evaluate(STATE)[1:] == [[v, True, None], [v, True, '09:30:00']]
    assert [x[0] for x in fr.evaluate(LOCKS)] == [False, False]                  # une vitesse d'office garde son cadenas actif
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#pts .pt-row.pts input.gs-auto')).fontStyle") == 'italic'
    assert fr.evaluate("() => document.getElementById('nav-red').hidden") is True
    # retirer une heure : les branches repassent en erreur (rouge), une ligne t.red.gap par branche au bandeau, la valeur d'office part
    tm_type(fr, pg, 2, '')
    g = fr.evaluate(GSF)
    assert [x[0] for x in g] == ['', ''] and [x[1] for x in g] == [False, False] and [x[2] for x in g] == [True, True]
    lines = fr.evaluate("() => [...document.querySelectorAll('#nav-red > div')].map(e => e.textContent)")
    names = fr.evaluate("() => S.points.map(p => p.name)")
    assert lines == ['2 branches sans vitesse ont un point sans heure. Saisissez une vitesse ou une heure.']       # lot B : une seule ligne regroupée (t.red.gaps, {n} = 2) pour les deux branches en erreur
    assert g[0][3] == 'Branche %s → %s sans vitesse\u202f: un de ses points n’a pas d’heure. Saisissez une vitesse ou une heure.' % (names[0], names[1]) and fr.evaluate(STATE)[1:] == [[None, False, None], [None, False, None]]       # lot B : l'infobulle du champ garde le message t.red.gap de sa branche
    assert fr.evaluate("() => { const e = document.querySelector('#pts .pt-row.pts input.gs-err'), n = document.querySelector('#pts .pt-row.pts input[data-k=\"alt\"]'), c = getComputedStyle(e); return [c.backgroundColor === getComputedStyle(n).backgroundColor, c.color, c.borderTopColor]; }") == [True, 'rgb(192, 57, 43)', 'rgb(192, 57, 43)']       # lot B : contour et texte rouges, fond du champ inchangé (plus de pavé plein)
    nt = fr.evaluate("() => [...document.querySelectorAll('#nav-body td.nm .tm-t')].map(e => e.textContent)")
    assert nt[0] == '09:00:00' and nt[1] == '—' and nt[2] == '—'                  # les points qu'on n'atteint pas n'ont pas d'heure
    # une vitesse tapée dans un champ d'office : une saisie, la marque part
    tm_type(fr, pg, 2, '09:30')
    attendre(fr, "S.points[1].gsAuto === true", 'la vitesse d\'office de la branche 1')
    fr.locator('#pts .pt-row.pts').nth(1).locator('input[data-k="gs"]').fill('400')
    attendre(fr, "S.points[1].gs === 400 && S.points[1].gsAuto === undefined", 'une saisie : la marque a disparu')
    assert fr.evaluate(STATE)[1][:2] == [400, False] and fr.evaluate(STATE)[2][1] is True
    # remettre une vitesse par défaut : les vitesses d'office s'effacent
    fr.evaluate("() => { delete S.points[1].gs; S.groundSpeed = 0; persistState(); }")
    attendre(fr, "S.points[1].gsAuto === true && S.points[2].gsAuto === true", 'les deux branches reçoivent leur vitesse')
    fr.locator('#gs-def').fill('250')
    attendre(fr, "S.groundSpeed === 250 && S.points[1].gsAuto === undefined && S.points[2].gsAuto === undefined && S.points[1].gs === undefined", 'la vitesse par défaut efface les vitesses d\'office')
    assert fr.evaluate("() => [...document.querySelectorAll('#pts input[data-k=\"gs\"]:not(:disabled)')].map(e => [e.value, e.classList.contains('gs-dflt'), e.placeholder])") == [['250', True, '']] * 2       # lot B : le champ montre la valeur par défaut (gs-dflt), plus d'exemple grisé
    # --- le Datacard Generator, sur cette route
    fr.evaluate("() => { delete S.points[1].gs; S.groundSpeed = 0; persistState(); }")
    tm_type(fr, pg, 2, '')
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()) !== null && dgRTcalc(curCard()).tm.has === true", 'la route liée a une heure')
    roles = dg.evaluate("() => curCard().times.map(x => x.role || null)")
    assert roles == ['su', 'to', None, None, 'rtb']
    pids = dg.evaluate("() => { const rt = dgRTcalc(curCard()); return curCard().times.map(x => x.pid === undefined ? null : rt.pts.findIndex(p => p.pid === x.pid)); }")
    assert pids[1] == 0 and pids[4] == 2 and pids[0] is None and pids[2] is None and pids[3] is None          # Décollage suit le point 0, RTB le dernier, avec ou sans heure
    dg_show(dg, 'times')
    assert dg.evaluate("() => [0, 1, 2, 4].map(i => document.querySelector('#editor select[data-tpt=\"' + i + '\"]').disabled)") == [True, True, False, True]       # la Mise en route (un T0 sans point), le Décollage et RTB
    assert dg.evaluate("() => document.querySelector('#editor select[data-tpt=\"0\"]').value") == '' and dg.evaluate("() => curCard().times[0].pid === undefined || curCard().times[0].pid === ''") is True
    rows = dg.evaluate(TIMES_ROWS)
    assert rows[1] == 'Décollage09:00:00' and rows[4] == 'RTB—'                 # le point n'est pas atteint : « — »
    assert dg.evaluate("() => [...document.querySelectorAll('#preview table.dc-nav tbody tr')].slice(0, 3).map(r => r.children[r.children.length - 2].textContent)") == ['09:00', '—', '—']
    # la liste d'un rôle grisé ne se change pas, même par un événement
    dg.evaluate("() => { const s = document.querySelector('#editor select[data-tpt=\"1\"]'); s.disabled = false; s.value = ''; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    assert dg.evaluate("() => { const rt = dgRTcalc(curCard()); return curCard().times[1].pid === rt.pts[0].pid; }") is True
    dg.evaluate("() => { const s = document.querySelector('#editor select[data-tpt=\"0\"]'); s.disabled = false; s.value = s.options[1].value; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    assert dg.evaluate("() => curCard().times[0].pid === undefined || curCard().times[0].pid === ''") is True       # la Mise en route refuse un point, même par un événement
    # une ligne de nav en erreur : le message de la branche au bandeau de la section Navigation
    dg_show(dg, 'nav')
    msgs = dg.evaluate("() => dgRedMsgs(dgRTcalc(curCard())).map(m => m.text)")
    assert msgs == ['2 branches sans vitesse ont un point sans heure. Saisissez une vitesse ou une heure.']       # lot B : un message regroupé (t.red.gaps, {n} = 2)
    # la Mise en route : après le Décollage, son champ est rouge (⚠, infobulle) ; avant, il ne l'est pas ; l'aperçu la rougit, jamais l'export
    dg_show(dg, 'times')
    dg_type(dg, pg, 'times.0.value', '10:00')
    attendre(dg, "document.querySelector('#editor input[data-path=\"times.0.value\"]').classList.contains('tm-redin')", 'la Mise en route rouge')
    assert dg.evaluate("() => { const e = document.querySelector('#editor input[data-path=\"times.0.value\"]'); return [e.title, e.getAttribute('aria-invalid'), !!e.parentElement.querySelector('.tm-warn')]; }") == ['La mise en route doit précéder le décollage.', 'true', True]
    assert dg.evaluate("() => document.querySelectorAll('#preview section[data-block=\"times\"] .dc-trow:nth-child(1) .tm-red').length") == 1
    assert dg.evaluate("() => { DGT.plain = true; try { return blkTimes(curCard()).indexOf('tm-red') >= 0; } finally { DGT.plain = false; } }") is False
    dg_type(dg, pg, 'times.0.value', '08:30')
    attendre(dg, "!document.querySelector('#editor input[data-path=\"times.0.value\"]').classList.contains('tm-redin')", 'la Mise en route juste')
    assert dg.evaluate("() => [document.querySelectorAll('#editor [data-path=\"times.0.value\"] ~ .tm-warn').length, document.querySelectorAll('#preview section[data-block=\"times\"] .dc-trow:nth-child(1) .tm-red').length]") == [0, 0]
    dg_type(dg, pg, 'times.0.value', '09:00')                                   # le même instant que le Décollage : fausse aussi
    attendre(dg, "document.querySelector('#editor input[data-path=\"times.0.value\"]').classList.contains('tm-redin')", 'la Mise en route à l\'instant du Décollage : rouge')
    dg_type(dg, pg, 'times.0.value', '20:30')                                   # plus de 12 h avant (modulo 24 h) : fausse ; 12 h pile : juste
    attendre(dg, "document.querySelector('#editor input[data-path=\"times.0.value\"]').classList.contains('tm-redin')", 'la Mise en route 12 h 30 avant : rouge')
    dg_type(dg, pg, 'times.0.value', '21:00')
    attendre(dg, "!document.querySelector('#editor input[data-path=\"times.0.value\"]').classList.contains('tm-redin')", 'la Mise en route 12 h avant : juste')
    # une heure tapée sur la ligne RTB va au dernier point, ne le verrouille pas, et le DG écrit d'office la vitesse des deux branches (comme le Route Planner)
    dg_type(dg, pg, 'times.4.value', '09:30')
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[2].t === '09:30:00'", 'le dernier point porte 09:30:00', lu=SETROUTE.replace('() => ', ''))
    got = dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points.map(p => [p.t || null, p.tLock === true, p.gs === undefined ? null : p.gs, p.gsAuto === true])")
    km = dg.evaluate("() => dgRTcalc(curCard()).tm.legs.slice(1).map(l => l.km)")
    v = round(sum(km) / 1800 * 3600)
    assert got == [['09:00:00', True, None, False], [None, False, v, True], ['09:30:00', False, v, True]]
    assert dg.evaluate(TIMES_ROWS)[4] == 'RTB09:30:00' and dg.evaluate("() => JSON.parse(localStorage.getItem('route_state_v1')).points.map(p => p.gsAuto === true)") == [False, True, True]
    # une carte ancienne (libellés sans rôle, en français ou en anglais) reçoit ses rôles à la lecture ; le rôle ne suit pas le libellé
    r = dg.evaluate("""() => {
      const lab = c => c.times.map(x => x.role || null);
      const fr = normalizeCard({ times: [{ label: 'Mise en route', value: '' }, { label: 'Décollage', value: '' }, { label: 'IP', value: '' }, { label: 'TOT', value: '' }, { label: 'RTB', value: '' }] });
      const en = normalizeCard({ times: [{ label: 'Take-off', value: '' }, { label: 'Start-up', value: '' }, { label: 'RTB', value: '' }, { label: 'RTB', value: '' }] });
      const kept = normalizeCard({ times: [{ label: 'Départ', value: '', role: 'to' }, { label: 'Décollage', value: '' }, { label: 'RTB', value: '', role: 'rtb' }, { label: 'x', value: '', role: 'bad' }] });
      const dup = normalizeCard({ times: [{ label: 'a', value: '', role: 'to' }, { label: 'b', value: '', role: 'to' }] });
      const none = normalizeCard({ times: [{ label: 'IP', value: '' }, { label: 'Autre', value: '' }] });
      return [lab(fr), lab(en), lab(kept), lab(dup), lab(none), lab(normalizeCard({}))]; }""")
    assert r == [['su', 'to', None, None, 'rtb'], ['to', 'su', 'rtb', None], ['to', None, 'rtb', None], ['to', None], [None, None], ['su', 'to', None, None, 'rtb']]
    # une carte qui donnait un point à la Mise en route le perd à la lecture (son heure reste) ; Décollage et RTB gardent le leur
    r = dg.evaluate("""() => {
      const pid = dgRTcalc(curCard()).pts[1].pid;
      const c = normalizeCard({ times: [{ label: 'Mise en route', value: '08:00', pid: pid }, { label: 'Décollage', value: '', pid: pid }, { label: 'RTB', value: '', pid: pid }] });
      const d = normalizeCard({ times: [{ label: 'Départ', value: '08:15', pid: pid, role: 'su' }, { label: 'x', value: '', pid: pid }] });
      return [c.times.map(x => [x.role || null, x.value, 'pid' in x]), d.times.map(x => [x.role || null, x.value, 'pid' in x])]; }""")
    assert r == [[['su', '08:00', False], ['to', '', True], ['rtb', '', True]], [['su', '08:15', False], [None, '', True]]]
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_flight_configurator_the_hf_radio_of_the_helicopters_is_greyed_out_with_its_note(browser):
    pg, fr = banc_outil.ouvert(browser, 'fc', 1280, 900, groupe='fl', lang='fr')
    n = fr.evaluate("() => S.flights.length")
    fr.evaluate("() => addFlight()")
    free = fr.evaluate("() => radioPostsOf('Mi-24P').filter(r => radioIsFree('Mi-24P', r))")
    posts = fr.evaluate("() => radioPostsOf('Mi-24P')")
    assert free == [3] and 1 in posts and 2 in posts
    sel = '.fc-flight[data-f="%d"] .fc-unit[data-u="0"]' % n
    r = fr.evaluate("""([sel, free]) => {
      const u = document.querySelector(sel);
      const info = k => [...u.querySelectorAll('.fc-post[data-key$="p' + k + '"]')].map(d => ({
        chan: [...d.querySelectorAll('input[data-k="chan"]')].map(i => i.disabled), prn: [...d.querySelectorAll('input[data-k="prn"]')].map(i => i.disabled),
        note: [...d.querySelectorAll('.ui-note.fc-free-note')].map(e => e.textContent) }));
      return { free: info(free), p1: info(1) }; }""", [sel, free[0]])
    assert len(r['free']) == 1 and r['free'][0]['chan'] and all(r['free'][0]['chan']) and all(r['free'][0]['prn']) and r['free'][0]['note'] == ['Poste non réglé par la mission : il se règle dans le cockpit.']
    assert len(r['p1']) == 1 and r['p1'][0]['chan'] and not any(r['p1'][0]['chan']) and r['p1'][0]['note'] == []
    # la valeur déjà présente reste, affichée et lue : le champ ne la perd pas
    fr.evaluate("([n, p]) => { S.flights[n].units[0].radios[String(p)] = { '1': '12.5' }; renderLeft(); }", [n, free[0]])
    v = fr.evaluate("""([sel, p]) => { const i = document.querySelector(sel + ' input[data-k="chan"][data-r="' + p + '"][data-c="1"]'); return [i.value, i.disabled]; }""", [sel, free[0]])
    assert v == ['12.5', True]
    # repeindre les cases « imprimer » ne dégrise pas un poste libre
    fr.evaluate("() => paintPrintBoxes()")
    assert fr.evaluate("""([sel, p]) => [...document.querySelectorAll(sel + ' input[data-k="prn"][data-r="' + p + '"]')].every(i => i.disabled)""", [sel, free[0]]) is True
    assert pg.errs == []
    pg.context.close()
