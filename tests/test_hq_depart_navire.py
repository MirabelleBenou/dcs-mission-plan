"""HQ pose le départ d'un paquet sur un navire de la mission : le navire (un seul, plusieurs, aucun puis un autre choisi), la place prévue de chaque appareil (DCS remplit le pont dans l'ordre de la mission
écrite ; HQ n'écrit aucune place), le point 1 lié au navire, l'appontage, le vol créé et le vol déjà dans la mission, la carte à 390 et 1 280.
Le .miz est fabriqué (tests/miz_fixture.py) puis complété ici : deux LHA_Tarawa bleus, un Stennis bleu au cap 90 et un Stennis rouge ; les paquets sont écrits ici ; HQ s'ouvre par le
shell, sans réseau ; le .miz sauvegardé est relu en texte."""
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre  # noqa: E402
from test_hq_depart_paquet import BASE_ID, BASE_NAME, S26, apply, departure, load_package, parse_lua, points, pt, read_miz, save, unit_text  # noqa: E402

from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# --- les navires : unitId -> (nom, type, camp, x, y, cap) ---
TARAWA1, TARAWA2, STENNIS, PERRY, STENNIS_RED = 801, 802, 803, 804, 901
FLEET = {TARAWA1: ('Tarawa-1', 'LHA_Tarawa', 'blue', 1000, 2000, 0), TARAWA2: ('Tarawa-2', 'LHA_Tarawa', 'blue', 20000, 21000, 0),
         STENNIS: ('Stennis-1', 'Stennis', 'blue', 5000, 6000, math.pi / 2), STENNIS_RED: ('Stennis-R', 'Stennis', 'red', 150, 250, 0),
         PERRY: ('Perry-1', 'PERRY', 'blue', 3000, 4000, 0)}      # un navire sans plan de pont, posé à la demande


# --- le .miz ---
def _ships(ids, gid):
    units = ''.join('[%d] = { ["unitId"] = %d, ["name"] = "%s", ["type"] = "%s", ["x"] = %r, ["y"] = %r, ["heading"] = %r, }, ' % (
        i + 1, u, FLEET[u][0], FLEET[u][1], FLEET[u][3], FLEET[u][4], FLEET[u][5]) for i, u in enumerate(ids))
    return '["ship"] = { ["group"] = { [1] = { ["groupId"] = %d, ["name"] = "NAVY %d", ["units"] = { %s}, }, }, },' % (gid, gid, units)


def _on_deck(key, gid, name, ship, parkings, typ, link='helipadId', extra='', skill='High'):
    """Un groupe de la mission posé sur le pont : son point 1 lié au navire, ses unités au point du navire, avec leur place (None : sans les clés). skill : le même pour toutes, ou un par unité."""
    x, y = FLEET[ship][3], FLEET[ship][4]
    units = ''.join('[%d] = { ["unitId"] = %d, ["name"] = "%s-%d", ["type"] = "%s", ["skill"] = "%s", ["x"] = %r, ["y"] = %r, %s}, ' % (
        i + 1, gid * 10 + i, name, i + 1, typ, skill if isinstance(skill, str) else skill[i], x, y, '' if p is None else '["parking"] = %s, ["parking_id"] = %s, ' % (p, p)) for i, p in enumerate(parkings))
    return ('[%d] = { ["groupId"] = %d, ["name"] = "%s", %s["x"] = %r, ["y"] = %r, ["route"] = { ["points"] = { [1] = { ["type"] = "TakeOffParking", ["action"] = "From Parking Area", ["%s"] = %d, '
            '["x"] = %r, ["y"] = %r, }, }, }, ["units"] = { %s}, },' % (key, gid, name, extra, x, y, link, ship, x, y, units))


def make_miz(path, sar=None, sar_link='helipadId', jag=None, ships=True, hind=False, sar_extra='', sar_skill='High', turkey=False, perry=False, hind_wing=False):
    """sar : les places d'un groupe d'hélicoptères sur Tarawa-1 (textes Lua : '"1"' ou '1' ; None : sans numéro) ; jag : celles d'un groupe d'avions ; sar_extra : d'autres clés du groupe SAR ;
    hind : HIND part d'un aérodrome, avec sa place (parking, parking_id) et un point 1 nommé ; turkey : un pays bleu de plus, écrit avant USA ; perry : un navire sans plan ;
    hind_wing : HIND (avec hind) a un second appareil, HIND-2, de l'IA, avec sa place."""
    miz_fixture.make(str(path))
    src = zipfile.ZipFile(path)
    items = {n: src.read(n) for n in src.namelist()}
    src.close()
    text = items['mission'].decode('utf-8')
    if hind:
        old = '["alt_type"] = "BARO",\n' + ' ' * 44 + '["speed"] = 50,\n'
        assert text.count(old) == 1
        text = text.replace(old, old + ' ' * 44 + '["airdromeId"] = 1, ["name"] = "MARQUE_P1",\n', 1)
        k = text.index('["onboard_num"]', text.index('["name"] = "HIND-1"'))
        text = text[:k] + '["parking"] = 9,\n' + ' ' * 40 + '["parking_id"] = "9",\n' + ' ' * 40 + text[k:]
        if hind_wing:
            k = text.index('\n', text.index('-- end of [1]', k)) + 1
            text = text[:k] + ('[2] = { ["unitId"] = 77, ["name"] = "HIND-2", ["type"] = "Mi-8MT", ["skill"] = "High", ["x"] = 110, ["y"] = 210, ["alt"] = 500, '
                               '["parking"] = 10, ["parking_id"] = "10", },\n') + text[k:]
    if sar:
        tail = '                        },\n                    },\n                },\n            },\n        },\n        ["red"] ='
        assert text.count(tail) == 1
        text = text.replace(tail, _on_deck(3, 50, 'SAR', TARAWA1, sar, 'Mi-8MT', sar_link, sar_extra, sar_skill) + '\n' + tail)
    add = ''
    if ships:
        add += _ships([TARAWA1, TARAWA2, STENNIS] + ([PERRY] if perry else []), 800)
    if jag:
        add += ' ["plane"] = { ["group"] = { %s }, },' % _on_deck(1, 60, 'JAG', TARAWA1, jag, 'AV8BNA', 'linkUnit')
    head = '["name"] = "USA",\n'
    assert text.count(head) == 1
    text = text.replace(head, head + add + '\n')
    if ships:
        old = '[1] = { ["id"] = 0, ["name"] = "Russia", },'
        assert text.count(old) == 1
        text = text.replace(old, '[1] = { ["id"] = 0, ["name"] = "Russia", %s },' % _ships([STENNIS_RED], 900))
    if turkey:      # clé [2], mais écrit avant USA dans le fichier
        old = '[1] =\n                {\n                    ["id"] = 2,\n'
        assert text.count(old) == 1
        text = text.replace(old, '[2] = { ["id"] = 3, ["name"] = "Turkey", },\n                ' + old)
    items['mission'] = text.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


# --- les paquets, comme le Flight Configurator les écrit ---
def wp(x, y, name, **kw):
    """Un point complet : un second passage du même paquet ne change alors rien."""
    return dict(pt(x, y, name), **dict({'ETA': 0, 'ETA_locked': False, 'speed_locked': True, 'formation_template': ''}, **kw))


ROUTE = {'1': wp(100, 200, 'DEP', alt=0, speed=60), '2': wp(9000, 9000, 'WP2'), '3': wp(12000, 9000, 'WP3', speed=45), '4': wp(150, 260, 'HOME')}


def ship_dep(typ='Stennis', back=True, start='parking', name=None):
    return {'start': start, 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': [],
            'ship': {'type': typ, 'name': name or typ, 'back': back}}


def flight(name, n=1, typ='Stennis', utype='Mi-24P', route=ROUTE, back=True, start='parking', coalition='blue', unames=None, dep=None):
    units = [{'name': (unames or [])[i] if unames else '%s-%d' % (name, i + 1), 'type': utype, 'callsign': 'Enfield1%d' % (i + 1), 'liveryId': 'standard', 'radios': None,
              'payload': {'chaff': 0, 'flare': 128, 'fuel': '1000', 'gun': 100, 'pylons': {}}, 'stand': None, 'AddPropAircraft': {}} for i in range(n)]
    f = {'groupName': name, 'coalition': coalition, 'groupFrequency': None, 'departure': dep or ship_dep(typ, back, start), 'units': units}
    if route is not None:
        f['route'] = {'points': route}
    return f


def package(*flights):
    return {'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-31T00:00:00.000Z', 'createdBy': 'test', 'theatre': 'Syria', 'flights': list(flights)}


# --- le navigateur ---
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def hq_frame(browser, width=1280, height=900, **kw):
    ctx = browser.new_context(viewport={'width': width, 'height': height}, locale='fr-FR', accept_downloads=True, **kw)
    pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto('file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html'), wait_until='commit')
    pg.wait_for_selector('#card-hq', state='visible', timeout=30000)
    pg.click('#card-hq')
    pg.wait_for_selector('#iframe-hq', timeout=20000)
    hq = pg.query_selector('#iframe-hq').content_frame()
    hq.wait_for_selector('#miz-file-input', state='attached', timeout=20000)
    return pg, hq


def open_miz(hq, tmp_path, tag, **kw):
    hq.evaluate("() => { if (_HQ_MIZ_CONTEXT) hqClearRun(true); setLang('fr'); }")
    attendre(hq, '!_HQ_MIZ_CONTEXT && _PK_LIST.length === 0 && CURRENT_LANG === "fr"', 'HQ sans mission, sans paquet, en français', lu='[!!_HQ_MIZ_CONTEXT, _PK_LIST.length, CURRENT_LANG]')
    miz = tmp_path / ('%s.miz' % tag)
    make_miz(miz, **kw)
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert', lu='[!!_HQ_MIZ_CONTEXT, !!HQ_SNAPSHOT, _mizLoading]')


def check_create(hq):
    """Coche « Créer ce vol » de tous les vols absents."""
    n = hq.evaluate("document.querySelectorAll('#pk-list input[data-pkc=create]').length")
    for i in range(n):
        hq.evaluate("i => document.querySelectorAll('#pk-list input[data-pkc=create]')[i].click()", i)
    attendre(hq, '_PK_LIST.every(p => p.flights.every(f => f.create !== false))', 'les cases Créer cochées')


def cards(hq):
    """{nom du vol : {lines: les lignes de sa carte, lists: [(sorte, libellé, texte choisi, [textes])], parts: les cases actives}}."""
    return hq.evaluate("""() => Object.fromEntries(Array.from(document.querySelectorAll('#pk-list .pk-flight')).map(c => [
        c.querySelector('.pk-flight-head').firstChild.textContent.trim(),
        { lines: Array.from(c.querySelectorAll('.pk-dep, .pk-stt, .pk-chint')).map(e => e.textContent),
          red: Array.from(c.querySelectorAll('.pk-stt.pk-why, .pk-chint.pk-why')).map(e => e.textContent),
          lists: Array.from(c.querySelectorAll('select[data-pkc=ship]')).map(s => [s.getAttribute('data-pkc'), s.closest('label').querySelector('span').textContent,
            s.options[s.selectedIndex].textContent, Array.from(s.options).map(o => o.textContent)]),
          parts: Array.from(c.querySelectorAll('input[data-part]')).filter(i => !i.disabled || i.checked).map(i => i.getAttribute('data-part')),
          create: !!c.querySelector('input[data-pkc=create]:not(:disabled)') }]))""")


def choose(hq, flight_name, kind, value, nth=0):
    """Choisit dans la n-ième liste `kind` (ship, country, side) du vol."""
    hq.evaluate("""([name, kind, value, nth]) => { const c = Array.from(document.querySelectorAll('#pk-list .pk-flight')).find(c => c.querySelector('.pk-flight-head').firstChild.textContent.trim() === name);
        const s = c.querySelectorAll('select[data-pkc=' + kind + ']')[nth]; s.value = String(value); s.dispatchEvent(new Event('change', { bubbles: true })); }""", [flight_name, kind, value, nth])


def all_groups(path):
    """Le texte de la mission sauvegardée et ses groupes avion et hélicoptère, par nom."""
    text = zipfile.ZipFile(path).read('mission').decode('utf-8')
    out = {}
    for side in parse_lua(text)['coalition'].values():
        for country in side.get('country', {}).values():
            for cat in ('helicopter', 'plane'):
                for g in country.get(cat, {}).get('group', {}).values():
                    out[g['name']] = g
    return text, out


def written(pg, hq, tmp_path, tag):
    save(pg, hq, tmp_path, tag)
    return all_groups(tmp_path / ('sortie_%s.miz' % tag))


def on_ship(p, ship, typ='TakeOffParking'):
    """Un point lié au navire : départ ou appontage."""
    assert (p['type'], p['helipadId'], p['linkUnit'], p['x'], p['y'], p['alt'], p['alt_type']) == (typ, ship, ship, FLEET[ship][3], FLEET[ship][4], 0, 'BARO'), p
    assert 'airdromeId' not in p, p


def units(g):
    return [g['units'][k] for k in sorted(g['units'])]


def stands(g):
    """Les places écrites : (parking, parking_id) par unité, None sans les deux clés."""
    out = []
    for u in units(g):
        assert ('parking' in u) == ('parking_id' in u), u
        out.append((u['parking'], u['parking_id']) if 'parking' in u else None)
    return out


def expected(hq, name):
    """La ligne des places prévues de la carte d'un vol."""
    lines = [l for l in cards(hq)[name]['lines'] if l.startswith(('Places prévues', 'Places : ', 'Expected spots', 'Spots: '))]
    assert len(lines) == 1, cards(hq)[name]
    return lines[0]


def group_text(text, name):
    """Le texte d'un groupe posé ici sur le pont (_on_deck : une seule ligne)."""
    found = [l for l in text.split('\n') if '["name"] = "%s", ' % name in l and '["units"]' in l]
    assert len(found) == 1, (name, len(found))
    return found[0]


# ================= le navire unique, l'écriture d'un vol créé =================
def test_one_ship_creates_the_flight_on_its_deck(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'a')
    old = flight('ANTON', 2)      # un paquet qui porte encore une place par unité : il s'ouvre sans message, la clé ne se garde pas
    for u in old['units']:
        u['spot'] = {'spot': 'H4', 'kind': 'helicopter', 'parking': 4}
    load_package(hq, tmp_path, 'p.json', package(old))
    assert hq.evaluate("_PK_LIST[0].flights[0].units.map(u => 'spot' in u)") == [False, False]
    check_create(hq)
    card = cards(hq)['ANTON']
    ship = FLEET[STENNIS]
    km = round(math.hypot(ship[3] - 100, ship[4] - 200) / 1000)
    assert card['lines'] == ['Départ (Flight Configurator) : CVN-74 John C. Stennis, sur le pont, à froid',
                             'Navire : « Stennis-1 », le seul CVN-74 John C. Stennis du camp bleu, à %d km du 1er point de la route' % km,
                             'Places prévues : ANTON-1 en H1, ANTON-2 en H2', 'Retour : appontage sur « Stennis-1 », au point 4'], card
    assert card['lists'] == [] and card['red'] == [] and 'route' in card['parts'], card       # le Stennis rouge, plus proche, n'est pas offert
    report = apply(hq)
    assert any(l.startswith('ok|') and 'ANTON' in l and 'créé — USA, sur le pont de « Stennis-1 », à froid, 2 unités · appontage au point 4' in l for l in report), report
    text, grp = written(pg, hq, tmp_path, 'a')
    g = grp['ANTON']
    pts = points(g)
    on_ship(pts[0], STENNIS)
    assert pts[0]['action'] == 'From Parking Area' and pts[0]['speed'] == 0 and (g['x'], g['y']) == (ship[3], ship[4])
    assert [q.get('name') for q in pts] == ['', 'WP2', 'WP3', 'HOME']                        # le point 1 du paquet disparaît, à toute distance
    on_ship(pts[3], STENNIS, 'Land')
    assert pts[3]['action'] == 'Landing' and pts[3]['speed'] == 45                            # la vitesse du point d'avant
    assert stands(g) == [None, None]                                                          # DCS choisit les places
    heading = math.atan2(9000 - ship[4], 9000 - ship[3])
    for u in units(g):
        assert (u['x'], u['y'], u['alt'], u['alt_type'], u['speed']) == (ship[3], ship[4], 0, 'BARO', 0), u
        assert abs(u['heading'] - heading) < 1e-9 and u['psi'] == -u['heading'], u
    # le départ d'un vol de la mission, dans la liste des vols
    tag = hq.evaluate("""() => Array.from(document.querySelectorAll('.snap-flight')).find(e => e.querySelector('.pk-chk').textContent.trim() === 'ANTON').querySelector('[data-depart]').textContent""")
    assert tag == 'Stennis-1, sur le pont, à froid', tag
    # le même paquet, une seconde fois : le vol existe, rien ne change
    before = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    load_package(hq, tmp_path, 'p.json', package(flight('ANTON', 2)))
    card = cards(hq)['ANTON']
    assert expected(hq, 'ANTON') == 'Places prévues : ANTON-1 en H1, ANTON-2 en H2' and card['lists'] == [], card      # ses propres appareils ne le décalent pas
    report = apply(hq)
    assert any('rien à écrire' in l.lower() or l.startswith('a|') for l in report) and not any(l.startswith(('ok|', 'w|')) for l in report), report
    assert hq.evaluate('_HQ_MIZ_CONTEXT.missionText') == before


def test_hot_start_in_english_and_no_route(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'h')
    hq.evaluate("setLang('en')")
    load_package(hq, tmp_path, 'p.json', package(flight('NOROUTE', route=None, start='parkingHot'), flight('ONE', route={'1': ROUTE['1']}),
                                                flight('AS-IS', back=False)))
    check_create(hq)
    c = cards(hq)
    assert c['NOROUTE']['lines'] == ['Start (Flight Configurator): CVN-74 John C. Stennis, on deck, engines running', 'Ship: “Stennis-1”, the only CVN-74 John C. Stennis of the blue side',
                                     'Expected spots: NOROUTE-1 on H1'], c['NOROUTE']
    assert [expected(hq, n) for n in ('ONE', 'AS-IS')] == ['Expected spots: ONE-1 on H2 · 1 aircraft starts from this ship before this flight',
                                                           'Expected spots: AS-IS-1 on H3 · 2 aircraft start from this ship before this flight'], c
    assert not any('Return' in l for n in c for l in c[n]['lines']), c
    report = apply(hq)
    assert any('created — USA, on the deck of “Stennis-1”, engines running, 1 unit' in l for l in report), report
    assert not any('deck landing' in l for l in report), report
    _, grp = written(pg, hq, tmp_path, 'h')
    p = points(grp['NOROUTE'])
    assert len(p) == 1 and p[0]['action'] == 'From Parking Area Hot'
    on_ship(p[0], STENNIS, 'TakeOffParkingHot')
    assert len(points(grp['ONE'])) == 1                                                       # un seul point dans le paquet : pas d'appontage
    assert [q['type'] for q in points(grp['AS-IS'])] == ['TakeOffParking', 'Turning Point', 'Turning Point', 'Turning Point']      # back faux : la route finit comme le paquet la porte
    assert stands(grp['NOROUTE']) == [None]


# ================= les places prévues : l'ordre de la mission écrite =================
AHEAD = ' appareils partent de ce navire avant ce vol'


@pytest.mark.parametrize('tag,kw', [('sans', {'sar': [None, None]}), ('nombre', {'sar': ['7', '3'], 'sar_link': 'linkUnit'}), ('texte', {'sar': ['"1"', '"2"']})])
def test_helicopters_already_aboard_push_the_flight_along(browser, tmp_path, tag, kw):
    """Deux hélicoptères à bord, avec ou sans numéro : le vol créé aura H3 et H4 ; leurs clés ne bougent pas."""
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, tag, **kw)
    before = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    load_package(hq, tmp_path, 'p.json', package(flight('BERTA', 2, typ='LHA_Tarawa')))
    check_create(hq)
    card = cards(hq)['BERTA']
    assert expected(hq, 'BERTA') == 'Places prévues : BERTA-1 en H3, BERTA-2 en H4 · 2' + AHEAD, card
    assert card['red'] == [] and [x[:2] for x in card['lists']] == [['ship', 'Navire de la mission (2 du même type)']], card
    assert [o.split(' ·')[0] for o in card['lists'][0][3]] == ['« Tarawa-1 »', '« Tarawa-2 »'], card       # le plus proche du 1er point de la route en tête
    choose(hq, 'BERTA', 'ship', TARAWA2)                                                                  # la ligne suit le navire choisi
    assert expected(hq, 'BERTA') == 'Places prévues : BERTA-1 en H1, BERTA-2 en H2', cards(hq)['BERTA']
    choose(hq, 'BERTA', 'ship', TARAWA1)
    assert expected(hq, 'BERTA').startswith('Places prévues : BERTA-1 en H3, '), cards(hq)['BERTA']
    report = apply(hq)
    assert any(l.startswith('ok|') and 'sur le pont de « Tarawa-1 », à froid, 2 unités' in l for l in report), report
    text, grp = written(pg, hq, tmp_path, tag)
    assert stands(grp['BERTA']) == [None, None]
    assert group_text(text, 'SAR') == group_text(before, 'SAR')                                          # les autres groupes, à l'octet


def test_a_plane_aboard_does_not_shift_a_helicopter(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'jag', jag=['"1"', None])
    load_package(hq, tmp_path, 'p.json', package(flight('BERTA', 2, typ='LHA_Tarawa'), flight('JETS', 1, typ='LHA_Tarawa', utype='AV8BNA')))
    check_create(hq)
    assert expected(hq, 'BERTA') == 'Places prévues : BERTA-1 en H1, BERTA-2 en H2', cards(hq)['BERTA']
    assert expected(hq, 'JETS') == 'Places prévues : JETS-1 en A3 · 2' + AHEAD, cards(hq)['JETS']


@pytest.mark.parametrize('tag,extra,ahead', [('retard', '["start_time"] = 600, ', False), ('tardif', '["lateActivation"] = true, ', False),
                                             ('aucun', '["start_time"] = 0, ["lateActivation"] = false, ', True)])
def test_a_delayed_or_late_group_goes_after_all_the_others(browser, tmp_path, tag, extra, ahead):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, tag, sar=[None], sar_extra=extra)
    load_package(hq, tmp_path, 'p.json', package(flight('BERTA', 1, typ='LHA_Tarawa')))
    check_create(hq)
    want = 'Places prévues : BERTA-1 en H2 · 1 appareil part de ce navire avant ce vol' if ahead else 'Places prévues : BERTA-1 en H1'
    assert expected(hq, 'BERTA') == want, cards(hq)['BERTA']


def test_the_order_of_the_file_with_two_packages_and_three_flights(browser, tmp_path):
    """HIND est avant SAR dans la mission : posé sur le navire, il passe devant lui. Les vols créés suivent, dans l'ordre de leur création. La ligne suit « Créer », la case Route et les paquets."""
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'o', hind=True, sar=['"1"'])
    before = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    first = package(flight('HIND', 1, typ='LHA_Tarawa', utype='Mi-8MT'))
    second = package(flight('BERTA', 1, typ='LHA_Tarawa'), flight('DORA', 1, typ='LHA_Tarawa'))
    load_package(hq, tmp_path, 'p1.json', first)
    load_package(hq, tmp_path, 'p2.json', second)
    check_create(hq)
    got = lambda: [expected(hq, n) for n in ('HIND', 'BERTA', 'DORA')]
    full = ['Places prévues : HIND-1 en H1', 'Places prévues : BERTA-1 en H3 · 2' + AHEAD, 'Places prévues : DORA-1 en H4 · 3' + AHEAD]
    assert got() == full, cards(hq)

    def box(name, sel):
        hq.evaluate("""([name, sel]) => Array.from(document.querySelectorAll('#pk-list .pk-flight')).find(c => c.querySelector('.pk-flight-head').firstChild.textContent.trim() === name).querySelector(sel).click()""", [name, sel])

    box('HIND', 'input[data-part=route]')                         # HIND garde son aérodrome
    assert [expected(hq, n) for n in ('BERTA', 'DORA')] == ['Places prévues : BERTA-1 en H2 · 1 appareil part de ce navire avant ce vol', 'Places prévues : DORA-1 en H3 · 2' + AHEAD], cards(hq)
    box('HIND', 'input[data-part=route]')
    assert got() == full, cards(hq)
    box('BERTA', 'input[data-pkc=create]')                        # BERTA n'est pas créé
    assert expected(hq, 'DORA') == 'Places prévues : DORA-1 en H3 · 2' + AHEAD, cards(hq)
    box('BERTA', 'input[data-pkc=create]')
    assert got() == full, cards(hq)
    hq.evaluate("document.querySelectorAll('#pk-list [data-pk-remove]')[0].click()")      # le paquet de HIND retiré
    assert [expected(hq, n) for n in ('BERTA', 'DORA')] == ['Places prévues : BERTA-1 en H2 · 1 appareil part de ce navire avant ce vol', 'Places prévues : DORA-1 en H3 · 2' + AHEAD], cards(hq)
    load_package(hq, tmp_path, 'p1.json', first)
    assert got() == full, cards(hq)
    report = apply(hq)
    assert not any(l.startswith('w|') for l in report), report
    text, grp = written(pg, hq, tmp_path, 'o')
    assert [stands(grp[n]) for n in ('HIND', 'BERTA', 'DORA')] == [[None]] * 3
    assert group_text(text, 'SAR') == group_text(before, 'SAR')
    for n in ('HIND', 'BERTA', 'DORA'):
        on_ship(points(grp[n])[0], TARAWA1)
    # les mêmes paquets, une seconde fois : la mission ne change plus, les places dites sont les mêmes
    saved = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    load_package(hq, tmp_path, 'p1.json', first)
    load_package(hq, tmp_path, 'p2.json', second)
    assert got() == full, cards(hq)
    report = apply(hq)
    assert not any(l.startswith(('ok|', 'w|')) for l in report) and hq.evaluate('_HQ_MIZ_CONTEXT.missionText') == saved, report


def test_a_flight_created_in_a_country_written_before_goes_first(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'y', sar=[None], turkey=True)
    load_package(hq, tmp_path, 'p.json', package(flight('ANTON', 1, typ='LHA_Tarawa'), flight('BERTA', 1, typ='LHA_Tarawa')))
    check_create(hq)
    usa = ['Places prévues : ANTON-1 en H2 · 1 appareil part de ce navire avant ce vol', 'Places prévues : BERTA-1 en H3 · 2' + AHEAD]
    assert [expected(hq, n) for n in ('ANTON', 'BERTA')] == usa, cards(hq)
    choose(hq, 'ANTON', 'country', 'Turkey')                      # la ligne suit le pays
    assert [expected(hq, n) for n in ('ANTON', 'BERTA')] == ['Places prévues : ANTON-1 en H1', 'Places prévues : BERTA-1 en H3 · 2' + AHEAD], cards(hq)
    report = apply(hq)
    assert any('créé — Turkey, sur le pont de « Tarawa-1 »' in l for l in report), report
    text, _ = written(pg, hq, tmp_path, 'y')
    assert text.index('"ANTON-1"') < text.index('"SAR-1"') < text.index('"BERTA-1"')


def test_a_flight_a_package_takes_off_the_deck_no_longer_counts(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'x', sar=[None], sar_skill='Client')
    air = flight('SAR', 1, utype='Mi-8MT', dep=departure(), route={'1': ROUTE['1'], '2': ROUTE['2']})
    air['units'][0]['stand'] = S26
    load_package(hq, tmp_path, 'p.json', package(flight('BERTA', 1, typ='LHA_Tarawa'), air))
    check_create(hq)
    assert expected(hq, 'BERTA') == 'Places prévues : BERTA-1 en H1', cards(hq)
    apply(hq)
    _, grp = written(pg, hq, tmp_path, 'x')
    assert 'helipadId' not in points(grp['SAR'])[0] and stands(grp['BERTA']) == [None] and units(grp['SAR'])[0]['parking_id'] == '26'


def test_every_aircraft_of_a_group_put_on_a_deck_loses_its_keys(browser, tmp_path):
    """Un groupe de la mission à deux appareils, un paquet qui n'en porte qu'un : aucun des deux ne garde de place."""
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'g', sar=['1', '2'], sar_skill='Client')
    load_package(hq, tmp_path, 'p.json', package(flight('SAR', 1, typ='LHA_Tarawa', utype='Mi-8MT')))
    assert expected(hq, 'SAR') == 'Places prévues : SAR-1 en H1', cards(hq)
    apply(hq)
    text, grp = written(pg, hq, tmp_path, 'g')
    strict_commas(text)
    assert stands(grp['SAR']) == [None, None]


@pytest.mark.parametrize('tag,kw,name,unit,spot', [
    ('ailier', {'sar': ['1', '2'], 'sar_skill': ['Client', 'High']}, 'SAR', 'SAR-1', 'H1'),            # l'ailier est de l'IA
    ('premier', {'sar': ['1', '2'], 'sar_skill': ['High', 'Client']}, 'SAR', 'SAR-2', 'H2'),           # le premier est de l'IA : le Client est le deuxième du pont
    ('aerodrome', {'hind': True, 'hind_wing': True}, 'HIND', 'HIND-1', 'H1')])                          # le groupe vient d'un aérodrome
def test_the_ai_aircraft_of_a_group_put_on_a_deck_lose_their_keys(browser, tmp_path, tag, kw, name, unit, spot):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, tag, **kw)
    _, old = all_groups(tmp_path / ('%s.miz' % tag))
    before = {u['name']: u for u in units(old[name])}
    assert len(before) == 2 and all('parking' in u and 'parking_id' in u for u in before.values()), before
    pack = package(flight(name, 1, typ='LHA_Tarawa', utype='Mi-8MT', unames=[unit]))
    pack['flights'][0]['units'][0]['payload'] = None                      # les unités posées ici sur le pont n'ont pas d'emport dans le .miz
    load_package(hq, tmp_path, 'p.json', pack)
    assert expected(hq, name) == 'Places prévues : %s en %s' % (unit, spot), cards(hq)
    report = apply(hq)
    assert any(l.startswith('ok|') for l in report) and not any(l.startswith('w|') for l in report), report
    text, grp = written(pg, hq, tmp_path, 'o' + tag)
    strict_commas(text)
    assert stands(grp[name]) == [None, None]
    for u in units(grp[name]):
        if before[u['name']]['skill'] == 'High':                          # l'IA : ses autres clés ne changent pas
            assert u == {k: v for k, v in before[u['name']].items() if k not in ('parking', 'parking_id')}, u
    saved = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    load_package(hq, tmp_path, 'p.json', pack)
    report = apply(hq)
    assert not any(l.startswith(('ok|', 'w|')) for l in report) and hq.evaluate('_HQ_MIZ_CONTEXT.missionText') == saved, report


def test_a_ship_without_a_plan_and_the_rules_of_the_deck(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'v', perry=True)
    load_package(hq, tmp_path, 'p.json', package(flight('ANTON', 1, typ='PERRY', utype='Mi-8MT'), flight('BERTA', 2, typ='PERRY', utype='Mi-8MT')))
    check_create(hq)
    assert [expected(hq, n) for n in ('ANTON', 'BERTA')] == ['Places : DCS choisit', 'Places : DCS choisit · 1 appareil part de ce navire avant ce vol'], cards(hq)
    seats = lambda ship, *types: hq.evaluate("""([ship, types]) => { const g = { units: types.map(t => ({ kind: t === 'AV8BNA' || t === 'F-16C_50' ? 'plane' : 'helicopter', type: t })) };
        return pkDeckSeats(ship, [g]).get(g).spots; }""", [ship, list(types)])
    assert seats('Essex', 'Mi-24P', 'Mi-8MT') == [None, 'H1']                                  # aucun Mi-24P : il ne compte pas
    assert seats('atconveyor', 'Mi-24P', 'Mi-24P', 'Mi-8MT') == ['H1', None, 'H2']             # un seul Mi-24P
    assert seats('hms_invincible', *['Mi-8MT'] * 8) == ['H%d' % i for i in range(1, 8)] + [None]
    assert seats('LHA_Tarawa', 'AV8BNA', 'F-16C_50', '', 'Mi-8MT', 'AV8BNA') == ['A1', None, None, 'H1', 'A2']      # un type que le pont ne prend pas, ou sans type


def move_parking_keys(path, where, trailing, one_line):
    """Donne à HIND-1 les clés parking et parking_id en tête de sa table (where='first') ou à la fin ('last'), avec ou sans virgule finale, sur une ligne ou une chacune."""
    src = zipfile.ZipFile(path)
    items = {n: src.read(n) for n in src.namelist()}
    src.close()
    text = items['mission'].decode('utf-8')
    name = text.index('["name"] = "HIND-1"')
    a = text.rfind('["unitId"]', 0, name)
    brace = text.rfind('}', 0, text.index('-- end of [1]', name))
    ind = ' ' * (a - text.rfind('\n', 0, a) - 1)
    keys = '["parking"] = 9,%s["parking_id"] = "9"%s' % (' ' if one_line else '\n' + ind, ',' if trailing else '')
    if where == 'first':
        text = text[:a] + keys + '\n' + ind + text[a:]
    else:
        line = text.rfind('\n', 0, brace) + 1
        text = text[:line] + ind + keys + '\n' + text[line:]
    items['mission'] = text.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


def strict_commas(text):
    """Le texte de la mission est du Lua bien ponctué : dans une table, chaque entrée est suivie d'une virgule ou de la fin de la table (parse_lua, lui, tolère une virgule absente)."""
    toks = [t for t in re.findall(r'--[^\n]*|"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|[A-Za-z_]\w*|[{}\[\]=,;]', text) if not t.startswith('--')]
    for i, t in enumerate(toks[:-1]):
        end_of_value = t == '}' or (t not in '{[]=,;' and toks[i - 1] == '=')
        if end_of_value and i + 1 < len(toks):
            assert toks[i + 1] in (',', ';', '}'), ' '.join(toks[max(0, i - 6):i + 6])


@pytest.mark.parametrize('where,trailing,one_line', [('first', True, False), ('first', True, True), ('last', True, False), ('last', True, True),
                                                     ('last', False, False), ('last', False, True)])
def test_dcs_chooses_removes_the_keys_wherever_they_are(browser, tmp_path, where, trailing, one_line):
    pg, hq = hq_frame(browser)
    hq.evaluate("() => { setLang('fr'); }")
    miz = tmp_path / 'k.miz'
    make_miz(miz)
    move_parking_keys(miz, where, trailing, one_line)
    before = zipfile.ZipFile(miz).read('mission').decode('utf-8')
    assert before.count('["parking"]') == 1 and before.count('["parking_id"]') == 1
    strict_commas(before)
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert', lu='[!!_HQ_MIZ_CONTEXT, !!HQ_SNAPSHOT, _mizLoading]')
    load_package(hq, tmp_path, 'p.json', package(flight('HIND', typ='LHA_Tarawa', utype='Mi-8MT')))
    assert expected(hq, 'HIND') == 'Places prévues : HIND-1 en H1'
    report = apply(hq)
    assert any(l.startswith('ok|') for l in report) and not any(l.startswith('w|') for l in report), report
    text, grp = written(pg, hq, tmp_path, 'k')
    strict_commas(text)
    u = units(grp['HIND'])[0]
    assert '"parking"' not in text and '"parking_id"' not in text and 'parking' not in u and 'parking_id' not in u, u
    assert u['alt_type'] == 'BARO' and u['name'] == 'HIND-1' and u['unitId'] == 1 and u['onboard_num'] == '011' and 'AddPropAircraft' in u, u


# ================= aucun navire du type demandé =================
def test_no_ship_then_another_one_chosen(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'n')
    start = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    pack = package(flight('EMIL', typ='Forrestal'), flight('XRAY', dep=ship_dep('NotInTable', name='Mystery ship')),
                   flight('JETS', typ='Forrestal', utype='F-16C_50'))
    load_package(hq, tmp_path, 'p.json', pack)
    check_create(hq)
    c = cards(hq)
    assert c['EMIL']['red'] == ['Aucun CV-59 Forrestal du camp bleu dans la mission.'], c
    assert c['EMIL']['parts'] == [] and c['EMIL']['create'] is True, c
    kind, label, chosen, options = c['EMIL']['lists'][0]
    assert (kind, label, chosen) == ('ship', 'Partir d’un autre navire', '— à choisir —'), c
    assert [o.split(' · ')[0] for o in options[1:]] == ['LHA-1 Tarawa « Tarawa-1 »', 'CVN-74 John C. Stennis « Stennis-1 »', 'LHA-1 Tarawa « Tarawa-2 »'], options      # jamais le navire rouge
    assert c['XRAY']['red'] == ['Aucun Mystery ship du camp bleu dans la mission.'], c
    assert c['JETS']['red'] == ['Aucun CV-59 Forrestal du camp bleu dans la mission.', 'Aucun autre navire du camp bleu ne prend ce vol.'] and c['JETS']['lists'] == [], c
    report = apply(hq)
    why = 'absent de la mission · aucun CV-59 Forrestal du camp bleu : vol non créé ; choisissez un autre navire, ou posez-en un dans la mission'
    assert any(l.startswith('a|') and 'EMIL' in l and why in l for l in report), report
    assert hq.evaluate('_HQ_MIZ_CONTEXT.missionText') == start
    # un autre navire : la place prévue sur celui-là
    choose(hq, 'EMIL', 'ship', STENNIS)
    card = cards(hq)['EMIL']
    assert card['red'] == ['Aucun CV-59 Forrestal du camp bleu dans la mission.'] and card['lists'][0][2].startswith('CVN-74 John C. Stennis « Stennis-1 » · à '), card
    assert len(card['lists']) == 1 and expected(hq, 'EMIL') == 'Places prévues : EMIL-1 en H1' and 'route' in card['parts'], card
    # le choix se garde
    hq.evaluate('pkRender()')
    assert cards(hq)['EMIL']['lists'][0][2].startswith('CVN-74'), cards(hq)['EMIL']
    apply(hq)
    _, grp = written(pg, hq, tmp_path, 'n')
    on_ship(points(grp['EMIL'])[0], STENNIS)
    assert stands(grp['EMIL']) == [None] and 'XRAY' not in grp and 'JETS' not in grp


def test_the_choice_drops_with_the_coalition_and_names_order_without_a_route(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'c')
    load_package(hq, tmp_path, 'p.json', package(flight('ANTON', typ='LHA_Tarawa', coalition=None, route=None)))
    check_create(hq)

    def side(value):
        hq.evaluate("""v => { const s = document.querySelector('#pk-list select[data-pkc=side]'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }""", value)

    side('blue')
    card = cards(hq)['ANTON']
    assert card['lists'][0][2:] == ['« Tarawa-1 »', ['« Tarawa-1 »', '« Tarawa-2 »']], card       # sans route : par nom
    choose(hq, 'ANTON', 'ship', TARAWA2)
    assert cards(hq)['ANTON']['lists'][0][2] == '« Tarawa-2 »', cards(hq)['ANTON']
    side('red')
    card = cards(hq)['ANTON']
    assert card['red'] == ['Aucun LHA-1 Tarawa du camp rouge dans la mission.'] and card['lists'][0][2] == '— à choisir —', card
    side('blue')
    assert cards(hq)['ANTON']['lists'][0][2] == '« Tarawa-1 »', cards(hq)['ANTON']                 # le choix est tombé avec la coalition


# ================= le vol déjà dans la mission =================
def test_existing_flight_to_a_ship_and_back_to_an_airfield(browser, tmp_path):
    pg, hq = hq_frame(browser)
    hind = lambda **kw: flight('HIND', typ='LHA_Tarawa', utype='Mi-8MT', **kw)
    open_miz(hq, tmp_path, 'e', hind=True)
    load_package(hq, tmp_path, 'p.json', package(hind()))
    card = cards(hq)['HIND']
    assert card['lines'][0] == 'Départ (Flight Configurator) : LHA-1 Tarawa, sur le pont, à froid' and card['lines'][-2:] == ['Places prévues : HIND-1 en H1', 'Retour : appontage sur « Tarawa-1 », au point 4'], card
    report = apply(hq)
    assert any(l.startswith('ok|') and 'départ « Tarawa-1 », à froid · appontage au point 4' in l for l in report), report
    assert not any(l.startswith('w|') for l in report), report
    text, grp = written(pg, hq, tmp_path, 'e')
    g = grp['HIND']
    pts = points(g)
    on_ship(pts[0], TARAWA1)
    assert pts[0]['name'] == 'MARQUE_P1' and pts[0]['speed'] == 0 and pts[0]['task']['id'] == 'ComboTask'      # les autres clés du point 1 restent
    on_ship(pts[3], TARAWA1, 'Land')
    u = units(g)[0]
    assert (u['x'], u['y'], u['alt'], u['alt_type'], u['speed']) == (1000, 2000, 0, 'BARO', 0) and (g['x'], g['y']) == (1000, 2000)
    ut = unit_text(text, 'HIND-1')
    assert '"parking"' not in ut and '"parking_id"' not in ut and ut.count('["onboard_num"]') == 1, ut      # sur un navire, les deux clés sortent de la table
    before = hq.evaluate('_HQ_MIZ_CONTEXT.missionText')
    load_package(hq, tmp_path, 'p.json', package(hind()))
    report = apply(hq)
    assert not any(l.startswith(('ok|', 'w|')) for l in report) and hq.evaluate('_HQ_MIZ_CONTEXT.missionText') == before, report
    # un paquet d'aérodrome sur le vol parti du navire : plus de lien au navire, la place de parking est écrite
    air = flight('HIND', utype='Mi-8MT', dep=departure(), route={'1': ROUTE['1'], '2': ROUTE['2']})
    air['units'][0]['stand'] = S26
    load_package(hq, tmp_path, 'q.json', package(air))
    report = apply(hq)
    assert any(l.startswith('ok|') and 'départ %s, places 26, à froid' % BASE_NAME in l for l in report), report
    _, grp = written(pg, hq, tmp_path, 'f')
    pts = points(grp['HIND'])
    assert pts[0]['airdromeId'] == BASE_ID and 'helipadId' not in pts[0] and 'linkUnit' not in pts[0] and not any(q['type'] == 'Land' for q in pts), pts
    assert units(grp['HIND'])[0]['parking_id'] == '26'


def test_existing_flight_keeps_the_mission_departure_without_a_ship(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'k', hind=True)
    load_package(hq, tmp_path, 'p.json', package(flight('HIND', typ='Forrestal', utype='Mi-8MT')))
    card = cards(hq)['HIND']
    assert card['red'] == ['Aucun CV-59 Forrestal du camp bleu dans la mission.'] and card['lists'][0][2] == '— à choisir —', card
    report = apply(hq)
    assert 'w|⚠ HIND : aucun CV-59 Forrestal du camp bleu dans la mission. Départ de la mission gardé (point 1 et places inchangés) ; choisissez un autre navire, ou posez-en un dans la mission.' in report, report
    _, grp = written(pg, hq, tmp_path, 'k')
    pts = points(grp['HIND'])
    assert pts[0]['airdromeId'] == 1 and pts[0]['name'] == 'MARQUE_P1' and pts[0]['x'] == 100 and 'helipadId' not in pts[0]
    assert [q.get('name') for q in pts[1:]] == ['WP2', 'WP3', 'HOME']                       # la route s'applique comme avant, sans appontage
    assert units(grp['HIND'])[0]['parking_id'] == '9'


def test_the_ship_the_flight_already_starts_from_comes_first(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'm', hind=True)
    pack = package(flight('HIND', typ='LHA_Tarawa', utype='Mi-8MT'))
    load_package(hq, tmp_path, 'p.json', pack)
    choose(hq, 'HIND', 'ship', TARAWA2)
    apply(hq)
    load_package(hq, tmp_path, 'p.json', pack)
    card = cards(hq)['HIND']
    assert card['lists'][0][2].startswith('« Tarawa-2 »') and card['lists'][0][3][0].startswith('« Tarawa-2 »') and 'Places prévues : HIND-1 en H1' in card['lines'], card


# ================= l'appontage =================
def test_the_four_cases_of_the_deck_landing(browser, tmp_path):
    pg, hq = hq_frame(browser)
    far = {'1': ROUTE['1'], '2': ROUTE['2'], '3': ROUTE['3']}
    edge = {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(3100, 200, 'EDGE')}                              # à 3 000 m du 1er point : au plus
    landed = {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(30000, 200, 'LAND', type='Land', action='Landing', helipadId=12, linkUnit=12)}
    airfield = {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(120, 200, 'FIELD', type='Land', action='Landing', airdromeId=1)}
    open_miz(hq, tmp_path, 'l')
    load_package(hq, tmp_path, 'p.json', package(flight('ADD', route=far), flight('EDGE', route=edge), flight('LANDED', route=landed), flight('FIELD', route=airfield)))
    check_create(hq)
    c = cards(hq)
    assert [c[n]['lines'][-1] for n in ('ADD', 'EDGE', 'LANDED', 'FIELD')] == [
        'Retour : appontage sur « Stennis-1 », au point 4', 'Retour : appontage sur « Stennis-1 », au point 3', 'Retour : appontage sur « Stennis-1 », au point 3',
        'Retour : la route finit déjà sur un aérodrome, elle est gardée'], c
    report = apply(hq)
    assert not any(l.startswith('w|') for l in report), report
    _, grp = written(pg, hq, tmp_path, 'l')
    add = points(grp['ADD'])
    assert [q['type'] for q in add] == ['TakeOffParking', 'Turning Point', 'Turning Point', 'Land'] and add[2]['name'] == 'WP3'
    on_ship(add[3], STENNIS, 'Land')
    assert add[3]['speed'] == 45
    for n, name in (('EDGE', 'EDGE'), ('LANDED', 'LAND')):
        p = points(grp[n])
        assert len(p) == 3 and p[2]['name'] == name, p
        on_ship(p[2], STENNIS, 'Land')
        assert p[2]['speed'] == 50 and p[2]['action'] == 'Landing', p
    f = points(grp['FIELD'])
    assert len(f) == 3 and f[2]['airdromeId'] == 1 and f[2]['x'] == 120 and 'helipadId' not in f[2], f


def test_the_deck_landing_of_a_flight_already_in_the_mission(browser, tmp_path):
    pg, hq = hq_frame(browser)
    routes = {
        'far': {'1': ROUTE['1'], '2': ROUTE['2'], '3': ROUTE['3']},
        'edge': {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(3100, 200, 'EDGE')},
        'landed': {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(30000, 200, 'LAND', type='Land', action='Landing', helipadId=12, linkUnit=12)},
        'airfield': {'1': ROUTE['1'], '2': ROUTE['2'], '3': wp(120, 200, 'FIELD', type='Land', action='Landing', airdromeId=1)},
        'single': {'1': ROUTE['1']},
    }
    got = {}
    for tag, route in routes.items():
        open_miz(hq, tmp_path, tag, hind=True)
        load_package(hq, tmp_path, 'p.json', package(flight('HIND', typ='LHA_Tarawa', utype='Mi-8MT', route=route)))
        back = [l for l in cards(hq)['HIND']['lines'] if l.startswith('Retour')]
        report = apply(hq)
        assert any(l.startswith('ok|') for l in report) and not any(l.startswith('w|') for l in report), (tag, report)
        _, grp = written(pg, hq, tmp_path, tag)
        p = points(grp['HIND'])
        on_ship(p[0], TARAWA1)
        got[tag] = (back, any('appontage au point' in l for l in report), p)

    back, said, p = got['far']                                     # l'appontage s'ajoute
    assert back == ['Retour : appontage sur « Tarawa-1 », au point 4'] and said, back
    assert [q['type'] for q in p] == ['TakeOffParking', 'Turning Point', 'Turning Point', 'Land'] and p[2]['name'] == 'WP3', p
    on_ship(p[3], TARAWA1, 'Land')
    assert p[3]['action'] == 'Landing' and p[3]['speed'] == 45, p[3]
    for tag, name in (('edge', 'EDGE'), ('landed', 'LAND')):        # le dernier point devient l'appontage
        back, said, p = got[tag]
        assert back == ['Retour : appontage sur « Tarawa-1 », au point 3'] and said and len(p) == 3 and p[2]['name'] == name, (tag, back, p)
        on_ship(p[2], TARAWA1, 'Land')
        assert p[2]['action'] == 'Landing' and p[2]['speed'] == 50, p[2]
    back, said, p = got['airfield']                                 # l'atterrissage sur un aérodrome est gardé
    assert back == ['Retour : la route finit déjà sur un aérodrome, elle est gardée'] and not said, back
    assert len(p) == 3 and p[2]['type'] == 'Land' and p[2]['airdromeId'] == 1 and p[2]['x'] == 120 and 'helipadId' not in p[2] and 'linkUnit' not in p[2], p
    back, said, p = got['single']                                   # un seul point : pas d'appontage
    assert back == [] and not said and len(p) == 1, (back, p)


# ================= un paquet sans navire =================
# L'empreinte de la mission que la base du lot (avant le départ d'un navire) écrit pour ce paquet, sur ce .miz : un paquet sans navire ne change pas d'un octet, même dans une mission qui a des navires.
# Elle se refait quand un lot change exprès ce qu'HQ écrit pour un vol créé ou pour un vol de la mission.
BASE_SHA = '0b4ae08133e91ee299b30e97f406f7dc09641e5262618d72de25c75bd9107f4b'


def plain_package():
    a = flight('NEUF', 2, utype='Mi-8MT', dep=departure(), route={'1': ROUTE['1'], '2': ROUTE['2'], '3': ROUTE['4']})
    b = flight('HIND', utype='Mi-8MT', dep=departure(), route={'1': ROUTE['1'], '2': ROUTE['3']})
    a['units'][0]['stand'] = S26
    return package(a, b)


def test_a_package_without_a_ship_writes_the_same_mission_as_before(browser, tmp_path):
    pg, hq = hq_frame(browser)
    open_miz(hq, tmp_path, 'z', hind=True)
    load_package(hq, tmp_path, 'p.json', plain_package())
    check_create(hq)
    apply(hq)
    text, _ = written(pg, hq, tmp_path, 'z')
    assert hashlib.sha256(text.encode('utf-8')).hexdigest() == BASE_SHA


# ================= la carte à 390 et 1 280 =================
BOXES = """() => { const out = [];
  document.querySelectorAll('#pk-list .pk-flight').forEach(card => { const c = card.getBoundingClientRect();
    card.querySelectorAll('.pk-dep, .pk-stl, .pk-chint, .pk-cfields, .pk-stl label, .pk-stl label > span, .pk-stl select, .pk-stl .tbm-trigger').forEach(e => {
      const r = e.getBoundingClientRect(); if (r.width && (r.left < c.left - 0.5 || r.right > c.right + 0.5 || e.scrollWidth > e.clientWidth + 1 && !e.matches('.tbm-trigger, select'))) out.push([e.className || e.tagName, r.left, r.right, c.right]); }); });
  const lists = Array.from(document.querySelectorAll('#pk-list label.pk-dksel')).map(l => {
    const s = l.querySelector('span').getBoundingClientRect(), f = Array.from(l.querySelectorAll('.tbm-trigger, select')).map(e => e.getBoundingClientRect()).find(r => r.width > 1 && r.height > 1);
    return { above: s.bottom <= f.top + 1, height: f.height, width: f.width }; });
  return { out, lists, page: document.documentElement.scrollWidth - document.documentElement.clientWidth }; }"""


@pytest.mark.parametrize('width,touch', [(390, True), (1280, False)])
def test_the_card_holds_in_its_width(browser, tmp_path, width, touch):
    pg, hq = hq_frame(browser, width=width, height=844, has_touch=touch, is_mobile=touch)
    open_miz(hq, tmp_path, 'w%d' % width, sar=['"1"'])
    load_package(hq, tmp_path, 'p.json', package(flight('ANTON', 4, typ='LHA_Tarawa'), flight('EMIL', typ='Forrestal')))
    check_create(hq)
    hq.evaluate("document.getElementById('btn-packages').click()")       # la fenêtre des paquets
    attendre(hq, "!document.getElementById('pk-modal').hidden && document.querySelectorAll('#pk-list label.pk-dksel').length >= 2", 'la fenêtre des paquets et les listes du départ')
    assert expected(hq, 'ANTON') == 'Places prévues : ANTON-1 en H2, ANTON-2 en H3, ANTON-3 en H4, ANTON-4 en H5 · 1 appareil part de ce navire avant ce vol'      # la ligne la plus longue
    for theme in hq.evaluate("() => [document.body.getAttribute('data-theme'), 'modern-nato']"):
        hq.evaluate("t => document.body.setAttribute('data-theme', t)", theme)
        got = hq.evaluate(BOXES)
        assert got['out'] == [] and got['page'] <= 0, (theme, got)
        assert len(got['lists']) >= 2 and all(x['width'] > 100 for x in got['lists']), (theme, got)
        if width < 720:
            assert all(x['above'] and x['height'] >= 44 for x in got['lists']), (theme, got)      # le libellé au-dessus de sa liste, 44 px au doigt
