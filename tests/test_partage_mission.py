"""Partager le travail avec une mission depuis une Ready Room, et ouvrir un partage par son lien (le shell seul : suite_file_block.py, les textes de build_mission_plan.py, un paragraphe du Field Manual).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium). La Ready Room est simulée : page.route('http://rr.test/**') sert le shell sous /outils/mission-plan/ et répond aux routes /api/ du contrat ;
chaque requête /api est notée (méthode, chemin, requête, corps) ; toute autre requête externe reste bloquée comme au banc commun. L'horloge est fixée (2026-12-07 19:30 UTC) et le fuseau est Europe/Paris.
Les contrôles passent par le DOM, le stockage et les requêtes interceptées, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py).
C2 hors Ready Room, C3 la liste, C4 partager, C5 les refus, C6 ouvrir un partage, C7 le téléphone, C8 les textes et le Field Manual."""
import base64
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_shell, exemple  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_kneeboard import IDB_KEYS, LAND, add_files, open_tool  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
SHELL_FILE = ROOT / 'dist' / 'dcs_mission_plan.html'
SHELL_URL = 'file://' + str(SHELL_FILE)
SHELL_BYTES = SHELL_FILE.read_bytes()
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
NOW = datetime(2026, 12, 7, 19, 30, tzinfo=timezone.utc)
RR = 'http://rr.test'
APP = '/outils/mission-plan/'
UUID = '0b1f6c2e-3d4a-4e5f-8a9b-1c2d3e4f5a6b'
CTX = []

LIRE_LIGNES = """() => Array.from(document.querySelectorAll('#mp-share-list .mp-share-row')).map(li => { const w = li.querySelector('.mp-share-what'), sm = w.querySelector('small'), mi = li.querySelector('.mp-share-mine');
  return { when: li.querySelector('.mp-share-when').textContent, what: w.textContent, title: w.querySelector('span').textContent, small: sm ? sm.textContent : null, mine: mi ? mi.textContent : null,
           checked: li.querySelector('input').checked, aria: li.getAttribute('aria-checked'), role: li.getAttribute('role'), type: li.querySelector('input').type }; })"""
LIRE_SECTION = """() => { const q = id => document.getElementById(id), vis = e => !e.hidden && e.getClientRects().length > 0;
  return { section: vis(q('mp-share')), msg: vis(q('mp-share-msg')) ? q('mp-share-msg').textContent : null, liste: vis(q('mp-share-list')), note: vis(q('mp-share-note')) ? q('mp-share-note').textContent : null,
           bouton: vis(q('mp-share-go')) ? { texte: q('mp-share-go').textContent, off: q('mp-share-go').disabled } : null, titre: vis(q('mp-share-h')) ? q('mp-share-h').textContent : null }; }"""
# les éléments visibles de la fenêtre du nom (balise, id, classe) : la fenêtre d'aujourd'hui, hors Ready Room
VISIBLES = """() => Array.from(document.querySelectorAll('#mp-work-modal, #mp-work-modal *')).filter(e => e.getClientRects().length > 0).map(e => [e.tagName.toLowerCase(), e.id, e.className])"""
VISIBLES_BASE = [['div', 'mp-work-modal', 'ui-modal'], ['div', 'mp-work-backdrop', 'ui-backdrop'], ['div', '', 'ui-panel'], ['button', 'mp-work-close', 'ui-close'], ['h2', 'mp-work-title', 'ui-title'],
                 ['div', '', 'ui-field'], ['label', '', 'ui-lbl'], ['div', '', 'ui-row'], ['input', 'mp-work-name', 'ui-in'], ['span', '', 'ui-ext'], ['div', '', 'ui-actions'],
                 ['button', 'mp-work-cancel', 'ui-btn'], ['button', 'mp-work-go', 'ui-btn primary']]
INDIC = """() => { const s = document.querySelector('#btn-work-save .mp-sv-word');
  return { st: s.dataset.st, hidden: s.hidden, texte: s.textContent, ref: localStorage.getItem('mp_work_saved_v1') }; }"""
TOAST = "() => document.getElementById('toast').textContent"
CLES = "() => { const o = {}; SUITE_KEYS.forEach(k => { o[k] = localStorage.getItem(k); }); return o; }"


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CTX:
        try:
            CTX.pop().close()
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------------- la Ready Room simulée
class FauxRR:
    """Les routes du contrat, selon le test ; self.log note chaque requête /api. Une réponse est (statut, corps) ; le corps est un objet JSON ou un texte ; 'abort' coupe la requête ;
    hold_events retient les requêtes /api/events (self.held) et hold_me la requête /api/me (self.held_me) : le test les libère à la main."""

    def __init__(self):
        self.log = []
        self.me = (200, {'id': 1})
        self.events = (200, [])
        self.depots = {}
        self.depots_def = (200, {'depots': []})
        self.post = (201, {'id': 'd1', 'sha256': 'x'})
        self.depot = (200, '')
        self.hold_events = False
        self.held = []
        self.hold_me = False
        self.held_me = []

    def api(self, method=None, path=None):
        return [x for x in self.log if (method is None or x['method'] == method) and (path is None or x['path'] == path)]

    def posts(self):
        return self.api('POST')

    def answer(self, route, rep):
        if rep == 'abort':
            route.abort()
            return
        st, body = rep
        route.fulfill(status=st, body=body if isinstance(body, str) else json.dumps(body), content_type='application/json')

    def handle(self, route):
        req = route.request
        u = urlparse(req.url)
        if not u.path.startswith('/api/'):
            if req.method == 'GET' and (u.path.startswith('/outils/mission-plan') or u.path.startswith('/dcs-mission-plan')):
                route.fulfill(status=200, body=SHELL_BYTES, content_type='text/html; charset=utf-8')
            else:
                route.abort()
            return
        buf = req.post_data_buffer
        self.log.append({'method': req.method, 'path': u.path, 'qs': u.query, 'query': parse_qs(u.query, keep_blank_values=True), 'body': buf, 'ctype': req.headers.get('content-type')})
        if u.path == '/api/me':
            if self.hold_me:
                self.held_me.append(route)
            else:
                self.answer(route, self.me)
        elif u.path == '/api/events':
            if self.hold_events:
                self.held.append(route)
            else:
                self.answer(route, self.events)
        else:
            m = re.fullmatch(r'/api/events/([^/]+)/occurrences/([^/]+)/depots', u.path)
            if m and req.method == 'GET':
                self.answer(route, self.depots.get((unquote(m.group(1)), unquote(m.group(2))), self.depots_def))
            elif m and req.method == 'POST':
                self.answer(route, self.post)
            elif re.fullmatch(r'/api/depots/[^/]+', u.path) and req.method == 'GET':
                self.answer(route, self.depot)
            else:
                route.fulfill(status=404, body='{}', content_type='application/json')


def contexte(br, w=1280, h=800, lang='fr', seed=None, touch=False, rr=None):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), timezone_id='Europe/Paris', accept_downloads=True, **kw)
    CTX.append(ctx)
    ctx.clock.install(time=NOW)
    ctx.add_init_script(SEED.replace('@@', lang))
    if seed:
        ctx.add_init_script("(() => { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } })()" % json.dumps(seed))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    if rr is not None:
        ctx.route(RR + '/**', rr.handle)
    return ctx


def page(ctx, url):
    pg = ctx.new_page()
    pg.errs, pg.api = [], []
    pg.downloads = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.on('request', lambda r: pg.api.append(r.url) if '/api/' in r.url else None)
    pg.on('download', lambda d: pg.downloads.append(d.suggested_filename))
    pg.goto(url, wait_until='commit')
    attendre_shell(pg, 60000)
    return pg


def rr_shell(br, rr, path=APP, query='', **kw):
    """Le shell servi par la Ready Room simulée, une fois sa détection finie (une fenêtre ouverte avant la réponse de /api/me est celle d'une page hors Ready Room)."""
    pg = page(contexte(br, rr=rr, **kw), RR + path + query)
    rr_fini(pg)
    return pg


def rr_fini(pg):
    """La détection de la Ready Room est finie (SUITE.rrReady résolue)."""
    pg.evaluate('() => SUITE.rrReady.then(() => true)')


def ouvrir_fenetre(pg):
    pg.evaluate('() => MP_WORK_SAVE()')
    attendre(pg, "!document.getElementById('mp-work-modal').hidden", 'la fenêtre du nom ouverte')


def fenetre_prete(pg):
    """La section a fini de chercher : la liste est montrée, ou un message autre que « Recherche… »."""
    attendre(pg, "(() => { const m = document.getElementById('mp-share-msg'); return !document.getElementById('mp-share-list').hidden || (!m.hidden && m.textContent !== t('share.load')); })()",
             'la section a fini de chercher', lu="document.getElementById('mp-share').outerHTML.slice(0, 600)", delai=30000)


def nouveau_toast(pg, n0, delai=20000):
    attendre(pg, "showToast._n > arg && document.getElementById('toast').classList.contains('show')", 'un nouveau toast', lu='[showToast._n, document.getElementById("toast").textContent]', arg=n0, delai=delai)
    return pg.evaluate(TOAST)


def n_toast(pg):
    return pg.evaluate('() => showToast._n || 0')


def libre(pg):
    attendre(pg, '!SUITE.busy', 'le geste fini (SUITE.busy retombé)', delai=30000)


def toast_depot_ok(pg):
    """Le toast de l'ouverture d'un partage (fr), avec son bouton « Restaurer »."""
    attendre(pg, "document.getElementById('toast').classList.contains('show') && !!document.querySelector('#toast button')", 'le toast « Restaurer »', lu=TOAST[6:], delai=30000)


# ---------------------------------------------------------------------------------------------------- les missions
def occ(eid, start, title, mapn, state='present'):
    return {'event_id': eid, 'occ_date': start[:10], 'start_at_utc': start, 'title': title, 'map_name': mapn, 'my_state': state}


A = occ('e-sable', '2026-12-09T19:30:00Z', 'Op. Tempête de sable', 'Caucasus')
B = occ('e-cas', '2026-12-11T19:30:00Z', 'Entraînement CAS', 'Caucasus')
C = occ('e-conv', '2026-12-13T14:00:00Z', 'Escorte de convoi', '')
D = occ('e-vieux', '2026-12-07T06:30:00Z', 'Trop tôt (−13 h)', 'Caucasus')
E = occ('e-peutetre', '2026-12-08T19:30:00Z', 'Peut-être', 'Syria', 'maybe')
F = occ('e-loin', '2026-12-15T19:30:00Z', 'Trop loin (+8 jours)', 'Syria')
G = occ('e-absent', '2026-12-10T19:30:00Z', 'Absent', 'Syria', 'absent')
SIX = [C, F, A, D, E, B, G]       # dans le désordre : l'ordre se fait par start_at_utc
MES = {'depots': [{'id': 'x1', 'kind': 'travail', 'nom': 'mon_plan', 'mien': True}, {'id': 'x2', 'kind': 'travail', 'nom': 'autre', 'mien': False}]}
PAS_MES = {'depots': [{'id': 'x3', 'kind': 'travail', 'nom': 'celui_d_un_autre', 'mien': False}, {'id': 'x4', 'kind': 'briefing', 'nom': 'b', 'mien': True}]}


def rr_missions():
    rr = FauxRR()
    rr.events = (200, SIX)
    rr.depots = {('e-sable', '2026-12-09'): (200, MES), ('e-cas', '2026-12-11'): (200, PAS_MES)}
    return rr


def un_travail(pg):
    """Un travail (Exemple « fl ») et une page du kneeboard gardée ; rend l'id de la ligne."""
    exemple(pg, 'fl')
    fc = open_tool(pg, 'fc')
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}], 1)
    ids = fc.evaluate('() => kbLines(S.flights[S.sel.f]).map(l => l.id)')
    assert len(ids) == 1 and fc.evaluate(IDB_KEYS) == sorted(ids)
    attendre(pg, "(() => { const o = JSON.parse(localStorage.getItem('flight_set_v1')); return o.flights.some(f => Array.isArray(f.kneeboard) && f.kneeboard.length === 1); })()", 'la ligne dans la fiche partagée', delai=30000)
    return ids[0]


def taille(b, lang='fr'):
    """La taille d'un partage : sous 1 Mio des Ko entiers (1 au moins), au-delà des Mo à une décimale."""
    if b < 1048576:
        return '%d %s' % (max(1, int(b / 1024 + 0.5)), 'Ko' if lang == 'fr' else 'KB')
    s = '%.1f' % (b / 1048576)
    return s.replace('.', ',') + ' Mo' if lang == 'fr' else s + ' MB'


def sans_date(texte):
    d = json.loads(texte)
    d.pop('createdAt', None)
    return d


def sauvegarder(pg, nom='travail'):
    """Sauvegarder : la fenêtre, le nom, le téléchargement ; rend le texte du fichier."""
    ouvrir_fenetre(pg)
    pg.fill('#mp-work-name', nom)
    attendre(pg, "!document.getElementById('mp-work-go').disabled", 'le bouton Sauvegarder actif')
    with pg.expect_download(timeout=60000) as dl:
        pg.click('#mp-work-go')
    return Path(dl.value.path()).read_text(encoding='utf-8')


# ---------------------------------------------------------------------------------------------------- C2 : hors Ready Room
def test_c2_hors_ready_room_aucune_requete_et_la_fenetre_d_aujourd_hui(browser):
    """C2 : file:// et un autre chemin sous la même origine : aucune requête /api, aucune section visible, le DOM visible de la fenêtre est celui de la base, le fichier téléchargé est celui du stockage ;
    /api/me en 401 sous /outils/mission-plan/ : la même chose, avec la seule requête /api/me."""
    # file:// (le banc d'aujourd'hui)
    pg = page(contexte(browser), SHELL_URL)
    assert pg.evaluate('() => [SUITE.rr, typeof SUITE.rrReady.then]') == [False, 'function']
    exemple(pg, 'fl')
    ouvrir_fenetre(pg)
    assert pg.evaluate(VISIBLES) == VISIBLES_BASE
    assert pg.evaluate("() => document.getElementById('mp-share').hidden") is True and pg.evaluate(LIRE_SECTION)['section'] is False
    pg.fill('#mp-work-name', 'hors ligne')
    with pg.expect_download(timeout=60000) as dl:
        pg.click('#mp-work-go')
    texte = Path(dl.value.path()).read_text(encoding='utf-8')
    d = json.loads(texte)
    cles = {k: v for k, v in pg.evaluate(CLES).items() if v is not None}
    fs = json.loads(cles.pop('fc_state_v1'))
    fk = json.loads(d['keys'].pop('fc_state_v1'))
    fs.pop('mine', None)
    assert d['format'] == 'dcs-mission-plan-work-v1' and 'kneeboard' not in d and d['keys'] == cles and fk == fs
    assert pg.api == [] and pg.errs == []
    pg.context.close()
    # un autre chemin, même origine
    rr = FauxRR()
    pg = rr_shell(browser, rr, path='/dcs-mission-plan/')
    ouvrir_fenetre(pg)
    assert pg.evaluate('() => SUITE.rr') is False and pg.evaluate(VISIBLES) == VISIBLES_BASE and rr.log == [] and pg.api == []
    pg.context.close()
    # /api/me refuse : une seule requête, pas de Ready Room
    rr = FauxRR()
    rr.me = (401, {})
    pg = rr_shell(browser, rr)
    rr_fini(pg)
    ouvrir_fenetre(pg)
    assert pg.evaluate('() => SUITE.rr') is False and pg.evaluate(VISIBLES) == VISIBLES_BASE
    assert [(x['method'], x['path']) for x in rr.log] == [('GET', '/api/me')] and pg.errs == []
    pg.context.close()
    # une erreur réseau : pas de Ready Room, sans toast
    rr = FauxRR()
    rr.me = 'abort'
    pg = rr_shell(browser, rr)
    rr_fini(pg)
    assert pg.evaluate('() => SUITE.rr') is False and not pg.evaluate("() => document.getElementById('toast').classList.contains('show')") and pg.errs == []
    assert [(x['method'], x['path']) for x in rr.log] == [('GET', '/api/me')]


def test_c2_le_chemin_de_la_ready_room(browser):
    """La détection : /outils/mission-plan (avec ou sans barre finale) ; /outils/mission-planner et un sous-chemin voisin ne sont pas la Ready Room. Les pages file: et http: hors chemin ne font aucune requête."""
    for chemin, attendu in (('/outils/mission-plan', True), ('/outils/mission-plan/', True), ('/outils/mission-plan/index.html', True), ('/outils/mission-planner/', False), ('/outils/', False), ('/', False)):
        rr = FauxRR()
        pg = rr_shell(browser, rr, path=chemin) if chemin.startswith('/outils/mission-plan') or chemin == '/dcs-mission-plan/' else None
        if pg is None:
            # une page servie sous un autre chemin : le shell est servi par la route du banc
            ctx = contexte(browser, rr=rr)
            ctx.route(RR + chemin, lambda r: r.fulfill(status=200, body=SHELL_BYTES, content_type='text/html; charset=utf-8'))
            pg = page(ctx, RR + chemin)
        rr_fini(pg)
        assert pg.evaluate('() => SUITE.rr') is attendu, chemin
        assert [x['path'] for x in rr.log] == (['/api/me'] if attendu else []), chemin
        pg.context.close()


def section_cachee(pg):
    return pg.evaluate("() => document.getElementById('mp-share').hidden")


def attendre_me_retenue(pg, rr):
    fin = time.monotonic() + 15
    while not rr.held_me:
        assert time.monotonic() < fin, 'état attendu : /api/me retenue ; lu : rien'
        pg.evaluate('() => new Promise(r => setTimeout(r, 50))')


def test_c2_la_section_attend_la_detection(browser):
    """La fenêtre ouverte avant la réponse de /api/me : section cachée, aucune /api/events ; /api/me en 200 : « Recherche… » puis la liste, une seule requête /api/events."""
    rr = rr_missions()
    rr.hold_me = True
    rr.hold_events = True
    pg = page(contexte(browser, rr=rr), RR + APP)
    attendre_me_retenue(pg, rr)
    ouvrir_fenetre(pg)
    pg.evaluate("() => new Promise(r => setTimeout(r, 300))")
    assert section_cachee(pg) and rr.api('GET', '/api/events') == []
    rr.answer(rr.held_me[0], (200, {'id': 1}))
    attendre_python_len(pg, rr, 1)
    sec = pg.evaluate(LIRE_SECTION)
    assert not section_cachee(pg) and sec['msg'] == 'Recherche de vos missions…'
    rr.hold_events = False
    rr.answer(rr.held[0], rr.events)
    fenetre_prete(pg)
    assert len(pg.evaluate(LIRE_LIGNES)) == 3 and len(rr.api('GET', '/api/events')) == 1 and pg.errs == []


def test_c2_la_fenetre_fermee_avant_la_detection(browser):
    """Fermée avant la réponse de /api/me : rien ne se peint, aucune /api/events ; rouverte : un seul chargement."""
    rr = rr_missions()
    rr.hold_me = True
    pg = page(contexte(browser, rr=rr), RR + APP)
    attendre_me_retenue(pg, rr)
    ouvrir_fenetre(pg)
    pg.evaluate("() => document.getElementById('mp-work-close').click()")
    rr.answer(rr.held_me[0], (200, {'id': 1}))
    rr_fini(pg)
    pg.evaluate("() => new Promise(r => setTimeout(r, 400))")
    assert section_cachee(pg) and rr.api('GET', '/api/events') == []
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    assert not section_cachee(pg) and len(pg.evaluate(LIRE_LIGNES)) == 3 and len(rr.api('GET', '/api/events')) == 1 and pg.errs == []


def test_c2_la_detection_refusee(browser):
    """/api/me en 401 : la section reste cachée, aucune /api/events."""
    rr = rr_missions()
    rr.hold_me = True
    pg = page(contexte(browser, rr=rr), RR + APP)
    attendre_me_retenue(pg, rr)
    ouvrir_fenetre(pg)
    rr.answer(rr.held_me[0], (401, {}))
    rr_fini(pg)
    pg.evaluate("() => new Promise(r => setTimeout(r, 400))")
    assert section_cachee(pg) and pg.evaluate('() => SUITE.rr') is False and rr.api('GET', '/api/events') == [] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- C3 : la liste
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_c3_la_liste_des_missions(browser, lang):
    """C3 : sept occurrences (trois à proposer) : trois lignes dans l'ordre de start_at_utc, la première choisie ; date, heure locale, titre, carte (rien si vide) ; la mention sur la bonne ligne seule ; from et to."""
    rr = rr_missions()
    pg = rr_shell(browser, rr, lang=lang)
    rr_fini(pg)
    assert pg.evaluate('() => SUITE.rr') is True
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    fr = lang == 'fr'
    lignes = pg.evaluate(LIRE_LIGNES)
    quand = ['mer. 9 déc. · 20 h 30', 'ven. 11 déc. · 20 h 30', 'dim. 13 déc. · 15 h 00'] if fr else ['Wed 9 Dec · 20:30', 'Fri 11 Dec · 20:30', 'Sun 13 Dec · 15:00']
    mine = 'votre travail y est déjà : il sera remplacé' if fr else 'your work is already there: it will be replaced'
    assert [x['when'] for x in lignes] == quand
    assert [x['title'] for x in lignes] == ['Op. Tempête de sable', 'Entraînement CAS', 'Escorte de convoi']
    assert [x['small'] for x in lignes] == ['· Caucasus', '· Caucasus', None]
    assert [x['what'] for x in lignes] == ['Op. Tempête de sable · Caucasus', 'Entraînement CAS · Caucasus', 'Escorte de convoi']
    assert [x['mine'] for x in lignes] == [mine, None, None]
    assert [(x['checked'], x['aria']) for x in lignes] == [(True, 'true'), (False, 'false'), (False, 'false')] and all(x['role'] == 'radio' and x['type'] == 'radio' for x in lignes)
    sec = pg.evaluate(LIRE_SECTION)
    assert sec['section'] and sec['liste'] and sec['msg'] is None
    assert sec['titre'] == ('Partager avec la mission' if fr else 'Share with the mission')
    assert sec['note'] == ('Visible des pilotes inscrits à la mission (présent ou peut-être) ; effacé 30 jours après la mission.' if fr else 'Seen by the pilots signed up for the mission (present or maybe); deleted 30 days after the mission.')
    assert sec['bouton'] == {'texte': 'Partager' if fr else 'Share', 'off': False}
    ev = rr.api('GET', '/api/events')
    assert len(ev) == 1 and ev[0]['query'] == {'from': ['2026-12-06'], 'to': ['2026-12-15']}
    dep = sorted(x['path'] for x in rr.api('GET') if x['path'].endswith('/depots'))
    assert dep == sorted('/api/events/%s/occurrences/%s/depots' % (e['event_id'], e['occ_date']) for e in (A, B, C))
    assert pg.errs == []


def test_c3_le_choix_se_fait_au_clic_et_aux_fleches(browser):
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    pg.click('#mp-share-list .mp-share-row:nth-child(2) .mp-share-what')
    assert [(x['checked'], x['aria']) for x in pg.evaluate(LIRE_LIGNES)] == [(False, 'false'), (True, 'true'), (False, 'false')]
    pg.focus('#mp-share-list .mp-share-row:nth-child(2) input')
    pg.keyboard.press('ArrowDown')
    attendre(pg, "document.querySelectorAll('#mp-share-list .mp-share-row')[2].getAttribute('aria-checked') === 'true'", 'la 3e ligne choisie aux flèches')
    assert [x['checked'] for x in pg.evaluate(LIRE_LIGNES)] == [False, False, True] and pg.evaluate('() => SUITE.shareSel') == 2
    pg.keyboard.press('ArrowUp')
    pg.keyboard.press('ArrowUp')
    attendre(pg, "document.querySelectorAll('#mp-share-list .mp-share-row')[0].getAttribute('aria-checked') === 'true'", 'la 1re ligne choisie aux flèches')
    assert pg.evaluate('() => SUITE.shareSel') == 0
    # Entrée dans le champ du nom garde « Sauvegarder » : un téléchargement, aucune requête de partage
    pg.focus('#mp-work-name')
    with pg.expect_download(timeout=60000):
        pg.keyboard.press('Enter')
    assert rr.posts() == [] and pg.errs == []


def test_c3_les_cas_limites(browser):
    """Dépôts en 403 : aucune mention, aucun message ; aucune occurrence : share.none sans note ni bouton ; liste en 500, illisible ou coupée : share.err.list sans note ni bouton."""
    rr = rr_missions()
    rr.depots_def = (403, {'detail': 'non'})
    rr.depots = {}
    pg = rr_shell(browser, rr)
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    assert [x['mine'] for x in pg.evaluate(LIRE_LIGNES)] == [None, None, None]
    sec = pg.evaluate(LIRE_SECTION)
    assert sec['msg'] is None and sec['liste'] and sec['bouton']['off'] is False
    # aucune occurrence
    for events, msg in (((200, []), 'Aucune mission à venir où vous êtes présent (de −12 h à 7 jours).'), ((200, [D, E, F, G]), 'Aucune mission à venir où vous êtes présent (de −12 h à 7 jours).'),
                        ((500, {}), '⚠ Vos missions ne se lisent pas : réessayez plus tard.'), ((200, 'pas du json'), '⚠ Vos missions ne se lisent pas : réessayez plus tard.'),
                        ((200, {'pas': 'un tableau'}), '⚠ Vos missions ne se lisent pas : réessayez plus tard.'), ('abort', '⚠ Vos missions ne se lisent pas : réessayez plus tard.')):
        rr.events = events
        pg.evaluate("() => document.getElementById('mp-work-close').click()")
        attendre(pg, "document.getElementById('mp-work-modal').hidden", 'la fenêtre fermée')
        ouvrir_fenetre(pg)
        fenetre_prete(pg)
        sec = pg.evaluate(LIRE_SECTION)
        assert sec['section'] and sec['msg'] == msg and not sec['liste'] and sec['note'] is None and sec['bouton'] is None, (events, sec)
    assert pg.errs == []


def test_c3_une_fenetre_fermee_pendant_le_chargement(browser):
    """Un chargement d'une fenêtre fermée ne montre rien à la réouverture qui ne vienne d'un nouveau chargement (jeton)."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    rr.hold_events = True
    ouvrir_fenetre(pg)
    attendre_python_len(pg, rr, 1)
    assert pg.evaluate(LIRE_SECTION)['msg'] == 'Recherche de vos missions…' and pg.evaluate(LIRE_SECTION)['bouton'] is None
    pg.evaluate("() => document.getElementById('mp-work-close').click()")
    ouvrir_fenetre(pg)
    attendre_python_len(pg, rr, 2)
    rr.answer(rr.held[0], rr.events)            # la réponse de la première fenêtre arrive : rien ne s'affiche
    pg.evaluate("() => new Promise(r => setTimeout(r, 400))")
    sec = pg.evaluate(LIRE_SECTION)
    assert sec['msg'] == 'Recherche de vos missions…' and not sec['liste'] and pg.evaluate(LIRE_LIGNES) == []
    rr.events = (200, [B])
    rr.answer(rr.held[1], rr.events)
    fenetre_prete(pg)
    assert [x['title'] for x in pg.evaluate(LIRE_LIGNES)] == ['Entraînement CAS'] and pg.errs == []


def attendre_python_len(pg, rr, n, delai=15000):
    """n requêtes /api/events retenues ; chaque tour passe par la page : les routes ne répondent que lorsque le test appelle Playwright."""
    import time
    fin = time.monotonic() + delai / 1000.0
    while len(rr.held) < n:
        assert time.monotonic() < fin, 'état attendu : %d requêtes /api/events retenues ; lu : %d' % (n, len(rr.held))
        pg.evaluate('() => new Promise(r => setTimeout(r, 25))')


# ---------------------------------------------------------------------------------------------------- C4 : partager
@pytest.mark.parametrize('code', [201, 200])
def test_c4_partager(browser, code):
    """C4 : un travail et une page du kneeboard ; la 2e ligne ; un seul POST, au chemin de cette occurrence, kind=travail, nom nettoyé et encodé ; le corps égal au texte de « Sauvegarder » (createdAt retiré), kneeboard compris ;
    201 ou 200 : fenêtre fermée, toast avec le titre et la taille, aucun téléchargement, indicateur de sauvegarde inchangé."""
    rr = rr_missions()
    rr.post = (code, {'id': 'd1', 'sha256': 'ab'})
    pg = rr_shell(browser, rr)
    iid = un_travail(pg)
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    pg.click('#mp-share-list .mp-share-row:nth-child(2) .mp-share-when')
    pg.fill('#mp-work-name', 'Plan été+2')
    attendre(pg, "!document.getElementById('mp-share-go').disabled", 'le bouton Partager actif')
    avant = pg.evaluate(INDIC)
    assert avant['st'] == 'n' and avant['ref'] is None and avant['hidden'] is False and avant['texte'] == 'Jamais sauvegardé'
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    msg = nouveau_toast(pg, n0)
    posts = rr.posts()
    assert len(posts) == 1
    p = posts[0]
    assert p['path'] == '/api/events/e-cas/occurrences/2026-12-11/depots' and p['query'] == {'kind': ['travail'], 'nom': ['Plan_ete+2']} and p['qs'] == 'kind=travail&nom=Plan_ete%2B2'
    assert p['ctype'] == 'application/json'
    doc = json.loads(p['body'].decode('utf-8'))
    assert doc['format'] == 'dcs-mission-plan-work-v1' and list(doc['kneeboard']) == [iid] and doc['kneeboard'][iid]['jpeg'] != ''
    assert msg == 'Partagé avec la mission : Entraînement CAS (%s)' % taille(len(p['body']))
    assert pg.evaluate("() => document.getElementById('mp-work-modal').hidden") is True and pg.downloads == []
    assert pg.evaluate(INDIC) == avant
    # le même texte que « Sauvegarder » pour le même stockage, à une clé près : le partage d'un travail de Flight Leader a marqué l'étape 4 de sa trame, après l'envoi, et le fichier sauvegardé ensuite la porte
    texte = sauvegarder(pg, 'Plan été+2')
    sauve, partage = sans_date(texte), sans_date(p['body'].decode('utf-8'))
    assert 'trame_fl_v1' not in partage['keys'] and json.loads(sauve['keys'].pop('trame_fl_v1')) == {'format': 1, 'marks': {'4': True}}
    assert sauve == partage
    assert pg.downloads == ['Plan_ete+2.json'] and len(rr.posts()) == 1 and pg.errs == []


def test_c4_en_anglais(browser):
    rr = rr_missions()
    pg = rr_shell(browser, rr, lang='en')
    exemple(pg, 'mc')
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    msg = nouveau_toast(pg, n0)
    p = rr.posts()[0]
    assert p['path'] == '/api/events/e-sable/occurrences/2026-12-09/depots'
    assert msg == 'Shared with the mission: Op. Tempête de sable (%s)' % taille(len(p['body']), 'en')


def partager(pg):
    """La fenêtre, la première ligne (la mission la plus proche), « Partager » ; rend le toast."""
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    return nouveau_toast(pg, n0)


BANDE_FL = "() => document.getElementById('tr-band-fl').dataset.etat"


@pytest.mark.parametrize('etat', ['s', 'u'])
def test_c4_le_partage_marque_l_etape_4_sans_toucher_l_indicateur(browser, etat):
    """D2 a : partager un travail de Flight Leader marque l'étape 4 de sa trame (trame_fl_v1) ; l'indicateur de sauvegarde ne bouge pas : « sauvegardé » reste « sauvegardé » (même heure), « non sauvegardé » reste tel (même heure)."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    exemple(pg, 'fl')
    sauvegarder(pg, 'travail')
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's'", 'sauvegardé')
    if etat == 'u':
        pg.evaluate("() => { localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ name: 'autre', points: [{}, {}] }] })); suiteSaveRecalc(); }")
        attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 'u'", 'non sauvegardé')
    avant = pg.evaluate(INDIC)
    assert avant['st'] == etat and pg.evaluate(BANDE_FL) == 'suivante'
    partager(pg)
    apres = pg.evaluate(INDIC)
    assert apres['st'] == etat and apres['texte'] == avant['texte'] and apres['hidden'] is False, (avant, apres)
    ref0, ref1 = json.loads(avant['ref']), json.loads(apres['ref'])
    assert ref1['at'] == ref0['at'] and ref1['dirtyAt'] == ref0['dirtyAt'], (ref0, ref1)           # ni l'heure de la sauvegarde, ni celle du premier changement
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')")) == {'format': 1, 'marks': {'4': True}}
    assert pg.evaluate(BANDE_FL) == 'fait'
    assert len(rr.posts()) == 1 and pg.errs == []


def test_c4_un_travail_modifie_et_pas_encore_relu_reste_non_sauvegarde_apres_un_partage(browser):
    """E2 a : la marque de l'étape 4 décide « sauvegardé » d'après la signature relue au moment de la marque, non d'après l'état en cache : un travail modifié que le sondage n'a pas encore relu reste « non sauvegardé » après un partage."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    exemple(pg, 'fl')
    sauvegarder(pg, 'travail')
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's'", 'sauvegardé')
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    # le travail change sous le nez du sondage : l'état en cache dit encore « sauvegardé », la signature ne dit plus la même chose
    pg.evaluate("() => { suiteSaveSync = function () {}; localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ name: 'modifié', points: [{}, {}] }] })); }")
    assert pg.evaluate("() => SUITE.sv.st") == 's'
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    nouveau_toast(pg, n0)
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')"))['marks'] == {'4': True}
    pg.evaluate("() => suiteSaveRecalc()")
    assert pg.evaluate(INDIC)['st'] == 'u', pg.evaluate(INDIC)
    assert pg.errs == []



def test_c4_un_travail_de_mission_commander_ne_marque_pas_l_etape_4(browser):
    """D2 a : le partage d'un travail de Mission Commander (aucun contenu de Flight Leader) ne marque pas l'étape 4."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    exemple(pg, 'mc')
    partager(pg)
    assert len(rr.posts()) == 1
    assert pg.evaluate("() => localStorage.getItem('trame_fl_v1')") is None and pg.evaluate(BANDE_FL) == 'afaire'
    assert pg.errs == []


@pytest.mark.parametrize('calques,marque', [([], False), ([{'id': 'c1', 'name': 'Calque', 'visible': True, 'source': {'kind': 'drawn'}, 'items': []}], True)])
def test_c4_des_calques_vides_ne_sont_pas_du_travail_de_flight_leader(browser, calques, marque):
    """E2 d : route_layers_v1 sans calque (le Route Planner l'écrit dès qu'on l'ouvre) n'est pas du travail : un Mission Commander qui a seulement ouvert le Route Planner partage sans marquer l'étape 4 ; avec un calque, si."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    exemple(pg, 'mc')
    pg.evaluate("(c) => localStorage.setItem('route_layers_v1', JSON.stringify({ format: 1, layers: c }))", calques)
    partager(pg)
    assert len(rr.posts()) == 1
    assert (pg.evaluate("() => localStorage.getItem('trame_fl_v1')") is not None) == marque
    assert pg.errs == []


def test_c4_la_taille_d_un_partage(browser):
    """La taille (share.done et share.err.size, une seule fonction) : sous 1 Mio des Ko entiers arrondis, 1 au moins ; à partir de 1 Mio des Mo à une décimale ; fr et en. Le texte coupé dit « network » en anglais."""
    rr = rr_missions()
    pg = rr_shell(browser, rr, lang='en')
    cas = [0, 1, 512, 513, 1024, 49152, 1048575, 1048576, 1887437, 10485760, 11000000]
    assert pg.evaluate('(l) => l.map(suiteShareSize)', cas) == [taille(b, 'en') for b in cas] == ['1 KB', '1 KB', '1 KB', '1 KB', '1 KB', '48 KB', '1024 KB', '1.0 MB', '1.8 MB', '10.0 MB', '10.5 MB']
    pg.evaluate("() => { CURRENT_LANG = 'fr'; }")
    assert pg.evaluate('(l) => l.map(suiteShareSize)', cas) == [taille(b) for b in cas] and taille(1887437) == '1,8 Mo' and taille(49152) == '48 Ko'
    pg.evaluate("() => { CURRENT_LANG = 'en'; }")
    rr.post = 'abort'
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    assert nouveau_toast(pg, n0) == '⚠ The Ready Room does not answer (network).' and pg.errs == []


def test_c5_les_refus(browser):
    """C5 : 401, 403, 404, 413, 422, 500 et une requête coupée : le toast de la règle, la fenêtre ouverte, le bouton actif. Plus de 10 Mio : aucun POST, le toast avec sa taille. Fenêtre fermée pendant le rassemblement : aucun POST."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    taille_locale = pg.evaluate('() => new Blob([suiteWorkText()]).size')
    cas = [(401, '⚠ Session de la Ready Room expirée : reconnectez-vous.'), (403, "⚠ Partage refusé : vous n'êtes pas inscrit présent à cette mission."), (404, '⚠ Mission introuvable ou annulée.'),
           (413, '⚠ Travail trop lourd pour un partage : %s (10 Mo au plus).' % taille(taille_locale)), (422, '⚠ La Ready Room ne répond pas (422).'), (500, '⚠ La Ready Room ne répond pas (500).'),
           ('abort', '⚠ La Ready Room ne répond pas (réseau).')]
    for i, (rep, toast) in enumerate(cas, 1):
        rr.post = 'abort' if rep == 'abort' else (rep, {'detail': 'non'})
        n0 = n_toast(pg)
        pg.click('#mp-share-go')
        assert nouveau_toast(pg, n0) == toast
        libre(pg)
        assert len(rr.posts()) == i and pg.evaluate("() => document.getElementById('mp-work-modal').hidden") is False
        assert pg.evaluate(LIRE_SECTION)['bouton']['off'] is False and pg.evaluate("() => document.getElementById('mp-work-go').disabled") is False
    # plus de 10 Mio : une clé du stockage grossie (chaque caractère de contrôle pèse six octets dans le fichier)
    pg.evaluate("() => localStorage.setItem('recon_state_v1', '\\u0001'.repeat(1800000))")
    gros = pg.evaluate('() => new Blob([suiteWorkText()]).size')
    assert gros > 10 * 1024 * 1024
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    assert nouveau_toast(pg, n0) == '⚠ Travail trop lourd pour un partage : %s (10 Mo au plus).' % taille(gros)
    libre(pg)
    assert len(rr.posts()) == len(cas) and pg.evaluate("() => document.getElementById('mp-work-modal').hidden") is False and pg.evaluate(LIRE_SECTION)['bouton']['off'] is False
    pg.evaluate("() => localStorage.removeItem('recon_state_v1')")
    # la fenêtre fermée pendant le rassemblement : rien n'est envoyé
    rr.post = (201, {'id': 'd1', 'sha256': 'x'})
    pg.click('#mp-share-go')
    pg.evaluate("() => document.getElementById('mp-work-close').click()")
    attendre(pg, '!SUITE.busy', 'le rassemblement fini', delai=30000)
    assert len(rr.posts()) == len(cas) and pg.downloads == [] and pg.errs == []


def test_c5_la_fenetre_fermee_pendant_la_requete(browser):
    """Une requête partie n'est pas annulée : son toast s'affiche quand elle répond, même la fenêtre fermée."""
    rr = rr_missions()
    pg = rr_shell(browser, rr)
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    held = []
    ctx = pg.context
    ctx.unroute(RR + '/**')
    ctx.route(RR + '/**', lambda route: held.append(route) if route.request.method == 'POST' else rr.handle(route))
    n0 = n_toast(pg)
    pg.click('#mp-share-go')
    import time
    fin = time.monotonic() + 30
    while not held:
        assert time.monotonic() < fin, 'le POST n est pas parti'
        pg.evaluate('() => new Promise(r => setTimeout(r, 25))')
    pg.evaluate("() => document.getElementById('mp-work-close').click()")
    held[0].fulfill(status=500, body='{}', content_type='application/json')
    assert nouveau_toast(pg, n0) == '⚠ La Ready Room ne répond pas (500).'
    assert pg.evaluate('() => SUITE.busy') is False and pg.errs == []


# ---------------------------------------------------------------------------------------------------- C6 : ouvrir un partage
def un_fichier_partage(browser):
    """Un fichier de travail avec une image du kneeboard : le groupe « fl » et sa page gardée, et l'Exemple « mc » ; rend (texte, id de l'image)."""
    pg = page(contexte(browser), SHELL_URL)
    iid = un_travail(pg)
    exemple(pg, 'mc')
    texte = pg.evaluate('() => suiteWorkText(suiteWorkKeys(), null)')
    kb = pg.evaluate('() => suiteKbTable(suiteKbFileIds(suiteWorkKeys().flight_set_v1))')
    d = json.loads(texte)
    d['kneeboard'] = kb
    assert list(kb) == [iid]
    pg.context.close()
    return json.dumps(d, indent=2), iid


AUTRE = {'briefing_state_v2': '{"autre":"briefing"}', 'recon_state_v1': '{"autre":"recon"}', 'datacard_state_v1': '{"autre":"datacard"}'}


def test_c6_ouvrir_un_partage(browser):
    """C6 : ?partage=<uuid> : le fichier s'ouvre comme « Ouvrir… » (clés égales, image au magasin, toast, « Restaurer » rend le travail d'avant) ; le paramètre sort de l'adresse (les autres restent) ; un rechargement ne refait aucune requête /api/depots."""
    texte, iid = un_fichier_partage(browser)
    rr = FauxRR()
    rr.depot = (200, texte)
    pg = rr_shell(browser, rr, query='?partage=%s&x=1' % UUID, seed=AUTRE)
    # AUTRE est un travail en cours : la question paraît ; « Remplacer mon travail » ouvre le partage
    attendre(pg, "!document.getElementById('mp-ask-modal').hidden", "la question avant l'ouverture du partage", delai=30000)
    pg.click('#mp-ask-replace')
    toast_depot_ok(pg)
    assert pg.evaluate(TOAST).startswith('Travail ouvert : travail partagé') and pg.evaluate("() => document.querySelector('#toast button').textContent") == 'Restaurer'
    assert [x['path'] for x in rr.api('GET')] == ['/api/me', '/api/depots/' + UUID]
    assert pg.evaluate('() => location.search') == '?x=1' and pg.evaluate('() => location.pathname') == APP
    assert pg.evaluate('() => activeModule') is None and pg.evaluate("() => document.getElementById('landing').style.display") != 'none'
    ouvert = pg.evaluate(CLES)
    assert ouvert['briefing_state_v2'] != AUTRE['briefing_state_v2'] and pg.evaluate(IDB_KEYS) == [iid]
    # « Restaurer » rend le travail d'avant
    pg.click('#toast button')
    attendre(pg, '!SUITE.restore', 'la restauration faite', delai=30000)
    rendu = pg.evaluate(CLES)
    for k, v in AUTRE.items():
        assert rendu[k] == v, k
    # la même ouverture par « Ouvrir… » du même fichier : les mêmes clés
    pg.evaluate("() => document.getElementById('toast').classList.remove('show')")
    assert pg.evaluate('(t) => MP_WORK_OPEN_TEXT(t, "x")', texte) is True
    assert pg.evaluate(CLES) == ouvert
    # un rechargement ne rouvre pas le partage
    n = len(rr.api('GET', '/api/depots/' + UUID))
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='shell')
    attendre(pg, 'SUITE.rr === true', 'la Ready Room détectée')
    assert len(rr.api('GET', '/api/depots/' + UUID)) == n == 1 and pg.evaluate('() => location.search') == '?x=1' and pg.errs == []


def test_c6_le_parametre_sort_de_l_adresse(browser):
    """suiteSharePop : lit « partage », le retire, garde les autres paramètres et le # ; rend null sans le paramètre."""
    pg = rr_shell(browser, FauxRR(), seed=None)
    r = pg.evaluate("""() => { const out = [];
      history.replaceState(null, '', '/outils/mission-plan/?a=1&partage=u1&b=2&partage=u2#x'); out.push([suiteSharePop(), location.search, location.hash]);
      history.replaceState(null, '', '/outils/mission-plan/?partage=u3'); out.push([suiteSharePop(), location.search, location.hash]);
      history.replaceState(null, '', '/outils/mission-plan/?partage=&c'); out.push([suiteSharePop(), location.search, location.hash]);
      history.replaceState(null, '', '/outils/mission-plan/?a=1#y'); out.push([suiteSharePop(), location.search, location.hash]);
      history.replaceState(null, '', '/outils/mission-plan/'); return out; }""")
    assert r == [['u1', '?a=1&b=2', '#x'], ['u3', '', ''], ['', '?c', ''], [None, '?a=1', '#y']] and pg.errs == []


@pytest.mark.parametrize('rep,toast', [((401, {}), '⚠ Session de la Ready Room expirée : reconnectez-vous.'), ((403, {}), '⚠ Ce travail partagé est réservé aux pilotes inscrits à sa mission.'),
                                       ((404, {}), "⚠ Ce travail partagé n'existe plus (effacé 30 jours après la mission, ou retiré)."), ((500, {}), '⚠ La Ready Room ne répond pas (500).'),
                                       ('abort', '⚠ La Ready Room ne répond pas (réseau).'), ((200, 'ceci n est pas du json'), '⚠ Fichier illisible : ce n\'est pas du JSON.'),
                                       ((200, {'format': 'autre'}), "⚠ Ce fichier n'est pas un travail de Mission Plan.")])
def test_c6_les_refus_a_l_ouverture(browser, rep, toast):
    """C6 : 401, 403, 404, 500, réseau : leurs toasts, le stockage inchangé à l'octet ; un contenu qui n'est pas un travail : le toast d'« Ouvrir… »."""
    rr = FauxRR()
    rr.depot = rep
    pg = rr_shell(browser, rr, query='?partage=' + UUID, seed=AUTRE)
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == toast
    cles = pg.evaluate(CLES)
    assert {k: cles[k] for k in AUTRE} == AUTRE and all(v is None for k, v in cles.items() if k not in AUTRE and k != 'mp_nav_v1' and k != 'mp_units_v1')
    assert pg.evaluate('() => location.search') == '' and len(rr.api('GET', '/api/depots/' + UUID)) == 1 and pg.errs == []


@pytest.mark.parametrize('param', ['pas-un-uuid', '', '../../etc/passwd', UUID + 'x', UUID[:-1]])
def test_c6_un_partage_qui_n_est_pas_un_uuid(browser, param):
    rr = FauxRR()
    pg = rr_shell(browser, rr, query='?partage=' + param)
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == "⚠ Ce travail partagé n'existe plus (effacé 30 jours après la mission, ou retiré)."
    assert [x['path'] for x in rr.log] == ['/api/me'] and pg.evaluate('() => location.search') == '' and pg.errs == []


def test_c6_un_partage_hors_ready_room(browser):
    """?partage=<uuid> hors Ready Room (file://, un autre chemin, /api/me en 401) : aucune requête /api/depots, share.open.rr ; l'adresse est nettoyée."""
    pg = page(contexte(browser), SHELL_URL + '?partage=' + UUID + '&y=2')
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == "⚠ Un travail partagé s'ouvre depuis la Ready Room." and pg.api == [] and pg.evaluate('() => location.search') == '?y=2'
    pg.context.close()
    rr = FauxRR()
    pg = rr_shell(browser, rr, path='/dcs-mission-plan/', query='?partage=' + UUID)
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == "⚠ Un travail partagé s'ouvre depuis la Ready Room." and rr.log == [] and pg.evaluate('() => location.search') == ''
    pg.context.close()
    rr = FauxRR()
    rr.me = (401, {})
    pg = rr_shell(browser, rr, query='?partage=' + UUID)
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == "⚠ Un travail partagé s'ouvre depuis la Ready Room." and [x['path'] for x in rr.log] == ['/api/me'] and pg.errs == []


def test_c6_en_anglais(browser):
    rr = FauxRR()
    rr.depot = (404, {})
    pg = rr_shell(browser, rr, query='?partage=' + UUID, lang='en')
    attendre(pg, "document.getElementById('toast').classList.contains('show')", 'un toast', lu=TOAST[6:], delai=30000)
    assert pg.evaluate(TOAST) == '⚠ This shared work no longer exists (deleted 30 days after the mission, or removed).'


# ---------------------------------------------------------------------------------------------------- C7 : téléphone
def test_c7_telephone(browser):
    """C7 : 390 × 844, tactile : la section tient dans la fenêtre (défilable), une ligne se choisit au toucher, « Partager » est atteignable, le piège de Tab passe par les lignes et le bouton."""
    rr = rr_missions()
    pg = rr_shell(browser, rr, w=390, h=844, touch=True)
    exemple(pg, 'mc')
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    g = pg.evaluate("""() => { const p = document.querySelector('#mp-work-modal .ui-panel'), s = document.getElementById('mp-share'), b = document.getElementById('mp-share-go'), r = p.getBoundingClientRect(), sr = s.getBoundingClientRect(), cs = getComputedStyle(p);
      return { panel: [r.left, r.top, r.right, r.bottom], section: [sr.left, sr.right], overflowY: cs.overflowY, maxH: cs.maxHeight, scrollW: p.scrollWidth, clientW: p.clientWidth, iw: innerWidth, ih: innerHeight, scrollH: p.scrollHeight, clientH: p.clientHeight,
               btn: b.getBoundingClientRect().height }; }""")
    assert g['panel'][0] >= 0 and g['panel'][2] <= g['iw'] and g['panel'][3] <= g['ih'] and g['overflowY'] in ('auto', 'scroll') and g['scrollW'] <= g['clientW']
    assert g['section'][0] >= g['panel'][0] and g['section'][1] <= g['panel'][2] and g['btn'] >= 44
    pg.tap('#mp-share-list .mp-share-row:nth-child(3)')
    assert [x['checked'] for x in pg.evaluate(LIRE_LIGNES)] == [False, False, True] and pg.evaluate('() => SUITE.shareSel') == 2
    # un panneau trop bas : « Partager » reste atteignable en faisant défiler
    pg.set_viewport_size({'width': 390, 'height': 380})
    attendre(pg, 'innerHeight === 380', 'la fenêtre à 380 px')
    pg.evaluate("() => document.getElementById('mp-share-go').scrollIntoView()")
    r = pg.evaluate("() => { const p = document.querySelector('#mp-work-modal .ui-panel').getBoundingClientRect(), b = document.getElementById('mp-share-go').getBoundingClientRect(); return [p.top <= b.top, b.bottom <= p.bottom, p.scrollHeight]; }")
    assert r[0] and r[1]
    pg.set_viewport_size({'width': 390, 'height': 844})
    attendre(pg, 'innerHeight === 844', 'la fenêtre à 844 px')
    # le piège de Tab
    pg.focus('#mp-work-name')
    vu = []
    for _ in range(6):
        pg.keyboard.press('Tab')
        vu.append(pg.evaluate("() => { const a = document.activeElement; return a.id || (a.type === 'radio' ? 'radio' + a.value : a.tagName); }"))
    assert vu == ['mp-work-cancel', 'mp-work-go', 'radio2', 'mp-share-go', 'mp-work-close', 'mp-work-name']
    pg.keyboard.press('Shift+Tab')
    pg.keyboard.press('Shift+Tab')
    assert pg.evaluate("() => document.activeElement.id") == 'mp-share-go'
    # le partage au toucher
    n0 = n_toast(pg)
    pg.tap('#mp-share-go')
    msg = nouveau_toast(pg, n0)
    assert rr.posts()[0]['path'] == '/api/events/e-conv/occurrences/2026-12-13/depots' and msg.startswith('Partagé avec la mission : Escorte de convoi (') and pg.errs == []


# ---------------------------------------------------------------------------------------------------- C8 : textes et Field Manual
TEXTES = {
    'fr': {'share.h': 'Partager avec la mission', 'share.load': 'Recherche de vos missions…', 'share.none': 'Aucune mission à venir où vous êtes présent (de −12 h à 7 jours).', 'share.mine': 'votre travail y est déjà : il sera remplacé',
           'share.note': 'Visible des pilotes inscrits à la mission (présent ou peut-être) ; effacé 30 jours après la mission.', 'share.go': 'Partager', 'share.days': 'dim. lun. mar. mer. jeu. ven. sam.',
           'share.done': 'Partagé avec la mission : {0} ({1})', 'share.err.list': '⚠ Vos missions ne se lisent pas : réessayez plus tard.', 'share.err.size': '⚠ Travail trop lourd pour un partage : {0} (10 Mo au plus).',
           'share.err.auth': '⚠ Session de la Ready Room expirée : reconnectez-vous.', 'share.err.denied': "⚠ Partage refusé : vous n'êtes pas inscrit présent à cette mission.", 'share.err.gone': '⚠ Mission introuvable ou annulée.',
           'share.err.net': '⚠ La Ready Room ne répond pas ({0}).', 'share.net': 'réseau', 'share.name': 'travail partagé', 'share.open.denied': '⚠ Ce travail partagé est réservé aux pilotes inscrits à sa mission.',
           'share.open.gone': "⚠ Ce travail partagé n'existe plus (effacé 30 jours après la mission, ou retiré).", 'share.open.rr': "⚠ Un travail partagé s'ouvre depuis la Ready Room."},
    'en': {'share.h': 'Share with the mission', 'share.load': 'Looking for your missions…', 'share.none': 'No upcoming mission where you are present (from −12 h to 7 days).', 'share.mine': 'your work is already there: it will be replaced',
           'share.note': 'Seen by the pilots signed up for the mission (present or maybe); deleted 30 days after the mission.', 'share.go': 'Share', 'share.days': 'Sun Mon Tue Wed Thu Fri Sat',
           'share.done': 'Shared with the mission: {0} ({1})', 'share.err.list': '⚠ Your missions cannot be read: try again later.', 'share.err.size': '⚠ Work too heavy to share: {0} (10 MB at most).',
           'share.err.auth': '⚠ Ready Room session expired: sign in again.', 'share.err.denied': '⚠ Sharing refused: you are not signed up as present for this mission.', 'share.err.gone': '⚠ Mission not found or cancelled.',
           'share.err.net': '⚠ The Ready Room does not answer ({0}).', 'share.net': 'network', 'share.name': 'shared work', 'share.open.denied': '⚠ This shared work is for the pilots signed up for its mission.',
           'share.open.gone': '⚠ This shared work no longer exists (deleted 30 days after the mission, or removed).', 'share.open.rr': '⚠ A shared work opens from the Ready Room.'}}
FM_FR = ('Ouverte depuis une <strong>Ready Room</strong>, la fenêtre <strong>Sauvegarder</strong> propose aussi <strong>Partager avec la mission</strong> : choisissez une de vos missions à venir où vous êtes présent, et le fichier de travail y part, '
         'images du kneeboard comprises. Les pilotes inscrits l’ouvrent depuis la fiche de la mission par <strong>Ouvrir dans Mission Plan</strong>, comme un <strong>Ouvrir</strong>. Un second partage sur la même mission remplace le vôtre ; '
         'un partage pèse 10 Mo au plus et s’efface 30 jours après la mission. Ailleurs, rien ne change.')
FM_EN = ('Opened from a <strong>Ready Room</strong>, the <strong>Save</strong> window also offers <strong>Share with the mission</strong>: pick one of your upcoming missions where you are present, and the work file goes there, kneeboard images included. '
         'The pilots signed up for it open it from the mission page with <strong>Open in Mission Plan</strong>, as an <strong>Open</strong> would. Sharing again on the same mission replaces yours; a share weighs at most 10 MB and is deleted 30 days after the mission. '
         'Elsewhere, nothing changes.')


def test_c8_les_textes_du_shell(browser):
    """C8 : les textes de la règle 8 (fr et en), tels que le dictionnaire du shell les porte ; aucune espace fine insécable (comme work.err.*)."""
    pg = page(contexte(browser), SHELL_URL)
    for lang in ('fr', 'en'):
        d = pg.evaluate('(l) => I18N[l]', lang)
        for k, v in TEXTES[lang].items():
            assert d[k] == v, (lang, k, d.get(k))
        assert not any(' ' in d[k] for k in TEXTES[lang])
    assert pg.errs == []


def test_c8_le_paragraphe_du_field_manual():
    """C8 : le paragraphe, en fr et en, une seule fois, juste après celui de l'état de la sauvegarde (la ligne sous « Sauvegarder ») et avant le titre « La fenêtre d’import commune »."""
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace(' ', ' ')
    mp = (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8').replace(' ', ' ')
    for frag in (FM_FR, FM_EN):
        assert fm.count(frag) == 1, frag[:60]
    assert 'Ouverte depuis une <strong>Ready Room</strong>' not in mp
    # le manuel porte chaque langue dans son bloc : le français, puis l'anglais, de chaque paragraphe
    i_orange, i_fr = fm.index('Sous <strong>Sauvegarder</strong>, une ligne dit l’état du travail'), fm.index(FM_FR)
    i_titre = fm.index('La fenêtre d’import commune', i_fr)
    gap = fm[fm.index('</p>', i_orange):i_fr]
    assert gap.count('<p>') == 2 and fm.index('Under <strong>Save</strong>, a line tells the state of the work') < fm.index(FM_EN) < i_titre, gap.count('<p>')
    assert fm[i_fr:i_titre].count('<p>') == 1       # le seul autre paragraphe entre le sien et le titre suivant : sa version anglaise
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert '**Share the work with a mission, from a Ready Room**' in log
