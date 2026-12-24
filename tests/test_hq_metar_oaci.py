"""La ligne METAR qu'HQ écrit commence par le code OACI de l'aérodrome d'où partent le plus de groupes joueurs ; sans code connu, ou sans aérodrome de départ, elle commence à la date : jamais de faux code.
La table des codes est airfield_icao.json, embarquée dans HQ. Le .miz est fabriqué comme dans test_hq_depart_groupe.py ; HQ s'ouvre par le shell, sans réseau ; un seul lancement du navigateur.
La ligne reprise ensuite par le Datacard Generator porte le code sur la carte."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
import miz_fixture  # noqa: E402
from banc_attente import attendre  # noqa: E402
from test_hq_depart_groupe import _group, _pt, make_miz  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# des aérodromes réels : théâtre, airdromeId (airdromes.json), code (airfield_icao.json) ou None
DAMASCUS = ('Syria', 7, 'OSDI')
BEIRUT = ('Syria', 6, 'OLBA')
ABU_AL_DUHUR = ('Syria', 1, None)
SOCHI = ('Caucasus', 18, 'URSS')

# la météo, la date et l'heure du .miz fabriqué (miz_fixture)
LIGNE = '150800Z 09006KT CAVOK 20/XX Q1013'


def parking(airfield):
    return _pt({'airdromeId': airfield[1]}, 'TakeOffParking')


FARP = _pt({'helipadId': 999}, 'TakeOffParking')
SHIP = _pt({'linkUnit': 801}, 'TakeOffParking')
GROUND = _pt({}, 'TakeOffGround')


def survol(airfield):
    """Un point de départ en vol qui porte l'airdromeId d'une place : il ne compte pas."""
    return _pt({'airdromeId': airfield[1]}, 'Turning Point')


def fabriquer(path, routes, theatre='Syria'):
    """Le .miz de miz_fixture (deux groupes en vol) et un groupe de plus par route, dans l'ordre."""
    miz_fixture.make(str(path))
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    text = items['mission'].decode('utf-8')
    tail = '                        },\n                    },\n                },\n            },\n        },\n        ["red"] ='
    assert text.count(tail) == 1
    text = text.replace(tail, ''.join(_group(11 + i, 'G%d' % i, r) for i, r in enumerate(routes)) + tail)
    if theatre != 'Syria':
        assert text.count('["theatre"] = "Syria"') == 1
        text = text.replace('["theatre"] = "Syria"', '["theatre"] = "%s"' % theatre)
    items['mission'] = text.encode('utf-8')
    items['theatre'] = theatre.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


def sans_aerodrome(path):
    """Le .miz de test_hq_depart_groupe (FARP, navire, sol, vol), ses deux airdromeId retirés."""
    make_miz(path)
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    text = items['mission'].decode('utf-8')
    for adid in (1, 99999):
        old = '["airdromeId"] = %d, ' % adid
        assert old in text
        text = text.replace(old, '')
    assert 'airdromeId' not in text
    items['mission'] = text.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


CAS = [
    # majorité pour une base codée : un seul départ à Beyrouth d'abord, deux à Damas ; FARP, navire, sol et survols de Beyrouth ne comptent pas
    ('majorite', 'Syria', [parking(BEIRUT), FARP, FARP, FARP, SHIP, GROUND, survol(BEIRUT), survol(BEIRUT), parking(DAMASCUS), _pt({'airdromeId': DAMASCUS[1]}, 'TakeOff')], DAMASCUS[2]),
    # égalité : l'aérodrome du premier groupe concerné (Damas), même si Beyrouth atteint deux le premier et porte le plus petit identifiant
    ('egalite', 'Syria', [FARP, parking(DAMASCUS), parking(BEIRUT), parking(BEIRUT), parking(DAMASCUS)], DAMASCUS[2]),
    # la base la plus fréquentée n'a pas de code : aucun code, pas celui de Damas
    ('sans_code', 'Syria', [parking(DAMASCUS), parking(ABU_AL_DUHUR), parking(ABU_AL_DUHUR)], None),
    ('caucase', 'Caucasus', [parking(SOCHI)], SOCHI[2]),
]


@needs_pw
def test_la_station_du_metar(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        contextes = []
        try:
            ctx = br.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR')
            contextes.append(ctx)
            pg = ctx.new_page()
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
            pg.goto('file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html'), wait_until='commit')
            pg.wait_for_selector('#card-hq', state='visible', timeout=20000)
            pg.click('#card-hq')
            pg.wait_for_selector('#iframe-hq', timeout=20000)
            hq = pg.query_selector('#iframe-hq').content_frame()
            hq.wait_for_selector('#miz-file-input', state='attached', timeout=20000)

            def ligne(nom, fabrique):
                miz = tmp_path / (nom + '.miz')
                fabrique(miz)
                hq.set_input_files('#miz-file-input', str(miz))
                attendre(hq, '!_mizLoading && !!HQ_SNAPSHOT && HQ_SNAPSHOT.sourceMission.filename === arg', 'le .miz %s ouvert' % nom, arg=miz.name,
                         lu='[_mizLoading, HQ_SNAPSHOT && HQ_SNAPSHOT.sourceMission.filename]')
                metar = hq.evaluate('() => HQ_SNAPSHOT.weather.metar')
                assert hq.evaluate("() => document.querySelector('.snap-metar').textContent") == metar
                return metar

            # aucune station : seulement FARP, navire, sol et vol
            metar = ligne('sans_station', sans_aerodrome)
            assert metar == LIGNE and metar.split(' ')[0] == '150800Z', metar

            for nom, theatre, routes, code in CAS:
                metar = ligne(nom, lambda path: fabriquer(path, routes, theatre))
                attendu = LIGNE if code is None else code + ' ' + LIGNE
                assert metar == attendu, (nom, metar)
                assert metar.split(' ')[0] == (code or '150800Z'), (nom, metar)

            # un théâtre ou un nom venu de la mission qui est une propriété héritée : aucun code
            assert hq.evaluate("() => ['constructor', '__proto__', 'toString'].flatMap(x => [hqStationIcao(x, ['Damascus']), hqStationIcao('Syria', [x])])") == [''] * 6

            # la ligne d'HQ, reprise au Datacard Generator : le code est sur la carte
            metar = ligne('reprise', lambda path: fabriquer(path, [parking(DAMASCUS)]))
            assert metar == 'OSDI ' + LIGNE
            snapshot = hq.evaluate("() => localStorage.getItem(KEY_SNAPSHOT)")          # ce que HQ laisse aux autres outils
            assert json.loads(snapshot)['weather']['metar'] == metar
            assert errs == [], errs
            dg_pg, dg = banc_outil.ouvrir(br, 'dg', 1280, 900, 'fl', contextes=contextes, graine={'mission_snapshot_v1': snapshot})
            attendre(dg, "!!document.getElementById('dg-ma-hq') && !document.getElementById('dg-ma-hq').disabled", 'la mission d’HQ reprenable', delai=30000)
            dg.evaluate("() => document.getElementById('dg-ma-hq').click()")
            assert dg.evaluate('() => curCard().weather.metar') == metar
            attendre(dg, "[...document.querySelectorAll('.dc-page .dc-metar')].some(e => e.textContent === arg)", 'la ligne sur la carte', arg=metar)
            assert dg_pg.errs == []
        finally:
            for c in contextes:
                c.close()
            br.close()
