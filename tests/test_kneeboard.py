"""Le kneeboard du paquet de vol (lot mp-kneeboard) : le Flight Configurator compose les pages de chaque groupe, HQ les écrit dans la mission.
Hors navigateur (node, sur les fonctions extraites des pages construites, et Python sur les fichiers) : le nom ASCII d'une page, HQ et les dossiers du kneeboard d'un .miz de tests/miz_fixture.py
(deux imports successifs, un second vol du même type, un fichier KNEEBOARD/IMAGES/autre.jpg).
Au navigateur (le shell construit, chromium ; aucun réseau : sous l'adresse publique, le banc sert un index dcs-fiches-v1 et ses pages), à 1 280 × 800 et 360 × 780 : le rendu hors de l'écran (outil
ouvert, caché, jamais ouvert), « Vers le kneeboard » du Datacard Generator et du Briefing Generator, le stockage (Exemple → Restaurer, rechargement et ménage, travail rouvert : lignes « absente »),
le PDF de trois pages et l'image paysage, les pages de Charts, le paquet .zip et le .json sans page, HQ, l'heure rouge d'une Datacard, l'empreinte d'une page du DG, la boîte et Groupes
(textes, 44 px, contraste dans les quatre thèmes). Les contrôles passent par le DOM et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import miz_fixture  # noqa: E402
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_rp_menaces import Bench, PT, png  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
FC = (ROOT / 'dist' / 'dcs_flight_configurator.html').read_text(encoding='utf-8')
HQ = (ROOT / 'dist' / 'dcs_hq.html').read_text(encoding='utf-8')
PDF3 = ROOT / 'tests' / 'fixtures' / 'trois.pdf'
SIZES = [(1280, 800), (360, 780)]
NOTOAST = '.toast, #toast, [class*="toast"] { display: none !important; }'
LAND = png(400, 200, lambda x, y: (200, 30, 30, 255))            # une image paysage, rouge
PORT = png(150, 212, lambda x, y: (30, 30, 200, 255))            # une image portrait, bleue
INDEX = {'format': 'dcs-fiches-v1', 'theatre': 'Syria', 'edition': 'AC-V1.9.0',
         'fiches': {'Akrotiri': {'pages': [{'titre': '10-9', 'fichier': 'akrotiri_10-9.png'}, {'titre': '10-9A', 'fichier': 'akrotiri_10-9a.png'}]},
                    'At Tanf': {'pages': [{'titre': 'page 17', 'fichier': 'h/at tanf.png', 'cadre': [0.1, 0.1, 0.5, 0.5]}]}}}


# ---------------------------------------------------------------------------------------------------- hors navigateur
def fn(src, name):
    i = src.index('function %s(' % name)
    j = src.index('{', i)
    depth, k = 0, j
    while True:
        c = src[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[i:k + 1]
        k += 1


def node(js):
    r = subprocess.run([NODE, '-e', js], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


NAMES = [('CAESAR', 1, 'Briefing STEPPE WIND — page 1', 'CAESAR_01_Briefing_STEPPE_WIND___page_1.jpg'),
         ('Élan 2', 12, 'Akrotiri — 10-9A', 'Elan_2_12_Akrotiri___10-9A.jpg'),
         ('A/B', 3, 'x' * 50, 'A_B_03_' + 'x' * 40 + '.jpg'),
         ('Ça', 1, 'Fiche « ü » ✈', 'Ca_01_Fiche___u____.jpg')]


@needs_node
def test_the_name_of_a_page_is_the_ascii_group_its_number_and_its_title():
    js = 'const KB_TITLE_MAX = 40;\n' + fn(FC, 'kbAscii') + '\n' + fn(FC, 'kbFileName') + '\n' + fn(HQ, 'pkKbAscii') + '\n'
    js += 'const cases = %s;\nprocess.stdout.write(JSON.stringify(cases.map(c => [kbFileName(c[0], c[1], c[2]), kbAscii(c[0]) === pkKbAscii(c[0])])));' % json.dumps(NAMES)
    out = node(js)
    assert [o[0] for o in out] == [c[3] for c in NAMES]
    assert all(o[1] for o in out)                                    # HQ lit le nom du groupe par la même règle


def fixture_files(tmp_path):
    """Les fichiers du .miz de miz_fixture (mixte : HIND et SAME sont deux groupes de Mi-8MT), plus un kneeboard déjà là : une image de la mission et une page de SAME."""
    miz = tmp_path / 'essai.miz'
    miz_fixture.make(str(miz), mixed=True)
    with zipfile.ZipFile(miz, 'a') as z:
        z.writestr('KNEEBOARD/IMAGES/autre.jpg', b'autre')
        z.writestr('KNEEBOARD/Mi-8MT/IMAGES/SAME_01_carte.jpg', b'same')
    return miz


@needs_node
def test_hq_replaces_only_the_pages_it_put_for_the_group(tmp_path):
    miz = fixture_files(tmp_path)
    with zipfile.ZipFile(miz) as z:
        files = {n: list(z.read(n)) for n in z.namelist() if n != 'mission'}
    first = {'HIND_01_a.jpg': [1], 'HIND_02_b.jpg': [2], 'HIND_03_c.jpg': [3]}
    second = {'HIND_01_d.jpg': [4], 'HIND_02_e.jpg': [5]}
    pages = lambda d: [{'file': k, 'title': k} for k in d]
    js = '\n'.join([fn(HQ, 'uiKeyOk'), fn(HQ, 'pkNameKey'), fn(HQ, 'pkKbAscii'), fn(HQ, 'pkKbRe'), fn(HQ, 'pkKbWrite'), fn(HQ, 'pkKbTypes')]) + '\n'
    js += '''const files = %s, first = %s, second = %s, p1 = %s, p2 = %s;
const r1 = pkKbWrite(files, ' HIND ', ['Mi-8MT'], p1, first);
const r2 = pkKbWrite(r1.files, 'HIND', ['Mi-8MT'], p2, second);
const miss = pkKbWrite(files, 'HIND', ['Mi-8MT'], [{ file: 'HIND_04_x.jpg' }], first);
const other = pkKbWrite(files, 'HIND', ['Mi-8MT'], [{ file: 'SAME_02_x.jpg' }], { 'SAME_02_x.jpg': [9] });
const two = pkKbWrite(files, 'HIND', pkKbTypes([{ type: 'Mi-8MT' }, { type: 'Mi-24P' }, { type: 'Mi-8MT' }]), p2, second);
const odd = pkKbWrite(files, 'HIND', ['Mi-8MT'], [{ file: 'HIND_01_a b.jpg' }], { 'HIND_01_a b.jpg': [7] });
const dA = 'KNEEBOARD/Mi-8MT/IMAGES/', fa = Object.assign({}, files, { [dA + 'A_01_x.jpg']: [1], [dA + 'A_01_02_y.jpg']: [2], [dA + 'A_01_03_z.jpg']: [3] });
const ra = pkKbWrite(fa, 'A', ['Mi-8MT'], [{ file: 'A_01_n.jpg' }], { 'A_01_n.jpg': [8] }, ['HIND', 'SAME', 'A', 'A_01']);
process.stdout.write(JSON.stringify({ r1: r1.files, n1: r1.n, t1: r1.types, r2: r2.files, miss: miss, other: other, two: Object.keys(two.files).sort(), files: files, odd: odd,
  ra: Object.keys(ra.files).filter(k => k.indexOf(dA + 'A_') === 0).sort() }));''' % (
        json.dumps(files), json.dumps(first), json.dumps(second), json.dumps(pages(first)), json.dumps(pages(second)))
    out = node(js)
    base = out['files']
    d = 'KNEEBOARD/Mi-8MT/IMAGES/'
    # premier import : les trois pages, sous le dossier du type ; rien d'autre ne change
    assert out['n1'] == 3 and out['t1'] == ['Mi-8MT']
    assert {k: v for k, v in out['r1'].items() if k not in base} == {d + 'HIND_01_a.jpg': [1], d + 'HIND_02_b.jpg': [2], d + 'HIND_03_c.jpg': [3]}
    assert all(out['r1'][k] == v for k, v in base.items())
    # second import : les pages de HIND sont remplacées (la troisième s'en va), celles de SAME (même type) et autre.jpg restent
    assert sorted(k for k in out['r2'] if k.startswith(d)) == [d + 'HIND_01_d.jpg', d + 'HIND_02_e.jpg', d + 'SAME_01_carte.jpg']
    assert out['r2'][d + 'HIND_01_d.jpg'] == [4] and out['r2'][d + 'SAME_01_carte.jpg'] == list(b'same') and out['r2']['KNEEBOARD/IMAGES/autre.jpg'] == list(b'autre')
    assert all(out['r2'][k] == v for k, v in base.items())
    # une page citée absente du paquet, ou qui n'est pas une page de ce groupe : rien n'est écrit
    assert out['miss'] == {'missing': 'HIND_04_x.jpg'} and out['other'] == {'missing': 'SAME_02_x.jpg'}
    # un nom de page hors de [A-Za-z0-9_.-] : une page absente
    assert out['odd'] == {'missing': 'HIND_01_a b.jpg'}
    # « A » et « A_01 » : importer A retire sa page, laisse celles de A_01
    assert out['ra'] == [d + 'A_01_02_y.jpg', d + 'A_01_03_z.jpg', d + 'A_01_n.jpg']
    # deux types dans le groupe : chacun reçoit les pages
    assert [k for k in out['two'] if k.startswith('KNEEBOARD/Mi-24P/')] == ['KNEEBOARD/Mi-24P/IMAGES/HIND_01_d.jpg', 'KNEEBOARD/Mi-24P/IMAGES/HIND_02_e.jpg']


def jpeg_size(b):
    """Largeur et hauteur d'un JPEG, lues dans son marqueur SOF."""
    assert b[:2] == b'\xff\xd8'
    i = 2
    while i < len(b):
        assert b[i] == 0xFF
        m, ln = b[i + 1], struct.unpack('>H', b[i + 2:i + 4])[0]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return w, h
        i += 2 + ln
    raise AssertionError('pas de SOF')


# ---------------------------------------------------------------------------------------------------- le navigateur
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


class KbBench(Bench):
    """Le banc du Route Planner, plus l'index des pages de Charts (dcs-fiches-v1) de Syria et ses pages ; fiches=False : l'index répond 503."""
    def __init__(self, fiches=True):
        super().__init__()
        self.fiches = fiches

    def handler(self, route):
        url = route.request.url
        if url.startswith(PT + 'fiches/'):
            self.log.append(url)
            cors = {'Access-Control-Allow-Origin': '*'}
            rest = url[len(PT + 'fiches/'):]
            if not self.fiches:
                return route.fulfill(status=503, headers=cors, body='')
            if rest == 'Syria/index.json':
                return route.fulfill(status=200, headers={**cors, 'Content-Type': 'application/json'}, body=json.dumps(INDEX))
            if rest.startswith('Syria/') and rest.endswith('.png'):
                return route.fulfill(status=200, headers={**cors, 'Content-Type': 'image/png'}, body=PORT if 'akrotiri' in rest else LAND)
            return route.fulfill(status=404, headers=cors, body='')
        return super().handler(route)


def open_shell(br, w, h, lang='fr', groups=('mc', 'fl'), bench=None):
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=w < 700, is_mobile=w < 700, accept_downloads=True)
    ctx.add_init_script("try{ if (!sessionStorage.getItem('kb-seeded')) { localStorage.setItem('lang_v1','%s'); sessionStorage.setItem('kb-seeded','1'); } }catch(e){}" % lang)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
    pg.bench = bench or KbBench()
    pg.route('**/*', pg.bench.handler)
    pg.goto('about:blank')
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in groups:
        exemple(pg, g)
    return pg


def open_tool(pg, tid):
    pg.evaluate('(t) => openModule(t)', tid)
    fr = attendre_outil(pg, tid, delai=30000)
    if tid == 'fc':
        attendre(fr, "typeof KB === 'object' && !!document.getElementById('col-kb')", 'le Flight Configurator prêt')
    return fr


def fc_again(pg, gesture):
    """Un geste du shell qui refait le cadre du Flight Configurator (Exemple, Restaurer) : le cadre neuf, chargé"""
    pg.evaluate('() => { window.__kbOld = iframes.fc; }')
    gesture()
    attendre(pg, "!!iframes.fc && iframes.fc !== window.__kbOld && iframes.fc.mpState === 'ready'", 'le Flight Configurator refait', delai=30000)
    fc = attendre_outil(pg, 'fc', delai=30000)
    attendre(fc, "typeof KB === 'object' && !!document.getElementById('col-kb')", 'le Flight Configurator prêt')
    return fc


def rows(fc):
    return fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-row')).map(r => [r.querySelector('.kb-t').textContent, r.querySelector('.kb-s').textContent, r.querySelector('.kb-s').classList.contains('warn'), !!r.querySelector('.kb-th img')])")


def add_files(fc, files, n):
    fc.set_input_files('#fc-in-kb', files=files)
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === arg", '%d lignes dans la boîte' % n, arg=n, lu="document.querySelectorAll('#blk-kb .kb-row').length", delai=30000)


IDB_KEYS = """() => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
  rq.onupgradeneeded = () => { rq.result.createObjectStore('pages', { keyPath: 'id' }); };
  rq.onsuccess = () => { const db = rq.result, k = db.transaction('pages').objectStore('pages').getAllKeys(); k.onsuccess = () => { db.close(); res(k.result.slice().sort()); }; }; })"""
IDB_IMG = """(id) => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
  rq.onsuccess = () => { const db = rq.result, g = db.transaction('pages').objectStore('pages').get(id);
    g.onsuccess = async () => { db.close(); const v = g.result; if (!v) { res(null); return; }
      const bm = await createImageBitmap(v.jpeg), c = new OffscreenCanvas(bm.width, bm.height), x = c.getContext('2d'); x.drawImage(bm, 0, 0);
      const px = (a, b) => Array.from(x.getImageData(a, b, 1, 1).data.slice(0, 3));
      res({ w: bm.width, h: bm.height, type: v.jpeg.type, title: v.title, corner: px(4, 4), top: px(707, 30), center: px(707, 1000), bottom: px(707, 1970) }); }; }; })"""
# une image rendue (Blob PNG ou JPEG) : sa taille et l'empreinte de ses pixels
SHAPES = """async (blobs) => { const out = []; for (const b of blobs) { const bm = await createImageBitmap(b); out.push([bm.width, bm.height]); } return out; }"""


def shell_render(pg, tid, req):
    """MP_KB_TOOL du shell : la réponse, les images en [largeur, hauteur]"""
    return pg.evaluate("""async ([t, req]) => { const r = await MP_KB_TOOL(t, req); if (!r || !r.pngs) return r;
      const s = []; for (const b of r.pngs) { if (!b) { s.push(null); continue; } const bm = await createImageBitmap(b); s.push([bm.width, bm.height]); }
      return Object.assign({}, r, { pngs: s }); }""", [tid, req])


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_the_shell_renders_the_bg_and_dg_pages_off_screen_never_opened_hidden_or_open(browser, w, h):
    pg = open_shell(browser, w, h)
    open_tool(pg, 'fc')
    before = pg.evaluate('() => Object.keys(iframes).sort()')
    # jamais ouverts : chargés hors de l'écran, puis retirés
    bg = shell_render(pg, 'bg', {'op': 'render', 'pages': [1, 2, 9]})
    assert bg['n'] >= 2 and bg['pngs'][:2] == [[2000, 2828], [2000, 2828]] and bg['pngs'][2] is None       # une page au-delà du nombre : null
    lst = shell_render(pg, 'dg', {'op': 'list'})
    card = [c for c in lst['cards'] if c['cs'] == 'CAESAR'][0]
    assert card['n'] == 2 and card['gsId'] != '' and card['ref'] == card['gsId']
    dg = shell_render(pg, 'dg', {'op': 'render', 'items': [{'card': card['ref'], 'cs': 'CAESAR', 'page': 1}, {'card': card['ref'], 'cs': 'CAESAR', 'page': 2},
                                                             {'card': card['ref'], 'cs': 'CAESAR', 'page': 3}, {'card': card['ref'], 'cs': 'AUTRE', 'page': 1}]})
    assert dg['pngs'] == [[2000, 2828], [2000, 2828], None, None] and dg['res'] == [None, None, 'page', 'card']
    assert pg.evaluate('() => [Object.keys(iframes).sort(), activeModule, document.querySelectorAll("iframe[id^=kb-]").length]') == [before, 'fc', 0]
    # ouverts puis cachés : posés hors de l'écran le temps du rendu, puis remis
    for t in ('bg', 'dg'):
        open_tool(pg, t)
    open_tool(pg, 'fc')
    st = pg.evaluate("() => [iframes.bg.getAttribute('style'), iframes.dg.getAttribute('style')]")
    assert shell_render(pg, 'bg', {'op': 'render', 'pages': [1]})['pngs'] == [[2000, 2828]]
    assert shell_render(pg, 'dg', {'op': 'render', 'items': [{'card': card['ref'], 'cs': 'CAESAR', 'page': 2}]})['pngs'] == [[2000, 2828]]
    assert pg.evaluate("() => [iframes.bg.getAttribute('style'), iframes.dg.getAttribute('style'), activeModule]") == st + ['fc']
    # retour à l'accueil (#module-view caché) : un cadre à part, l'outil caché n'est pas touché
    pg.evaluate('() => goHub()')
    assert shell_render(pg, 'bg', {'op': 'render', 'pages': [1]})['pngs'] == [[2000, 2828]]
    assert pg.evaluate("() => [iframes.bg.getAttribute('style'), activeModule, document.querySelectorAll('iframe[id^=kb-]').length]") == [st[0], None, 0]
    # ouvert et affiché : rendu sur place
    open_tool(pg, 'dg')
    assert shell_render(pg, 'dg', {'op': 'render', 'items': [{'card': card['ref'], 'cs': 'CAESAR', 'page': 1}]})['pngs'] == [[2000, 2828]]
    assert pg.evaluate("() => [activeModule, iframes.dg.style.display]") == ['dg', 'block']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_send_to_the_kneeboard_from_the_datacard_generator_and_without_a_group_from_the_briefing_generator(browser, w, h):
    pg = open_shell(browser, w, h)
    dg = open_tool(pg, 'dg')
    attendre(dg, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout", "l'aperçu mesuré", delai=30000)
    dg.evaluate('() => openExportModal()')
    attendre(dg, "!document.getElementById('export-modal').hidden", "la fenêtre d'export")
    assert dg.evaluate("() => ['pdf', 'png', 'kb'].map(v => document.getElementById('export-fmt-' + v).textContent)") == ['PDF', 'PNG · 2 000 × 2 828', 'Kneeboard']
    assert dg.evaluate("() => { document.getElementById('export-fmt-png').click(); return document.getElementById('export-fmt-note').textContent; }") == 'Impression haute définition · 2 000 × 2 828, A4'
    dg.locator('#export-fmt-kb').click()
    n = dg.evaluate('() => allExportPages().length')
    assert dg.evaluate("() => [document.getElementById('export-fmt-note').textContent, document.getElementById('export-fname-field').hidden, document.getElementById('export-png-go').textContent]") == \
        ['Page de kneeboard · JPEG 1 414 × 2 000, envoyée au Flight Configurator, dans le groupe choisi', True, 'Envoyer (%d)' % n]
    dg.locator('#export-png-go').click()
    attendre(dg, "document.getElementById('export-modal').hidden && /envoyées au kneeboard de CAESAR/.test(document.getElementById('toast').textContent)", 'le toast de l\'envoi',
             lu="document.getElementById('toast').textContent", delai=30000)
    assert dg.evaluate("() => document.getElementById('toast').textContent").startswith('%d pages envoyées au kneeboard de CAESAR' % n)
    # le Flight Configurator, chargé caché, a pris les pages en mémoire, dans le groupe choisi
    assert pg.evaluate("() => [activeModule, !!iframes.fc, iframes.fc.style.display]") == ['dg', True, 'none']
    fc = open_tool(pg, 'fc')
    r = rows(fc)
    assert len(r) == n and all(x[1] == 'Envoyée du Datacard Generator · perdue au rechargement' and x[2] and x[3] for x in r)
    assert r[0][0].startswith('CAESAR — page 1/')
    # le Briefing Generator, sans groupe au Flight Configurator : rien n'est envoyé
    pg2 = open_shell(browser, w, h, groups=('mc',))
    bgf = open_tool(pg2, 'bg')
    bgf.evaluate('() => openExportModal()')
    bgf.locator('#export-fmt-kb').click()
    assert bgf.evaluate("() => document.getElementById('export-png-go').textContent").startswith('Envoyer')
    bgf.locator('#export-png-go').click()
    attendre(bgf, "/Créez d’abord un groupe dans le Flight Configurator/.test(document.getElementById('toast').textContent)", 'le toast sans groupe', lu="document.getElementById('toast').textContent", delai=30000)
    fc2 = pg2.query_selector('#iframe-fc').content_frame()
    assert fc2.evaluate('() => S.flights.length') == 0 and pg2.evaluate('() => activeModule') == 'bg'
    assert pg.errs == [] and pg2.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_storage_example_restore_reload_cleanup_and_a_reopened_work(browser, w, h):
    pg = open_shell(browser, w, h)
    fc = open_tool(pg, 'fc')
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}], 1)
    ids = fc.evaluate('() => kbLines(S.flights[S.sel.f]).map(l => l.id)')
    assert fc.evaluate(IDB_KEYS) == ids and rows(fc)[0][:3] == ['paysage.png', 'Image · gardée dans ce navigateur', False]
    attendre(fc, "JSON.parse(localStorage.getItem('flight_set_v1')).flights.some(f => Array.isArray(f.kneeboard) && f.kneeboard.length === 1)", 'la ligne dans la fiche partagée')
    work = pg.evaluate('() => suiteWorkText()')
    assert '"kneeboard' in json.loads(work)['keys']['flight_set_v1'] and 'jpeg' not in work           # la ligne est dans le fichier de travail, l'image non
    # Exemple, puis Restaurer : toutes les pages, aucune image effacée entre-temps (le toast de l'exemple d'ouverture est passé : « Restaurer » photographie l'état d'avant ce geste-ci)
    pg.evaluate("() => document.getElementById('toast').classList.remove('show')")
    fc = fc_again(pg, lambda: exemple(pg, 'fl'))
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 0", "l'exemple, sans page")
    assert fc.evaluate(IDB_KEYS) == ids
    fc = fc_again(pg, lambda: pg.evaluate("() => new Promise(r => { const t = () => { const b = document.querySelector('#toast button'); if (b) { b.click(); r(); } else setTimeout(t, 50); }; t(); })"))
    attendre(fc, "typeof KB === 'object' && document.querySelectorAll('#blk-kb .kb-row .kb-th img').length === 1", 'Restaurer : la page et son image', delai=30000)
    assert rows(fc)[0][:3] == ['paysage.png', 'Image · gardée dans ce navigateur', False]
    # Exemple sans Restaurer, puis rechargement : le ménage efface l'image qu'aucune ligne ne cite
    exemple(pg, 'fl')
    pg.reload(wait_until='commit')
    attendre_shell(pg, 60000)
    assert pg.evaluate('() => SUITE.kbClean') == 1
    assert pg.evaluate(IDB_KEYS) == []
    # le travail rouvert : sa ligne est « absente de ce navigateur », une page de plus, l'export part sans elle et le dit
    pg.evaluate('(w) => MP_WORK_OPEN_TEXT(w, "travail.json")', work)
    fc = open_tool(pg, 'fc')
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-s.warn').length === 1", 'la ligne absente')
    assert rows(fc)[0][:4] == ['paysage.png', 'Image · absente de ce navigateur', True, False]
    add_files(fc, [{'name': 'portrait.png', 'mimeType': 'image/png', 'buffer': PORT}], 2)
    bar = fc.evaluate("() => document.getElementById('fc-status').textContent")
    assert bar.startswith('Prêt à exporter : paquet_CAESAR_') and bar.endswith('.zip — 2 pages de kneeboard (1 absente, exportée sans elle)'), bar
    fc.locator('#btn-export').click()
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    assert fc.evaluate("() => document.getElementById('fn-ext').textContent") == '.zip'
    with pg.expect_download(timeout=60000) as dl:
        fc.locator('#fn-go').click()
    path = dl.value.path()
    assert dl.value.suggested_filename.endswith('.zip')
    z = zipfile.ZipFile(path)
    pk = json.loads(z.read('package.json'))
    kb = pk['flights'][0]['kneeboard']
    assert [k['title'] for k in kb] == ['portrait.png'] and kb[0]['file'] == 'CAESAR_01_portrait_png.jpg' and sorted(z.namelist()) == ['kneeboard/CAESAR_01_portrait_png.jpg', 'package.json']
    attendre(fc, "/exporté.*\\(1 absente, exportée sans elle\\)/.test(document.getElementById('toast').textContent)", 'le toast dit la page absente', lu="document.getElementById('toast').textContent")
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_a_three_page_pdf_a_landscape_image_and_an_unreadable_file(browser, w, h):
    pg = open_shell(browser, w, h)
    fc = open_tool(pg, 'fc')
    add_files(fc, str(PDF3), 3)
    assert [r[:3] for r in rows(fc)] == [['trois.pdf — page %d sur 3' % i, 'PDF, mis en image · gardé dans ce navigateur', False] for i in (1, 2, 3)]
    ids = fc.evaluate('() => kbLines(S.flights[S.sel.f]).map(l => l.id)')
    for i in ids:
        im = fc.evaluate(IDB_IMG, i)
        assert (im['w'], im['h'], im['type']) == (1414, 2000, 'image/jpeg')
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}], 4)
    im = fc.evaluate(IDB_IMG, fc.evaluate('() => kbLines(S.flights[S.sel.f])[3].id'))
    assert (im['w'], im['h']) == (1414, 2000)
    white = lambda p: all(c >= 245 for c in p)
    red = lambda p: p[0] > 150 and p[1] < 80 and p[2] < 80
    assert white(im['corner']) and white(im['top']) and white(im['bottom']) and red(im['center'])          # tenue dans le format, centrée, sur fond blanc
    fc.set_input_files('#fc-in-kb', files=[{'name': 'notes.txt', 'mimeType': 'text/plain', 'buffer': b'pas une image'}])
    attendre(fc, "/notes\\.txt ne se lit pas : ni une image ni un PDF lisible\\./.test(document.getElementById('toast').textContent)", 'la phrase du fichier illisible', lu="document.getElementById('toast').textContent", delai=30000)
    assert len(rows(fc)) == 4
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_charts_pages_from_the_host_with_a_search_and_a_failure_not_retained(browser, w, h):
    bench = KbBench(fiches=False)
    pg = open_shell(browser, w, h, bench=bench)
    fc = open_tool(pg, 'fc')
    fc.locator('[data-act="kb-ac"]').click()
    attendre(fc, "!!document.querySelector('#kb-body .kb-acerr')", "l'échec dit dans la fenêtre")
    assert fc.evaluate("() => [document.getElementById('kb-title').textContent, document.querySelector('#kb-body .kb-acerr').textContent, document.getElementById('kb-go').disabled]") == \
        ['Pages de DCS Airfield Charts', 'Les pages de Charts ne se lisent pas (hôte injoignable ou index illisible).', True]
    fc.locator('#kb-cancel').click()
    bench.fiches = True
    fc.locator('[data-act="kb-ac"]').click()                                      # l'échec n'est pas retenu : l'index est relu
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-achead').textContent") == 'Syrie · édition AC-V1.9.0, servie par l’hôte de la suite'
    assert fc.evaluate("() => document.getElementById('kb-q').placeholder") == 'Nom ou indicatif OACI'
    fc.locator('#kb-q').fill('lcra')                                               # l'indicatif OACI, sans tenir compte de la casse
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'Akrotiri trouvé par son OACI')
    fc.locator('#kb-q').fill('TANF')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1 && /At Tanf/.test(document.querySelector('#kb-body .kb-acf').textContent)", 'At Tanf trouvé')
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-ack').textContent") == 'hélistation · page 17'
    fc.locator('#kb-q').fill('akr')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1 && /Akrotiri/.test(document.querySelector('#kb-body .kb-acf').textContent)", 'Akrotiri trouvé')
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-ack').textContent") == 'aérodrome · 10-9, 10-9A'
    fc.locator('#kb-body .kb-acf').click()
    attendre(fc, "document.querySelectorAll('#kb-body [data-kbap]').length === 2", 'les pages du terrain')
    assert fc.evaluate("() => [Array.from(document.querySelectorAll('#kb-body [data-kbap]')).map(c => c.checked), document.getElementById('kb-go').textContent]") == [[True, True], 'Ajouter 2 pages']
    assert fc.evaluate("() => { const r = document.querySelector('#kb-body .kb-acpp').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }") == [84, 119]
    for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):            # le contraste de la fenêtre, dans les quatre thèmes
        fc.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        for sel in ('#kb-body .kb-achead', '#kb-body .kb-acn', '#kb-body .kb-ack', '#kb-body .kb-acpc', '#kb-body .kb-acpp', '#kb-body .ui-lbl', '#kb-title'):
            cs = fc.evaluate(CONTRAST, sel)
            assert cs and min(cs) >= 4.5, (th, sel, cs)
    fc.evaluate('() => document.body.setAttribute("data-theme", "cw-nato")')
    fc.locator('#kb-body [data-kbap="1"]').uncheck()
    assert fc.evaluate("() => document.getElementById('kb-go').textContent") == 'Ajouter 1 page'
    fc.locator('#kb-body [data-kbap="0"]').uncheck()
    assert fc.evaluate("() => document.getElementById('kb-go').disabled") is True
    fc.locator('#kb-body [data-kbap="0"]').check()
    fc.locator('#kb-body [data-kbap="1"]').check()
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acpp img.kb-acok').length === 2", 'les deux vignettes chargées')
    seen = len([u for u in bench.log if '/fiches/' in u])           # les index et les vignettes du terrain choisi
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 2", 'deux pages de Charts', delai=30000)
    assert [r[:3] for r in rows(fc)] == [['Akrotiri — 10-9', 'DCS Airfield Charts · gardé dans ce navigateur', False], ['Akrotiri — 10-9A', 'DCS Airfield Charts · gardé dans ce navigateur', False]]
    lines = fc.evaluate('() => kbLines(S.flights[S.sel.f])')
    assert [(l['src'], l['theatre'], l['edition'], l['fiche'], l['fichier']) for l in lines] == [('ac', 'Syria', 'AC-V1.9.0', 'Akrotiri', 'akrotiri_10-9.png'), ('ac', 'Syria', 'AC-V1.9.0', 'Akrotiri', 'akrotiri_10-9a.png')]
    got = [u for u in bench.log if '/fiches/' in u]
    pages = [PT + 'fiches/Syria/akrotiri_10-9.png', PT + 'fiches/Syria/akrotiri_10-9a.png']
    assert got[:2] == [PT + 'fiches/Syria/index.json'] * 2 and sorted(got[2:seen]) == pages and got[seen:] == pages
    im = fc.evaluate(IDB_IMG, lines[0]['id'])
    assert (im['w'], im['h']) == (1414, 2000)
    # l'adresse d'une page : chaque segment encodé, les « / » gardés ; la page d'une hélistation se prend entière (1 414 × 2 000, sans découpe au cadre)
    fc.locator('[data-act="kb-ac"]').click()
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    fc.locator('#kb-q').fill('tanf')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'At Tanf trouvé')
    fc.locator('#kb-body .kb-acf').click()
    attendre(fc, "document.querySelectorAll('#kb-body [data-kbap]').length === 1", 'sa page')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acpp img.kb-acok').length === 1", 'sa vignette chargée')
    seen = len(bench.log)
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 3", 'la page de l’hélistation', delai=30000)
    assert bench.log[seen:] == [PT + 'fiches/Syria/h/at%20tanf.png']
    im = fc.evaluate(IDB_IMG, fc.evaluate('() => kbLines(S.flights[S.sel.f])[2].id'))
    assert (im['w'], im['h']) == (1414, 2000)
    # la fenêtre fermée pendant le téléchargement : rien n'est ajouté
    fc.evaluate("() => { const o = kbJpegOf; window.__kbCalls = window.__kbSlow = 0; const gate = new Promise(r => window.__kbOpen = r); window.kbJpegOf = b => { window.__kbCalls++; return gate.then(() => o(b)).then(x => { window.__kbSlow++; return x; }); }; }")
    fc.locator('[data-act="kb-ac"]').click()
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    fc.locator('#kb-q').fill('akr')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'Akrotiri')
    fc.locator('#kb-body .kb-acf').click()
    attendre(fc, "document.querySelectorAll('#kb-body [data-kbap]').length === 2", 'ses pages')
    fc.locator('#kb-go').click()
    attendre(fc, 'KB.md && KB.md.busy && window.__kbCalls >= 1', "l'ajout en cours, la première image à la vanne")
    fc.locator('#kb-cancel').click()
    attendre(fc, '!KB.md', 'la fenêtre fermée')
    fc.evaluate('() => window.__kbOpen()')
    attendre(fc, 'window.__kbSlow === 2', 'les deux conversions achevées', delai=30000)
    for _ in range(200):                                                           # les deux images gardées : l'ajout est allé au bout, puis s'est tu
        if len(fc.evaluate(IDB_KEYS)) == 5:
            break
    assert len(fc.evaluate(IDB_KEYS)) == 5
    assert len(rows(fc)) == 3
    assert pg.errs == []


@needs_pw
def test_the_package_is_a_zip_with_its_pages_and_the_same_json_without_any(browser):
    pg = open_shell(browser, 1280, 800)
    fc = open_tool(pg, 'fc')
    pg.add_style_tag(content=NOTOAST)
    fc.locator('[data-act="kb-bg"]').click()
    attendre(fc, "!document.getElementById('kb-modal').hidden", 'la fenêtre + Briefing', delai=30000)
    assert fc.evaluate("() => [document.getElementById('kb-title').textContent, Array.from(document.querySelectorAll('#kb-body .ui-seg-btn')).map(b => b.textContent)]") == ['Pages du Briefing Generator', ['Toutes', 'Choisir…']]
    fc.locator('#kb-body [data-kbm="pick"]').click()
    for k in range(2, fc.evaluate("() => document.querySelectorAll('#kb-body [data-kbp]').length") + 1):                 # toutes les pages sauf la première, quel qu'en soit le nombre (celui du BG de l'exemple n'est pas figé)
        fc.locator('#kb-body [data-kbp="%d"]' % k).uncheck()
    assert fc.evaluate("() => document.getElementById('kb-go').textContent") == 'Ajouter 1 page'
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 1", 'la page du briefing')
    fc.locator('[data-act="kb-dg"]').click()
    attendre(fc, "!document.getElementById('kb-modal').hidden", 'la fenêtre + Datacard', delai=30000)
    assert fc.evaluate("() => [document.querySelector('#kb-body .kb-pk input').checked, document.querySelector('#kb-body .kb-pk').textContent, document.getElementById('kb-go').textContent]") == [True, 'CAESAR — 2 pages', 'Ajouter 2 pages']
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 3", 'les deux pages de la datacard')
    assert [r[:2] for r in rows(fc)] == [['Briefing STEPPE WIND — page 1', 'Briefing Generator · fait à l’export'], ['Datacard CAESAR — page 1 sur 2', 'Datacard Generator · fait à l’export'],
                                         ['Datacard CAESAR — page 2 sur 2', 'Datacard Generator · fait à l’export']]
    # ↓ puis ↑ : l'ordre change et revient
    fc.locator('#blk-kb .kb-row').nth(0).locator('[data-act="kb-down"]').click()
    assert rows(fc)[1][0] == 'Briefing STEPPE WIND — page 1'
    fc.locator('#blk-kb .kb-row').nth(1).locator('[data-act="kb-up"]').click()
    assert rows(fc)[0][0] == 'Briefing STEPPE WIND — page 1'
    before = json.loads(fc.evaluate('() => JSON.stringify(buildPackage(), null, 1)'))
    assert fc.evaluate("() => document.getElementById('fc-status').textContent").endswith('.zip — 3 pages de kneeboard')
    fc.locator('#btn-export').click()
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    with pg.expect_download(timeout=90000) as dl:
        fc.locator('#fn-go').click()
    z = zipfile.ZipFile(dl.value.path())
    pk = json.loads(z.read('package.json'))
    kb = pk['flights'][0].pop('kneeboard')
    for p in (pk, before):
        p.pop('createdAt')
    assert pk == before                                                             # le paquet d'avant, plus les clés kneeboard
    assert kb == [{'file': 'CAESAR_01_Briefing_STEPPE_WIND___page_1.jpg', 'title': 'Briefing STEPPE WIND — page 1'},
                  {'file': 'CAESAR_02_Datacard_CAESAR___page_1_sur_2.jpg', 'title': 'Datacard CAESAR — page 1 sur 2'},
                  {'file': 'CAESAR_03_Datacard_CAESAR___page_2_sur_2.jpg', 'title': 'Datacard CAESAR — page 2 sur 2'}]
    assert sorted(z.namelist()) == sorted(['package.json'] + ['kneeboard/' + k['file'] for k in kb])
    assert all(jpeg_size(z.read('kneeboard/' + k['file'])) == (1414, 2000) for k in kb)
    assert pg.evaluate('() => activeModule') == 'fc'
    # sans page : le .json d'aujourd'hui
    for _ in range(3):
        fc.locator('#blk-kb .kb-row').nth(0).locator('[data-act="kb-rm"]').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 0 && document.querySelector('#blk-kb .kb-dest').textContent === 'Aucune page.'", 'plus de page')
    assert fc.evaluate("() => document.getElementById('fc-status').textContent").endswith('.json')
    fc.locator('#btn-export').click()
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    assert fc.evaluate("() => document.getElementById('fn-ext').textContent") == '.json'
    want = fc.evaluate('() => JSON.stringify(buildPackage(), null, 1)')
    with pg.expect_download(timeout=60000) as dl:
        fc.locator('#fn-go').click()
    text = Path(dl.value.path()).read_text(encoding='utf-8')
    strip = lambda t: '\n'.join(l for l in t.split('\n') if not l.startswith(' "createdAt"'))
    assert 'kneeboard' not in text and strip(text) == strip(want) and dl.value.suggested_filename.endswith('.json')
    assert pg.errs == []


@needs_pw
def test_hq_writes_the_pages_twice_and_touches_nothing_else(browser, tmp_path):
    miz = fixture_files(tmp_path)
    def package(n, tag):
        files = ['HIND_%02d_%s.jpg' % (i + 1, tag) for i in range(n)]
        pk = {'format': 'dcs-flight-package-v2', 'createdAt': '2026-11-28T00:00:00.000Z', 'createdBy': 'test', 'theatre': 'Syria',
              'flights': [{'groupName': 'HIND', 'coalition': 'blue', 'groupFrequency': None, 'route': None, 'departure': None,
                           'units': [{'name': 'HIND-1', 'type': 'Mi-8MT', 'callsign': 'Enfield11', 'liveryId': None, 'radios': None, 'payload': None, 'stand': None}],
                           'kneeboard': [{'file': f, 'title': f} for f in files]}]}
        p = tmp_path / ('paquet_%s.zip' % tag)
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('package.json', json.dumps(pk))
            for i, f in enumerate(files):
                z.writestr('kneeboard/' + f, ('%s%d' % (tag, i)).encode())
        return p
    pg = open_shell(browser, 1280, 800, groups=())
    hq = open_tool(pg, 'hq')
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT', 'le .miz ouvert', delai=30000)
    orig = {n: zipfile.ZipFile(miz).read(n) for n in zipfile.ZipFile(miz).namelist()}
    for tag, n in (('a', 3), ('b', 2)):
        hq.set_input_files('#pk-file-input', str(package(n, tag)))
        attendre(hq, "document.querySelectorAll('#pk-list input[data-part=\"kneeboard\"]').length === 1", 'la case Kneeboard', delai=30000)
        box = hq.locator('#pk-list input[data-part="kneeboard"]')
        assert box.is_checked() and box.is_enabled()
        assert hq.evaluate("() => document.querySelector('#pk-list input[data-part=\"kneeboard\"]').parentElement.textContent") == 'Kneeboard'
        hq.evaluate("() => document.getElementById('pk-apply-btn').click()")
        attendre(hq, "!!_PK_REPORT && !_PK_BUSY", 'le compte rendu', delai=30000)
        rep = hq.evaluate("() => document.getElementById('pk-report').textContent")
        assert '%d pages de kneeboard pour Mi-8MT' % n in rep, rep
        hq.evaluate("() => { _PK_LIST = []; pkRender(); }")
    out = tmp_path / 'sortie.miz'
    hq.evaluate("document.getElementById('btn-save').click()")
    attendre(hq, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    with pg.expect_download(timeout=30000) as dl:
        hq.evaluate("document.getElementById('fn-go').click()")
    dl.value.save_as(str(out))
    got = {n: zipfile.ZipFile(out).read(n) for n in zipfile.ZipFile(out).namelist()}
    d = 'KNEEBOARD/Mi-8MT/IMAGES/'
    assert sorted(k for k in got if k.startswith('KNEEBOARD/')) == ['KNEEBOARD/IMAGES/autre.jpg', d + 'HIND_01_b.jpg', d + 'HIND_02_b.jpg', d + 'SAME_01_carte.jpg']
    assert got[d + 'HIND_01_b.jpg'] == b'b0' and got[d + 'HIND_02_b.jpg'] == b'b1'
    assert all(got[k] == v for k, v in orig.items() if k != 'mission')              # les autres fichiers à l'octet, la page de SAME et autre.jpg comprises
    # un paquet sans page : ni case Kneeboard, rien de changé
    plain = tmp_path / 'plain.json'
    plain.write_text(json.dumps({'format': 'dcs-flight-package-v2', 'theatre': 'Syria', 'flights': [{'groupName': 'HIND', 'coalition': 'blue', 'route': None,
                                 'units': [{'name': 'HIND-1', 'type': 'Mi-8MT', 'radios': None, 'payload': None}]}]}), encoding='utf-8')
    hq.set_input_files('#pk-file-input', str(plain))
    attendre(hq, "document.querySelectorAll('#pk-list .pk-flight').length === 1", 'le paquet sans page')
    assert hq.evaluate("() => [document.querySelectorAll('#pk-list input[data-part]').length, document.querySelectorAll('#pk-list input[data-part=\"kneeboard\"]').length]") == [4, 0]
    assert pg.errs == []


@needs_pw
def test_a_datacard_with_a_red_time_asks_before_the_export_and_cancel_writes_nothing(browser):
    from test_route_heures import nav_open, open_rp, set_margin, tm_lock, tm_type
    pg = open_shell(browser, 1280, 860)
    pg.add_style_tag(content=NOTOAST)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '10:14'); tm_lock(fr, 4); set_margin(fr, 1)
    fc = open_tool(pg, 'fc')
    fc.locator('[data-act="kb-dg"]').click()
    attendre(fc, "!document.getElementById('kb-modal').hidden", 'la fenêtre + Datacard', delai=30000)
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 2", 'les pages de la datacard')
    fc.evaluate("() => { window.__dl = []; window.fcDownload = (b, n) => window.__dl.push(n); }")
    fc.locator('#btn-export').click()
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    fc.locator('#fn-go').click()
    attendre(fc, "!!document.getElementById('ui-confirm') && !document.getElementById('ui-confirm').hidden", 'la question du DG', delai=30000)
    assert fc.evaluate("() => [document.getElementById('ui-confirm-title').textContent, document.getElementById('ui-confirm-ok').textContent]") == \
        ['Kneeboard de CAESAR, page 01 : une heure verrouillée n’est pas tenue (KARAVOSTASI). Exporter quand même\u202f?', 'Exporter']
    fc.locator('#ui-confirm-cancel').click()
    attendre(fc, "document.getElementById('ui-confirm').hidden && !KB.busy && !document.getElementById('btn-export').disabled", "l'export abandonné")
    assert fc.evaluate('() => window.__dl') == []
    # « Exporter » : le paquet part
    fc.locator('#btn-export').click()
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom')
    fc.locator('#fn-go').click()
    attendre(fc, "!!document.getElementById('ui-confirm') && !document.getElementById('ui-confirm').hidden", 'la question du DG', delai=30000)
    fc.locator('#ui-confirm-ok').click()
    attendre(fc, 'window.__dl.length === 1', 'le paquet exporté', delai=60000)
    assert fc.evaluate('() => window.__dl[0]').endswith('.zip')
    assert pg.errs == []


@needs_pw
def test_a_datacard_page_rendered_by_the_shell_is_the_png_export_during_an_open_edit(browser):
    pg = open_shell(browser, 1280, 800)
    dg = open_tool(pg, 'dg')
    attendre(dg, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout && curCard().times.some(x => hasText(x.value))", "l'aperçu de l'exemple mesuré", delai=30000)
    dg.locator('#preview section[data-block="times"] .dc-tv').first.click()
    attendre(dg, '!!DGE.ed', 'une saisie sur place ouverte')
    assert dg.evaluate("() => document.querySelectorAll('.dge-ed, .dge-box, .dge-tip').length") > 0
    card = dg.evaluate('() => ({ ref: curCard().gsId || curIdx, cs: str(curCard().flight.callsign).trim(), ci: curIdx })')
    hashes = """async (blobs) => { const out = []; for (const b of blobs) { const bm = await createImageBitmap(b), c = new OffscreenCanvas(bm.width, bm.height), x = c.getContext('2d'); x.drawImage(bm, 0, 0);
      const d = await crypto.subtle.digest('SHA-256', x.getImageData(0, 0, bm.width, bm.height).data); out.push(Array.from(new Uint8Array(d)).map(v => v.toString(16).padStart(2, '0')).join('')); } return out; }"""
    shell = pg.evaluate("""async ([card, h]) => { const r = await MP_KB_TOOL('dg', { op: 'render', items: [{ card: card.ref, cs: card.cs, page: 1 }, { card: card.ref, cs: card.cs, page: 2 }] });
      return await (eval(h))(r.pngs); }""", [card, hashes])
    mine = dg.evaluate("""async ([ci, h]) => { const ps = allExportPages().filter(p => p.card === ci), b = []; for (const p of ps) b.push(await renderPageToPng(p.html)); return await (eval(h))(b); }""", [card['ci'], hashes])
    assert len(shell) == 2 and shell == mine
    assert pg.errs == []


BOX_TEXT = {
    'fr': {'dest': 'Dans le kneeboard des Mi-24P de la mission, rangées sous « CAESAR_01 » à « CAESAR_06 » : chaque pilote de Mi-24P les voit.',
           'states': ['Briefing Generator · fait à l’export', 'Datacard Generator · fait à l’export', 'DCS Airfield Charts · gardé dans ce navigateur', 'PDF, mis en image · gardé dans ce navigateur',
                      'Envoyée du Briefing Generator · perdue au rechargement', 'Image · absente de ce navigateur'],
           'add': ['+ Briefing', '+ Datacard', '+ Charts…', '+ Fichier…'], 'aria': ['Monter', 'Descendre', 'Retirer cette page'], 'sum': '6 pages · Mi-24P', 'groups': 'CAESAR · 2 × Mi-24P',
           'line': 'Kneeboard : 6 pages', 'see': 'Voir le kneeboard ↓',
           'note': 'Les pages du Briefing et du Datacard Generator sont faites à l’export, telles qu’ils sont à ce moment ; celles de Charts et des fichiers (image ou PDF) sont gardées dans ce navigateur. DCS ne lit que des images : chaque page d’un PDF devient une image, et tout part en JPEG.'},
    'en': {'dest': 'In the kneeboard of the mission’s Mi-24P, filed as “CAESAR_01” to “CAESAR_06”: every Mi-24P pilot sees them.',
           'states': ['Briefing Generator · made at export', 'Datacard Generator · made at export', 'DCS Airfield Charts · kept in this browser', 'PDF, turned into an image · kept in this browser',
                      'Sent from the Briefing Generator · lost on reload', 'Image · not in this browser'],
           'add': ['+ Briefing', '+ Datacard', '+ Charts…', '+ File…'], 'aria': ['Move up', 'Move down', 'Remove this page'], 'sum': '6 pages · Mi-24P', 'groups': 'CAESAR · 2 × Mi-24P',
           'line': 'Kneeboard: 6 pages', 'see': 'See the kneeboard ↓',
           'note': 'Briefing and Datacard Generator pages are made at export, as they are at that moment; Charts and file pages (image or PDF) are kept in this browser. DCS reads images only: each PDF page becomes an image, and everything goes as JPEG.'},
}
# six lignes, une par source et par état ; l'image envoyée est en mémoire, l'image de fichier manque à ce navigateur
SEED_LINES = """async () => { const f = S.flights[S.sel.f], oc = new OffscreenCanvas(10, 14); oc.getContext('2d').fillRect(0, 0, 10, 14); const bmp = oc.convertToBlob({ type: 'image/jpeg' });
  const b = await bmp; KB.mem.set('kbS', b); kbSetImage('kbS', b); KB.have.set('kbA', true); KB.have.set('kbP', true); KB.have.set('kbI', false);
  f.kneeboard = [{ id: 'kbB', src: 'bg', page: 1, title: 'Briefing STEPPE WIND — page 1' }, { id: 'kbD', src: 'dg', card: f.fcId, cs: 'CAESAR', page: 1, title: 'Datacard CAESAR — page 1 sur 2' },
    { id: 'kbA', src: 'ac', theatre: 'Syria', edition: 'AC-V1.9.0', fiche: 'Akrotiri', fichier: 'a.png', title: 'Akrotiri — 10-9' }, { id: 'kbP', src: 'pdf', title: 'consignes.pdf — page 1 sur 2' },
    { id: 'kbS', src: 'sent', tool: 'bg', title: 'Carte de la phase 2' }, { id: 'kbI', src: 'img', title: 'photo.png' }];
  renderAll(); }"""
# le contraste d'un texte sur le fond qu'il a réellement (les fonds des ancêtres composés, du plus lointain au plus proche)
CONTRAST = """(sel) => { const rgba = s => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const v = m[1].split(',').map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
  const lum = c => { const f = x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  return Array.from(document.querySelectorAll(sel)).filter(e => e.getClientRects().length).map(e => { const chain = []; for (let p = e; p; p = p.parentElement) chain.unshift(p);
    let bg = [255, 255, 255]; chain.forEach(p => { const c = rgba(getComputedStyle(p).backgroundColor); if (c && c[3] > 0) bg = bg.map((v, i) => v * (1 - c[3]) + c[i] * c[3]); });
    const fg = rgba(getComputedStyle(e).color), a = fg[3], col = bg.map((v, i) => v * (1 - a) + fg[i] * a), l1 = lum(col), l2 = lum(bg);
    return Math.round((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05) * 100) / 100; }); }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(1280, 800), (360, 780), (345, 780)])
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_kneeboard_box_and_the_groups_section(browser, w, h, lang):
    T = BOX_TEXT[lang]
    pg = open_shell(browser, w, h, lang=lang)
    fc = open_tool(pg, 'fc')
    fc.evaluate(SEED_LINES)
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 6", 'les six lignes')
    # sous Groupes, dans la colonne de gauche, au même écart que les boîtes de droite
    assert fc.evaluate("() => { const k = document.getElementById('blk-kb'), g = document.getElementById('blk-groups'); return [k.tagName, k.closest('#col-flights') !== null, Math.round(k.getBoundingClientRect().top - g.getBoundingClientRect().bottom), getComputedStyle(k).marginTop]; }") == ['DETAILS', True, 16, '16px']
    assert fc.evaluate("() => document.querySelector('#blk-kb > summary').textContent.replace(/\\s+/g, ' ').trim()") == 'KNEEBOARD · CAESAR'
    assert fc.evaluate("() => document.querySelector('#blk-kb .kb-dest').textContent") == T['dest']
    r = rows(fc)
    assert [x[1] for x in r] == T['states'] and [x[2] for x in r] == [False, False, False, False, True, True]
    assert fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-n')).map(e => e.textContent)") == ['01', '02', '03', '04', '05', '06']
    assert fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-th')).map(e => e.querySelector('img') ? 'img' : e.textContent + (e.classList.contains('mem') ? '-' : ''))") == ['BG', 'DG', 'AC', 'PDF', 'img', 'IMG'] and fc.evaluate("() => ['bg', 'dg', 'rp'].map(k => kbState({ id: 'kbX', src: 'sent', tool: k }).sigle)") == ['BG', 'DG', 'RP']
    assert fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-row')[1].querySelectorAll('.kb-b')).map(b => b.getAttribute('aria-label'))") == T['aria']
    assert fc.evaluate("() => { const b = Array.from(document.querySelectorAll('#blk-kb .kb-b')).map(e => e.getBoundingClientRect()); return b.every(r => r.width >= 44 && r.height >= 44); }") is True
    assert fc.evaluate("() => [document.querySelector('#blk-kb .kb-row .kb-b[data-act=kb-up]').disabled, document.querySelectorAll('#blk-kb .kb-row')[5].querySelector('[data-act=kb-down]').disabled]") == [True, True]
    assert fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-add .miz-btn')).map(b => b.textContent)") == T['add']
    assert fc.evaluate("() => document.querySelector('#blk-kb .kb-note').textContent") == T['note']
    # sous 520 px, les commandes passent sous le titre
    under = fc.evaluate("() => { const r = document.querySelectorAll('#blk-kb .kb-row')[2]; return r.querySelector('.kb-ctl').getBoundingClientRect().top >= r.querySelector('.kb-tx').getBoundingClientRect().bottom - 1; }")
    assert under is (w < 520)
    # la ligne de la carte du groupe
    assert fc.evaluate("() => [document.querySelector('.fc-flight .fc-kbline .fc-route-t').textContent, document.querySelector('.fc-flight .fc-kbline .fc-see').textContent]") == [T['line'], T['see']]
    # la page ne déborde pas
    assert fc.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth')
    # le contraste, dans les quatre thèmes
    for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):
        fc.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        for sel in ('#blk-kb .kb-dest', '#blk-kb .kb-t', '#blk-kb .kb-s', '#blk-kb .kb-note', '#blk-kb .kb-n', '#blk-kb > summary', '.fc-kbline .fc-route-t'):
            cs = fc.evaluate(CONTRAST, sel)
            assert cs and min(cs) >= 4.5, (th, sel, cs)
    fc.evaluate('() => document.body.setAttribute("data-theme", "cw-nato")')
    # « Voir le kneeboard ↓ » ouvre la boîte repliée
    fc.locator('#blk-kb > summary').click()
    attendre(fc, "!document.getElementById('blk-kb').open", 'la boîte repliée')
    # le résumé est posé par l'évènement toggle, après la bascule de <details> : avant lui, .ui-sum n'existe pas encore (null) ; la condition le tolère et attend le texte
    attendre(fc, "(e => !!e && e.textContent === arg)(document.querySelector('#blk-kb > summary .ui-sum'))", 'le résumé de la boîte repliée posé', lu="(e => e ? e.textContent : null)(document.querySelector('#blk-kb > summary .ui-sum'))", arg=T['sum'])
    assert fc.evaluate("() => document.querySelector('#blk-kb > summary .ui-sum').textContent") == T['sum']
    if w < 1100:
        fc.locator('.fc-flight .fc-kbline .fc-see').click()
    else:
        fc.evaluate("() => document.querySelector('.fc-flight .fc-kbline .fc-see').click()")
    attendre(fc, "document.getElementById('blk-kb').open", 'la boîte rouverte')
    # Groupes se replie, son résumé, l'état gardé
    fc.locator('#blk-groups > summary').click()
    attendre(fc, "!document.getElementById('blk-groups').open", 'Groupes repliée')
    attendre(fc, "(e => !!e && e.textContent === arg)(document.querySelector('#blk-groups > summary .ui-sum'))", 'le résumé de Groupes posé', lu="(e => e ? e.textContent : null)(document.querySelector('#blk-groups > summary .ui-sum'))", arg=T['groups'])       # posé par l'évènement toggle, comme celui de la boîte Kneeboard
    assert fc.evaluate("() => [document.querySelector('#blk-groups > summary .ui-sum').textContent, JSON.parse(localStorage.getItem('fc_folds_v1')).groups]") == [T['groups'], False]
    assert pg.errs == []


@needs_pw
def test_two_groups_with_the_same_ascii_name_block_the_export_and_a_refused_storage_adds_nothing(browser):
    pg = open_shell(browser, 1280, 800)
    fc = open_tool(pg, 'fc')
    assert fc.evaluate("() => document.querySelector('.fc-flight .fc-kbline .fc-route-t').textContent") == 'Kneeboard : aucune page'
    add_files(fc, [{'name': 'portrait.png', 'mimeType': 'image/png', 'buffer': PORT}], 1)
    assert fc.evaluate("() => document.querySelector('#blk-kb .kb-dest').textContent") == 'Dans le kneeboard des Mi-24P de la mission, rangée sous « CAESAR_01 » : chaque pilote de Mi-24P la voit.'
    # un second groupe « Caesar » ne pose pas de problème (la casse compte) ; « CAESAR » écrit « ÇAESAR » donne le même nom ASCII
    fc.evaluate("() => { addFlight(); const f = S.flights[S.flights.length - 1]; f.name = 'ÇAESAR'; f.coalition = 'blue'; renderAll(); }")
    bar = fc.evaluate("() => document.getElementById('fc-status').textContent")
    assert 'Deux groupes donnent le même nom aux pages du kneeboard : « CAESAR » et « ÇAESAR » (CAESAR). Renommez l’un des deux.' in bar, bar
    fc.locator('#btn-export').click()
    assert fc.evaluate("() => document.getElementById('fn-modal').hidden") is True                      # rien ne s'exporte
    # le stockage refuse l'image : pas de ligne, et un toast le dit
    fc.evaluate("() => { S.sel = { f: 0, u: 0 }; renderAll(); window.kbPut = () => Promise.resolve(false); }")
    fc.set_input_files('#fc-in-kb', files=[{'name': 'refus.png', 'mimeType': 'image/png', 'buffer': PORT}])
    attendre(fc, "/refus\\.png : la page n’a pas pu être gardée dans ce navigateur \\(stockage plein ou refusé\\)\\./.test(document.getElementById('toast').textContent)", 'le toast du refus',
             lu="document.getElementById('toast').textContent", delai=30000)
    assert len(rows(fc)) == 1
    assert pg.errs == []
