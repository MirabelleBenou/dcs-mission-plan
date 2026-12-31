"""HQ montre, dans la liste des groupes, d'où chaque groupe part et comment (le premier point de sa route) : sur la place à froid ou moteurs en route, sur la piste, au sol, en vol ;
le nom est celui de l'aérodrome (sa table, à défaut « Aérodrome n »), du FARP ou du navire (le nom de son unité dans la mission, à défaut « FARP ou navire »). Le nom vient de la mission : du texte, jamais du HTML.
Le .miz est fabriqué (tests/miz_fixture.py, six groupes de plus) ; HQ s'ouvre par le shell, sans réseau ; un seul lancement du navigateur ; rien n'est écrit dans la mission (le bouton Sauvegarder reste éteint, le texte de la mission est celui d'ouverture)."""
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

FARP_NAME = 'FARP <b>LONDRES</b> ' + 'TRESLONGNOMSANSESPACE' * 4       # du HTML et un nom long
SHIP_NAME = 'TARAWA'
STATIC_OTHER_SIDE = 701       # un FARP du camp rouge : « tous camps »


def _pt(extra, typ):
    keys = ''.join('["%s"] = %s, ' % (k, v) for k, v in extra.items())
    return ('["route"] = { ["points"] = { [1] = { ["type"] = "%s", ["action"] = "From Parking Area", %s["x"] = 100, ["y"] = 200, ["alt"] = 0, ["alt_type"] = "BARO", ["speed"] = 0, '
            '["task"] = { ["id"] = "ComboTask", ["params"] = { ["tasks"] = {}, }, }, }, }, },' % (typ, keys))


def _group(gid, name, route):
    unit = miz_fixture._unit(gid * 10 + 1, name + '-1', 'Mi-8MT') + miz_fixture._unit(gid * 10 + 2, name + '-2', 'Mi-8MT')
    g = miz_fixture._group(gid, name, unit)
    start = g.index('["route"]')
    end = g.index('["units"]')
    return g[:start] + route + '\n                                ' + g[end:]


def make_miz(path):
    miz_fixture.make(str(path))
    src = zipfile.ZipFile(path)
    items = {n: src.read(n) for n in src.namelist()}
    src.close()
    text = items['mission'].decode('utf-8')
    tail = '                        },\n                    },\n                },\n            },\n        },\n        ["red"] ='
    assert text.count(tail) == 1
    groups = [
        (11, 'GCOLD', _pt({'airdromeId': 1}, 'TakeOffParking')),
        (12, 'GHOT', _pt({'airdromeId': 1}, 'TakeOffParkingHot')),
        (13, 'GRUNWAY', _pt({'airdromeId': 99999}, 'TakeOff')),
        (14, 'GGROUND', _pt({'linkUnit': STATIC_OTHER_SIDE}, 'TakeOffGround')),
        (15, 'GGROUNDHOT', _pt({}, 'TakeOffGroundHot')),
        (16, 'GSHIP', _pt({'linkUnit': 801}, 'TakeOffParking')),
        (17, 'GPAD', _pt({'helipadId': 999}, 'TakeOffParking')),
        (18, 'GAIR', _pt({}, 'Turning Point')),
        (19, 'GNOPOINT', '["route"] = { ["points"] = {}, },'),
    ]
    add = ''.join(_group(g, n, r) for g, n, r in groups)
    text = text.replace(tail, add + tail)
    # un FARP statique (camp rouge) et un navire, dans le pays rouge
    farp = ('{ ["id"] = 0, ["name"] = "Russia", ["static"] = { ["group"] = { [1] = { ["groupId"] = 700, ["name"] = "FARP G", ["units"] = { [1] = { ["unitId"] = %d, ["name"] = "%s", ["type"] = "FARP", }, }, }, }, },'
            ' ["ship"] = { ["group"] = { [1] = { ["groupId"] = 800, ["name"] = "NAVY", ["units"] = { [1] = { ["unitId"] = 801, ["name"] = "%s", ["type"] = "LHA_Tarawa", }, }, }, }, }, },' % (STATIC_OTHER_SIDE, FARP_NAME, SHIP_NAME))
    old = '[1] = { ["id"] = 0, ["name"] = "Russia", },'
    assert text.count(old) == 1
    text = text.replace(old, '[1] = ' + farp)
    items['mission'] = text.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)
    return text


def departs(hq):
    """{nom du groupe : (data-depart, texte de l'étiquette) ou None}."""
    return hq.evaluate("""() => Object.fromEntries(Array.from(document.querySelectorAll('.snap-flight')).map(el => {
        const t = el.querySelector('.snap-flight-tag[data-depart]');
        return [el.querySelector('.pk-chk').textContent.trim(), t ? [t.getAttribute('data-depart'), t.textContent] : null];
      }))""")


@needs_pw
def test_depart_de_chaque_groupe(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        try:
            ctx = br.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR', accept_downloads=True)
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
            hq.evaluate("() => setLang('fr')")
            miz = tmp_path / 'depart.miz'
            original = make_miz(miz)
            hq.set_input_files('#miz-file-input', str(miz))
            attendre(hq, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert', lu='[!!_HQ_MIZ_CONTEXT, !!HQ_SNAPSHOT, _mizLoading]')
            ad = hq.evaluate("() => DYN_AIRDROMES['Syria']['1']")
            assert ad, 'Syria 1 absent de la table des aérodromes'

            # 1 — les six départs, en français ; un aérodrome hors table, un FARP statique rouge et un navire, un helipadId inconnu
            d = departs(hq)
            assert d['GCOLD'] == ['cold', '%s, sur la place, à froid' % ad], d
            assert d['GHOT'] == ['hot', '%s, sur la place, moteurs en route' % ad], d
            assert d['GRUNWAY'] == ['runway', 'Aérodrome 99999, sur la piste'], d
            assert d['GGROUND'] == ['ground', '%s, au sol, à froid' % FARP_NAME], d       # le nom de la mission, tel quel (du texte, pas du HTML)
            assert d['GGROUNDHOT'] == ['groundHot', 'Au sol, moteurs en route'], d
            assert d['GAIR'] == ['air', 'En vol'] and d['HIND'] == ['air', 'En vol'] and d['CAESAR'] == ['air', 'En vol'], d
            assert d['GSHIP'] == ['cold', '%s, sur le pont, à froid' % SHIP_NAME], d       # un navire de la mission : « sur le pont »
            assert d['GPAD'] == ['cold', 'FARP ou navire, sur la place, à froid'], d
            assert d['GNOPOINT'] is None, d       # sans premier point : rien
            # l'étiquette vient après celle du nombre d'unités, même classe
            ordre = hq.evaluate("""() => Array.from(document.querySelectorAll('.snap-flight')[2].querySelectorAll('.snap-flight-header > .snap-flight-tag')).map(t => t.hasAttribute('data-depart') ? 'dep' : 'tag')""")
            assert ordre == ['tag', 'tag', 'tag', 'dep'], ordre
            # le nom piégé reste du texte
            assert hq.evaluate("() => document.querySelectorAll('.snap-flight-header b').length") == 0

            # 2 — en anglais
            hq.evaluate("() => setLang('en')")
            attendre(hq, 'CURRENT_LANG === "en"', 'HQ en anglais', lu='CURRENT_LANG')
            d = departs(hq)
            assert d['GCOLD'][1] == '%s, on the stand, cold' % ad and d['GHOT'][1] == '%s, on the stand, engines running' % ad, d
            assert d['GRUNWAY'][1] == 'Airfield 99999, on the runway', d
            assert d['GGROUND'][1] == '%s, on the ground, cold' % FARP_NAME and d['GGROUNDHOT'][1] == 'On the ground, engines running', d
            assert d['GAIR'][1] == 'In the air' and d['GPAD'][1] == 'FARP or ship, on the stand, cold', d

            # 3 — à 360 px : aucune étiquette hors de sa carte
            pg.set_viewport_size({'width': 360, 'height': 800})
            attendre(hq, 'window.innerWidth <= 360', 'le cadre à 360 px', lu='window.innerWidth')
            hors = hq.evaluate("""() => Array.from(document.querySelectorAll('.snap-flight')).flatMap(el => {
                const c = el.getBoundingClientRect();
                return Array.from(el.querySelectorAll('.snap-flight-tag')).filter(t => { const r = t.getBoundingClientRect(); return r.left < c.left - 0.5 || r.right > c.right + 0.5; })
                  .map(t => el.querySelector('.pk-chk').textContent.trim() + ' : ' + t.textContent);
              })""")
            assert hors == [], hors
            assert hq.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")

            # 4 — aucune écriture : rien à sauvegarder, et le texte de la mission ouverte est celui du .miz d'origine
            pg.set_viewport_size({'width': 1280, 'height': 900})
            assert hq.evaluate("() => [_HQ_DIRTY, document.getElementById('btn-save').disabled, _HQ_MIZ_CONTEXT.missionText]") == [0, True, original]
            assert errs == [], errs
        finally:
            br.close()
