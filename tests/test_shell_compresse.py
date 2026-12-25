"""Le shell compressé : les sept outils y sont embarqués en gzip puis base64 et décodés à l'ouverture (dist/dcs_mission_plan.html, chromium, aucun réseau).
Les polices communes aux outils sont une fois dans le shell (style#mp-fonts) ; un outil embarqué porte à leur place la marque @@MPF<rang>@@.
Sans navigateur : chaque outil embarqué, décodé en Python et ses polices remises, égale son fichier à l'octet ; le shell tient dans son budget de 9 500 000 octets ; le build s'arrête au-delà.
Au navigateur : le décodé de la page égale le fichier ; deux ouvertures rapprochées du même outil ne font qu'un cadre et qu'un décodage ; sans DecompressionStream (ou si le décodage échoue),
aucun outil ne s'ouvre, le message dit le navigateur requis, dans la langue du shell, avec le retour à l'accueil ; l'ouverture par l'adresse et au rechargement ; la carte du Route Planner
envoyée au Briefing Generator fermé arrive dans sa fenêtre « Placer la carte ». Les contrôles passent par le DOM, dans le shell."""
import base64
import gzip
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_navigation_stable, attendre_outil, attendre_shell  # noqa: E402

from _navigateur import CHROMIUM
sys.path.insert(0, str(ROOT))
import build_mission_plan  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL_FILE = ROOT / 'dist' / 'dcs_mission_plan.html'
SHELL = 'file://' + str(SHELL_FILE)
BUDGET = 9_500_000
FILES = {'hq': 'dcs_hq.html', 'bg': 'dcs_briefing_generator.html', 'rs': 'dcs_recon_station.html', 'rp': 'dcs_route_planner.html',
         'dg': 'dcs_datacard_generator.html', 'fc': 'dcs_flight_configurator.html', 'fm': 'dcs_field_manual.html'}
OLD_FR = 'Ce navigateur est trop ancien pour Mission Plan : il faut Safari ou iOS 16.4, Chrome ou Edge 80, Firefox 113, ou plus récent.'
OLD_EN = 'This browser is too old for Mission Plan: it needs Safari or iOS 16.4, Chrome or Edge 80, Firefox 113, or later.'
BACK = {'fr': '◄ Mission Plan', 'en': '◄ Mission Plan'}


def embedded():
    """{id : base64} des outils de MODULE_HTML, lus dans le shell construit."""
    shell = SHELL_FILE.read_text(encoding='utf-8')
    block = re.search(r'const MODULE_HTML = \{(.*?)\n\};', shell, re.S).group(1)
    return dict(re.findall(r'\n\s+(\w+): "([A-Za-z0-9+/=]*)"', '\n' + block))


def shell_fonts():
    """Les base64 des polices de la feuille style#mp-fonts du shell construit, dans son ordre : la marque de rang n prend la n-ième."""
    shell = SHELL_FILE.read_text(encoding='utf-8')
    css = re.search(r'<style id="mp-fonts">(.*?)</style>', shell, re.S).group(1)
    return re.findall(r'base64,([A-Za-z0-9+/=]+)', css)


# ---------- sans navigateur ----------
def test_every_embedded_tool_decodes_to_its_file_byte_for_byte():
    tools, fonts = embedded(), shell_fonts()
    assert sorted(tools) == sorted(FILES), sorted(tools)
    for tid, b64 in tools.items():
        packed = base64.b64decode(b64, validate=True)
        assert packed[:2] == b'\x1f\x8b', tid                                     # du gzip, pas du HTML en base64
        marked = gzip.decompress(packed).decode('utf-8')
        assert re.sub(r'@@MPF(\d+)@@', lambda m: fonts[int(m.group(1))], marked).encode('utf-8') == (ROOT / 'dist' / FILES[tid]).read_bytes(), tid


def test_the_shared_fonts_are_stored_once():
    assets = json.loads((ROOT / 'assets.json').read_text(encoding='utf-8'))
    keys = [k for k, _, _ in build_mission_plan.TOOL_FONTS]
    assert shell_fonts() == [assets[k] for k in keys]                              # la feuille suit la liste, dans son ordre
    shell = SHELL_FILE.read_text(encoding='utf-8')
    tools = {tid: gzip.decompress(base64.b64decode(b64)).decode('utf-8') for tid, b64 in embedded().items()}
    for key in keys:
        assert shell.count(assets[key]) == 1, key
        for tid, marked in tools.items():
            assert assets[key] not in marked, (tid, key)


def test_the_shell_is_within_its_budget():
    assert SHELL_FILE.stat().st_size <= BUDGET, SHELL_FILE.stat().st_size
    assert re.search(r'^SHELL_BUDGET = 9_500_000$', (ROOT / 'build_mission_plan.py').read_text(encoding='utf-8'), re.M)       # relever le budget est une décision : ce test change avec elle


def test_the_build_stops_over_budget():
    """Le build, budget abaissé à 1 000 000 dans une copie du script (lue en mémoire ; le fichier du shell part dans un dossier à part, jamais dans dist/) : code 1, le message, rien d'écrit."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'shell.html'
        stub = (
            "import sys\n"
            "root, out = sys.argv[1], sys.argv[2]\n"
            "sys.path.insert(0, root)\n"
            "path = root + '/build_mission_plan.py'\n"
            "src = open(path, encoding='utf-8').read()\n"
            "a, b = 'SHELL_BUDGET = 9_500_000', \"OUT_FILE = 'dist/dcs_mission_plan.html'\"\n"
            "assert src.count(a) == 1 and src.count(b) == 1\n"
            "src = src.replace(a, 'SHELL_BUDGET = 1_000_000').replace(b, 'OUT_FILE = ' + repr(out))\n"
            "exec(compile(src, path, 'exec'), {'__name__': '__main__', '__file__': path})\n")
        r = subprocess.run([sys.executable, '-B', '-c', stub, str(ROOT), str(out)], capture_output=True, text=True, timeout=300)
        assert r.returncode == 1, (r.returncode, r.stdout[-300:], r.stderr[-300:])
        assert re.search(r'\[ERREUR\] Le shell pèse \d{1,3}(?: \d{3})+ octets, au-delà du budget de 1 000 000 octets : relever le budget est une décision — build arrêté', r.stderr), r.stderr[-400:]
        assert not out.exists()


def test_the_build_stops_on_a_tool_that_already_carries_a_font_mark():
    """Le Field Manual recopié dans un dossier à part avec une marque en queue, et le script (lu en mémoire) qui le prend pour source : code 1, le message, rien d'écrit."""
    with tempfile.TemporaryDirectory() as tmp:
        out, tool = Path(tmp) / 'shell.html', Path(tmp) / 'tool.html'
        tool.write_bytes((ROOT / 'dist' / FILES['fm']).read_bytes() + b'<!-- @@MPF0@@ -->')
        stub = (
            "import sys\n"
            "root, out, tool = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            "sys.path.insert(0, root)\n"
            "path = root + '/build_mission_plan.py'\n"
            "src = open(path, encoding='utf-8').read()\n"
            "a, b = \"'dist/dcs_field_manual.html'\", \"OUT_FILE = 'dist/dcs_mission_plan.html'\"\n"
            "assert src.count(a) == 1 and src.count(b) == 1\n"
            "src = src.replace(a, repr(tool)).replace(b, 'OUT_FILE = ' + repr(out))\n"
            "exec(compile(src, path, 'exec'), {'__name__': '__main__', '__file__': path})\n")
        r = subprocess.run([sys.executable, '-B', '-c', stub, str(ROOT), str(out), str(tool)], capture_output=True, text=True, timeout=300)
        assert r.returncode == 1, (r.returncode, r.stdout[-300:], r.stderr[-300:])
        assert "l'outil porte déjà une marque de police (@@MPF) — build arrêté" in r.stderr, r.stderr[-400:]
        assert not out.exists()


# ---------- au navigateur ----------
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


SEED = "(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '@@'); } } catch (e) {} })();"
NO_DS = "try { delete window.DecompressionStream; } catch (e) {} window.DecompressionStream = undefined;"          # un navigateur d'avant mars 2023


def new_page(br, lang='fr', w=1280, h=800, url=SHELL, init=None):
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto('about:blank')
    pg.goto(url, wait_until='commit')
    attendre_shell(pg)
    pg.errs = errs
    return pg


LOADING = """() => { const ld = document.getElementById('module-loading'), b = ld.querySelector('button'), p = ld.querySelector('p');
  return { hidden: ld.classList.contains('hidden'), err: ld.hasAttribute('data-err'), msg: p ? p.textContent : null, btn: b ? b.textContent : null,
           btnH: b ? Math.round(b.getBoundingClientRect().height) : 0, btnW: b ? Math.round(b.getBoundingClientRect().width) : 0,
           frames: Object.keys(iframes), dom: document.querySelectorAll('#module-view iframe').length, active: activeModule,
           wall: document.getElementById('landing').style.display !== 'none', role: ld.getAttribute('role'),
           focus: document.activeElement === b ? 'bouton' : document.activeElement.tagName }; }"""


@needs_pw
def test_the_page_decodes_the_biggest_tool_to_its_file(browser):
    pg = new_page(browser)
    got = pg.evaluate("() => decodeModule(MODULE_HTML.fc)")                      # une promesse de la chaîne
    assert got.encode('utf-8') == (ROOT / 'dist' / FILES['fc']).read_bytes()
    assert pg.evaluate("() => decodeModule(MODULE_HTML.fm) instanceof Promise")
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tid', ['bg', 'fm'])
def test_the_page_puts_the_shared_fonts_back(browser, tid):
    pg = new_page(browser)
    got = pg.evaluate("id => decodeModule(MODULE_HTML[id])", tid)
    assert got.encode('utf-8') == (ROOT / 'dist' / FILES[tid]).read_bytes()
    assert pg.errs == []


@needs_pw
def test_an_unknown_font_mark_rejects_the_decoding(browser):
    pg = new_page(browser)
    packed = base64.b64encode(gzip.compress(b'<html>@@MPF0@@ @@MPF99@@</html>')).decode('ascii')
    got = pg.evaluate("b => decodeModule(b).then(() => 'tenue', e => 'rejetée : ' + e.message)", packed)
    assert got == 'rejetée : police inconnue : @@MPF99@@', got
    assert pg.errs == []


@needs_pw
def test_two_close_openings_of_one_tool_make_one_frame_and_one_decoding(browser):
    pg = new_page(browser)
    pg.evaluate("() => { window.__dec = 0; const d = decodeModule; decodeModule = function (b) { window.__dec++; return d(b); }; }")
    r = pg.evaluate("""() => { openModule('rp'); openModule('rp');
      return { frames: Object.keys(iframes), dom: document.querySelectorAll('#iframe-rp').length, loading: !document.getElementById('module-loading').classList.contains('hidden'), active: activeModule }; }""")
    assert r == {'frames': ['rp'], 'dom': 1, 'loading': True, 'active': 'rp'}, r        # le cadre est rangé tout de suite, « Chargement… » à l'écran
    attendre_outil(pg, 'rp')
    attendre_navigation_stable(pg)
    assert pg.evaluate("() => [window.__dec, document.querySelectorAll('#module-view iframe').length, Object.keys(iframes)]") == [1, 1, ['rp']]
    assert pg.errs == []


@needs_pw
def test_back_to_the_wall_while_the_tool_decodes_breaks_nothing(browser):
    pg = new_page(browser)
    pg.evaluate("() => { window.__dec = 0; const d = decodeModule; decodeModule = function (b) { window.__dec++; return d(b); }; }")
    pg.evaluate("() => { openModule('fc'); goHub(); }")                              # le cadre se remplit, caché
    r = pg.evaluate(LOADING)
    assert r['hidden'] and r['wall'] and r['active'] is None and r['frames'] == ['fc'], r
    attendre(pg, "iframes.fc.mpState === 'ready'", "le cadre du Flight Configurator rempli et chargé", lu="[iframes.fc.mpState, document.getElementById('iframe-fc').contentDocument.location.href]")
    r = pg.evaluate("""() => ({ shown: document.getElementById('iframe-fc').style.display, wall: document.getElementById('landing').style.display !== 'none', active: activeModule,
      focus: document.activeElement.tagName, frame: document.activeElement === document.getElementById('iframe-fc'), loadingHidden: document.getElementById('module-loading').classList.contains('hidden') })""")
    assert r['shown'] == 'none' and r['wall'] and r['active'] is None and r['loadingHidden'], r
    assert not r['frame'] and r['focus'] != 'IFRAME', r                              # le clavier reste dans le document du shell : Ctrl+S à l'accueil n'ira pas à l'outil caché
    pg.evaluate("() => openModule('fc')")                                            # il se rouvre, sans nouveau décodage
    attendre_outil(pg, 'fc')
    assert pg.evaluate("() => [window.__dec, document.querySelectorAll('#module-view iframe').length]") == [1, 1]
    assert pg.errs == []


@needs_pw
def test_a_tool_that_finishes_loading_hidden_leaves_the_loading_of_the_other_tool(browser):
    pg = new_page(browser)
    pg.evaluate("""() => { const d = decodeModule; decodeModule = function (b) { return b === MODULE_HTML.hq ? new Promise(r => { window.__lache = r; }).then(() => d(b)) : d(b); }; }""")
    pg.evaluate("() => { openModule('fc'); goHub(); openModule('hq'); }")           # HQ attend son décodage, le FC se charge caché
    attendre(pg, "iframes.fc.mpState === 'ready'", "le Flight Configurator chargé, caché", lu="iframes.fc.mpState")
    r = pg.evaluate("() => ({ hq: iframes.hq.mpState, active: activeModule, loadingHidden: document.getElementById('module-loading').classList.contains('hidden'), frame: document.activeElement === document.getElementById('iframe-fc') })")
    assert r == {'hq': 'decoding', 'active': 'hq', 'loadingHidden': False, 'frame': False}, r      # « Chargement… » reste à HQ, le clavier n'est pas au FC
    pg.evaluate("() => window.__lache()")
    attendre_outil(pg, 'hq')
    assert pg.errs == []


@needs_pw
def test_a_frame_removed_while_its_tool_decodes_is_never_filled(browser):
    """Un remplacement du travail (Exemple « fl ») dans le même tour qu'openModule : l'ancien cadre est retiré, jamais rempli ; le cadre neuf s'ouvre."""
    pg = new_page(browser)
    pg.evaluate("() => { window.__dec = 0; const d = decodeModule; decodeModule = function (b) { window.__dec++; return d(b); }; }")
    r = pg.evaluate("() => { openModule('rp'); window.__f0 = iframes.rp; const ok = MP_WORK_EXAMPLE('fl'); return { ok, remplace: iframes.rp !== window.__f0, connecte: window.__f0.isConnected }; }")
    assert r == {'ok': True, 'remplace': True, 'connecte': False}, r
    attendre_outil(pg, 'rp')
    r = pg.evaluate("() => ({ dec: window.__dec, dom: document.querySelectorAll('#module-view iframe').length, vieux: [window.__f0.srcdoc, window.__f0.mpState], neuf: iframes.rp.mpState, charge: document.getElementById('module-loading').className })")
    assert r == {'dec': 2, 'dom': 1, 'vieux': ['', 'decoding'], 'neuf': 'ready', 'charge': 'hidden'}, r       # deux décodages, un cadre, l'ancien jamais rempli
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang, msg', [('fr', OLD_FR), ('en', OLD_EN)])
def test_an_old_browser_opens_no_tool_and_says_so(browser, lang, msg):
    pg = new_page(browser, lang, init=NO_DS)
    assert pg.evaluate("() => typeof DecompressionStream") == 'undefined'
    for essai in (1, 2):                                                             # un outil réessayé redit le message
        pg.evaluate("() => openModule('rp')")
        attendre(pg, "!document.getElementById('module-loading').classList.contains('hidden') && document.getElementById('module-loading').hasAttribute('data-err')",
                 'le message du navigateur trop ancien à l\'écran', lu="document.getElementById('module-loading').className")
        r = pg.evaluate(LOADING)
        assert r['msg'] == msg and r['btn'] == BACK[lang], (essai, r)
        assert r['btnH'] >= 44 and r['btnW'] >= 44, r                                # une cible tactile
        assert r['frames'] == [] and r['dom'] == 0 and r['active'] == 'rp', r        # aucun outil, aucun cadre gardé
        assert r['role'] == 'alert' and r['focus'] == 'bouton', r                    # lu par les lecteurs d'écran, et le clavier va au retour
        pg.locator('#module-loading button').click()
        r = pg.evaluate(LOADING)
        assert r['hidden'] and r['wall'] and r['active'] is None and not r['err'] and r['role'] is None, r  # l'accueil, utilisable
        attendre_navigation_stable(pg)
    pg.locator('#card-hq').click()                                                   # une carte de l'accueil répond : le message revient
    attendre(pg, "document.getElementById('module-loading').hasAttribute('data-err')", 'le message pour HQ', lu="document.getElementById('module-loading').className")
    assert pg.evaluate("() => document.querySelector('#module-loading p').textContent") == msg
    assert pg.errs == []


@needs_pw
def test_the_message_follows_the_language_of_the_shell(browser):
    pg = new_page(browser, 'fr', init=NO_DS)
    pg.evaluate("() => openModule('hq')")
    attendre(pg, "document.getElementById('module-loading').hasAttribute('data-err')", 'le message à l\'écran', lu="document.getElementById('module-loading').className")
    pg.evaluate("() => setLang('en')")
    r = pg.evaluate(LOADING)
    assert r['msg'] == OLD_EN and r['btn'] == BACK['en'] and not r['hidden'], r
    assert pg.errs == []


@needs_pw
def test_a_decoding_that_fails_says_the_same_and_keeps_no_frame(browser):
    pg = new_page(browser)
    pg.evaluate("() => { MODULE_HTML.hq = 'AAAA'; }")                                # du base64 valide qui n'est pas du gzip
    pg.evaluate("() => openModule('hq')")
    attendre(pg, "document.getElementById('module-loading').hasAttribute('data-err')", 'le message à l\'écran', lu="document.getElementById('module-loading').className")
    r = pg.evaluate(LOADING)
    assert r['msg'] == OLD_FR and r['frames'] == [] and r['dom'] == 0, r
    pg.locator('#module-loading button').click()
    assert pg.evaluate(LOADING)['wall']
    pg.evaluate("() => openModule('bg')")                                            # un autre outil s'ouvre
    attendre_outil(pg, 'bg')
    assert pg.errs == []


@needs_pw
def test_a_tool_opened_by_the_address_and_after_a_reload(browser):
    pg = new_page(browser, url=SHELL + '#rp')
    attendre_outil(pg, 'rp')
    attendre_navigation_stable(pg)
    s = pg.evaluate("() => ({ tool: activeModule, hash: location.hash, state: history.state, frames: Object.keys(iframes) })")
    assert s == {'tool': 'rp', 'hash': '#rp', 'state': {'mp': 1, 'tool': 'rp'}, 'frames': ['rp']}, s
    pg.reload(wait_until='commit')
    attendre_shell(pg)
    attendre_outil(pg, 'rp')
    attendre_navigation_stable(pg)
    s = pg.evaluate("() => ({ tool: activeModule, hash: location.hash, state: history.state, dom: document.querySelectorAll('#module-view iframe').length })")
    assert s == {'tool': 'rp', 'hash': '#rp', 'state': {'mp': 1, 'tool': 'rp'}, 'dom': 1}, s
    assert pg.errs == []


@needs_pw
def test_the_route_planner_map_sent_to_a_closed_briefing_generator_arrives_in_its_window(browser):
    pg = new_page(browser)
    assert pg.evaluate("() => Object.keys(iframes)") == []
    pg.evaluate("""() => { const c = document.createElement('canvas'); c.width = c.height = 8; c.getContext('2d').fillRect(0, 0, 8, 8);
      MP_SEND_MAP({ dataUrl: c.toDataURL('image/jpeg'), name: 'carte', theatre: 'caucasus', width: 8, height: 8 }); }""")
    fr = attendre_outil(pg, 'bg')                                                    # la carte envoyée ouvre le Briefing Generator
    attendre(fr, "!document.getElementById('rpmap-modal').hidden && document.getElementById('rpmap-title').getBoundingClientRect().width > 0",
             "la fenêtre « Placer la carte » ouverte dans le Briefing Generator", lu="[document.getElementById('rpmap-modal').hidden, document.getElementById('rpmap-img').src.length]")
    assert fr.evaluate("() => document.getElementById('rpmap-title').textContent") == 'Placer la carte du Route Planner'
    assert pg.evaluate("() => MP_TAKE_MAP()") is None                                # le BG l'a prise
    assert pg.errs == []
