"""Le contrat du profil « Mission Map » du Route Planner : `python3 build_route_planner.py --profile mission-map --out <fichier>`.
Ce fichier tient le contrat du profil, il vit autant que lui : la page se construit dans un dossier temporaire (jamais sous dist/), avec deux --add-css, deux --add-js et un --title d'essai écrits ici ;
elle s'ouvre SEULE (file://, chromium, requêtes externes bloquées, sans tuiles), à 1280 x 800 et à 412 x 915 au doigt. Les contrôles passent par le DOM et les fichiers.
Sections : les refus de la ligne de commande (rien d'écrit, pas de temporaire), la page sur disque, ce qui est masqué et ce qui reste (le Thème montré, le théâtre libre), le stockage à part (« mm. »),
window.RPMM (contrat 2), les blocs d'essai, le Route Planner du shell (même MGRS, même théâtre masqué)."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
from test_rp_menaces import browser, needs_pw, open_rp  # noqa: E402,F401
from version_block import SUITE_VERSION, DEV_BUILD  # noqa: E402

BUILD = ROOT / 'build_route_planner.py'
DIST = ROOT / 'dist'
needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
# Le titre d'essai garde le marqueur __APP_VERSION__ : <title> et document.title doivent dire la même chose
TITRE = 'Carte de mission & « test » __APP_VERSION__'
TAILLES = [(1280, 800, False), (412, 915, True)]

# Ce que le profil masque (exactement cette liste) ; display calculé
MASQUES = ['#btn-save', '#btn-export-menu', '#btn-clear', '.tb-files-end', '.tb-classif',
           '#tapmode .tb-btn[data-tap="wp"]', '#tapmode .tb-btn[data-tap="ref"]',
           '#panel .ed-section[data-section="route"]', '#panel .ed-section[data-section="refs"]', '#panel .ed-section[data-section="nav"]', '#panel #sec-layers',
           '#tab-bar']
VISIBLES = ['#tapmode .tb-btn[data-tap="read"]', '#tapmode .tb-btn[data-tap="draw"]', '#tapmode .tb-btn[data-tap="ruler"]', '#btn-open', '#btn-display', '#map']
THEATRE_BOUTON = '[aria-controls="tbm-list-theatre"]'     # le bouton qui remplace le <select id="theatre">, masqué par le Route Planner lui-même (select[data-tbm-src])
FONCTIONS = ['setTheatre', 'toMGRS', 'toDMS', 'legInfo', 'declAt', 'navYear', 'rpDissD0', 'dissCells', 'dissKind', 'fmtDist', 'fmtVar',
            'dcsToLl', 'rtmCompute', 'dissTheatreOk', 'dissRot', 'impZipText', 'zipFindEntry', 'cfRead', 'cfLayer', 'cfMerge', 'persistLayers', 'layersChanged', 'drawLayers', 'showToast', 'setLang']
LECTURES = ['map', 'state', 'layers', 'lang', 'theatres']
POINT = (42.1, 43.7)        # un point fixe du Caucase, pour toMGRS
VERSION = 'MP-V%s+%d' % (SUITE_VERSION, DEV_BUILD) if DEV_BUILD else 'MP-V%s' % SUITE_VERSION        # la chaîne que le build calcule, release ou non
SENTINELLE = "route_state_v1 d'avant : ne doit pas bouger"

CSS_1 = "body { --mm-essai: un; --mm-ordre: a; }\n"
CSS_2 = "body { --mm-ordre: b; }\n#map { outline: 3px solid rgb(1, 2, 3); }\n"
JS_1 = "window.__mm_ordre = ['a']; document.documentElement.setAttribute('data-mm-essai', typeof window.RPMM + '/' + document.readyState);\n"
JS_2 = "window.__mm_ordre.push('b'); document.addEventListener('rpmm:ready', () => document.documentElement.setAttribute('data-mm-pret', String(!!window.__RP)));\n"

# Le stockage réel de la page, lu depuis un cadre vide de même origine (window.localStorage de la page est celui du profil, préfixé)
REEL = """() => { const f = document.createElement('iframe'); document.body.appendChild(f); const r = f.contentWindow.localStorage, o = {};
  for (let i = 0; i < r.length; i++) o[r.key(i)] = r.getItem(r.key(i)); f.remove(); return o; }"""


def lancer(args, cwd):
    return subprocess.run([sys.executable, '-B', str(BUILD)] + [str(a) for a in args], capture_output=True, text=True, cwd=str(cwd))


@pytest.fixture(scope='module')
def profil(tmp_path_factory):
    """La page du profil, construite une fois dans un dossier temporaire avec les blocs d'essai (le premier CSS avec un BOM) ; rend (chemin, texte)."""
    d = tmp_path_factory.mktemp('profil_mm')
    (d / 'a.css').write_text(CSS_1, encoding='utf-8-sig')
    (d / 'b.css').write_text(CSS_2, encoding='utf-8')
    (d / 'a.js').write_text(JS_1, encoding='utf-8')
    (d / 'b.js').write_text(JS_2, encoding='utf-8')
    out = d / 'mission_map.html'
    r = lancer(['--profile', 'mission-map', '--out', out, '--add-css', d / 'a.css', '--add-css', d / 'b.css', '--add-js', d / 'a.js', '--add-js', d / 'b.js', '--title', TITRE], d)
    assert r.returncode == 0, r.stderr[-600:]
    assert out.is_file() and sorted(p.name for p in d.iterdir()) == ['a.css', 'a.js', 'b.css', 'b.js', 'mission_map.html']        # aucun temporaire
    return out, out.read_text(encoding='utf-8')


@pytest.fixture
def ouvre(browser, profil):
    """Ouvre la page du profil, seule : requêtes externes bloquées (les tuiles), erreurs de page et de console relevées (hors les ressources http(s) refusées par le banc) ;
    les contextes sont fermés à la fin du test."""
    ctxs = []

    def ouvrir(w=1280, h=800, touch=False, lang='en', seed=None, init=''):
        ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch)
        ctxs.append(ctx)
        ctx.add_init_script("try{localStorage.setItem('lang_v1','%s')}catch(e){}" % lang)
        if seed:
            ctx.add_init_script("try{localStorage.setItem(%r, %r)}catch(e){}" % tuple(seed))
        if init:
            ctx.add_init_script(init)
        pg = ctx.new_page()
        pg.errs = []
        pg.on('pageerror', lambda e: pg.errs.append('pageerror: ' + str(e)))
        pg.on('console', lambda m: pg.errs.append('console: ' + m.text) if m.type == 'error' and not m.location.get('url', '').startswith(('http:', 'https:')) else None)
        pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
        pg.goto('file://' + str(profil[0]))
        pg.wait_for_function('!!window.RPMM && !!window.__RP', timeout=30000)
        assert pg.evaluate('RPMM.ready.then(() => true)') is True
        return pg
    yield ouvrir
    for c in ctxs:
        try:
            c.close()
        except Exception:        # déjà fermé par le test
            pass


# ---------- les refus de la ligne de commande : code non nul, rien d'écrit, pas de temporaire ----------
def test_the_command_line_refusals_write_nothing(tmp_path):
    avant = sorted((p.name, p.stat().st_mtime_ns) for p in DIST.iterdir())
    ok_js, ok_css = tmp_path / 'x.js', tmp_path / 'x.css'
    ok_js.write_text('1;', encoding='utf-8')
    ok_css.write_text('body { color: red }', encoding='utf-8')
    out = tmp_path / 'sortie.html'
    P = ['--profile', 'mission-map', '--out', out]
    cas = [(['--profile', 'inconnu', '--out', out], r'profil inconnu'),
           (['--profile', 'mission-map', '--out', DIST / 'mm_essai.html'], r'sous dist/'),
           (['--profile', 'mission-map', '--out', DIST / '..' / 'dist' / 'sous' / 'mm_essai.html'], r'sous dist/'),
           (['--profile', 'mission-map', '--out', DIST / 'dcs_route_planner.html'], r'sous dist/'),
           (['--profile', 'mission-map'], r'exige --out'),
           (['--add-js', ok_js], r'qu.avec --profile'), (['--add-css', ok_css], r'qu.avec --profile'), (['--title', 'x'], r'qu.avec --profile'), (['--out', out], r'qu.avec --profile'),
           (['--title', ''], r'qu.avec --profile'), (['--out', ''], r'qu.avec --profile'),
           (P + ['--add-js', tmp_path / 'absent.js'], r'illisible'),
           (P + ['--title', 'a<b'], r'ni « < » ni « > »'), (P + ['--title', 'a>b'], r'ni « < » ni « > »'), (P + ['--title', '<!--<script>'], r'ni « < » ni « > »'),
           (P + ['--title', ''], r'valeur vide'), (['--profile', 'mission-map', '--out', '', '--title', 'x'], r'exige --out'),
           (P + ['--add-css', ''], r'valeur vide'), (P + ['--add-js', ''], r'valeur vide')]
    for nom, txt, msg in (('c1.js', 'var a = "<!--";', '<!--'), ('c2.js', 'var a = "<script>";', '<script'), ('c3.js', 'var a = "</SCRIPT>";', '</script'), ('c4.js', 'var a = "<Script src=x>";', '<script'),
                          ('c5.css', 'a::after { content: "</style>" }', '</style'), ('c6.css', '/* <!-- */ body { color: red }', '<!--')):
        (tmp_path / nom).write_text(txt, encoding='utf-8')
        cas.append((P + ['--add-js' if nom.endswith('js') else '--add-css', tmp_path / nom], re.escape(msg)))
    entrees = sorted(p.name for p in tmp_path.iterdir())
    for args, msg in cas:
        r = lancer(args, tmp_path)
        assert r.returncode != 0, args
        assert re.search(msg, r.stderr + r.stdout), (args, r.stderr[-300:])
    assert not out.exists() and not (DIST / 'mm_essai.html').exists() and not (DIST / 'sous').exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == entrees, 'aucun fichier ni temporaire de plus'
    assert sorted((p.name, p.stat().st_mtime_ns) for p in DIST.iterdir()) == avant


@needs_node
def test_an_invalid_added_script_leaves_neither_the_output_nor_a_temporary_file(tmp_path):
    bad = tmp_path / 'bad.js'
    bad.write_text('function (', encoding='utf-8')
    out = tmp_path / 'sous' / 'sortie.html'
    r = lancer(['--profile', 'mission-map', '--out', out, '--add-js', bad], tmp_path)
    assert r.returncode != 0 and 'Syntaxe JS invalide' in r.stderr and '--add-js' in r.stderr
    assert not out.exists() and sorted(p.name for p in out.parent.iterdir()) == [], 'ni --out, ni .part, ni .check.js'
    # et sans erreur : seule la page s'écrit
    ok = tmp_path / 'ok.js'
    ok.write_text('1;', encoding='utf-8')
    r = lancer(['--profile', 'mission-map', '--out', out, '--add-js', ok], tmp_path)
    assert r.returncode == 0 and sorted(p.name for p in out.parent.iterdir()) == ['sortie.html']


def test_a_symlink_into_dist_is_refused_too(tmp_path):
    lien = tmp_path / 'lien'
    try:
        lien.symlink_to(DIST, target_is_directory=True)
    except OSError:
        pytest.skip('liens symboliques indisponibles')
    r = lancer(['--profile', 'mission-map', '--out', lien / 'mm_essai.html'], tmp_path)
    assert r.returncode != 0 and 'sous dist/' in r.stderr
    assert not (DIST / 'mm_essai.html').exists()


# ---------- la page sur disque ----------
def test_the_page_on_disk_has_no_guard_the_profile_mark_and_the_blocks_in_place(profil):
    _, h = profil
    assert '<body data-theme="cw-nato" data-profile="mission-map">\n' in h
    assert 'data-lang-key="lang_v1"' not in h, 'la garde du module seul ne doit pas être là'
    assert h.count('<title>') == 1 and '<title>Carte de mission &amp; « test » __APP_VERSION__</title>' in h
    head_end = h.index('</head>')
    store = h.index('<script data-profile="mission-map">')
    assert store < h.index('<style data-profile="mission-map">') < h.index('data-profile-add="css"') < head_end, 'le stockage du profil, puis sa feuille, puis le CSS ajouté, dans le <head>'
    assert h.index('--mm-ordre: a') < h.index('--mm-ordre: b') < head_end
    assert '﻿' not in h[h.index('data-profile-add="css"'):head_end], "le BOM du CSS ajouté n'entre pas dans la feuille"
    assert store < h.index('window.RPMM = '), "le stockage du profil passe avant le script de l'App"
    fin = h.rindex('</body>')
    assert h.rindex('<script data-profile-add="js">') < fin and h.index("window.__mm_ordre = ['a']") < h.index("window.__mm_ordre.push('b')")
    assert h.rindex('window.RPMM = Object.freeze(') < h.index('data-profile-add="js"'), "window.RPMM est posé à la fin du script de l'App, avant le JS ajouté"
    assert h.count('window.RPMM = ') == 1
    assert h.index('window.RPMM = Object.freeze(') < h.index('if (window.__RP) fire();'), 'RPMM est posé avant que ready se résolve, la page déjà démarrée ou non'
    style = h[h.index('<style data-profile="mission-map">'):h.index('</style>', h.index('<style data-profile="mission-map">'))]
    assert not any(t in style for t in ('tbm-list-theme', 'tbm-list-theatre', '#theatre', '#theme')), 'la feuille du profil ne touche ni au Thème ni au théâtre'
    assert h.count("document.title = 'Route Planner") == 0 and h.count('document.title = "Carte de mission & « test » __APP_VERSION__";') == 1


def test_the_normal_page_carries_nothing_of_the_profile():
    n = (DIST / 'dcs_route_planner.html').read_text(encoding='utf-8')
    assert 'RPMM' not in n and 'data-profile="mission-map"' not in n and 'rpmm:ready' not in n
    assert "Object.defineProperty(window, 'localStorage'" not in n and "const PFX = 'mm.'" not in n
    assert n.count('data-lang-key="lang_v1"') == 1


# ---------- ce qui disparaît, ce qui reste ----------
@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_the_listed_elements_are_hidden_and_the_reading_tools_stay(ouvre, w, h, touch):
    pg = ouvre(w, h, touch)
    for sel in MASQUES:
        r = pg.evaluate("(s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).display : null; }", sel)
        assert r == 'none', (sel, r, w)          # masqués, pas retirés : l'élément existe
    for sel in VISIBLES:
        r = pg.evaluate("(s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [getComputedStyle(e).display, b.width, b.height]; }", sel)
        assert r is not None and r[0] != 'none' and r[1] > 0 and r[2] > 0, (sel, r, w)
    th = pg.evaluate("(() => { const e = document.querySelector(%r); const b = e.getBoundingClientRect(); return [e.className, getComputedStyle(e).display, b.width, b.height, e.textContent.trim(), "
                     "document.getElementById('theatre').selectedOptions[0].textContent.trim()]; })()" % THEATRE_BOUTON)
    assert 'tbm-trigger' in th[0] and th[1] != 'none' and th[2] > 0 and th[3] > 0 and th[4] == th[5] == 'Caucasus', th
    if touch:
        assert pg.evaluate("matchMedia('(pointer: coarse)').matches") is True
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES + [(320, 640, True)])        # à 412 et 320, le menu « ⋯ » existe : il propose le Thème
def test_the_theme_is_offered_in_the_bar_and_the_overflow_menu(ouvre, w, h, touch):
    pg = ouvre(w, h, touch)
    more = pg.evaluate("(() => { const b = document.querySelector('.tb-more-btn'); return !!b && getComputedStyle(b).display !== 'none'; })()")
    assert more == (w < 1280), (w, more)        # absent à 1280, présent à 412 et 320 (débordement ordinaire de la barre)
    btn = pg.evaluate("(() => { const e = document.querySelector('[aria-controls=\"tbm-list-theme\"]'); const b = e.getBoundingClientRect(); return [getComputedStyle(e).display, b.width, b.height]; })()")
    if more:        # le menu « ⋯ » propose une ligne Thème (le bouton de la barre y est replié)
        pg.click('.tb-more-btn')
        pg.wait_for_function("!!document.querySelector('.tb-more-panel')")
        rows = pg.evaluate("Array.from(document.querySelectorAll('.tb-more-panel [role=menuitem]')).map(e => e.textContent.trim())")
        assert any(re.search(r'th[eè]me|theme', r, re.I) for r in rows), rows
    else:
        assert btn[0] != 'none' and btn[1] > 0 and btn[2] > 0, (btn, w)
    if w == 1280:
        avant = pg.evaluate("document.body.dataset.theme")
        pg.click('[aria-controls="tbm-list-theme"]')
        pg.wait_for_function("!!document.querySelector('.tbm-panel:not(.tb-more-panel)')")
        cible = pg.evaluate("(() => { const o = Array.from(document.querySelectorAll('.tbm-panel:not(.tb-more-panel) .tbm-opt')).find(e => e.getAttribute('aria-selected') !== 'true' && e.getAttribute('aria-disabled') !== 'true'); return o ? document.getElementById('theme').options[Number(o.getAttribute('data-i'))].value : null; })()")
        assert cible and cible != avant, (cible, avant)
        pg.click('.tbm-panel:not(.tb-more-panel) .tbm-opt[aria-selected="false"]:not([aria-disabled="true"])')
        pg.wait_for_function("(t) => document.body.dataset.theme === t", arg=cible)
        reel = pg.evaluate(REEL)
        assert reel.get('mm.theme_v1') == cible, (cible, sorted(reel))
        assert 'theme_v1' not in reel, sorted(reel)
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_the_theatre_list_is_free_by_hand(ouvre, w, h, touch):
    pg = ouvre(w, h, touch)
    r = pg.evaluate("(() => { const e = document.querySelector(%r); const b = e.getBoundingClientRect();"
                    " return { vis: getComputedStyle(e).display, pe: getComputedStyle(e).pointerEvents, tab: e.tabIndex, aria: e.getAttribute('aria-disabled'), x: b.x + b.width / 2, y: b.y + b.height / 2 }; })()" % THEATRE_BOUTON)
    assert r['vis'] != 'none' and r['pe'] != 'none' and r['tab'] >= 0 and r['aria'] is None, r
    pg.mouse.click(r['x'], r['y'])
    pg.wait_for_function("!!document.querySelector('.tbm-panel:not(.tb-more-panel)')")
    assert pg.evaluate("document.querySelector(%r).getAttribute('aria-expanded')" % THEATRE_BOUTON) == 'true'
    pg.locator('.tbm-panel:not(.tb-more-panel) .tbm-opt', has_text=re.compile(r'Germany|Allemagne')).first.click()
    pg.wait_for_function("RPMM.state().theatre === 'GermanyCW'")
    pg.wait_for_function("document.querySelector(%r).textContent.trim() === document.getElementById('theatre').selectedOptions[0].textContent.trim() && document.getElementById('theatre').value === 'GermanyCW'" % THEATRE_BOUTON)
    assert pg.evaluate(REEL).get('mm.mp_theatre_v1') == '{"theatre":"GermanyCW"}'
    pg.evaluate("document.activeElement && document.activeElement.blur()")
    atteint = False
    for _ in range(40):      # le clavier s'y pose
        pg.keyboard.press('Tab')
        if pg.evaluate("document.activeElement === document.querySelector(%r)" % THEATRE_BOUTON):
            atteint = True
            break
    assert atteint, 'Tab atteint le bouton du théâtre'
    pg.evaluate("RPMM.setTheatre('Syria')")        # RPMM.setTheatre marche toujours, et le bouton suit
    assert pg.evaluate('RPMM.state().theatre') == 'Syria'
    pg.wait_for_function("document.querySelector(%r).textContent.trim() === document.getElementById('theatre').selectedOptions[0].textContent.trim() && document.getElementById('theatre').value === 'Syria'" % THEATRE_BOUTON)
    assert pg.errs == [], pg.errs


@needs_pw
def test_the_page_opens_alone_with_the_title_and_without_console_errors(ouvre):
    pg = ouvre()
    assert pg.evaluate("document.title") == TITRE, 'le titre posé par --title doit durer après le démarrage du Route Planner'
    assert pg.evaluate("document.querySelector('title').textContent") == TITRE
    assert pg.evaluate("document.body.dataset.profile") == 'mission-map'
    pg.evaluate("document.getElementById('btn-lang').click()")      # l'application des textes remet le titre : celui du profil reste (setLang est synchrone)
    assert pg.evaluate("document.title") == TITRE
    assert pg.evaluate("window.top === window && !document.documentElement.classList.contains('mp-in-shell')") is True
    assert pg.errs == [], pg.errs


@needs_pw
def test_the_theatre_label_follows_the_language_without_a_literal(ouvre):
    pg = ouvre(lang='fr')
    r = pg.evaluate("[document.querySelector(%r).textContent.trim(), document.getElementById('theatre').selectedOptions[0].textContent.trim(), document.documentElement.lang]" % THEATRE_BOUTON)
    assert r[0] == r[1] and r[0] != '' and r[2] == 'fr', r
    assert pg.errs == [], pg.errs


# ---------- le stockage à part : « mm. » devant chaque clé, sauf la langue ----------
@needs_pw
def test_every_key_the_page_reads_or_writes_is_prefixed_except_the_language(ouvre):
    pg = ouvre(seed=('route_state_v1', SENTINELLE))
    # la page lit sa propre clé, pas celle de Mission Plan : la route d'avant n'a pas été prise pour la sienne
    assert pg.evaluate("localStorage.getItem('route_state_v1')") != SENTINELLE
    pg.evaluate("RPMM.setTheatre('GermanyCW')")
    pg.evaluate("() => { setTapMode('draw'); drSetTool('line'); DR.free = true; drSyncUi(); }")
    pg.wait_for_function("tapMode === 'draw'")
    r = pg.evaluate("(() => { const b = document.getElementById('map').getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })()")
    pg.mouse.move(r[0] - 120, r[1])
    pg.mouse.down()
    for i in range(1, 25):
        pg.mouse.move(r[0] - 120 + i * 10, r[1] + (40 if i % 2 else -40))
    pg.mouse.up()
    pg.wait_for_function("CF_LAYERS.some(l => l.items.length > 0)")
    reel = pg.evaluate(REEL)
    autres = sorted(k for k in reel if not k.startswith('mm.') and k not in ('lang_v1', 'route_state_v1'))
    assert autres == [], autres
    assert reel['route_state_v1'] == SENTINELLE, "la clé de Mission Plan posée avant l'ouverture reste intacte"
    assert reel['lang_v1'] == 'en'
    for k in ('mm.route_state_v1', 'mm.route_set_v1', 'mm.mp_theatre_v1', 'mm.mp_units_v1', 'mm.mp_nav_v1', 'mm.route_layers_v1'):
        assert k in reel, (k, sorted(reel))
    assert reel['mm.mp_theatre_v1'] == '{"theatre":"GermanyCW"}'
    # le même objet vu de la page : sans préfixe, sans la clé d'avant
    vu = pg.evaluate("Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i)).sort()")
    assert 'route_state_v1' in vu and 'mm.route_state_v1' not in vu and 'lang_v1' in vu and len(vu) == len(reel) - 1, vu
    assert pg.errs == [], pg.errs


@needs_pw
def test_storage_events_are_translated_and_other_keys_are_ignored(ouvre):
    pg = ouvre(seed=('route_state_v1', SENTINELLE))
    r = pg.evaluate("""() => {
      const seen = [], f = e => seen.push(e.key), mk = k => new StorageEvent('storage', { key: k, newValue: 'x' });
      window.addEventListener('storage', f);
      ['mm.zz_essai', 'zz_essai', 'lang_v1', null].forEach(k => window.dispatchEvent(mk(k)));
      window.removeEventListener('storage', f);
      window.dispatchEvent(mk('mm.zz_essai'));
      return seen; }""")
    assert r == ['zz_essai', 'lang_v1', None], r
    pg.evaluate("localStorage.setItem('zz_essai', '1')")
    assert pg.evaluate(REEL).get('mm.zz_essai') == '1'
    pg.evaluate("localStorage.clear()")        # clear() ne vide que le profil : la langue et la clé de Mission Plan restent
    reel = pg.evaluate(REEL)
    assert sorted(reel) == ['lang_v1', 'route_state_v1'] and reel['route_state_v1'] == SENTINELLE
    assert pg.errs == [], pg.errs


# ---------- window.RPMM ----------
@needs_pw
def test_rpmm_contract_names_types_identity_and_readiness(ouvre):
    pg = ouvre()
    assert pg.evaluate("RPMM.contract") == 2
    assert pg.evaluate("RPMM.version") == VERSION
    assert pg.evaluate("Object.isFrozen(RPMM)") is True
    for nom in FONCTIONS + LECTURES:
        assert pg.evaluate("typeof RPMM[%r]" % nom) == 'function', nom
    for nom in FONCTIONS:        # la même fonction que celle du Route Planner, pas une copie
        assert pg.evaluate("RPMM[%r] === window[%r]" % (nom, nom)) is True, nom
    assert pg.evaluate("Object.keys(RPMM).sort().join()") == ','.join(sorted(['contract', 'version', 'map', 'state', 'ready', 'layers', 'lang', 'theatres'] + FONCTIONS))
    assert pg.evaluate("RPMM.ready instanceof Promise") is True
    assert pg.evaluate("RPMM.map() === __RP.map && RPMM.map() instanceof L.Map && RPMM.state() === __RP.S") is True
    assert pg.evaluate("(() => { try { RPMM.contract = 3; RPMM.extra = 1; } catch (e) {} return RPMM.contract === 2 && RPMM.extra === undefined; })()") is True
    assert pg.errs == [], pg.errs


@needs_pw
def test_rpmm_contract2_readings_return_the_current_values(ouvre):
    pg = ouvre()
    assert pg.evaluate("RPMM.layers() === CF_LAYERS") is True
    assert pg.evaluate("RPMM.theatres() === THEATRES && Array.isArray(RPMM.theatres())") is True
    pg.evaluate("RPMM.setLang('en')")
    assert pg.evaluate("RPMM.lang()") == 'en'
    assert pg.evaluate("RPMM.lang() === CURRENT_LANG") is True
    assert pg.errs == [], pg.errs


@needs_pw
def test_rpmm_ready_event_fires_once_when_the_map_is_created(ouvre):
    init = "window.__ev = []; document.addEventListener('rpmm:ready', () => window.__ev.push([!!window.__RP, !!window.__RP && !!window.__RP.map, typeof window.RPMM]));"
    pg = ouvre(init=init)
    assert pg.evaluate("window.__ev") == [[True, True, 'object']]        # une fois, la carte créée, l'interface posée
    assert pg.evaluate("document.documentElement.getAttribute('data-mm-pret')") == 'true'      # un écouteur posé par le JS ajouté, avant le démarrage, l'a reçu aussi


@needs_pw
def test_rpmm_set_theatre_changes_the_state(ouvre):
    pg = ouvre()
    avant = pg.evaluate("RPMM.state().theatre")
    ids = pg.evaluate("Array.from(document.getElementById('theatre').options).map(o => o.value)")
    autre = next(i for i in ids if i != avant)
    pg.evaluate("(t) => RPMM.setTheatre(t)", autre)
    assert pg.evaluate("RPMM.state().theatre") == autre != avant
    assert pg.evaluate("document.getElementById('theatre').value") == autre
    assert pg.errs == [], pg.errs


# ---------- les blocs d'essai ----------
@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_the_added_css_and_js_blocks_apply_in_the_given_order(ouvre, w, h, touch):
    pg = ouvre(w, h, touch)
    assert pg.evaluate("getComputedStyle(document.body).getPropertyValue('--mm-essai').trim()") == 'un'      # la première règle du premier fichier, enregistré avec un BOM
    assert pg.evaluate("getComputedStyle(document.body).getPropertyValue('--mm-ordre').trim()") == 'b'
    assert pg.evaluate("getComputedStyle(document.getElementById('map')).outlineColor") == 'rgb(1, 2, 3)'
    assert pg.evaluate("window.__mm_ordre") == ['a', 'b']
    assert pg.evaluate("document.documentElement.getAttribute('data-mm-essai')") == 'object/loading'     # le JS ajouté tourne après le script de l'App : RPMM existe déjà
    assert pg.errs == [], pg.errs


# ---------- le Route Planner du shell : même résultat, même théâtre masqué ----------
@needs_pw
def test_toMGRS_equals_the_one_of_the_route_planner_opened_by_the_shell(browser, ouvre):
    pg = ouvre()
    mm = pg.evaluate("(p) => RPMM.toMGRS(p[0], p[1])", list(POINT))
    th_mm = pg.evaluate("getComputedStyle(document.getElementById('theatre')).display")
    pg.context.close()
    assert isinstance(mm, str) and re.match(r'^\d{1,2}[C-X][A-Z]{2}\d+$', mm.replace(' ', '')), mm
    pg2, fr = open_rp(browser)
    assert fr.evaluate("(p) => toMGRS(p[0], p[1])", list(POINT)) == mm
    assert fr.evaluate("getComputedStyle(document.getElementById('theatre')).display") == th_mm      # le profil ne touche pas au <select> du théâtre


# ---------- le profil « mission-generator » : la même page et la même interface, son stockage (« mg. ») et le choix OTAN ou silhouettes ----------
@pytest.fixture(scope='module')
def pages_nues(tmp_path_factory):
    """Les deux profils sans rien d'ajouté, construits dans un dossier temporaire : {profil: (chemin, texte)}."""
    d = tmp_path_factory.mktemp('profils')
    pages = {}
    for p in ('mission-map', 'mission-generator'):
        out = d / (p + '.html')
        r = lancer(['--profile', p, '--out', out], d)
        assert r.returncode == 0, r.stderr[-600:]
        pages[p] = (out, out.read_text(encoding='utf-8'))
    return pages


def ouvrir_nue(browser, chemin, seed=None):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
    ctx.add_init_script("try{localStorage.setItem('lang_v1','en')}catch(e){}")
    if seed:
        ctx.add_init_script("try{if(!sessionStorage.getItem('seme')){localStorage.setItem(%r, %r);sessionStorage.setItem('seme','1')}}catch(e){}" % tuple(seed))
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append('pageerror: ' + str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto('file://' + str(chemin))
    pg.wait_for_function('!!window.RPMM && !!window.__RP', timeout=30000)
    return pg


def test_the_two_profile_pages_differ_only_by_their_name_and_prefix(pages_nues):
    mm, mg = pages_nues['mission-map'][1], pages_nues['mission-generator'][1]
    assert mg.count("const PFX = 'mg.'") == 1 and "const PFX = 'mm.'" not in mg and mm.count("const PFX = 'mm.'") == 1
    assert '<body data-theme="cw-nato" data-profile="mission-generator">\n' in mg
    for marque in ('data-profile="%s"',):
        mg = mg.replace(marque % 'mission-generator', marque % 'mission-map')
    assert mg.replace("const PFX = 'mg.'", "const PFX = 'mm.'") == mm


@needs_pw
def test_mission_generator_has_its_own_storage_the_same_contract_and_silhouettes(browser, pages_nues):
    interfaces = {}
    for p in ('mission-map', 'mission-generator'):
        pg = ouvrir_nue(browser, pages_nues[p][0])
        interfaces[p] = pg.evaluate("[RPMM.contract, RPMM.version, Object.isFrozen(RPMM), Object.keys(RPMM).sort().map(k => k + ':' + typeof RPMM[k]).join()]")
        assert pg.errs == [], pg.errs
        pg.context.close()
    assert interfaces['mission-generator'] == interfaces['mission-map'] and interfaces['mission-map'][0] == 2
    pg = ouvrir_nue(browser, pages_nues['mission-generator'][0], seed=('mm.rp_display_v1', '{"symSet":"sil"}'))
    assert pg.evaluate('DISP.symSet') == 'nato'        # le réglage de Mission Map n'est pas le sien
    pg.evaluate("""() => { CF_LAYERS.length = 0;
        CF_LAYERS.push({ id: 'L1', name: 'x', visible: true, source: { kind: 'drawn', file: '' }, items: [cfItem({ id: 's1', type: 'symbol', name: 'T', lat: 42.1, lon: 43.7, sidc: 'SHGPEVATH------', style: 'fill', size: 'm', formation: '' })] });
        drawLayers(); }""")
    silhouettes = "document.querySelectorAll('.sil-ic').length"
    assert pg.evaluate(silhouettes) == 0
    pg.click('#btn-display')
    pg.wait_for_function('DSP.open')
    assert pg.evaluate("Array.from(document.querySelectorAll('#dsp-panel [data-ss]')).map(b => b.getAttribute('data-ss'))") == ['nato', 'sil']
    pg.click('#dsp-panel [data-ss=sil]')
    pg.wait_for_function("DISP.symSet === 'sil' && " + silhouettes + " === 1")
    reel = pg.evaluate(REEL)
    assert '"symSet":"sil"' in reel['mg.rp_display_v1'] and reel['mm.rp_display_v1'] == '{"symSet":"sil"}', sorted(reel)
    assert sorted(k for k in reel if not k.startswith('mg.')) == ['lang_v1', 'mm.rp_display_v1'], sorted(reel)
    assert pg.errs == [], pg.errs
    pg.context.close()
    # Mission Map n'offre toujours pas les silhouettes
    pg = ouvrir_nue(browser, pages_nues['mission-map'][0])
    pg.click('#btn-display')
    pg.wait_for_function('DSP.open')
    assert pg.evaluate("document.querySelectorAll('#dsp-panel [data-ss]').length") == 0
    pg.context.close()


@needs_pw
def test_mission_map_draws_no_silhouette_even_when_its_setting_says_so(browser, pages_nues):
    pg = ouvrir_nue(browser, pages_nues['mission-map'][0], seed=('mm.rp_display_v1', '{"symSet":"sil"}'))
    assert pg.evaluate('DISP.symSet') == 'sil'        # la clé est lue, sans effet
    pg.evaluate("""() => { CF_LAYERS.length = 0;
        CF_LAYERS.push({ id: 'L1', name: 'x', visible: true, source: { kind: 'drawn', file: '' }, items: [cfItem({ id: 's1', type: 'symbol', name: 'T', lat: 42.1, lon: 43.7, sidc: 'SHGPEVATH------', style: 'fill', size: 'm', formation: '' })] });
        drawLayers(); }""")
    assert pg.evaluate("[document.querySelectorAll('.ms-ic').length, document.querySelectorAll('.sil-ic, .sil-t').length]") == [1, 0]
    assert pg.errs == [], pg.errs
    pg.context.close()
