"""Le calque DCS Battleground du Route Planner : un calque en lecture seule, en mémoire seulement, que le shell d'une Ready Room offre au Route Planner (window.parent.MP_RR_CALQUE) ou qu'un fichier
dcs-layers-v1 apporte. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : les requêtes hors file:/data:/blob: sont interceptées ; la Ready Room est simulée
(FauxRR de test_partage_mission.py) et sert /api/calques/battleground. Le fuseau est Europe/Paris et l'horloge est fixée (7 déc. 2026, 19 h 30 UTC) : une heure se vérifie à la minute.
Les contrôles passent par le DOM, le stockage et les requêtes interceptées, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py).
1 le modèle, 2 un fichier, 3 la Ready Room simulée, 4 les fiches, 5 le dessin, 6 le Dessin (la copie), 7 le téléphone, 8 l'anglais."""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_images, attendre_relief_repos, attendre_rp, attendre_shell, exemple, poser_mode, viser  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_partage_mission import APP, CTX, RR, FauxRR, contexte, page, rr_shell  # noqa: E402
from test_rp_menaces import open_rp  # noqa: E402
import test_relief_rp as TR  # noqa: E402  (son banc de relief : relief.json et tuiles servis sans réseau, importé sans être modifié)

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL_URL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
FIXTURE_PATH = ROOT / 'tests' / 'fixtures' / 'calque_battleground.json'
FIXTURE = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))
CALQUE = FIXTURE['layers'][0]
BG_PATH = '/api/calques/battleground'
LIGNE_FR = 'Lecture seule · à jour à 12 déc. 20:30'          # updated 2026-12-12T19:30:00Z, vu de Paris, un autre jour que l'horloge fixée
LIGNE_EN = 'Read-only · updated 12 Dec 20:30'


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


class RRBg(FauxRR):
    """La Ready Room simulée de test_partage_mission.py, qui sert aussi /api/calques/battleground (self.bg : (statut, corps) ; 'abort' coupe la requête)."""

    def __init__(self, bg=None):
        super().__init__()
        self.bg = bg if bg is not None else (200, FIXTURE)

    def handle(self, route):
        req = route.request
        u = urlparse(req.url)
        if u.path != BG_PATH:
            super().handle(route)
            return
        self.log.append({'method': req.method, 'path': u.path, 'qs': u.query, 'query': parse_qs(u.query, keep_blank_values=True), 'body': req.post_data_buffer, 'ctype': req.headers.get('content-type')})
        self.answer(route, self.bg)

    def n_bg(self):
        return len(self.api('GET', BG_PATH))


# ---------------------------------------------------------------------------------------------------- les aides
def ouvrir_rp(pg):
    """Le Route Planner ouvert par le shell, en mode Lire. Rend le cadre."""
    exemple(pg, 'fl')
    pg.evaluate("openModule('rp')")
    fr = attendre_rp(pg)
    poser_mode(fr, 'read')
    return fr


def attendre_calque(fr):
    attendre(fr, "__RP.layers.some(l => l.source.kind === 'battleground')", 'le calque Battleground en mémoire', lu='__RP.layers.map(l => l.source.kind)')


def ouvrir_section_calques(fr):
    """La section Calques du panneau déplié (à 1 280 px elle est repliée au départ) : ses boutons se touchent."""
    attendre(fr, "!document.getElementById('sec-layers').hidden", 'la section Calques montrée')
    fr.evaluate("""() => { const h = document.querySelector('#sec-layers .ui-fold-head'); if (h.getAttribute('aria-expanded') !== 'true') h.click(); }""")
    attendre(fr, "document.querySelector('#layers-list').getClientRects().length > 0", 'la liste des calques visible')


def attendre_bg(fr, n):
    """Le Route Planner a fini son n-ième chargement du pont (BG.n, posé en fin de chargement : la réponse est lue, le calque posé ou refusé, la ligne dessinée, ⟳ de nouveau actif) ;
    c'est cet état qui compte, jamais la seule requête vue par la Ready Room simulée."""
    attendre(fr, "BG.n >= arg && !BG.busy", 'le chargement n° %d du calque Battleground fini' % n, lu='[BG.n, BG.busy, BG.bridge]', arg=n)


def attendre_n_requetes(rr, n):
    """La Ready Room simulée a vu n requêtes /api/calques/battleground (son journal) ; vérifié après attendre_bg."""
    assert rr.n_bg() == n, 'requêtes /api/calques/battleground : %d (attendu %d)' % (rr.n_bg(), n)


def aller_a_l_accueil_et_revenir(pg):
    """Le shell montre l'accueil (le Route Planner caché), puis rouvre le module : le cadre est le même, le shell le réaffiche."""
    pg.evaluate('() => goHub()')
    attendre(pg, "activeModule === null && document.getElementById('iframe-rp').style.display === 'none'", "l'accueil affiché, le Route Planner caché")
    pg.evaluate("openModule('rp')")
    attendre(pg, "activeModule === 'rp' && document.getElementById('iframe-rp').style.display === 'block'", 'le Route Planner réaffiché')
    return pg.query_selector('#iframe-rp').content_frame()


def clic_confirmer(fr):
    """Le bouton de la fenêtre de confirmation, une fois passé le délai où elle ignore les clics."""
    attendre(fr, "!!document.getElementById('ui-confirm') && !document.getElementById('ui-confirm').hidden && performance.now() - UIK.cf.at > 450", 'la confirmation ouverte et prête', lu="document.getElementById('ui-confirm') ? document.getElementById('ui-confirm').hidden : '(absente)'")
    fr.click('#ui-confirm-ok')


def n_toast(fr):
    return fr.evaluate('() => showToast._n || 0')


def toast_apres(fr, n0, delai=20000):
    """Le texte du premier toast posé après le n0-ième."""
    attendre(fr, "showToast._n > arg && document.getElementById('toast').classList.contains('show')", 'un nouveau toast', lu='[showToast._n, document.getElementById("toast").textContent]', arg=n0, delai=delai)
    return fr.evaluate("() => document.getElementById('toast').textContent")


LIGNES = """() => Array.from(document.querySelectorAll('#layers-list .cf-row')).map(r => ({ id: r.dataset.id, vis: r.querySelector('[data-act="vis"]').checked,
  nom: r.querySelector('.cf-nm').textContent, n: r.querySelector('.cf-n').textContent, meta: (r.querySelector('.cf-meta') || {}).textContent || null,
  cadenas: !!r.querySelector('.cf-meta .cf-lock svg'), recharger: !!r.querySelector('[data-act="reload"]'), retirer: !!r.querySelector('[data-act="del"]'),
  recharger_off: r.querySelector('[data-act="reload"]') ? r.querySelector('[data-act="reload"]').disabled : null }))"""

OUVRIR_FICHE = """(id) => { let hit = null;
  __RP.layersGroup.eachLayer(l => { if (hit || !l.getPopup || !l.getPopup()) return;
    const el = l.getElement && l.getElement();
    if ((l.options && l.options.cfId === id) || (el && el.getAttribute && el.getAttribute('data-cf-id') === id)) hit = l; });
  if (!hit) return false;
  hit.openPopup(hit.getLatLng ? hit.getLatLng() : hit.getBounds().getCenter());
  return true; }"""

FICHE = """() => { const f = document.querySelector('.cf-popup .cf-fiche'); return f ? Array.from(f.children).map(e => [e.className, e.textContent]) : null; }"""


def fiche(fr, id, nom):
    """Ouvre la fiche de l'objet `id` (mode Lire) et rend ses lignes [classe, texte]."""
    fr.evaluate('() => __RP.map.closePopup()')
    assert fr.evaluate(OUVRIR_FICHE, id) is True, 'objet %s sans fiche' % id
    attendre(fr, "(() => { const e = document.querySelector('.cf-popup .cf-f-nm'); return !!e && e.textContent === arg; })()", 'la fiche de « %s » ouverte' % nom, arg=nom,
             lu="(document.querySelector('.cf-popup') || {}).textContent || '(aucune fiche)'")
    return fr.evaluate(FICHE)


def frame_xy(pg, xy):
    """Un point du cadre du Route Planner → un point de la page du shell (le cadre est affiché à son coin)."""
    d = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    return [xy[0] + d[0], xy[1] + d[1]]


def classes(lignes):
    return [c for c, _ in lignes]


def texte(lignes, classe):
    return [t for c, t in lignes if c == classe]


# ---------------------------------------------------------------------------------------------------- 1 · le modèle
SANS_CHAMP = [
    {'id': 'p1', 'type': 'point', 'name': 'Pt A', 'lat': 35.1, 'lon': 36.2, 'kind': 'dmpi', 'note': 'à voir', 'color': '#112233'},
    {'id': 'z1', 'type': 'zone', 'name': 'Zone B', 'kind': 'lines', 'points': [[35.0, 36.0], [35.2, 36.1], [35.1, 36.3]], 'closed': True, 'filled': True, 'color': '#aa5500'},
    {'id': 'c1', 'type': 'circle', 'name': 'Cercle C', 'lat': 35.3, 'lon': 36.4, 'radiusNm': 12.5, 'color': '#00aa55', 'showName': True},
]
# les trois sorties de la base (c1fc042), mesurées avant le lot, au caractère
BASE = [
    '{"id":"p1","type":"point","name":"Pt A","lat":35.1,"lon":36.2,"kind":"dmpi","note":"à voir","color":"#112233"}',
    '{"id":"z1","type":"zone","name":"Zone B","kind":"lines","points":[[35,36],[35.2,36.1],[35.1,36.3]],"closed":true,"filled":true,"widthNm":5,"color":"#aa5500","lineOpacity":1,"fillOpacity":0.5,"lineWidth":2,"dash":"solid"}',
    '{"id":"c1","type":"circle","name":"Cercle C","lat":35.3,"lon":36.4,"radiusNm":12.5,"filled":false,"color":"#00aa55","lineOpacity":1,"fillOpacity":0.5,"lineWidth":2,"dash":"solid","maxAlt":"","showName":true}',
]


def test_1_le_modele(browser):
    pg, fr = open_rp(browser, 1280, 800, 'fr')
    try:
        lay = fr.evaluate('(l) => JSON.parse(JSON.stringify(cfLayer(l)))', CALQUE)
        assert lay['source'] == {'kind': 'battleground', 'file': '', 'server': 'Serveur d’exemple', 'updated': '2026-12-12T19:30:00Z'}
        assert lay['visible'] is True and len(lay['items']) == 8
        it = {x['id']: x for x in lay['items']}
        assert it['bg-107']['kind'] == 'recon' and it['bg-301']['kind'] == 'mission'
        assert sorted(x['type'] for x in lay['items']) == ['circle', 'point', 'point', 'point', 'zone', 'zone', 'zone', 'zone']
        for x in lay['items']:
            assert x['author'] and x['time'], x['id']
        assert it['bg-101']['note'] == 'Vu à 3 NM au nord du pont\nPas de radar actif à 20:04' and it['bg-101']['author'] == 'Alpha 1-1'
        assert it['bg-102']['note'] == 'Feu libre au-dessus de 5 000 ft' and it['bg-104']['note'] == 'Rayon estimé'
        assert it['bg-301']['note'] == 'Briefing 20:30\nDépart Incirlik' and it['bg-301']['time'] == '2026-12-12T19:30:00Z'
        assert [k['title'] for k in it['bg-301']['tasks']] == ['SEAD', 'Frappe'] and it['bg-301']['tasks'][0] == {'title': 'SEAD', 'slots': 2, 'note': '2 × F-16C, HARM', 'status': 'Open'}
        assert it['bg-103']['labels'] == ['IP', 'Vallée', 'Crête', 'Cible']
        assert it['bg-107']['links'] == ['https://images.example.invalid/recon/107-1.png', 'https://images.example.invalid/recon/107-3.png']       # le lien « http:// » est écarté
        assert 'avatar' not in it['bg-107'] and all('avatar' not in x for x in lay['items'])
        assert 'links' not in it['bg-101'] and 'tasks' not in it['bg-101'] and 'labels' not in it['bg-102']
        # absent à l'entrée, absent à la sortie : un point, une zone et un cercle sans champ neuf donnent exactement la sortie de la base
        sorties = [fr.evaluate('(x) => JSON.stringify(cfItem(x))', x) for x in SANS_CHAMP]
        assert sorties == BASE
        # les règles de lecture
        lu = fr.evaluate("""() => { const z = { type: 'zone', points: [[35, 36], [35.1, 36.1]] }, p = { type: 'point', lat: 35, lon: 36 };
          return { auteur: cfItem(Object.assign({ author: 'x'.repeat(100) }, p)).author.length, vide: Object.keys(cfItem(Object.assign({ author: '  ', note: '', time: 'jamais', links: ['http://a'], tasks: [{ slots: 1 }] }, p))).join(),
            heure: cfItem(Object.assign({ time: '2026-12-12T19:30:00Z' }, z)).time, liens: cfItem(Object.assign({ links: Array.from({ length: 14 }, (_, i) => 'https://x/' + i) }, p)).links.length,
            taches: cfItem(Object.assign({ tasks: Array.from({ length: 25 }, (_, i) => ({ title: 't' + i, slots: -3 })) }, p)).tasks.map(k => k.slots).length,
            plancher: cfItem(Object.assign({ tasks: [{ title: 'a', slots: -3 }, { title: '', slots: 4 }, { title: 'b', slots: 2.4 }] }, p)).tasks.map(k => k.title + k.slots).join(),
            tachesZone: 'tasks' in cfItem(Object.assign({ tasks: [{ title: 'a' }] }, z)), nomsZone: cfItem(Object.assign({ labels: ['a', 'b', 'c', 'd'] }, z)).labels,
            noteZone: cfItem(Object.assign({ note: 'a\\nb' }, z)).note, ordre: Object.keys(cfItem(Object.assign({ labels: ['a'], time: '2026-12-12T19:30:00Z', author: 'a', note: 'n' }, z))).slice(-4).join(),
            genres: [cfItem(Object.assign({ kind: 'recon' }, p)).kind, cfItem(Object.assign({ kind: 'mission' }, p)).kind, cfItem(Object.assign({ kind: 'autre' }, p)).kind],
            liste: [CF_POINT_KINDS.join(), CF_POINT_KINDS_READ.join()],
            maj: [cfLayer({ items: [], source: { kind: 'battleground', updated: 'hier' } }).source.updated, cfLayer({ items: [], source: { kind: 'battleground', server: 3 } }).source.server] }; }""")
        assert lu['auteur'] == 80
        assert lu['vide'] == 'id,type,name,lat,lon,kind,note,color'          # ni auteur vide, ni date illisible, ni lien http, ni tâche sans titre : rien n'est ajouté
        assert lu['heure'] == '2026-12-12T19:30:00Z' and lu['liens'] == 10 and lu['taches'] == 20
        assert lu['plancher'] == 'a0,b2' and lu['tachesZone'] is False and lu['nomsZone'] == ['a', 'b']       # les sommets en trop sont coupés
        assert lu['noteZone'] == 'a\nb' and lu['ordre'] == 'author,note,time,labels'
        assert lu['genres'] == ['recon', 'mission', 'other'] and lu['liste'] == ['target,dmpi,exit,lz,other', 'recon,mission']
        assert lu['maj'] == ['', '3']                                         # une date illisible : ''
        assert pg.errs == []
    finally:
        pg.context.close()


# ---------------------------------------------------------------------------------------------------- 2 · un fichier, hors Ready Room
def effacer_calques_importes(fr):
    """« Effacer › calques importés », joué par la fenêtre : on coche l'ensemble « layers », puis « Effacer »."""
    fr.click('#btn-clear')
    attendre(fr, "!document.getElementById('clr-modal').hidden && !!document.querySelector('#clr-list input[data-k=\"layers\"]:not(:disabled)')", 'la fenêtre Effacer, « calques importés » cochable')
    fr.check('#clr-list input[data-k="layers"]')
    attendre(fr, "!document.getElementById('clr-go').disabled", '« Effacer » actif')
    fr.click('#clr-go')
    attendre(fr, "document.getElementById('clr-modal').hidden", 'la fenêtre Effacer fermée')


def tout_effacer(fr):
    """« Tout effacer », joué par la fenêtre Effacer puis la confirmation."""
    fr.click('#btn-clear')
    attendre(fr, "!document.getElementById('clr-modal').hidden", 'la fenêtre Effacer ouverte')
    fr.click('#clr-all')
    clic_confirmer(fr)


def test_2_un_fichier(browser):
    pg = page(contexte(browser), SHELL_URL)             # le contexte fixe le fuseau (Europe/Paris) et l'horloge : l'heure de la ligne du calque ne dépend pas de la machine
    fr = ouvrir_rp(pg)
    try:
        fr.set_input_files('#file-open', str(FIXTURE_PATH))
        attendre(fr, "!!document.querySelector('#layers-list .cf-row-bg')", 'la ligne du calque Battleground', lu='document.getElementById("layers-list").innerHTML.slice(0, 300)')
        lignes = fr.evaluate(LIGNES)
        assert len(lignes) == 1
        l = lignes[0]
        assert l['id'] == 'battleground-exemple' and l['nom'] == 'Battleground · Serveur d’exemple' and l['vis'] is True
        assert l['meta'] == LIGNE_FR and l['cadenas'] is True
        assert l['retirer'] is True and l['recharger'] is False                          # le calque d'un fichier : le ×, pas de ⟳ (aucun pont ne répond)
        assert l['n'] == '4 zones · 1 cercle · 3 points'
        stock = fr.evaluate("() => localStorage.getItem('route_layers_v1')")
        assert stock is not None and 'battleground' not in stock and 'bg-101' not in stock
        # un calque dessiné s'enregistre ; loadLayers garde le calque Battleground, à sa place
        fr.evaluate("""() => { cfMerge([cfLayer({ id: 'D1', name: 'Mes dessins', source: { kind: 'drawn' }, items: [{ type: 'point', id: 'dp', name: 'x', lat: 35, lon: 36, kind: 'other', color: '#ff0000' }] })]);
          return layersChanged(); }""")
        stock = json.loads(fr.evaluate("() => localStorage.getItem('route_layers_v1')"))
        assert [x['id'] for x in stock['layers']] == ['D1']
        assert fr.evaluate('() => { loadLayers(); return CF_LAYERS.map(l => l.id); }') == ['battleground-exemple', 'D1']
        # « Effacer › calques importés », joué : le calque Battleground part, le calque dessiné reste
        assert fr.evaluate("() => clrCounts().layers") == 1
        effacer_calques_importes(fr)
        assert fr.evaluate('() => __RP.layers.map(l => l.id)') == ['D1']
        assert [x['id'] for x in json.loads(fr.evaluate("() => localStorage.getItem('route_layers_v1')"))['layers']] == ['D1']
        # le fichier rouvert, la page rechargée : le calque Battleground n'y est plus (ni dans le navigateur ni dans le fichier de travail)
        fr.set_input_files('#file-open', str(FIXTURE_PATH))
        attendre(fr, "!!document.querySelector('#layers-list .cf-row-bg')", 'la ligne du calque Battleground')
        reopen(pg, attendre_shell, outil='rp')                       # le rechargement du banc, à l'abri de la perte de localStorage de Chromium sans tête
        pg.evaluate("openModule('rp')")
        fr = attendre_rp(pg)
        assert fr.evaluate('() => __RP.layers.map(l => l.id)') == ['D1']
        assert fr.evaluate(LIGNES)[0]['retirer'] is True
        assert pg.evaluate("() => SUITE_KEYS.map(k => localStorage.getItem(k) || '').join('').indexOf('battleground')") == -1        # le fichier de travail lit ces clés
        # « Tout effacer », joué : la page repart vide, le calque Battleground aussi
        fr.set_input_files('#file-open', str(FIXTURE_PATH))
        attendre(fr, "__RP.layers.some(l => l.source.kind === 'battleground')", 'le calque Battleground rouvert')
        assert fr.evaluate('() => __RP.layers.map(l => l.id).sort()') == ['D1', 'battleground-exemple']
        tout_effacer(fr)
        attendre(fr, "__RP.layers.length === 0", 'les calques effacés', lu='__RP.layers.map(l => l.id)')
        assert fr.evaluate("() => document.getElementById('sec-layers').hidden") is False       # la section Calques est toujours là : elle porte l'import des calques (lot mp-lde-fichiers)
        assert pg.errs == []
    finally:
        pg.context.close()


def test_2_un_fichier_de_calques_sans_calque_lisible(browser):
    pg, fr = open_rp(browser, 1280, 800, 'fr')
    try:
        n0 = n_toast(fr)
        fr.evaluate("""() => openRouteFile(new File([JSON.stringify({ format: 'dcs-layers-v1', layers: [{ nom: 'x' }] })], 'vide.json'))""")
        assert 'dcs-layers-v1' in toast_apres(fr, n0)
        assert fr.evaluate('() => __RP.layers.length') == 0
    finally:
        pg.context.close()


# ---------------------------------------------------------------------------------------------------- 3 · la Ready Room simulée
def test_3_la_ready_room(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)                                                                               # le chargement est fini côté page
    attendre_calque(fr)
    lignes = fr.evaluate(LIGNES)
    assert len(lignes) == 1 and lignes[0]['meta'] == LIGNE_FR and lignes[0]['recharger'] is True and lignes[0]['retirer'] is False
    req = rr.api('GET', BG_PATH)[0]
    assert req['qs'] == '' and rr.n_bg() == 1                                                        # une seule requête à l'ouverture
    assert fr.evaluate("() => __RP.layers[0].items.length") == 8
    stock = fr.evaluate("() => localStorage.getItem('route_layers_v1')")
    assert stock is None or 'battleground' not in stock
    # la case décochée reste décochée au rechargement par ⟳
    ouvrir_section_calques(fr)
    fr.click('#layers-list [data-act="vis"]')
    attendre(fr, "__RP.layers[0].visible === false && !document.querySelector('#layers-list [data-act=\"vis\"]').checked", 'la case décochée')
    n0 = n_toast(fr)
    fr.click('#layers-list [data-act="reload"]')
    assert toast_apres(fr, n0) == 'Calque Battleground à jour ✓'
    attendre_bg(fr, 2)
    attendre_n_requetes(rr, 2)
    assert fr.evaluate(LIGNES)[0]['vis'] is False and fr.evaluate('() => __RP.layers.length') == 1
    # la route répond 500, ou une réponse qui n'est pas du JSON, ou un objet qui n'est pas dcs-layers-v1 : un toast d'erreur, le calque reste
    for k, rep in enumerate(((500, {}), (200, 'pas du json'), (200, {'format': 'autre', 'layers': []}), (200, {'format': 'dcs-layers-v1'})), start=3):
        rr.bg = rep
        n0 = n_toast(fr)
        fr.click('#layers-list [data-act="reload"]')
        assert toast_apres(fr, n0) == 'Calque Battleground indisponible\u202f: le dernier reçu reste affiché', rep
        attendre_bg(fr, k)
        assert fr.evaluate('() => __RP.layers.map(l => [l.id, l.items.length])') == [['battleground-exemple', 8]]
    attendre_n_requetes(rr, 6)
    assert pg.errs == []


def test_3_le_serveur_n_a_plus_de_calque(browser):
    """Un 404, ou un objet dcs-layers-v1 valide sans calque Battleground : le serveur n'a plus de dessin, le calque disparaît (au ⟳ : toast « à jour »)."""
    for rep in ((200, {'format': 'dcs-layers-v1', 'layers': []}), (404, {}), (200, {'format': 'dcs-layers-v1', 'layers': [{'id': 'x', 'name': 'x', 'source': {'kind': 'combatflite'}, 'items': []}]})):
        rr = RRBg()
        pg = rr_shell(browser, rr)
        fr = ouvrir_rp(pg)
        attendre_bg(fr, 1)
        attendre_calque(fr)
        ouvrir_section_calques(fr)
        rr.bg = rep
        n0 = n_toast(fr)
        fr.click('#layers-list [data-act="reload"]')
        assert toast_apres(fr, n0) == 'Calque Battleground à jour ✓', rep
        attendre_bg(fr, 2)
        assert fr.evaluate('() => __RP.layers.length') == 0 and fr.evaluate("() => document.getElementById('sec-layers').hidden") is False
        pg.context.close()


def test_3_le_calque_recu_remplace_les_calques_battleground(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    ouvrir_section_calques(fr)
    # un calque dessiné et un calque d'un autre id : le serveur n'en renvoie qu'un, les deux anciens calques Battleground sont remplacés, le calque dessiné reste
    fr.evaluate("""(l) => { cfMerge([cfLayer({ id: 'D1', name: 'Mes dessins', source: { kind: 'drawn' }, items: [] }), cfLayer(Object.assign({}, l, { id: 'ancien', name: 'Ancien' }))]); renderLayers(); }""", CALQUE)
    assert fr.evaluate('() => __RP.layers.map(l => l.id)') == ['battleground-exemple', 'D1', 'ancien']
    n0 = n_toast(fr)
    fr.click('#layers-list .cf-row[data-id="battleground-exemple"] [data-act="reload"]')
    assert toast_apres(fr, n0) == 'Calque Battleground à jour ✓'
    attendre_bg(fr, 2)
    assert fr.evaluate('() => __RP.layers.map(l => l.id)') == ['battleground-exemple', 'D1']


def test_3_une_ready_room_sans_calque_puis_avec(browser):
    rr = RRBg(bg=(404, {}))
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    n0 = n_toast(fr)
    attendre_bg(fr, 1)
    attendre_n_requetes(rr, 1)
    assert fr.evaluate('() => __RP.layers.length') == 0 and n_toast(fr) == n0                       # aucun calque, aucun toast
    assert fr.evaluate("() => document.getElementById('sec-layers').hidden") is False
    # le serveur a un calque ; le Route Planner remontré (accueil, puis le module rouvert) le montre, sans ⟳ et sans toast
    rr.bg = (200, FIXTURE)
    fr = aller_a_l_accueil_et_revenir(pg)
    attendre_bg(fr, 2)
    attendre_calque(fr)
    assert n_toast(fr) == n0 and rr.n_bg() == 2
    l = fr.evaluate(LIGNES)[0]
    assert l['id'] == 'battleground-exemple' and l['recharger'] is True
    # remontré, le serveur en erreur : le calque affiché reste, sans toast
    rr.bg = (500, {})
    fr = aller_a_l_accueil_et_revenir(pg)
    attendre_bg(fr, 3)
    assert fr.evaluate('() => __RP.layers.map(l => l.id)') == ['battleground-exemple'] and n_toast(fr) == n0 and rr.n_bg() == 3
    # remontré, le serveur sans calque : il disparaît, sans toast
    rr.bg = (404, {})
    fr = aller_a_l_accueil_et_revenir(pg)
    attendre_bg(fr, 4)
    assert fr.evaluate('() => __RP.layers.length') == 0 and n_toast(fr) == n0
    # un calque d'un fichier ouvert ensuite : le pont a répondu, il a ⟳
    fr.set_input_files('#file-open', str(FIXTURE_PATH))
    attendre(fr, "!!document.querySelector('#layers-list .cf-row-bg')", 'la ligne du calque Battleground')
    l = fr.evaluate(LIGNES)[0]
    assert l['retirer'] is False and l['recharger'] is True
    assert rr.n_bg() == 4


def test_3_pas_deux_chargements_a_la_fois(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    fr.evaluate("() => { window.__n = []; for (let i = 0; i < 3; i++) window.__n.push(bgLoad()); }")        # trois appels d'un coup : un seul passe
    attendre_bg(fr, 2)
    assert fr.evaluate("() => Promise.all(window.__n).then(r => r.join())") == 'true,false,false'
    assert fr.evaluate('() => BG.n') == 2 and rr.n_bg() == 2


def test_3_une_erreur_a_l_ouverture_sans_toast(browser):
    rr = RRBg(bg=(500, {}))
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    n0 = n_toast(fr)
    attendre_bg(fr, 1)
    attendre_n_requetes(rr, 1)
    assert fr.evaluate('() => __RP.layers.length') == 0 and n_toast(fr) == n0
    rr.bg = (200, FIXTURE)                                    # le serveur revient : le calque d'un fichier a ⟳, qui le recharge
    fr.set_input_files('#file-open', str(FIXTURE_PATH))
    attendre(fr, "!!document.querySelector('#layers-list [data-act=\"reload\"]')", '⟳ sur la ligne du calque')
    ouvrir_section_calques(fr)
    n0 = n_toast(fr)
    fr.click('#layers-list [data-act="reload"]')
    assert toast_apres(fr, n0) == 'Calque Battleground à jour ✓'


def test_3_hors_ready_room_aucune_requete(browser):
    pg = page(contexte(browser), SHELL_URL)                       # le shell en file: : aucune requête /api/, jamais
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    assert fr.evaluate("() => typeof window.parent.MP_RR_CALQUE") == 'function'
    assert fr.evaluate("() => window.parent.MP_RR_CALQUE().then(r => r === null)") is True          # le pont rend null, sans requête
    fr = aller_a_l_accueil_et_revenir(pg)                                                           # remontré : toujours aucune requête
    attendre_bg(fr, 2)
    assert pg.api == [] and fr.evaluate('() => __RP.layers.length') == 0 and fr.evaluate('() => BG.bridge') is False
    # le shell servi en http hors de /outils/mission-plan/ : pas de Ready Room, pas de requête
    rr = RRBg()
    pg2 = page(contexte(browser, rr=rr), RR + '/dcs-mission-plan/')
    fr2 = ouvrir_rp(pg2)
    attendre_bg(fr2, 1)
    assert rr.n_bg() == 0 and fr2.evaluate('() => __RP.layers.length') == 0


def test_3_injection(browser):
    """Du HTML dans le nom du calque, son serveur, un nom de sommet et un nom d'objet : du texte, jamais un élément."""
    pwn = '<img src=x onerror=window.__pwn=1>'
    lay = json.loads(json.dumps(CALQUE))
    lay['name'] = pwn
    lay['source']['server'] = pwn
    for it in lay['items']:
        if it['id'] == 'bg-103':
            it['name'] = pwn
            it['labels'][1] = pwn
        if it['id'] == 'bg-101':
            it['name'] = pwn
    rr = RRBg(bg=(200, {'format': 'dcs-layers-v1', 'layers': [lay]}))
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    viser(fr, 35.19, 35.9, 9)
    attendre(fr, "Array.from(document.querySelectorAll('.cf-name')).some(e => e.textContent === arg)", 'le nom du sommet affiché en texte', arg=pwn)
    assert fr.evaluate("() => document.querySelectorAll('img[src=\"x\"], #layers-list img, .cf-name-icon img, .cf-pt-icon img, .leaflet-layers-pane img').length") == 0
    assert fr.evaluate("(p) => Array.from(document.querySelectorAll('.cf-name')).filter(e => e.textContent === p).length", pwn) == 2          # le nom de l'objet et celui du sommet
    assert fr.evaluate("() => document.querySelector('#layers-list .cf-nm').textContent") == pwn
    fiche(fr, 'bg-101', pwn)
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup img').length") == 0
    assert fr.evaluate("() => typeof window.__pwn") == 'undefined' and pg.evaluate("() => typeof window.__pwn") == 'undefined'
    assert fr.evaluate("(p) => __RP.layers[0].source.server === p", pwn) is True
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 4 · les fiches
def test_4_les_fiches(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    viser(fr, 35.0, 36.2, 9)
    m = fiche(fr, 'bg-301', 'Frappe sur le dépôt de Al Qusayr')
    assert classes(m) == ['cf-f-nm', 'cf-f-l', 'cf-f-mgrs', 'cf-f-note', 'cf-f-tasks', 'cf-f-by', 'rt-btn go']
    assert texte(m, 'cf-f-l') == ['Mission']
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-note > div')).map(e => e.textContent)") == ['Briefing 20:30', 'Départ Incirlik']
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-th').textContent") == 'Tâches'
    taches = fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-task')).map(e => [e.querySelector('b').textContent, e.querySelector('span').textContent, (e.querySelector('i') || {}).textContent])")
    assert taches == [['SEAD', '2 appareils · ouverte', '2 × F-16C, HARM'], ['Frappe', '4 appareils · ouverte', '4 × F-15E']]
    assert texte(m, 'cf-f-by') == ['par Mission lead · 12 déc. 20:30']
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-by b').textContent") == 'Mission lead'
    assert texte(m, 'rt-btn go') == ['→ Point de référence']
    r = fiche(fr, 'bg-107', 'Convoi au carrefour')
    assert texte(r, 'cf-f-l') == ['Repérage'] and texte(r, 'cf-f-note') == ['6 camions, 2 ZSU-23Cap vers le sud']
    liens = fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-links a')).map(a => [a.textContent, a.getAttribute('href'), a.target, a.rel])")
    assert liens == [['Photo 1 ↗', 'https://images.example.invalid/recon/107-1.png', '_blank', 'noopener noreferrer'],
                     ['Photo 2 ↗', 'https://images.example.invalid/recon/107-3.png', '_blank', 'noopener noreferrer']]
    assert 'cf-f-tasks' not in classes(r) and texte(r, 'cf-f-by') == ['par Charlie 3-2 · 12 déc. 20:20']
    p = fiche(fr, 'bg-101', 'SA-6 suspecté')
    assert texte(p, 'cf-f-l') == ['Point'] and 'cf-f-links' not in classes(p)
    route = fiche(fr, 'bg-103', "Route d'infiltration Mi-24")
    assert texte(route, 'cf-f-l') == ['Route · 4 points'] and 'cf-f-note' not in classes(route) and 'rt-btn go' not in classes(route)
    assert texte(fiche(fr, 'bg-106', 'Limite de secteur Est'), 'cf-f-l') == ['Frontière']
    assert texte(fiche(fr, 'bg-105', 'Ligne de front du 12'), 'cf-f-l') == ['Ligne']
    z = fiche(fr, 'bg-102', "Zone d'engagement Alpha")
    assert texte(z, 'cf-f-l') == ['Zone'] and texte(z, 'cf-f-note') == ['Feu libre au-dessus de 5 000 ft']
    c = fiche(fr, 'bg-104', 'Couverture SA-11')
    assert texte(c, 'cf-f-l') == ['18,9 NM'] and texte(c, 'cf-f-note') == ['Rayon estimé']
    # une note qui porte du HTML s'affiche en texte : aucun élément créé
    fr.evaluate("""() => { const it = __RP.layers[0].items.find(x => x.id === 'bg-101'); it.note = '<img src=x onerror="window.__x=1">\\n<b>gras</b>'; it.author = '<i>pirate</i>';
      it.tasks = [{ title: '<u>t</u>', slots: 1, note: '<s>n</s>', status: '<em>?</em>' }]; drawLayers(); }""")
    p = fiche(fr, 'bg-101', 'SA-6 suspecté')
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup img, .cf-popup b:not(.cf-f-by b):not(.cf-f-task b), .cf-popup i:not(.cf-f-task i), .cf-popup u, .cf-popup s, .cf-popup em').length") == 0
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-note > div')).map(e => e.textContent)") == ['<img src=x onerror="window.__x=1">', '<b>gras</b>']
    assert texte(p, 'cf-f-by') == ['par <i>pirate</i> · 12 déc. 20:05']
    assert fr.evaluate("() => window.__x === undefined")
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-task span').textContent") == '1 appareil · <em>?</em>'
    assert pg.errs == []


def test_4_avec_relief_les_points_gardent_leur_fiche(browser):
    """Relief actif, mode Lire : la mission et le repérage ouvrent leur fiche ; la zone donne l'altitude (pas de fiche). Le banc de relief de test_relief_rp.py est posé sur la page."""
    rr = RRBg()
    pg = rr_shell(browser, rr)
    bench = TR.Bench()
    pg.route('**/*', lambda route: bench.handler(route) if route.request.url.startswith(TR.PT) else route.fallback())
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    viser(fr, 34.9, 36.4, 8)
    TR.tick_relief_pose(fr, pg)
    assert fr.evaluate('() => reliefLive()') is True and fr.evaluate('() => tapMode') == 'read'

    def clic(lat, lon):
        fr.evaluate('() => __RP.map.closePopup()')
        c = fr.evaluate('([la, lo]) => { const p = __RP.map.latLngToContainerPoint([la, lo]), r = __RP.map.getContainer().getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; }', [lat, lon])
        x, y = frame_xy(pg, c)
        pg.mouse.move(x - 4, y - 4)
        pg.mouse.move(x, y)
        pg.mouse.click(x, y)
        attendre_relief_repos(fr)
        return fr.evaluate("() => document.querySelectorAll('.leaflet-popup.cf-popup').length")
    n = fr.evaluate('() => __RP.S.points.length')
    # la mission est posée sur l'aérodrome d'Al Qusayr, qui la recouvre : on la déplace de 0,06° vers le nord-est pour la toucher
    fr.evaluate("() => { const it = __RP.layers[0].items.find(x => x.id === 'bg-301'); it.lat = 34.61; it.lon = 36.64; drawLayers(); }")
    viser(fr, 35.0, 36.2, 9)
    assert clic(34.61, 36.64) == 1 and fr.evaluate("() => document.querySelector('.cf-popup .cf-f-nm').textContent") == 'Frappe sur le dépôt de Al Qusayr'     # la mission
    assert clic(35.350001, 36.150001) == 1 and fr.evaluate("() => document.querySelector('.cf-popup .cf-f-nm').textContent") == 'Convoi au carrefour'                    # le repérage
    assert clic(35.255, 36.1) == 0                                                                                                                                     # la zone : pas de fiche
    assert fr.evaluate('() => __RP.S.points.length') == n and fr.evaluate('() => tapMode') == 'read'
    TR.tick_relief_pose(fr, pg)                                                                                                                                        # Relief décoché : la zone rouvre sa fiche
    assert fr.evaluate('() => reliefLive()') is False
    assert clic(35.255, 36.1) == 1


def test_4_les_heures(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    h = fr.evaluate("""() => ['2026-12-07T19:35:00Z', '2026-12-07T23:30:00Z', '2026-12-12T19:30:00Z', '2026-12-31T22:59:00Z', '', 'jamais', null].map(bgHour)""")
    assert h == ['20:35', '8 déc. 00:30', '12 déc. 20:30', '31 déc. 23:59', '', '', '']                # aujourd'hui à Paris : l'heure seule ; 23 h 30 UTC, c'est déjà le 8 à Paris : avec la date
    fr.evaluate("""() => { const l = __RP.layers[0]; l.source.updated = ''; const it = l.items.find(x => x.id === 'bg-301'); delete it.time; renderLayers(); drawLayers(); }""")
    assert fr.evaluate(LIGNES)[0]['meta'] == 'Lecture seule'                                           # pas d'heure : « Lecture seule » seul
    m = fiche(fr, 'bg-301', 'Frappe sur le dépôt de Al Qusayr')
    assert texte(m, 'cf-f-by') == ['par Mission lead']                                                 # sans heure : sans « · »


# ---------------------------------------------------------------------------------------------------- 5 · le dessin
def test_5_le_dessin(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    viser(fr, 35.19, 35.9, 9)
    halos = fr.evaluate("""() => Array.from(document.querySelectorAll('path.cf-halo')).map(p => [p.getAttribute('data-cf-halo'), p.getAttribute('stroke'), p.getAttribute('stroke-opacity'), p.getAttribute('stroke-width'), p.getAttribute('fill'),
      p.nextElementSibling ? p.nextElementSibling.getAttribute('stroke') : null])""")
    assert sorted(h[0] for h in halos) == ['bg-102', 'bg-105']                                          # la zone jaune et la ligne blanche ; ni la route verte, ni le cercle rouge, ni la frontière violette
    for h in halos:
        assert h[1] == '#1b1b1b' and float(h[2]) == 0.55 and h[4] == 'none', h
        assert float(h[3]) == 5.0, h                                                                   # le trait (2) + 3
    assert fr.evaluate("() => Array.from(document.querySelectorAll('path.cf-halo')).every(p => !p.getAttribute('class').includes('cf-hit') && p.style.pointerEvents !== 'auto' && !p.classList.contains('leaflet-interactive'))")
    # le liseré est SOUS son trait : même pane (le même <svg>), avant lui dans le DOM
    ordre = fr.evaluate("""() => ['bg-102', 'bg-105'].map(id => { const h = document.querySelector('path.cf-halo[data-cf-halo="' + id + '"]'), m = document.querySelector('path.cf-obj[data-cf-id="' + id + '"]');
      return [!!h && !!m, h.ownerSVGElement === m.ownerSVGElement, !!(h.compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING), h.getAttribute('stroke-dasharray'), m.getAttribute('stroke-dasharray')]; })""")
    assert ordre == [[True, True, True, None, None], [True, True, True, None, None]]
    # une frontière claire en tirets : son liseré garde les tirets du trait
    fr.evaluate("""() => { __RP.layers[0].items.find(x => x.id === 'bg-106').color = '#ffffff'; drawLayers(); }""")
    fr.evaluate("() => __RP.map.setView([35.2, 36.55], 9, { animate: false })")
    tirets = fr.evaluate("""() => { const h = document.querySelector('path.cf-halo[data-cf-halo="bg-106"]'), m = document.querySelector('path.cf-obj[data-cf-id="bg-106"]');
      return h ? [h.getAttribute('stroke-dasharray'), m.getAttribute('stroke-dasharray'), h.getAttribute('stroke-width'), m.getAttribute('stroke-width'), h.ownerSVGElement === m.ownerSVGElement, !!(h.compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING)] : null; }""")
    assert tirets == ['8 6', '8 6', '5', '2', True, True], tirets
    fr.evaluate("""() => { __RP.layers[0].items.find(x => x.id === 'bg-106').color = '#a855f7'; drawLayers(); __RP.map.setView([35.19, 35.9], 9, { animate: false }); }""")
    # un nom clair reçoit l'ombre sombre ; les autres non
    noms = fr.evaluate("() => Array.from(document.querySelectorAll('.cf-name')).filter(e => !e.classList.contains('cf-pt-nm')).map(e => [e.textContent, e.classList.contains('cf-name-halo')])")
    assert ['Ligne de front du 12', True] in noms and ["Zone d'engagement Alpha", True] in noms
    assert ["Route d'infiltration Mi-24", False] in noms and ['Couverture SA-11', False] in noms
    # les sommets nommés : le rond en tout temps, le nom dès le zoom 9, pas au zoom 8
    sommets = "() => Array.from(document.querySelectorAll('.cf-name')).map(e => e.textContent).filter(x => ['IP', 'Vallée', 'Crête', 'Cible'].includes(x)).sort()"
    attendre(fr, "__RP.map.getZoom() === 9", 'le zoom 9')
    assert fr.evaluate(sommets) == ['Cible', 'Crête', 'IP', 'Vallée']
    assert fr.evaluate("() => document.querySelectorAll('path.cf-vtx').length") == 4
    assert fr.evaluate("() => Array.from(document.querySelectorAll('path.cf-vtx')).every(p => p.getAttribute('fill') === '#f0e8d6' && p.getAttribute('stroke') === '#22c55e' && !p.classList.contains('leaflet-interactive'))")
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-name')).filter(e => e.textContent === 'IP').every(e => getComputedStyle(e).color === 'rgb(34, 197, 94)' && getComputedStyle(e).pointerEvents === 'none')")
    viser(fr, 35.19, 35.9, 8)
    attendre(fr, "__RP.map.getZoom() === 8", 'le zoom 8')
    assert fr.evaluate(sommets) == [] and fr.evaluate("() => document.querySelectorAll('path.cf-vtx').length") == 4
    viser(fr, 35.19, 35.9, 9)
    attendre(fr, "Array.from(document.querySelectorAll('.cf-name')).some(e => e.textContent === 'IP')", 'les noms revenus au zoom 9')
    # les pictogrammes du repérage (un œil) et de la mission (un fanion), au tracé arrondi
    assert fr.evaluate("() => { const g = document.querySelector('[data-cf-id=\"bg-107\"] svg g'); return [g.querySelector('path').getAttribute('d'), g.querySelector('circle') !== null, g.getAttribute('stroke-linejoin'), g.getAttribute('stroke')]; }") == [
        'M2.5 9C4.5 5.5 6.6 4.2 9 4.2S13.5 5.5 15.5 9C13.5 12.5 11.4 13.8 9 13.8S4.5 12.5 2.5 9Z', True, 'round', '#0068ff']
    assert fr.evaluate("() => { const g = document.querySelector('[data-cf-id=\"bg-301\"] svg g'); return [g.querySelector('path').getAttribute('d'), g.getAttribute('stroke-linejoin')]; }") == ['M5 15.5V2.8M5 3.2H14L12 6.2L14 9.2H5', 'round']
    assert fr.evaluate("() => document.querySelector('[data-cf-id=\"bg-101\"] svg g').getAttribute('stroke-linejoin')") == 'miter'       # les cinq autres restent comme avant
    assert fr.evaluate("() => cfSymbolSvg('other', '#ff0000')") == ('<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="9" fill="rgba(240,232,214,.85)"/>'
                                                                  '<g stroke="#ff0000" stroke-width="2" fill="none" stroke-linejoin="miter"><rect x="4.5" y="4.5" width="9" height="9"/></g></svg>')
    # la luminance : blanc et jaune ≥ 0,5 ; vert, rouge, violet, bleu en dessous
    lum = fr.evaluate("() => ['#ffffff', '#fbbf24', '#22c55e', '#ff0000', '#a855f7', '#0068ff'].map(c => Math.round(cfLum(c) * 100) / 100)")
    assert lum[0] == 1.0 and lum[1] == 0.58 and lum[2] == 0.41 and all(x < 0.5 for x in lum[2:])
    # un calque dessiné ou CombatFlite n'a aucun liseré, même en blanc
    fr.evaluate("""() => { cfMerge([cfLayer({ id: 'CF', name: 'cf', source: { kind: 'combatflite', file: 'x.cf' }, items: [{ type: 'zone', id: 'w', name: 'Blanche', kind: 'lines', points: [[35.1, 35.8], [35.2, 35.9]], color: '#ffffff' }] })]); layersChanged(); }""")
    assert fr.evaluate("() => Array.from(document.querySelectorAll('path.cf-halo')).map(p => p.getAttribute('data-cf-halo')).sort().join()") == 'bg-102,bg-105'
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 6 · le Dessin : la copie
def test_6_copier_pour_dessiner(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr)
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    fr.evaluate("() => { setTapMode('draw'); DR.menu = true; drSyncUi(); }")
    attendre(fr, "!!document.querySelector('[data-dr=\"copylayer\"]')", 'la ligne « Copier pour dessiner »')
    assert fr.evaluate("() => document.querySelector('.dr-ly.ro .n').textContent") == 'BG'
    assert 'Battleground' in fr.evaluate("() => document.querySelector('.dr-ly.ro').title")
    fr.click('[data-dr="copylayer"]')
    attendre(fr, "__RP.layers.some(l => l.source.kind === 'drawn')", 'le calque dessiné copié')
    stock = json.loads(fr.evaluate("() => localStorage.getItem('route_layers_v1')"))
    assert [l['source']['kind'] for l in stock['layers']] == ['drawn']                                  # la copie s'enregistre, le calque Battleground non
    items = {x['name']: x for x in stock['layers'][0]['items']}
    assert items['Frappe sur le dépôt de Al Qusayr']['author'] == 'Mission lead' and len(items['Frappe sur le dépôt de Al Qusayr']['tasks']) == 2
    assert items['Frappe sur le dépôt de Al Qusayr']['kind'] == 'mission' and items['Convoi au carrefour']['links'] == CALQUE['items'][6]['links'][::2]
    assert items['Route d\'infiltration Mi-24']['labels'] == ['IP', 'Vallée', 'Crête', 'Cible']
    assert 'bg-107' not in json.dumps(stock)                                                              # des ids neufs
    lid = fr.evaluate("() => __RP.layers.find(l => l.source.kind === 'drawn').id")
    # le menu Type d'un point « repérage » : les cinq genres et le sien
    def options(nom):
        fr.evaluate("""([lid, nom]) => { const it = __RP.layers.find(l => l.id === lid).items.find(x => x.name === nom); setTapMode('draw'); DR.layerId = lid; drSelect(lid, it.id); DR.sheet = true; DR.sheetKey = ''; drSyncUi(); }""", [lid, nom])
        attendre(fr, "!!document.getElementById('dr-f-kind')", 'le menu Type', lu="document.getElementById('dr-sheet') ? document.getElementById('dr-sheet').innerHTML.slice(0, 200) : '(pas de fiche)'")
        return fr.evaluate("() => Array.from(document.querySelectorAll('#dr-f-kind option')).map(o => [o.value, o.textContent, o.selected])")
    o = options('Convoi au carrefour')
    assert len(o) == 6 and [x[0] for x in o] == ['target', 'dmpi', 'exit', 'lz', 'other', 'recon'] and [x[0] for x in o if x[2]] == ['recon'] and o[5][1] == 'Repérage'
    o = options('Frappe sur le dépôt de Al Qusayr')
    assert [x[0] for x in o] == ['target', 'dmpi', 'exit', 'lz', 'other', 'mission'] and [x[0] for x in o if x[2]] == ['mission']
    o = options('SA-6 suspecté')
    assert [x[0] for x in o] == ['target', 'dmpi', 'exit', 'lz', 'other'] and [x[0] for x in o if x[2]] == ['other']
    # changer vers un des cinq est permis, jamais vers recon ou mission
    res = fr.evaluate("""([lid, nom]) => { const it = __RP.layers.find(l => l.id === lid).items.find(x => x.name === nom);
      const r = [it.kind, drSetField(it, 'kind', 'mission'), it.kind, drSetField(it, 'kind', 'recon'), it.kind, drSetField(it, 'kind', 'exit'), it.kind]; return r; }""", [lid, 'Convoi au carrefour'])
    assert res[0] == 'recon' and res[2] == 'recon' and res[4] == 'recon' and res[6] == 'exit'            # vers recon ou mission : jamais ; vers un des cinq : permis
    assert fr.evaluate("() => CF_POINT_KINDS.join()") == 'target,dmpi,exit,lz,other'                   # la palette ne propose jamais ces deux genres pour un objet neuf
    assert fr.evaluate("""() => { DR.tool = 'point'; DR.sel = null; DR.draft = drNewDraft('point'); DR.sheet = true; DR.sheetKey = ''; drSyncUi();
      return Array.from(document.querySelectorAll('#dr-f-kind option')).map(o => o.value).join(); }""") == 'target,dmpi,exit,lz,other'
    # les noms des sommets : retirés dès que le nombre de sommets change (ajout, retrait) ; déplacer un sommet les garde
    def route_copie():
        return fr.evaluate("""(lid) => { const it = __RP.layers.find(l => l.id === lid).items.find(x => x.name === "Route d'infiltration Mi-24"); return { id: it.id, labels: it.labels || null, n: it.points.length }; }""", lid)
    r0 = route_copie()
    assert r0['labels'] == ['IP', 'Vallée', 'Crête', 'Cible'] and r0['n'] == 4
    fr.evaluate("""([lid, id]) => { setTapMode('draw'); DR.layerId = lid; drSelect(lid, id); DR.tool = 'select'; drSyncUi(); __RP.map.setView([35.19, 35.9], 10, { animate: false }); drBuildHandles(); }""", [lid, r0['id']])
    attendre(fr, "document.querySelectorAll('.leaflet-marker-icon.v').length === 4", 'les quatre poignées de sommet', lu="document.querySelectorAll('.leaflet-marker-icon').length")
    box = fr.evaluate("() => { const r = document.querySelectorAll('.leaflet-marker-icon.v')[1].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    avant = fr.evaluate("""([lid, id]) => __RP.layers.find(l => l.id === lid).items.find(x => x.id === id).points[1].slice()""", [lid, r0['id']])
    pg.mouse.move(*frame_xy(pg, box))
    pg.mouse.down()
    pg.mouse.move(*frame_xy(pg, [box[0] + 30, box[1] + 18]), steps=6)
    pg.mouse.up()
    attendre(fr, "(() => { const p = __RP.layers.find(l => l.id === arg[0]).items.find(x => x.id === arg[1]).points[1]; return p[0] !== arg[2][0] || p[1] !== arg[2][1]; })()", 'le sommet déplacé', arg=[lid, r0['id'], avant])
    r1 = route_copie()
    assert r1['labels'] == ['IP', 'Vallée', 'Crête', 'Cible'] and r1['n'] == 4                       # déplacé : les noms restent
    fr.evaluate("""([lid, id]) => { drSelect(lid, id); DR.vtx = 1; drSyncUi(); drRemoveVertex(); }""", [lid, r0['id']])
    attendre(fr, "__RP.layers.find(l => l.id === arg[0]).items.find(x => x.id === arg[1]).points.length === 3", 'un sommet de moins', arg=[lid, r0['id']])
    r2 = route_copie()
    assert r2['labels'] is None and r2['n'] == 3                                                     # un sommet retiré : plus de noms
    stock = json.loads(fr.evaluate("() => localStorage.getItem('route_layers_v1')"))
    route = [x for l in stock['layers'] for x in l['items'] if x['name'] == "Route d'infiltration Mi-24"][0]
    assert 'labels' not in route                                                                     # absent de l'objet enregistré
    # un sommet ajouté (une poignée du milieu touchée) : même effet, sur une seconde copie
    fr.evaluate("() => { const l = __RP.layers.find(x => x.source.kind === 'battleground'); drCopyLayer(l); }")
    attendre(fr, "__RP.layers.filter(l => l.source.kind === 'drawn').length === 2", 'la seconde copie')
    lid2 = fr.evaluate("() => __RP.layers.filter(l => l.source.kind === 'drawn')[1].id")
    id2 = fr.evaluate("(lid) => __RP.layers.find(l => l.id === lid).items.find(x => x.name === \"Route d'infiltration Mi-24\").id", lid2)
    fr.evaluate("""([lid, id]) => { setTapMode('draw'); DR.layerId = lid; drSelect(lid, id); drSyncUi(); __RP.map.setView([35.19, 35.9], 10, { animate: false }); drBuildHandles(); }""", [lid2, id2])
    attendre(fr, "document.querySelectorAll('.leaflet-marker-icon.mid').length === 3", 'les trois poignées du milieu')
    mid = fr.evaluate("() => { const r = document.querySelector('.leaflet-marker-icon.mid').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    pg.mouse.click(*frame_xy(pg, mid))
    attendre(fr, "__RP.layers.find(l => l.id === arg[0]).items.find(x => x.id === arg[1]).points.length === 5", 'un sommet de plus', arg=[lid2, id2])
    assert fr.evaluate("""([lid, id]) => 'labels' in __RP.layers.find(l => l.id === lid).items.find(x => x.id === id)""", [lid2, id2]) is False
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 7 · le téléphone
def test_7_le_telephone(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr, w=412, h=915, touch=True)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    fr.click('button[data-tab="layers"]')
    attendre(fr, "document.body.dataset.activeTab === 'layers' && !!document.querySelector('#layers-list .cf-row-bg') && document.querySelector('#layers-list .cf-row-bg').getClientRects().length > 0", "l'onglet Calques ouvert",
             lu='[document.body.dataset.activeTab, document.getElementById("layers-list").innerHTML.length]')
    ligne = fr.evaluate("""() => { const r = document.querySelector('.cf-row-bg'), b = r.querySelector('[data-act="reload"]'), m = r.querySelector('.cf-meta'), q = e => { const x = e.getBoundingClientRect(); return [x.left, x.right, x.top, x.bottom]; };
      return { meta: m.textContent, ligne: q(r), meta_r: q(m), panneau: q(document.getElementById('panel')), parts: ['.cf-vis', '.cf-nm', '.cf-n', '.cf-meta', '.cf-lock', '[data-act="reload"]'].map(c => q(r.querySelector(c))), ref: q(b), ref_titre: b.title, ref_nom: b.getAttribute('aria-label'), larg: window.innerWidth, retirer: !!r.querySelector('[data-act="del"]') }; }""")
    assert ligne['meta'] == LIGNE_FR and ligne['ref_titre'] == 'Recharger depuis la Ready Room' and ligne['ref_nom'] == 'Recharger depuis la Ready Room' and ligne['retirer'] is False
    assert ligne['ligne'][0] >= 0 and ligne['ligne'][1] <= ligne['larg'] and ligne['ref'][1] <= ligne['larg'] and ligne['ref'][1] - ligne['ref'][0] >= 40       # ⟳ tient dans l'écran, assez grand pour le doigt
    assert ligne['meta_r'][1] <= ligne['ref'][0] + 1 or ligne['meta_r'][3] <= ligne['ref'][3]
    # la ligne entière dans le panneau, ses parties une à une
    pan = ligne['panneau']
    for nom, bornes in zip(['ligne', 'case', 'nom', 'comptes', 'lecture seule', 'cadenas', '⟳'], [ligne['ligne']] + ligne['parts']):
        assert bornes[0] >= pan[0] and bornes[1] <= pan[1] and bornes[2] >= pan[2] and bornes[3] <= pan[3], (nom, bornes, pan)
    n0 = n_toast(fr)
    fr.click('[data-act="reload"]')
    assert toast_apres(fr, n0) == 'Calque Battleground à jour ✓'                               # le toast du ⟳, pas un autre
    attendre_bg(fr, 2)
    # la fiche du repérage s'ouvre entièrement dans la carte : au téléphone, la carte se lit dans l'onglet Carte
    fr.click('button[data-tab="map"]')
    attendre(fr, "document.body.dataset.activeTab === 'map' && document.getElementById('map').getClientRects().length > 0", "l'onglet Carte ouvert")
    attendre_images(fr, 2)
    fr.evaluate("() => __RP.map.setView([35.62, 36.15], 9, { animate: false })")
    fr.evaluate('() => __RP.map.closePopup()')
    assert fr.evaluate(OUVRIR_FICHE, 'bg-107') is True
    attendre(fr, """(() => { const p = document.querySelector('.cf-popup .leaflet-popup-content-wrapper'), m = document.getElementById('map');
      if (!p || !m) return false; const a = p.getBoundingClientRect(), b = m.getBoundingClientRect();
      return a.width > 0 && a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom; })()""", 'la fiche du repérage dans la carte',
             lu="""(() => { const p = document.querySelector('.cf-popup .leaflet-popup-content-wrapper'), m = document.getElementById('map'); return [p && p.getBoundingClientRect().toJSON(), m && m.getBoundingClientRect().toJSON()]; })()""")
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-links a')).length") == 2
    h = fr.evaluate("() => document.querySelector('.cf-popup .rt-btn').offsetHeight")          # la hauteur mise en page : la carte peut encore glisser
    assert h >= 44, 'bouton de la fiche : %s px de haut' % h
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 8 · l'anglais
def test_8_anglais(browser):
    rr = RRBg()
    pg = rr_shell(browser, rr, lang='en')
    fr = ouvrir_rp(pg)
    attendre_calque(fr)
    l = fr.evaluate(LIGNES)[0]
    assert l['meta'] == LIGNE_EN and l['n'] == '4 zones · 1 ring · 3 points'
    assert fr.evaluate("() => document.querySelector('#layers-list [data-act=\"reload\"]').title") == 'Reload from the Ready Room'
    m = fiche(fr, 'bg-301', 'Frappe sur le dépôt de Al Qusayr')
    assert texte(m, 'cf-f-l') == ['Mission'] and texte(m, 'cf-f-by') == ['by Mission lead · 12 Dec 20:30']
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-th').textContent") == 'Tasks'
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-task span')).map(e => e.textContent)") == ['2 aircraft · open', '4 aircraft · open']
    assert texte(fiche(fr, 'bg-107', 'Convoi au carrefour'), 'cf-f-l') == ['Recon']
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-links a').textContent") == 'Photo 1 ↗'
    assert texte(fiche(fr, 'bg-103', "Route d'infiltration Mi-24"), 'cf-f-l') == ['Route · 4 points']
    assert texte(fiche(fr, 'bg-106', 'Limite de secteur Est'), 'cf-f-l') == ['Border']
    assert texte(fiche(fr, 'bg-105', 'Ligne de front du 12'), 'cf-f-l') == ['Line']
    assert texte(fiche(fr, 'bg-101', 'SA-6 suspecté'), 'cf-f-l') == ['Point']
    fr.evaluate("() => { const l = __RP.layers[0]; l.items.find(x => x.id === 'bg-301').tasks[0].status = 'Closed'; l.items.find(x => x.id === 'bg-301').tasks[1].status = ''; drawLayers(); }")
    fiche(fr, 'bg-301', 'Frappe sur le dépôt de Al Qusayr')
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-popup .cf-f-task span')).map(e => e.textContent)") == ['2 aircraft · closed', '4 aircraft']     # sans état : sans « · »
    ouvrir_section_calques(fr)
    n0 = n_toast(fr)
    fr.click('#layers-list [data-act="reload"]')
    assert toast_apres(fr, n0) == 'Battleground layer updated ✓'
    rr.bg = (500, {})
    n0 = n_toast(fr)
    fr.click('#layers-list [data-act="reload"]')
    assert toast_apres(fr, n0) == 'Battleground layer unavailable: the last one received stays on the map'
    assert pg.errs == []
