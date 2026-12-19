"""Les images des objets du calque Battleground du Route Planner : le champ `images` d'un objet (au plus 10, `{ sha256, type, url }`, `url` = le chemin de la Ready Room), la vignette de la fiche, la vue en grand,
la case « image indisponible », et la fiche recadrée sous les boutons de mode au téléphone. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : la Ready Room est simulée (FauxRR de
test_partage_mission.py) et sert, en plus du calque, les images de test (de petits PNG écrits ici, sans Pillow) ; toute requête qui n'est ni file:, data:, blob: ni de la Ready Room simulée est refusée, et chaque test
vérifie que les seules requêtes d'image vues vont au chemin de la Ready Room. Les contrôles passent par le DOM et les requêtes interceptées, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py).
1 le filtre du contrat, 2 un calque sans image inchangé à l'octet, 3 la fiche, 4 la vue en grand au clavier, 5 au doigt, 6 le 404 et l'illisible, 7 le téléphone, 8 l'anglais, 9 le Field Manual et le CHANGELOG."""
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
from version_block import SUITE_VERSION, DEV_BUILD  # noqa: E402
from banc_attente import attendre, attendre_images, viser  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_partage_mission import CTX, RR, APP, FauxRR, contexte, page  # noqa: E402
from test_rp_calque_battleground import BASE, BG_PATH, FIXTURE, FIXTURE_PATH, OUVRIR_FICHE, SANS_CHAMP, attendre_bg, attendre_calque, classes, ouvrir_rp, texte  # noqa: E402
from test_rp_menaces import open_rp  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

CHEMIN = '/api/calques/battleground/images/'
# les sorties de cfLayer(calque de la base de test) mesurées sur la base du lot (cfe5377, sans le champ) : le calque lu comme Battleground, comme calque dessiné, comme calque CombatFlite
EMPREINTES_V1 = ['e7b6d8a4563985d30772b9db1607ab322f6e1b5d05a68b1f2b82646156afcbbc', 'b1563d8b724d54c39bab57895ff71cb1953892f487ad54cec504b83d9dfa0e4b', '514f1eb2fc861bdfea4ba5da154f11e8fa13b26a904a45a4cf6cb665334e574c']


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


# ---------------------------------------------------------------------------------------------------- les images de test
def png(w, h, rgb):
    """Un PNG uni, écrit à la main (zlib seulement)."""
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')


IMGS = {}


def entree(octets, mime='image/png'):
    sha = hashlib.sha256(octets).hexdigest()
    IMGS[sha] = (mime, octets)
    return {'sha256': sha, 'type': 'image/png', 'url': CHEMIN + sha}


def perdue(graine):
    sha = hashlib.sha256(graine.encode()).hexdigest()            # une image que le serveur n'a plus : 404
    return {'sha256': sha, 'type': 'image/png', 'url': CHEMIN + sha}


def calque():
    """La base de test, plus : « warship #1 » (bg-401 : 3 images, la troisième en 404), « Contact radar » (bg-402 : une image en 404), « Photo illisible » (bg-403 : une image servie en 200 qui n'est pas une image),
    le repérage bg-107 (une image) et la mission bg-301 (deux images : la fiche la plus haute) ; « SA-6 suspecté » (bg-101) n'a pas d'image."""
    cal = json.loads(json.dumps(FIXTURE))
    items = cal['layers'][0]['items']
    a, b = entree(png(300, 200, (40, 90, 160))), entree(png(200, 300, (30, 120, 60)))
    pt = {'type': 'point', 'kind': 'other', 'color': '#3b82f6', 'author': 'Alpha 1-1', 'time': '2026-12-12T19:22:00Z'}
    items.append(dict(pt, id='bg-401', name='warship #1', note='Frégate, cap 090', lat=35.62, lon=35.62, images=[a, b, perdue('perdue')]))
    items.append(dict(pt, id='bg-402', name='Contact radar', note='Aucune confirmation', lat=35.3, lon=35.75, images=[perdue('contact')]))
    items.append(dict(pt, id='bg-403', name='Photo illisible', note='', lat=35.15, lon=35.9, images=[entree(b'ceci n est pas une image')]))
    for x in items:
        if x['id'] == 'bg-107':
            x['images'] = [entree(png(240, 160, (150, 128, 92)))]
        if x['id'] == 'bg-301':
            x['images'] = [a, b]
    return cal


class RRImg(FauxRR):
    """La Ready Room simulée : le calque, les images (404 pour un sha256 inconnu), le journal des demandes d'images (self.imgs : le chemin demandé)."""

    def __init__(self, cal=None):
        super().__init__()
        self.cal = cal if cal is not None else calque()
        self.imgs = []

    def handle(self, route):
        u = urlparse(route.request.url)
        if u.path == BG_PATH:
            route.fulfill(status=200, body=json.dumps(self.cal), content_type='application/json')
        elif u.path.startswith(CHEMIN):
            self.imgs.append(u.path)
            sha = u.path[len(CHEMIN):]
            if sha in IMGS:
                route.fulfill(status=200, body=IMGS[sha][1], content_type=IMGS[sha][0])
            else:
                route.fulfill(status=404, body='', content_type='text/plain')
        else:
            super().handle(route)


# ---------------------------------------------------------------------------------------------------- les gestes
def ouvrir(br, rr=None, w=1280, h=800, lang='fr', touch=False):
    rr = rr or RRImg()
    pg = page(contexte(br, w=w, h=h, lang=lang, touch=touch, rr=rr), RR + APP)
    pg.evaluate('() => SUITE.rrReady.then(() => true)')
    pg.urls = []
    pg.on('request', lambda r: pg.urls.append(r.url) if r.url.startswith('http') else None)
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    return pg, fr, rr


def fiche(fr, id, lat, lon, z=9):
    """Ouvre la fiche de l'objet `id` et attend que son image soit lue ou refusée."""
    viser(fr, lat, lon, z)
    fr.evaluate('() => __RP.map.closePopup()')
    assert fr.evaluate(OUVRIR_FICHE, id) is True, id
    attendre(fr, "!!document.querySelector('.cf-popup .cf-f-nm')", 'la fiche ouverte')
    attendre(fr, """(() => { const b = document.querySelector('.cf-popup .cf-f-img'); if (!b) return true; const i = b.querySelector('img'); return !i || i.complete; })()""", "l'image de la fiche lue ou refusée")


def ouvrir_vue(fr):
    fr.click('.cf-popup .cf-f-img')
    attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue en grand ouverte')
    attendre_vue(fr)


def attendre_vue(fr):
    attendre(fr, "(() => { const m = document.querySelector('.cf-view'), i = m.querySelector('.cf-view-img'); return !!m.querySelector('.cf-img-off') || (!!i && i.complete); })()", "l'image de la vue lue ou refusée",
             lu="document.querySelector('.cf-view').innerHTML.slice(0, 300)")


VUE = """() => { const m = document.querySelector('.cf-view'), i = m.querySelector('.cf-view-img'), a = document.activeElement;
  return { ouverte: !m.hidden, n: m.querySelector('.cf-view-n').textContent, titre: m.querySelector('.cf-view-t').textContent, src: i ? i.getAttribute('src') : null, case: !!m.querySelector('.cf-img-off'),
    nav: Array.from(m.querySelectorAll('.cf-view-nav')).map(b => !b.hidden), focus: a ? a.className : null, dans: m.contains(a) }; }"""


def vue(fr):
    return fr.evaluate(VUE)


def sortantes(urls):
    """Les demandes d'image du calque qui sortent de la Ready Room simulée : une adresse http qui porte un sha256, un `images` ou le domaine de test (les tuiles de fond de la carte, refusées par le banc, n'en sont pas)."""
    return [u for u in urls if not u.startswith((RR + '/', 'file:', 'data:', 'blob:')) and (re.search(r'[0-9a-f]{64}', u) or 'example.invalid' in u or 'images' in u)]


def requetes_ok(pg, rr):
    """Aucune demande d'image du calque ne sort de la Ready Room simulée (les tuiles de fond de la carte, refusées par le banc, ne sont pas des images du calque) ; toute demande d'image va au chemin du contrat."""
    assert sortantes(pg.urls) == []
    assert all(p.startswith(CHEMIN) and len(p) == len(CHEMIN) + 64 for p in rr.imgs), rr.imgs


# ---------------------------------------------------------------------------------------------------- 1 · le filtre du contrat
def une(sha='a' * 64, **kw):
    e = {'sha256': sha, 'type': 'image/png', 'url': CHEMIN + sha}
    e.update(kw)
    return e


def test_1_le_filtre_du_contrat(browser):
    pg, fr = open_rp(browser, 1280, 800, 'fr')
    try:
        def lire(images, extra=None):
            return fr.evaluate("([im, ex]) => { const o = cfItem(Object.assign({ type: 'point', lat: 35, lon: 36 }, ex || {}, im === undefined ? {} : { images: im })); return o.images === undefined ? null : JSON.parse(JSON.stringify(o.images)); }", [images, extra])

        h = ['%064x' % (i + 1) for i in range(14)]
        bon = une(h[0])
        assert lire([bon]) == [bon]
        # chaque type permis ; jamais le SVG ni un type inventé
        for ty in ('image/png', 'image/jpeg', 'image/webp', 'image/gif'):
            assert lire([une(h[0], type=ty)]) == [une(h[0], type=ty)], ty
        for ty in ('image/svg+xml', 'image/svg', 'text/html', 'image/PNG', 'image/bmp', '', None, 3):
            assert lire([une(h[0], type=ty)]) is None, ty
        assert lire([{'sha256': h[0], 'url': CHEMIN + h[0]}]) is None                                    # sans type
        # le sha256 : 64 hex, lu sans casse, gardé en minuscules
        maj = 'ABCDEF' + '0' * 58
        assert lire([{'sha256': maj, 'type': 'image/png', 'url': CHEMIN + maj.lower()}]) == [une(maj.lower())]
        assert lire([{'sha256': maj, 'type': 'image/png', 'url': CHEMIN + maj}]) is None                 # l'url, elle, est le chemin exact (minuscules) : un chemin en majuscules n'est pas le chemin
        for mauvais in ('a' * 63, 'a' * 65, 'g' * 64, ' ' + 'a' * 63, 'a' * 64 + '\n', '', None, 12, ['a' * 64]):
            assert lire([{'sha256': mauvais, 'type': 'image/png', 'url': CHEMIN + str(mauvais)}]) is None, repr(mauvais)
        # l'url : le chemin exact, avec le sha256 de l'entrée, rien d'autre
        refus = [CHEMIN + h[1], CHEMIN + h[0] + '?x=1', CHEMIN + h[0] + '#x', CHEMIN + h[0] + '/', CHEMIN + h[0] + '.png', '/' + CHEMIN[1:].upper() + h[0],
                 'https://images.example.invalid' + CHEMIN + h[0], 'http://images.example.invalid' + CHEMIN + h[0], '//images.example.invalid' + CHEMIN + h[0], 'https://images.example.invalid/x.png',
                 'data:image/png;base64,iVBORw0KGgo=', 'javascript:alert(1)', 'blob:http://rr.test/x', 'file:///etc/passwd', CHEMIN[1:] + h[0], '/api/calques/battleground/images/../images/' + h[0],
                 '', None, 5, [CHEMIN + h[0]], {'u': 1}]
        for u in refus:
            assert lire([une(h[0], url=u)]) is None, repr(u)
        assert lire([{'sha256': h[0], 'type': 'image/png'}]) is None                                     # sans url : pas gardée
        # ce qui n'est pas une entrée
        assert lire([None, 3, 'x', [], [1], True]) is None and lire([bon, None, 'x', 3]) == [bon]
        # un tableau seul compte ; vide, il n'y a pas de champ
        for pas in ('abc', 5, {'0': bon}, None, True):
            assert lire(pas) is None, repr(pas)
        assert lire([]) is None
        # au plus 10 : on filtre, puis on coupe ; l'ordre est gardé
        douze = [une(x) for x in h[:12]]
        assert lire(douze) == douze[:10]
        melange = [une(h[0], type='image/svg+xml'), une(h[1], url='https://x/y'), {'sha256': 'zz', 'type': 'image/png'}] + [une(x) for x in h[2:14]]
        assert lire(melange) == [une(x) for x in h[2:12]]                                                # les trois premières refusées ne comptent pas : dix valides suivent
        # les doublons : la première entrée seule
        assert lire([une(h[0]), une(h[1]), une(h[0], type='image/jpeg'), une(h[1].upper(), url=CHEMIN + h[1])]) == [une(h[0]), une(h[1])]
        # une entrée ne porte que ses trois champs ; l'objet tient son ordre (links, images, labels)
        assert lire([dict(bon, extra='x', alt='y')]) == [bon]
        ordre = fr.evaluate("([b]) => Object.keys(cfItem({ type: 'zone', points: [[35, 36], [35.1, 36.1]], labels: ['a'], images: [b], links: ['https://x/y'], time: '2026-12-12T19:30:00Z', author: 'a', note: 'n' })).slice(-6).join()", [bon])
        assert ordre == 'author,note,time,links,images,labels'
        # tout type d'objet lit le champ
        for it in ({'type': 'circle', 'radiusNm': 3}, {'type': 'zone', 'points': [[35, 36], [35.1, 36.1]]}, {'type': 'point'}, {'type': 'orbit', 'lat2': 35.2, 'lon2': 36.2, 'brg': 10}, {'type': 'box', 'brg': 0, 'lengthNm': 2, 'widthNm': 1},
                   {'type': 'symbol', 'sidc': 'SHGPUCI----K---'}, {'type': 'text', 'text': 'x'}):
            r = fr.evaluate("([it, b]) => { const o = cfItem(Object.assign({ lat: 35, lon: 36 }, it, { images: [b] })); return o ? JSON.parse(JSON.stringify(o.images || null)) : 'objet illisible'; }", [it, bon])
            assert r in ([bon], 'objet illisible'), (it['type'], r)
        assert lire([bon], {'type': 'circle', 'radiusNm': 3}) == [bon]
        # un calque : Battleground garde les images ; un calque dessiné, un calque CombatFlite n'en gardent jamais
        sources = fr.evaluate("""([b]) => { const mk = so => cfLayer({ id: 'L', name: 'x', source: so, items: [{ id: 'o', type: 'point', lat: 35, lon: 36, images: [b] }, { id: 'p', type: 'point', lat: 35, lon: 36 }] });
          return ['battleground', 'drawn', 'combatflite', 'autre'].map(k => { const l = mk({ kind: k }); return [k, 'images' in l.items[0], 'images' in l.items[1]]; }).concat([[ 'sans source', 'images' in mk(undefined).items[0], false ]]); }""", [bon])
        assert sources == [['battleground', True, False], ['drawn', False, False], ['combatflite', False, False], ['autre', False, False], ['sans source', False, False]]
        assert pg.errs == []
    finally:
        pg.context.close()


# ---------------------------------------------------------------------------------------------------- 2 · un calque sans image, inchangé à l'octet
def test_2_un_calque_sans_image_inchange(browser):
    pg, fr = open_rp(browser, 1280, 800, 'fr')
    try:
        # les trois sorties de la base : un point, une zone et un cercle sans champ neuf
        assert [fr.evaluate('(x) => JSON.stringify(cfItem(x))', x) for x in SANS_CHAMP] == BASE
        # le calque de la base de test, lu comme Battleground, comme calque dessiné, comme calque CombatFlite : le texte JSON de la base (empreinte mesurée avant le lot)
        cal = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))['layers'][0]
        assert not any('images' in x for x in cal['items'])
        sorties = []
        for so in (None, {'kind': 'drawn'}, {'kind': 'combatflite', 'file': 'a.cf'}):
            c = json.loads(json.dumps(cal))
            if so:
                c['source'] = so
            sorties.append(hashlib.sha256(fr.evaluate('(c) => JSON.stringify(cfLayer(c))', c).encode()).hexdigest())
        assert sorties == EMPREINTES_V1
        # un calque dessiné dont les objets portent des images : les images n'y sont pas ; la sortie est celle des mêmes objets sans le champ
        bon = une('b' * 64)
        avec = json.loads(json.dumps(cal)); avec['source'] = {'kind': 'drawn'}
        sans = json.loads(json.dumps(avec))
        for x in avec['items']:
            x['images'] = [bon]
        a, b = (fr.evaluate('(c) => JSON.stringify(cfLayer(c))', c) for c in (avec, sans))
        assert a == b and '"images":' not in a
        # ce qui s'enregistre : le calque dessiné, jamais d'image (le calque Battleground ne s'écrit pas)
        fr.evaluate("""([b]) => { cfMerge([cfLayer({ id: 'D1', name: 'Mes dessins', source: { kind: 'drawn' }, items: [{ type: 'point', id: 'dp', name: 'x', lat: 35, lon: 36, kind: 'other', color: '#ff0000', images: [b] }] })]); return layersChanged(); }""", [bon])
        assert 'images' not in fr.evaluate("() => localStorage.getItem('route_layers_v1')")
        assert pg.errs == []
    finally:
        pg.context.close()


# ---------------------------------------------------------------------------------------------------- 3 · la fiche
def test_3_la_fiche(browser):
    pg, fr, rr = ouvrir(browser)
    assert fr.evaluate("() => __RP.layers[0].items.find(x => x.id === 'bg-401').images.length") == 3           # l'image en 404 est une entrée comme une autre : le serveur ne le dit pas avant
    fiche(fr, 'bg-401', 35.62, 35.62)
    m = fr.evaluate("() => Array.from(document.querySelector('.cf-popup .cf-fiche').children).map(e => [e.className, e.textContent])")
    assert classes(m) == ['cf-f-nm', 'cf-f-l', 'cf-f-mgrs', 'cf-f-img', 'cf-f-note', 'cf-f-by', 'rt-btn go']       # la vignette : après le type et les coordonnées, avant la note
    assert texte(m, 'cf-f-img') == ['1 / 3']
    v = fr.evaluate("""() => { const b = document.querySelector('.cf-popup .cf-f-img'), i = b.querySelector('img'), r = b.getBoundingClientRect(), f = document.querySelector('.cf-popup .cf-fiche').getBoundingClientRect();
      return { tag: b.tagName, type: b.type, nom: b.getAttribute('aria-label'), imgs: document.querySelectorAll('.cf-popup img').length, src: i.getAttribute('src'), abs: i.src, alt: i.alt, w: r.width, h: r.height, fw: f.width,
        ok: i.naturalWidth, ref: i.referrerPolicy, off: !!b.querySelector('.cf-img-off'), dis: b.disabled, ancre: !!document.querySelector('.cf-popup a[href*="images"]') }; }""")
    sha = fr.evaluate("() => __RP.layers[0].items.find(x => x.id === 'bg-401').images[0].sha256")
    assert v['tag'] == 'BUTTON' and v['type'] == 'button' and v['nom'] == 'Agrandir l’image 1 sur 3' and v['alt'] == 'Image 1 sur 3'
    assert v['imgs'] == 1 and v['src'] == CHEMIN + sha and v['abs'] == RR + CHEMIN + sha          # une seule image dans la fiche : la première, à l'adresse de la Ready Room (même origine que la page)
    assert v['ok'] == 300 and v['off'] is False and v['dis'] is False and v['ref'] == 'no-referrer' and v['ancre'] is False
    assert v['h'] >= 44 and v['w'] >= 44                                                              # assez grande pour le doigt
    assert rr.imgs == [CHEMIN + sha]                                                                  # les autres images ne sont pas demandées avant la vue en grand
    # une seule image : pas de compte
    fiche(fr, 'bg-107', 35.350001, 36.150001)
    m = fr.evaluate("() => Array.from(document.querySelector('.cf-popup .cf-fiche').children).map(e => [e.className, e.textContent])")
    assert 'cf-f-img' in classes(m) and texte(m, 'cf-f-img') == [''] and 'cf-f-links' in classes(m)    # les liens « Photo n ↗ » du repérage restent
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-f-img').getAttribute('aria-label')") == 'Agrandir l’image 1 sur 1'
    # un objet sans image : la fiche d'avant, aucun <img>, aucun bouton
    fiche(fr, 'bg-101', 35.41, 36.12)
    m = fr.evaluate("() => Array.from(document.querySelector('.cf-popup .cf-fiche').children).map(e => [e.className, e.textContent])")
    assert 'cf-f-img' not in classes(m) and fr.evaluate("() => document.querySelectorAll('.cf-popup img, .cf-popup .cf-f-img, .cf-popup .cf-has-img').length") == 0
    # rien dans la carte elle-même : pas d'<img> sur les objets, quel que soit l'objet
    assert fr.evaluate("() => document.querySelectorAll('.leaflet-pane img[src*=\"images\"], .cf-obj img').length") == 0
    # la fiche d'un objet de zone ou de cercle qui porte des images : même vignette
    fr.evaluate("""() => { const l = __RP.layers[0], b = l.items.find(x => x.id === 'bg-401').images[0];
      l.items.find(x => x.id === 'bg-104').images = [b]; l.items.find(x => x.id === 'bg-102').images = [b]; drawLayers(); }""")
    fiche(fr, 'bg-104', 35.48, 36.3)
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup .cf-f-img').length") == 1
    # un calque dessiné : aucune vignette, même si le fichier portait des images
    fr.evaluate("""([b]) => { cfMerge([cfLayer({ id: 'D1', name: 'Mes dessins', source: { kind: 'drawn' }, items: [{ type: 'point', id: 'dp', name: 'Dessiné', lat: 35.5, lon: 35.3, kind: 'other', color: '#ff0000', images: [b] }] })]);
      layersChanged(); }""", [une('c' * 64)])
    viser(fr, 35.5, 35.3, 9)
    fr.evaluate('() => __RP.map.closePopup()')
    assert fr.evaluate(OUVRIR_FICHE, 'dp') is True
    attendre(fr, "!!document.querySelector('.cf-popup .cf-f-nm') && document.querySelector('.cf-popup .cf-f-nm').textContent === 'Dessiné'", 'la fiche du dessin')
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup img, .cf-popup .cf-f-img').length") == 0
    requetes_ok(pg, rr)
    assert pg.errs == []


def test_3_le_texte_du_calque_reste_du_texte(browser):
    """Un nom, un titre ou une note qui portent du HTML ne créent aucun élément ; la vignette est la seule image de la fiche."""
    pg, fr, rr = ouvrir(browser)
    fr.evaluate("""() => { const it = __RP.layers[0].items.find(x => x.id === 'bg-401'); it.name = '<img src=x onerror="window.__x=1">'; it.note = '<img src=y onerror="window.__x=2">'; drawLayers(); }""")
    fiche(fr, 'bg-401', 35.62, 35.62)
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup img').length") == 1
    ouvrir_vue(fr)
    assert fr.evaluate("() => document.querySelector('.cf-view-t').textContent") == '<img src=x onerror="window.__x=1">'
    assert fr.evaluate("() => document.querySelectorAll('.cf-view img').length") == 1 and fr.evaluate('() => window.__x === undefined')
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 4 · la vue en grand, au clavier
def test_4_la_vue_au_clavier(browser):
    pg, fr, rr = ouvrir(browser)
    fiche_posee(fr, 'bg-401', 35.62, 35.62)                 # la carte s'est recadrée sur la fiche : la vue du départ est celle d'après
    centre = fr.evaluate('() => __RP.map.getCenter().lat + "|" + __RP.map.getCenter().lng + "|" + __RP.map.getZoom()')
    sha = fr.evaluate("() => __RP.layers[0].items.find(x => x.id === 'bg-401').images.map(i => i.sha256)")
    assert fr.evaluate("() => document.querySelector('.cf-view') === null") is True              # la vue n'existe qu'une fois ouverte
    ouvrir_vue(fr)
    v = vue(fr)
    assert v['ouverte'] and v['n'] == '1 / 3' and v['titre'] == 'warship #1' and v['src'] == CHEMIN + sha[0] and v['nav'] == [True, True]
    assert v['focus'] == 'ui-close' and v['dans']                                                      # le focus va à la croix
    assert fr.evaluate("() => { const m = document.querySelector('.cf-view'); return [m.getAttribute('role'), m.getAttribute('aria-modal'), m.getAttribute('aria-label')]; }") == ['dialog', 'true', 'warship #1 · Image 1 sur 3']
    # → et ← : l'ordre du serveur, et on boucle
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2")
    attendre_vue(fr)
    assert vue(fr)['src'] == CHEMIN + sha[1]
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3")
    attendre_vue(fr)
    assert vue(fr)['case'] is True and vue(fr)['src'] is None                                          # la troisième est en 404 : la case, pas une image cassée
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '1 / 3'", "retour à l'image 1")
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3, par la gauche")
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2, par la gauche")
    assert fr.evaluate('() => __RP.map.getCenter().lat + "|" + __RP.map.getCenter().lng + "|" + __RP.map.getZoom()') == centre        # les flèches ne déplacent pas la carte
    # Tab est piégé dans la vue (croix, précédente, suivante, + ; − est grisé à l'ajusté, donc hors de l'ordre), Maj+Tab aussi
    vus = []
    for _ in range(7):
        pg.keyboard.press('Tab')
        vus.append(fr.evaluate("() => [document.querySelector('.cf-view').contains(document.activeElement), document.activeElement.className]"))
    assert all(d for d, _ in vus), vus
    assert len({c for _, c in vus}) == 4, vus
    for _ in range(4):
        pg.keyboard.press('Shift+Tab')
        assert fr.evaluate("() => document.querySelector('.cf-view').contains(document.activeElement)") is True
    # les boutons : précédente et suivante, nommés ; au clavier (Entrée)
    noms = fr.evaluate("() => Array.from(document.querySelectorAll('.cf-view button')).map(b => [b.className, b.getAttribute('aria-label'), Math.round(b.getBoundingClientRect().width), Math.round(b.getBoundingClientRect().height)])")
    noms = [n for n in noms if n[0] != 'cf-view-fit']                                                  # « Taille ajustée » n'existe qu'agrandie : cachée, elle n'a pas de taille ; les autres boutons sont tous là
    assert sorted(noms) == sorted([['ui-close', 'Fermer', 44, 44], ['cf-view-nav cf-view-prev', 'Image précédente', 44, 44], ['cf-view-nav cf-view-next', 'Image suivante', 44, 44],
                                   ['cf-view-zb cf-view-zout', 'Zoom arrière', 44, 44], ['cf-view-zb cf-view-zin', 'Zoom avant', 44, 44]])
    fr.focus('.cf-view-next')
    pg.keyboard.press('Enter')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3, par le bouton")
    # Échap ferme, rend le focus à la vignette, et l'image est vidée (plus aucun chargement)
    pg.keyboard.press('Escape')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée')
    assert fr.evaluate("() => [document.activeElement.className, document.querySelector('.cf-view-stage').children.length, document.querySelectorAll('.cf-popup').length]") == ['cf-f-img', 0, 1]       # la fiche reste ouverte
    # la flèche d'une vue fermée ne fait rien ; la croix, le fond ferment
    pg.keyboard.press('ArrowRight')
    assert fr.evaluate("() => document.querySelector('.cf-view').hidden") is True
    ouvrir_vue(fr)
    assert vue(fr)['n'] == '1 / 3'                                                                    # elle s'ouvre toujours sur la première
    fr.click('.cf-view .ui-close')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée par la croix')
    ouvrir_vue(fr)
    fr.click('.cf-view .ui-backdrop', position={'x': 5, 'y': 300})
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée par le fond')
    # une seule image : ni flèches, ni compte ; les flèches du clavier ne font rien
    fiche(fr, 'bg-107', 35.350001, 36.150001)
    ouvrir_vue(fr)
    v = vue(fr)
    assert v['nav'] == [False, False] and v['n'] == '' and v['titre'] == 'Convoi au carrefour' and v['src'] is not None
    pg.keyboard.press('ArrowRight')
    pg.keyboard.press('ArrowLeft')
    assert vue(fr)['src'] == v['src'] and vue(fr)['n'] == ''
    pg.keyboard.press('Tab')
    assert fr.evaluate("() => document.activeElement.className") == 'cf-view-zb cf-view-zin'            # une seule image : plus de flèches ; reste « + » (« − » est grisé à l'ajusté)
    pg.keyboard.press('Tab')
    assert fr.evaluate("() => document.activeElement.className") == 'ui-close'                         # et la croix : le piège boucle
    pg.keyboard.press('Escape')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée')
    requetes_ok(pg, rr)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 5 · la vue en grand, au doigt
def glisser(pg, fr, dx, dy=0):
    """Un glissé du doigt au centre de la scène de la vue (évènements tactiles du navigateur, par son protocole)."""
    o = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    c = fr.evaluate("() => { const r = document.querySelector('.cf-view-stage').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    x, y = c[0] + o[0], c[1] + o[1]
    cdp = pg.context.new_cdp_session(pg)
    try:
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
        for k in range(1, 7):
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * k / 6, 'y': y + dy * k / 6}]})
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    finally:
        cdp.detach()
    fr.wait_for_timeout(250)                       # délai voulu : le doigt est levé, le geste suivant est un autre geste (hors de la fenêtre du double toucher)


def test_5_la_vue_au_doigt(browser):
    pg, fr, rr = ouvrir(browser, w=390, h=844, touch=True)
    fiche(fr, 'bg-401', 35.62, 35.62)
    fr.tap('.cf-popup .cf-f-img')
    attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue en grand ouverte au doigt')
    attendre_vue(fr)
    assert vue(fr)['n'] == '1 / 3'
    # les boutons : 44 px au moins, dans l'écran
    mes = fr.evaluate("""() => { const w = window.innerWidth, h = window.innerHeight; return ['.cf-view-prev', '.cf-view-next', '.cf-view .ui-close'].map(s => { const r = document.querySelector(s).getBoundingClientRect();
      return [s, r.width, r.height, r.left >= 0 && r.right <= w && r.top >= 0 && r.bottom <= h]; }); }""")
    assert all(w >= 44 and h >= 44 and ok for _, w, h, ok in mes), mes
    fr.tap('.cf-view-next')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2, au bouton")
    attendre_vue(fr)
    # l'image portrait tient entière dans l'écran
    r = fr.evaluate("() => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [i.left >= 0, i.right <= window.innerWidth, i.top >= 0, i.bottom <= window.innerHeight]; }")
    assert r == [True, True, True, True]
    # un glissé vers la gauche : l'image suivante ; vers la droite : la précédente
    glisser(pg, fr, -120)
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3, au glissé vers la gauche")
    glisser(pg, fr, 120)
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2, au glissé vers la droite")
    # un glissé court, ou plus vertical qu'horizontal, ne change rien
    glisser(pg, fr, -20)
    glisser(pg, fr, -60, 120)
    attendre_images(fr, 3)       # le glissé court ou vertical est jugé au doigt levé : aucune image de plus ne doit avoir changé la page
    assert vue(fr)['n'] == '2 / 3'
    fr.tap('.cf-view .ui-close')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée au doigt')
    requetes_ok(pg, rr)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 6 · le 404, l'illisible, hors de la Ready Room
def test_6_le_404_et_l_illisible(browser):
    pg, fr, rr = ouvrir(browser)
    # l'unique image est en 404 : la case à la place de la vignette, rien de cassé, rien à agrandir
    fiche(fr, 'bg-402', 35.3, 35.75)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-img-off')", 'la case indisponible')
    v = fr.evaluate("""() => { const b = document.querySelector('.cf-popup .cf-f-img'), c = b.querySelector('.cf-img-off'), r = b.getBoundingClientRect();
      return { imgs: document.querySelectorAll('.cf-popup img').length, texte: c.textContent, role: c.getAttribute('role'), nom: c.getAttribute('aria-label'), dis: b.disabled, h: r.height, w: r.width, nomb: b.getAttribute('aria-label'), n: b.querySelectorAll('.cf-f-img-n').length }; }""")
    assert v['imgs'] == 0 and v['texte'] == 'Image indisponible' and v['role'] == 'img' and v['nom'] == 'Image indisponible' and v['dis'] is True and v['nomb'] is None and v['n'] == 0
    assert abs(v['h'] - 120) < 0.5                                                                              # la même hauteur que la vignette : la fiche ne bouge pas
    # l'unique image est illisible (200, mais pas une image) : la même case
    fiche(fr, 'bg-403', 35.15, 35.9)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-img-off')", 'la case indisponible (illisible)')
    assert fr.evaluate("() => document.querySelectorAll('.cf-popup img').length") == 0
    # plusieurs images, la première bonne : la troisième, en 404, est une case dans la vue en grand ; les flèches restent
    fiche(fr, 'bg-401', 35.62, 35.62)
    ouvrir_vue(fr)
    fr.click('.cf-view-prev')                                                                         # de la première à la dernière
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3")
    attendre_vue(fr)
    v = vue(fr)
    assert v['case'] is True and v['nav'] == [True, True] and fr.evaluate("() => document.querySelector('.cf-view .cf-img-off').textContent") == 'Image indisponible'
    assert fr.evaluate("() => document.querySelectorAll('.cf-view img').length") == 0
    fr.click('.cf-view-next')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '1 / 3'", "l'image 1")
    attendre_vue(fr)
    assert vue(fr)['case'] is False
    pg.keyboard.press('Escape')
    # si la première est en 404 mais pas les autres, la vignette est une case qui s'ouvre quand même
    fr.evaluate("""() => { const it = __RP.layers[0].items.find(x => x.id === 'bg-401'); it.images = [it.images[2], it.images[0]]; drawLayers(); }""")
    fiche(fr, 'bg-401', 35.62, 35.62)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-img-off')", 'la case')
    assert fr.evaluate("() => [document.querySelector('.cf-popup .cf-f-img').disabled, document.querySelector('.cf-popup .cf-f-img-n').textContent]") == [False, '1 / 2']
    ouvrir_vue(fr)
    fr.click('.cf-view-next')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 2'", "l'image 2")
    attendre_vue(fr)
    assert vue(fr)['case'] is False and vue(fr)['src'] is not None
    requetes_ok(pg, rr)
    assert pg.errs == []


def test_6_hors_de_la_ready_room(browser, tmp_path):
    """Un fichier de calques ouvert hors Ready Room : les chemins valides sont gardés, les images ne se lisent pas, la fiche le dit par la case, sans erreur ; aucune requête n'en sort."""
    cal = calque()
    f = tmp_path / 'calques.json'
    f.write_text(json.dumps({'format': 'dcs-layers-v1', 'layers': [cal['layers'][0]]}), encoding='utf-8')
    ctx = contexte(browser)
    pg = page(ctx, 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html'))
    pg.requetes = []
    pg.on('request', lambda r: pg.requetes.append(r.url) if not r.url.startswith(('file:', 'data:', 'blob:')) else None)
    fr = ouvrir_rp(pg)
    fr.set_input_files('#file-open', str(f))
    attendre_calque(fr)
    assert fr.evaluate("() => __RP.layers[0].items.find(x => x.id === 'bg-401').images.length") == 3
    fiche(fr, 'bg-401', 35.62, 35.62)
    assert fr.evaluate("() => [document.querySelectorAll('.cf-popup img').length, !!document.querySelector('.cf-popup .cf-img-off'), document.querySelector('.cf-popup .cf-img-off').textContent]") == [0, True, 'Image indisponible']
    assert sortantes(pg.requetes) == []
    assert pg.errs == []
    # un fichier dont les images pointent ailleurs : aucune image gardée, aucune requête
    cal['layers'][0]['items'][-1]['images'] = [{'sha256': 'a' * 64, 'type': 'image/png', 'url': 'https://images.example.invalid/x.png'}]
    for x in cal['layers'][0]['items']:
        x.pop('images', None)
    cal['layers'][0]['items'][-1]['images'] = [{'sha256': 'a' * 64, 'type': 'image/png', 'url': 'https://images.example.invalid/x.png'}]
    f.write_text(json.dumps({'format': 'dcs-layers-v1', 'layers': [cal['layers'][0]]}), encoding='utf-8')
    fr.set_input_files('#file-open', str(f))
    attendre(fr, "__RP.layers[0].items.some(x => x.id === 'bg-402') && !('images' in __RP.layers[0].items.find(x => x.id === 'bg-402'))", 'le calque relu sans image')
    assert sortantes(pg.requetes) == []


# ---------------------------------------------------------------------------------------------------- 7 · le téléphone
def bornes(fr):
    return fr.evaluate("""() => { const q = e => { const r = document.querySelector(e).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, c = document.querySelector('.cf-popup .leaflet-popup-content');
      return { fiche: q('.cf-popup .leaflet-popup-content-wrapper'), modes: q('#tapmode'), carte: q('#map'), defile: c.classList.contains('leaflet-popup-scrolled'), haut: c.scrollHeight, vu: c.clientHeight,
        bouton: (() => { const b = document.querySelector('.cf-popup .rt-btn'); return b ? q('.cf-popup .rt-btn') : null; })(), contenu: q('.cf-popup .leaflet-popup-content') }; }""")


def fiche_posee(fr, id, lat, lon, z=9):
    """Ouvre la fiche et attend qu'elle ait fini de se placer (deux lectures égales à 100 ms d'écart)."""
    fiche(fr, id, lat, lon, z)
    fr.evaluate('() => { window.__bornes = null; }')
    attendre(fr, """(() => { const w = document.querySelector('.cf-popup .leaflet-popup-content-wrapper'); if (!w) return false; const r = w.getBoundingClientRect(), k = [r.left, r.top, r.width, r.height].map(Math.round).join();
      const ok = window.__bornes && window.__bornes[0] === k && performance.now() - window.__bornes[1] > 200; if (!window.__bornes || window.__bornes[0] !== k) window.__bornes = [k, performance.now()]; return !!ok; })()""", 'la fiche posée et stable')
    return bornes(fr)


@pytest.mark.parametrize('w,h', [(390, 844), (360, 740), (360, 640)])
def test_7_la_fiche_au_telephone_sous_les_boutons_de_mode(browser, w, h):
    pg, fr, rr = ouvrir(browser, w=w, h=h, touch=True)
    for id, lat, lon in (('bg-401', 35.62, 35.62), ('bg-301', 34.550004, 36.580004), ('bg-107', 35.350001, 36.150001), ('bg-101', 35.41, 36.12)):
        b = fiche_posee(fr, id, lat, lon)
        f, mo, ca = b['fiche'], b['modes'], b['carte']
        assert f[1] >= mo[3] - 0.5, (id, 'la fiche passe sous les boutons de mode', f, mo)            # le haut de la fiche est sous les boutons
        assert f[0] >= ca[0] - 0.5 and f[2] <= ca[2] + 0.5 and f[3] <= ca[3] + 0.5, (id, 'la fiche sort de la carte', f, ca)
        # trop haute pour la carte, la fiche défile en elle-même et son bouton reste atteignable ; sinon elle est entière
        if b['defile']:
            fr.evaluate("() => { const c = document.querySelector('.cf-popup .leaflet-popup-content'); c.scrollTop = c.scrollHeight; }")
            if id != 'bg-101':
                r = fr.evaluate("() => { const c = document.querySelector('.cf-popup .leaflet-popup-content').getBoundingClientRect(), b = document.querySelector('.cf-popup .rt-btn').getBoundingClientRect(); return [b.top >= c.top - 0.5, b.bottom <= c.bottom + 0.5]; }")
                assert r == [True, True], (id, r)
        else:
            assert b['haut'] <= b['vu'] + 1, (id, b)
    requetes_ok(pg, rr)
    assert pg.errs == []


def test_7_la_fiche_au_bureau_n_est_pas_changee(browser):
    """À 1 280 px la carte est haute : la fiche d'une mission à tâches et celle de « warship #1 » sont entières, sans défilement, et sous les boutons de mode."""
    pg, fr, rr = ouvrir(browser)
    for id, lat, lon in (('bg-401', 35.62, 35.62), ('bg-301', 34.550004, 36.580004)):
        b = fiche_posee(fr, id, lat, lon)
        assert b['defile'] is False and b['haut'] <= b['vu'] + 1, id
        assert b['fiche'][1] >= b['modes'][3] - 0.5 or b['fiche'][2] <= b['modes'][0] or b['fiche'][0] >= b['modes'][2], id
        assert b['fiche'][3] <= b['carte'][3] + 0.5
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 8 · l'anglais
def test_8_anglais(browser):
    pg, fr, rr = ouvrir(browser, lang='en')
    fiche(fr, 'bg-401', 35.62, 35.62)
    assert fr.evaluate("() => [document.querySelector('.cf-popup .cf-f-img').getAttribute('aria-label'), document.querySelector('.cf-popup .cf-f-img img').alt]") == ['Enlarge image 1 of 3', 'Image 1 of 3']
    ouvrir_vue(fr)
    noms = fr.evaluate("() => Array.from(document.querySelectorAll('.cf-view button')).map(b => b.getAttribute('aria-label')).sort()")
    assert noms == ['Close', 'Fit to screen', 'Next image', 'Previous image', 'Zoom in', 'Zoom out']
    assert fr.evaluate("() => document.querySelector('.cf-view').getAttribute('aria-label')") == 'warship #1 · Image 1 of 3'
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3")
    attendre_vue(fr)
    assert fr.evaluate("() => document.querySelector('.cf-view .cf-img-off').textContent") == 'Image unavailable'
    pg.keyboard.press('Escape')
    fiche(fr, 'bg-402', 35.3, 35.75)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-img-off')", 'la case')
    assert fr.evaluate("() => document.querySelector('.cf-popup .cf-img-off').textContent") == 'Image unavailable'
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 9 · le Field Manual et le CHANGELOG
FM_FR = 'Un objet peut aussi porter des images : la première s’affiche en vignette dans sa fiche, un toucher l’ouvre en grand, où l’on zoome en pinçant, par un double toucher, à la molette, par un double clic ou avec les boutons − et +.'
FM_EN = 'An object can also carry images: the first one shows as a thumbnail in its sheet, and a touch opens it full size, where it zooms by pinching, a double tap, the wheel, a double click or the − and + buttons.'


def test_9_le_field_manual_et_le_changelog():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace('\u202f', ' ').replace('\xa0', ' ')       # le manuel met une espace fine avant « : »
    for frag, avant, apres in ((FM_FR, 'les tâches d’une mission.', 'Copier pour dessiner'), (FM_EN, 'a mission’s tasks.', 'Copy to draw')):
        assert fm.count(frag) == 1, frag[:40]                                                          # une seule fois, dans la phrase du calque Battleground
        i = fm.index(frag)
        assert fm[i - len(avant) - 1:i].strip() == avant and fm[i + len(frag):i + len(frag) + len(apres) + 2].strip().startswith(apres)
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert 'An object of this layer can carry images' in log and 'a tall sheet stays below the mode buttons' in log
    assert ('MP-V%s+%d' % (SUITE_VERSION, DEV_BUILD)) in log and 'the − and + buttons' in log
    mp = (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8')
    rp = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
    assert FM_FR not in mp and FM_FR not in rp and CHEMIN in rp          # la phrase n'est qu'au manuel ; le chemin est dans le Route Planner
