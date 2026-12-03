"""Le contrat du profil « Mission Map » du Route Planner (MP-V2.1.0+42) : `python3 build_route_planner.py --profile mission-map --out <fichier>`.
Ce fichier tient le contrat du profil, il vit autant que lui : la page se construit dans un dossier temporaire (jamais sous dist/), avec un --add-css, un --add-js et un --title d'essai écrits ici ;
elle s'ouvre SEULE (file://, chromium, requêtes externes bloquées, sans tuiles), à 1280 x 800 et à 412 x 915 au doigt. Les contrôles passent par le DOM et les fichiers.
Sections : les refus de la ligne de commande, la page sur disque, ce qui est masqué et ce qui reste, window.RPMM (contrat 1), les blocs d'essai, le Route Planner du shell (même MGRS, même théâtre masqué)."""
import re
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
TITRE = 'Carte de mission <essai> & « test »'
TAILLES = [(1280, 800, False), (412, 915, True)]

# Ce que le profil masque (règle 3 : exactement cette liste) et ce qui reste ; display calculé
MASQUES = ['#btn-save', '#btn-export-menu', '#btn-clear', '.tb-files-end', '.tb-classif', '#theme',
           '#tapmode .tb-btn[data-tap="wp"]', '#tapmode .tb-btn[data-tap="ref"]',
           '#panel .ed-section[data-section="route"]', '#panel .ed-section[data-section="refs"]', '#panel .ed-section[data-section="nav"]', '#panel #sec-layers',
           '#tab-bar']
VISIBLES = ['#tapmode .tb-btn[data-tap="read"]', '#tapmode .tb-btn[data-tap="draw"]', '#tapmode .tb-btn[data-tap="ruler"]', '#btn-open', '#btn-display', '#map']
# Le sélecteur de théâtre : le <select id="theatre"> est masqué par le Route Planner lui-même (select[data-tbm-src]) ; ce qui se voit est le bouton qui le remplace, juste avant lui
THEATRE_BOUTON = "document.getElementById('theatre').previousElementSibling"
FONCTIONS = ['setTheatre', 'toMGRS', 'toDMS', 'legInfo', 'declAt', 'navYear', 'rpDissD0', 'dissCells', 'dissKind', 'fmtDist', 'fmtVar']
POINT = (42.1, 43.7)        # un point fixe du Caucase, pour toMGRS

CSS_1 = "body { --mm-essai: un; --mm-ordre: a; }\n"
CSS_2 = "body { --mm-ordre: b; }\n#map { outline: 3px solid rgb(1, 2, 3); }\n"
JS_1 = "window.__mm_ordre = ['a']; document.documentElement.setAttribute('data-mm-essai', typeof window.RPMM + '/' + document.readyState);\n"
JS_2 = "window.__mm_ordre.push('b'); document.addEventListener('rpmm:ready', () => document.documentElement.setAttribute('data-mm-pret', String(!!window.__RP)));\n"


@pytest.fixture(scope='module')
def profil(tmp_path_factory):
    """La page du profil, construite une fois dans un dossier temporaire avec les blocs d'essai ; rend (chemin, texte)."""
    d = tmp_path_factory.mktemp('profil_mm')
    for nom, txt in (('a.css', CSS_1), ('b.css', CSS_2), ('a.js', JS_1), ('b.js', JS_2)):
        (d / nom).write_text(txt, encoding='utf-8')
    out = d / 'mission_map.html'
    r = subprocess.run([sys.executable, '-B', str(BUILD), '--profile', 'mission-map', '--out', str(out), '--add-css', str(d / 'a.css'), '--add-css', str(d / 'b.css'),
                        '--add-js', str(d / 'a.js'), '--add-js', str(d / 'b.js'), '--title', TITRE], capture_output=True, text=True, cwd=str(d))
    assert r.returncode == 0, r.stderr[-600:]
    assert out.is_file()
    return out, out.read_text(encoding='utf-8')


def ouvrir(br, page, w, h, touch, init=''):
    """La page du profil, seule : requêtes externes bloquées (les tuiles), erreurs de page et de console relevées (hors les ressources externes refusées par le banc)."""
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch)
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    pg.errs, pg.externes = [], []
    pg.on('pageerror', lambda e: pg.errs.append('pageerror: ' + str(e)))
    pg.on('console', lambda m: pg.errs.append('console: ' + m.text) if m.type == 'error' and not m.location.get('url', '').startswith(('http:', 'https:')) else None)

    def route(r):
        u = r.request.url
        if u.startswith(('file:', 'data:', 'blob:')):
            return r.continue_()
        pg.externes.append(u)
        return r.abort()
    pg.route('**/*', route)
    pg.goto('file://' + str(page))
    pg.wait_for_function('!!window.RPMM && !!window.__RP', timeout=30000)
    assert pg.evaluate('RPMM.ready.then(() => true)') is True
    return pg


# ---------- les refus de la ligne de commande : code non nul, aucun fichier ----------
def test_the_command_line_refusals_write_nothing(tmp_path):
    avant = sorted((p.name, p.stat().st_mtime_ns) for p in DIST.iterdir())
    js = tmp_path / 'x.js'
    js.write_text('1;', encoding='utf-8')
    out = tmp_path / 'sortie.html'
    cas = [(['--profile', 'inconnu', '--out', str(out)], r'profil inconnu'),
           (['--profile', 'mission-map', '--out', str(DIST / 'mm_essai.html')], r'sous dist/'),
           (['--profile', 'mission-map', '--out', str(DIST / '..' / 'dist' / 'sous' / 'mm_essai.html')], r'sous dist/'),
           (['--profile', 'mission-map', '--out', str(DIST / 'dcs_route_planner.html')], r'sous dist/'),
           (['--profile', 'mission-map'], r'exige --out'),
           (['--add-js', str(js)], r'qu.avec --profile'),
           (['--add-css', str(js)], r'qu.avec --profile'),
           (['--title', 'x'], r'qu.avec --profile'),
           (['--out', str(out)], r'qu.avec --profile'),
           (['--profile', 'mission-map', '--out', str(out), '--add-js', str(tmp_path / 'absent.js')], r'illisible')]
    for args, msg in cas:
        r = subprocess.run([sys.executable, '-B', str(BUILD)] + args, capture_output=True, text=True, cwd=str(tmp_path))
        assert r.returncode != 0, args
        assert re.search(msg, r.stderr + r.stdout), (args, r.stderr[-300:])
    assert not out.exists() and not (DIST / 'mm_essai.html').exists() and not (DIST / 'sous').exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ['x.js']
    assert sorted((p.name, p.stat().st_mtime_ns) for p in DIST.iterdir()) == avant


def test_a_symlink_into_dist_is_refused_too(tmp_path):
    lien = tmp_path / 'lien'
    try:
        lien.symlink_to(DIST, target_is_directory=True)
    except OSError:
        pytest.skip('liens symboliques indisponibles')
    r = subprocess.run([sys.executable, '-B', str(BUILD), '--profile', 'mission-map', '--out', str(lien / 'mm_essai.html')], capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode != 0 and 'sous dist/' in r.stderr
    assert not (DIST / 'mm_essai.html').exists()


# ---------- la page sur disque ----------
def test_the_page_on_disk_has_no_guard_the_profile_mark_and_the_blocks_in_place(profil):
    _, h = profil
    assert '<body data-theme="cw-nato" data-profile="mission-map">\n' in h
    assert 'data-lang-key="lang_v1"' not in h, 'la garde du module seul ne doit pas être là'
    assert h.count('<title>') == 1 and '<title>' + 'Carte de mission &lt;essai&gt; &amp; « test »' + '</title>' in h
    head_end = h.index('</head>')
    assert h.index('data-profile-add="css"') < head_end and h.index('data-profile="mission-map">\n/*') < h.index('data-profile-add="css"')
    assert h.index('--mm-ordre: a') < h.index('--mm-ordre: b') < head_end
    fin = h.rindex('</body>')
    assert h.rindex('<script data-profile-add="js">') < fin and h.index("window.__mm_ordre = ['a']") < h.index("window.__mm_ordre.push('b')")
    assert h.rindex('window.RPMM = Object.freeze(') < h.index('data-profile-add="js"'), 'window.RPMM est posé à la fin du script de l\'App, avant le JS ajouté'
    assert h.count('window.RPMM = ') == 1


def test_the_normal_page_carries_nothing_of_the_profile():
    n = (DIST / 'dcs_route_planner.html').read_text(encoding='utf-8')
    assert 'RPMM' not in n and 'data-profile' not in n and 'rpmm:ready' not in n
    assert n.count('data-lang-key="lang_v1"') == 1


# ---------- ce qui disparaît, ce qui reste ----------
@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_the_listed_elements_are_hidden_and_the_reading_tools_stay(browser, profil, w, h, touch):
    pg = ouvrir(browser, profil[0], w, h, touch)
    for sel in MASQUES:
        r = pg.evaluate("(s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).display : null; }", sel)
        assert r == 'none', (sel, r, w)          # masqués, pas retirés : l'élément existe
    for sel in VISIBLES:
        r = pg.evaluate("(s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [getComputedStyle(e).display, b.width, b.height]; }", sel)
        assert r is not None and r[0] != 'none' and r[1] > 0 and r[2] > 0, (sel, r, w)
    th = pg.evaluate("(() => { const e = %s; const b = e.getBoundingClientRect(); return [e.className, getComputedStyle(e).display, b.width, b.height, e.textContent.trim()]; })()" % THEATRE_BOUTON)
    assert 'tbm-trigger' in th[0] and th[1] != 'none' and th[2] > 0 and th[3] > 0 and th[4] == 'Caucasus', th
    if touch:
        assert pg.evaluate("matchMedia('(pointer: coarse)').matches") is True
    assert pg.errs == [], pg.errs


@needs_pw
def test_the_page_opens_alone_with_the_title_and_without_console_errors(browser, profil):
    pg = ouvrir(browser, profil[0], 1280, 800, False)
    assert pg.evaluate("document.title") == TITRE, 'le titre posé par --title doit durer après le démarrage du Route Planner'
    assert pg.evaluate("document.body.dataset.profile") == 'mission-map'
    pg.evaluate("document.getElementById('btn-lang').click()")      # l'application des textes remet le titre : celui du profil reste
    pg.wait_for_timeout(300)
    assert pg.evaluate("document.title") == TITRE
    assert pg.evaluate("window.top === window && !document.documentElement.classList.contains('mp-in-shell')") is True
    assert pg.errs == [], pg.errs
    assert pg.externes, 'le banc doit avoir vu (et refusé) les tuiles : la page a bien tourné sans réseau'


# ---------- window.RPMM ----------
@needs_pw
def test_rpmm_contract_names_types_identity_and_readiness(browser, profil):
    pg = ouvrir(browser, profil[0], 1280, 800, False)
    assert pg.evaluate("RPMM.contract") == 1
    assert pg.evaluate("RPMM.version") == 'MP-V%s+%d' % (SUITE_VERSION, DEV_BUILD) and DEV_BUILD > 0
    assert pg.evaluate("Object.isFrozen(RPMM)") is True
    for nom in FONCTIONS + ['map', 'state']:
        assert pg.evaluate("typeof RPMM[%r]" % nom) == 'function', nom
    for nom in FONCTIONS:        # la même fonction que celle du Route Planner, pas une copie
        assert pg.evaluate("RPMM[%r] === window[%r]" % (nom, nom)) is True, nom
    assert pg.evaluate("Object.keys(RPMM).sort().join()") == ','.join(sorted(['contract', 'version', 'map', 'state', 'ready'] + FONCTIONS))
    assert pg.evaluate("RPMM.ready instanceof Promise") is True
    assert pg.evaluate("RPMM.map() === __RP.map && RPMM.map() instanceof L.Map && RPMM.state() === __RP.S") is True
    assert pg.evaluate("(() => { try { RPMM.contract = 2; RPMM.extra = 1; } catch (e) {} return RPMM.contract === 1 && RPMM.extra === undefined; })()") is True
    assert pg.errs == [], pg.errs


@needs_pw
def test_rpmm_ready_event_fires_when_the_map_is_created(browser, profil):
    init = "window.__ev = []; document.addEventListener('rpmm:ready', () => window.__ev.push([!!window.__RP, !!window.__RP && !!window.__RP.map, typeof window.RPMM]));"
    pg = ouvrir(browser, profil[0], 1280, 800, False, init=init)
    assert pg.evaluate("window.__ev") == [[True, True, 'object']]        # une fois, la carte créée, l'interface posée
    assert pg.evaluate("document.documentElement.getAttribute('data-mm-pret')") == 'true'      # un écouteur posé par le JS ajouté, avant le démarrage, l'a reçu aussi


@needs_pw
def test_rpmm_set_theatre_changes_the_state(browser, profil):
    pg = ouvrir(browser, profil[0], 1280, 800, False)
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
def test_the_added_css_and_js_blocks_apply_in_the_given_order(browser, profil, w, h, touch):
    pg = ouvrir(browser, profil[0], w, h, touch)
    assert pg.evaluate("getComputedStyle(document.body).getPropertyValue('--mm-essai').trim()") == 'un'
    assert pg.evaluate("getComputedStyle(document.body).getPropertyValue('--mm-ordre').trim()") == 'b'
    assert pg.evaluate("getComputedStyle(document.getElementById('map')).outlineColor") == 'rgb(1, 2, 3)'
    assert pg.evaluate("window.__mm_ordre") == ['a', 'b']
    assert pg.evaluate("document.documentElement.getAttribute('data-mm-essai')") == 'object/loading'     # le JS ajouté tourne après le script de l'App : RPMM existe déjà
    assert pg.errs == [], pg.errs


# ---------- le Route Planner du shell : même résultat, même théâtre masqué ----------
@needs_pw
def test_toMGRS_equals_the_one_of_the_route_planner_opened_by_the_shell(browser, profil):
    pg = ouvrir(browser, profil[0], 1280, 800, False)
    mm = pg.evaluate("(p) => RPMM.toMGRS(p[0], p[1])", list(POINT))
    th_mm = pg.evaluate("getComputedStyle(document.getElementById('theatre')).display")
    pg.context.close()
    assert isinstance(mm, str) and re.match(r'^\d{1,2}[C-X][A-Z]{2}\d+$', mm.replace(' ', '')), mm
    pg2, fr = open_rp(browser)
    assert fr.evaluate("(p) => toMGRS(p[0], p[1])", list(POINT)) == mm
    assert fr.evaluate("getComputedStyle(document.getElementById('theatre')).display") == th_mm      # le profil ne touche pas au <select> du théâtre
