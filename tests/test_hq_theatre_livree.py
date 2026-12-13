"""HQ : le théâtre est lu dans l'entrée « theatre » du .miz, sinon dans la clé « theatre » de la mission, sinon « Unknown » ; un paquet écrit la livrée
même sur une unité qui n'a pas de ligne livery_id (la clé est créée), et la remplace en place sinon. Le .miz est fabriqué (tests/miz_fixture.py) puis
modifié ici ; le paquet est écrit ici ; HQ s'ouvre par le shell ; le .miz sauvegardé est relu en texte."""
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROUTE = {'points': {'1': {'type': 'Turning Point', 'action': 'Turning Point', 'x': 100, 'y': 200, 'alt': 500, 'alt_type': 'BARO', 'speed': 50,
                           'task': {'id': 'ComboTask', 'params': {'tasks': {}}}}}}
DEPART = {'start': 'air', 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': []}
LOAD = {'chaff': 0, 'flare': 128, 'fuel': '1929', 'gun': 100, 'pylons': {}}
LIVERY = 'standard'


def package(livery=LIVERY):
    return {'format': 'dcs-flight-package-v2', 'createdAt': '2026-11-20T00:00:00.000Z', 'createdBy': 'test', 'theatre': 'Syria', 'missionDate': '1985-06-15',
            'flights': [{'groupName': 'HIND', 'coalition': 'blue', 'groupFrequency': None, 'route': ROUTE, 'departure': DEPART,
                         'units': [{'name': 'HIND-1', 'type': 'Mi-8MT', 'callsign': 'Enfield11', 'liveryId': livery, 'radios': None, 'payload': LOAD,
                                    'stand': None, 'AddPropAircraft': {}}]}]}


def make_miz(path, entry='Syria', key='Syria', strip_livery=False):
    """Le .miz de la fabrique, puis : l'entrée theatre (None = retirée), la clé theatre de la mission (None = retirée), la ligne livery_id de HIND-1 retirée."""
    miz_fixture.make(str(path))
    src = zipfile.ZipFile(path)
    items = {n: src.read(n) for n in src.namelist()}
    src.close()
    text = items['mission'].decode('utf-8')
    if key is None:
        text, n = re.subn(r'^[ \t]*\["theatre"\] = "Syria",\n', '', text, count=1, flags=re.M)
        assert n == 1
    elif key != 'Syria':
        assert text.count('["theatre"] = "Syria"') == 1
        text = text.replace('["theatre"] = "Syria"', '["theatre"] = "%s"' % key)
    if strip_livery:
        i = text.index('["name"] = "HIND-1"')
        j = text.rindex('["livery_id"]', 0, i) if text.rfind('["livery_id"]', 0, i) > text.rfind('["unitId"]', 0, i) else text.index('["livery_id"]', i)
        a = text.rindex('\n', 0, j) + 1
        b = text.index('\n', j) + 1
        text = text[:a] + text[b:]
    items['mission'] = text.encode('utf-8')
    if entry is None:
        del items['theatre']
    else:
        items['theatre'] = entry.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


def open_hq(p, tmp_path, **kw):
    shell = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
    br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
    ctx = br.new_context(viewport={'width': 1280, 'height': 800}, locale='en-US', accept_downloads=True)
    pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto(shell, wait_until='commit')
    pg.wait_for_selector('#card-hq', state='visible', timeout=20000)
    pg.click('#card-hq')
    pg.wait_for_selector('#iframe-hq', timeout=20000)
    hq = pg.query_selector('#iframe-hq').content_frame()
    hq.wait_for_selector('#miz-file-input', state='attached', timeout=20000)
    miz = tmp_path / 'essai.miz'
    make_miz(miz, **kw)
    hq.set_input_files('#miz-file-input', str(miz))
    hq.wait_for_function('typeof HQ_SNAPSHOT !== "undefined" && HQ_SNAPSHOT && HQ_SNAPSHOT.sourceMission', timeout=20000)
    return br, pg, hq


def theatre_of(hq):
    return hq.evaluate('[HQ_SNAPSHOT.sourceMission.theatre, _HQ_MIZ_CONTEXT.theatre]')


@needs_pw
@pytest.mark.parametrize('entry,key,expected', [
    (None, 'Syria', 'Syria'),          # sans l'entrée, la clé de la mission
    (None, None, 'Unknown'),           # ni l'une ni l'autre
    ('Syria', 'GermanyCW', 'Syria'),   # l'entrée prime
])
def test_theatre(tmp_path, entry, key, expected):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br, pg, hq = open_hq(p, tmp_path, entry=entry, key=key)
        try:
            assert theatre_of(hq) == [expected, expected]
        finally:
            br.close()


def apply_and_save(p, tmp_path, pkg_data, **kw):
    br, pg, hq = open_hq(p, tmp_path, **kw)
    try:
        pkg = tmp_path / 'paquet.json'
        pkg.write_text(json.dumps(pkg_data), encoding='utf-8')
        hq.set_input_files('#pk-file-input', str(pkg))
        hq.wait_for_function("(() => { const b = document.getElementById('pk-apply-btn'); return !!b && !b.disabled; })()", timeout=20000)
        hq.evaluate("document.getElementById('pk-apply-btn').click()")
        hq.wait_for_function("typeof _PK_REPORT !== 'undefined' && _PK_REPORT && !_PK_BUSY", timeout=30000)
        report = hq.evaluate('_PK_REPORT.lines.map(L => L.cls + "|" + L.text())')
        hq.evaluate("document.getElementById('btn-save').click()")
        hq.wait_for_function("!!document.getElementById('fn-go')", timeout=20000)
        out = tmp_path / 'sortie.miz'
        with pg.expect_download(timeout=20000) as dl:
            hq.evaluate("document.getElementById('fn-go').click()")
        dl.value.save_as(str(out))
        return out, report
    finally:
        br.close()


def unit_text(miz, name):
    text = zipfile.ZipFile(miz).read('mission').decode('utf-8')
    i = text.index('["name"] = "%s"' % name)
    k = text.rfind('["unitId"]', 0, i)
    nxt = text.find('["unitId"]', i)
    return text[min(k, i) if k >= 0 else i: nxt if nxt > 0 else len(text)], text


def unit_segment(miz, name):
    """Le texte de la table de l'unité `name` (de sa clé unitId à la suivante), lu dans le .miz."""
    text = zipfile.ZipFile(miz).read('mission').decode('utf-8')
    i = text.index('["name"] = "%s"' % name)
    k = max(text.rfind('["unitId"]', 0, i), text.rfind('["units"]', 0, i))
    nxt = text.find('["unitId"]', i)
    return text[k: nxt if nxt > 0 else len(text)]


@needs_pw
def test_livery_created_on_a_unit_without_one(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        out, report = apply_and_save(p, tmp_path, package(), strip_livery=True)
    assert re.search(r'\["livery_id"\] = "%s",' % LIVERY, unit_segment(out, 'HIND-1'))
    assert any(l.startswith('ok|') for l in report)
    assert not any(l.startswith('w|') for l in report), report       # aucun avertissement de livrée, ni d'autre
    assert not any(l.startswith('a|') for l in report), report       # et le vol n'est pas écarté ; la relecture a passé (sinon l'application échoue)


@needs_pw
def test_livery_replaced_in_place_on_a_unit_with_one(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        out, report = apply_and_save(p, tmp_path, package('Russian Air Force'))
    text = zipfile.ZipFile(out).read('mission').decode('utf-8')
    assert re.search(r'\["livery_id"\] = "Russian Air Force",', unit_segment(out, 'HIND-1'))
    assert text.count('["livery_id"]') == miz_fixture.MISSION.count('["livery_id"]')    # remplacée, pas ajoutée
    assert not any(l.startswith('w|') for l in report), report
