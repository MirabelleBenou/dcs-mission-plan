"""La maquette du lot calque-images (étape 1) : un faux calque Battleground dont des objets portent des images, joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau :
la Ready Room est simulée (FauxRR de test_partage_mission.py), ses images sont servies par la route de test (RRImages), jamais lues d'ailleurs. Le faux calque n'est que dans ce fichier.
Ce n'est pas un test (pas de test_ au début du nom) : python3 -B tests/maquette_calque_images.py <dossier de sortie> écrit les captures PNG et rend la mesure de chacune.
Les images : dessinées ici (Pillow), un sha256 vrai chacune ; la troisième image du navire et l'unique image du contact radar sont en 404."""
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_rp, attendre_shell, exemple, poser_mode, viser  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_partage_mission import RR, contexte, page, FauxRR  # noqa: E402
from test_rp_calque_battleground import BG_PATH, FIXTURE, OUVRIR_FICHE, attendre_bg, attendre_calque, ouvrir_rp  # noqa: E402
from urllib.parse import urlparse  # noqa: E402

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

CHEMIN = '/api/calques/battleground/images/'


# ---------------------------------------------------------------------------------------------------- les images de la maquette
def _mer(w, h, ciel):
    im = Image.new('RGB', (w, h), ciel)
    d = ImageDraw.Draw(im)
    hor = int(h * 0.42)
    for y in range(hor, h):
        k = (y - hor) / max(1, h - hor)
        d.line([(0, y), (w, y)], fill=(int(22 + 30 * (1 - k)), int(70 + 50 * (1 - k)), int(110 + 60 * (1 - k))))
    return im, d, hor


def navire_flanc():
    """Un navire de flanc, sur la mer (PNG, 1200 × 800)."""
    im, d, hor = _mer(1200, 800, (176, 196, 214))
    y = hor + 70
    d.polygon([(180, y), (1040, y), (980, y + 70), (250, y + 70)], fill=(88, 96, 104))
    d.rectangle([420, y - 80, 760, y], fill=(120, 128, 134))
    d.rectangle([520, y - 150, 650, y - 80], fill=(132, 140, 146))
    d.rectangle([575, y - 230, 590, y - 150], fill=(70, 74, 80))
    d.line([(450, y - 80), (330, y)], fill=(70, 74, 80), width=5)
    d.rectangle([760, y - 40, 900, y], fill=(104, 112, 118))
    d.text((200, y + 82), 'WARSHIP #1', fill=(230, 230, 230))
    for i in range(14):
        d.line([(0, hor + 40 + i * 22), (1200, hor + 40 + i * 22)], fill=(200, 215, 226, 40), width=1)
    return im.filter(ImageFilter.GaussianBlur(0.6))


def navire_radar():
    """Un écran radar, portrait (JPEG, 800 × 1000) : une image qui n'a pas le format de la fiche."""
    im = Image.new('RGB', (800, 1000), (10, 24, 14))
    d = ImageDraw.Draw(im)
    cx, cy = 400, 500
    for r in (120, 240, 360):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(40, 140, 70), width=2)
    d.line([(cx, cy - 380), (cx, cy + 380)], fill=(40, 140, 70))
    d.line([(cx - 380, cy), (cx + 380, cy)], fill=(40, 140, 70))
    d.polygon([(cx, cy), (cx + 300, cy - 210), (cx + 340, cy - 120)], fill=(20, 80, 40))
    for (x, y) in [(560, 330), (300, 620), (470, 700)]:
        d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(150, 255, 170))
    d.text((40, 40), 'SURFACE SEARCH · 3 CONTACTS', fill=(150, 255, 170))
    return im


def convoi():
    """Un convoi vu d'en haut (JPEG, 1024 × 768)."""
    im = Image.new('RGB', (1024, 768), (150, 128, 92))
    d = ImageDraw.Draw(im)
    for i in range(60):
        x, y = (i * 173) % 1024, (i * 97) % 768
        d.ellipse([x, y, x + 60 + i % 40, y + 26 + i % 20], fill=(138 + i % 20, 116 + i % 16, 84))
    d.line([(0, 560), (1024, 330)], fill=(92, 88, 80), width=46)
    for k in range(6):
        x = 120 + k * 150
        y = 560 - (x * 230 // 1024)
        d.rectangle([x, y - 14, x + 52, y + 8], fill=(58, 66, 44))
    return im


def _octets(im, fmt):
    b = io.BytesIO()
    im.save(b, fmt, **({'quality': 82} if fmt == 'JPEG' else {}))
    return b.getvalue()


IMGS = {}                                  # sha256 → (type, octets)


def une_image(im, fmt, mime):
    octets = _octets(im, fmt)
    sha = hashlib.sha256(octets).hexdigest()
    IMGS[sha] = (mime, octets)
    return {'sha256': sha, 'type': mime, 'url': CHEMIN + sha}


def sha_manquant(graine):
    sha = hashlib.sha256(graine.encode()).hexdigest()            # une image que le serveur n'a plus : 404
    return {'sha256': sha, 'type': 'image/png', 'url': CHEMIN + sha}


def faux_calque():
    """Le calque de la base de test, plus trois objets : « warship #1 » (un repère, 3 images dont la troisième est en 404), le repérage du convoi (1 image), un contact radar (1 image en 404).
    L'objet « SA-6 suspecté » n'a pas d'image."""
    cal = json.loads(json.dumps(FIXTURE))
    items = cal['layers'][0]['items']
    flanc, radar = une_image(navire_flanc(), 'PNG', 'image/png'), une_image(navire_radar(), 'JPEG', 'image/jpeg')
    items.append({'id': 'bg-401', 'name': 'warship #1', 'author': 'Alpha 1-1', 'note': 'Frégate, cap 090, 15 nœuds\nRadar de veille actif', 'time': '2026-12-12T19:22:00Z',
                  'type': 'point', 'lat': 35.62, 'lon': 35.62, 'kind': 'other', 'color': '#3b82f6', 'images': [flanc, radar, sha_manquant('perdue')]})
    for x in items:
        if x['id'] == 'bg-107':
            x['images'] = [une_image(convoi(), 'JPEG', 'image/jpeg')]
    items.append({'id': 'bg-402', 'name': 'Contact radar', 'author': 'Bravo 2-1', 'note': 'Aucune confirmation visuelle', 'time': '2026-12-12T19:25:00Z',
                  'type': 'point', 'lat': 35.3, 'lon': 35.75, 'kind': 'other', 'color': '#f59e0b', 'images': [sha_manquant('contact')]})
    return cal


class RRImages(FauxRR):
    """La Ready Room simulée : le calque (self.bg), les images (IMGS ; 404 sinon), le journal des demandes d'images (self.imgs)."""

    def __init__(self, calque):
        super().__init__()
        self.calque = calque
        self.imgs = []

    def handle(self, route):
        req = route.request
        u = urlparse(req.url)
        if u.path == BG_PATH:
            route.fulfill(status=200, body=json.dumps(self.calque), content_type='application/json')
        elif u.path.startswith(CHEMIN):
            sha = u.path[len(CHEMIN):]
            self.imgs.append({'sha': sha, 'cookie': req.headers.get('cookie')})
            if sha in IMGS:
                route.fulfill(status=200, body=IMGS[sha][1], content_type=IMGS[sha][0])
            else:
                route.fulfill(status=404, body='', content_type='text/plain')
        else:
            super().handle(route)


# ---------------------------------------------------------------------------------------------------- les gestes
def ouvrir(br, rr, w, h, lang='fr', touch=False, theme=None):
    pg = page(contexte(br, w=w, h=h, lang=lang, touch=touch, rr=rr), RR + '/outils/mission-plan/')
    pg.evaluate('() => SUITE.rrReady.then(() => true)')
    fr = ouvrir_rp(pg)
    attendre_bg(fr, 1)
    attendre_calque(fr)
    pg.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('show'); }")       # le toast de l'exemple chargé ne couvre pas la capture
    if theme:
        pg.evaluate('(t) => setTheme(t)', theme)
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + theme, arg=theme)
    return pg, fr


def fiche(fr, id, lat, lon, z=9):
    viser(fr, lat, lon, z)
    fr.evaluate('() => __RP.map.closePopup()')
    assert fr.evaluate(OUVRIR_FICHE, id) is True
    attendre(fr, "!!document.querySelector('.cf-popup .cf-f-nm')", 'la fiche ouverte')
    attendre(fr, """(() => { const im = document.querySelector('.cf-popup .cf-f-img'); if (!im) return true; const i = im.querySelector('img'); return !i || (i.complete) || !!im.querySelector('.cf-img-off'); })()""", "l'image de la fiche lue ou refusée")
    fr.wait_for_timeout(150)                       # la fiche a fini de se placer (autoPan)


def vue(pg, fr, i=0):
    fr.click('.cf-popup .cf-f-img')
    attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue en grand ouverte')
    for _ in range(i):
        pg.keyboard.press('ArrowRight')
    attendre(fr, "(() => { const m = document.querySelector('.cf-view'); const x = m.querySelector('.cf-view-img'); return !x || x.complete || !!m.querySelector('.cf-img-off'); })()", "l'image de la vue lue ou refusée")
    fr.wait_for_timeout(150)


def fermer_vue(pg, fr):
    pg.keyboard.press('Escape')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue en grand fermée')


def main(sortie):
    from playwright.sync_api import sync_playwright
    out = Path(sortie)
    out.mkdir(parents=True, exist_ok=True)
    cal = faux_calque()
    mesures = {}
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        # 1 280 × 800
        rr = RRImages(cal)
        pg, fr = ouvrir(br, rr, 1280, 800)
        fiche(fr, 'bg-401', 35.62, 35.62)
        pg.screenshot(path=str(out / '01_fiche_1280.png'))
        mesures['fiche_1280'] = fr.evaluate("() => { const r = e => { const x = document.querySelector(e).getBoundingClientRect(); return [Math.round(x.left), Math.round(x.top), Math.round(x.width), Math.round(x.height)]; }; return { popup: r('.cf-popup .leaflet-popup-content-wrapper'), vignette: r('.cf-f-img'), carte: r('#map') }; }")
        vue(pg, fr, 0)
        pg.screenshot(path=str(out / '02_vue_1280_image1.png'))
        pg.keyboard.press('ArrowRight')
        fr.wait_for_timeout(200)
        pg.screenshot(path=str(out / '03_vue_1280_image2_portrait.png'))
        pg.keyboard.press('ArrowRight')
        attendre(fr, "!!document.querySelector('.cf-view .cf-img-off')", 'la case indisponible dans la vue')
        pg.screenshot(path=str(out / '04_vue_1280_image3_indisponible.png'))
        mesures['demandes_images'] = len(rr.imgs)
        fermer_vue(pg, fr)
        fiche(fr, 'bg-107', 35.350001, 36.150001)
        pg.screenshot(path=str(out / '05_fiche_1280_reperage_une_image.png'))
        fiche(fr, 'bg-402', 35.3, 35.75)
        pg.screenshot(path=str(out / '06_fiche_1280_image_indisponible.png'))
        fiche(fr, 'bg-101', 35.41, 36.12)
        pg.screenshot(path=str(out / '07_fiche_1280_sans_image.png'))
        mesures['sans_image'] = fr.evaluate("() => document.querySelectorAll('.cf-popup .cf-f-img, .cf-popup img').length")
        pg.context.close()
        # 390 × 844, au doigt
        rr = RRImages(cal)
        pg, fr = ouvrir(br, rr, 390, 844, touch=True)
        fiche(fr, 'bg-401', 35.62, 35.62)
        pg.screenshot(path=str(out / '08_fiche_390.png'))
        mesures['fiche_390'] = fr.evaluate("() => { const r = e => { const x = document.querySelector(e).getBoundingClientRect(); return [Math.round(x.left), Math.round(x.top), Math.round(x.width), Math.round(x.height)]; }; return { popup: r('.cf-popup .leaflet-popup-content-wrapper'), vignette: r('.cf-f-img'), carte: r('#map') }; }")
        fr.tap('.cf-popup .cf-f-img')
        attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue en grand ouverte au doigt')
        attendre(fr, "(() => { const x = document.querySelector('.cf-view .cf-view-img'); return !!x && x.complete; })()", "l'image 1 lue")
        fr.wait_for_timeout(150)
        pg.screenshot(path=str(out / '09_vue_390_image1.png'))
        fr.tap('.cf-view-next')
        attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2")
        attendre(fr, "(() => { const x = document.querySelector('.cf-view .cf-view-img'); return !!x && x.complete; })()", "l'image 2 lue")
        fr.wait_for_timeout(150)
        pg.screenshot(path=str(out / '10_vue_390_image2_portrait.png'))
        mesures['vue_390'] = fr.evaluate("() => { const r = e => { const x = document.querySelector(e).getBoundingClientRect(); return [Math.round(x.left), Math.round(x.top), Math.round(x.width), Math.round(x.height)]; }; return { image: r('.cf-view-img'), prec: r('.cf-view-prev'), suiv: r('.cf-view-next'), croix: r('.cf-view .ui-close') }; }")
        fr.tap('.cf-view-next')
        attendre(fr, "!!document.querySelector('.cf-view .cf-img-off')", 'la case indisponible dans la vue (390)')
        pg.screenshot(path=str(out / '11_vue_390_image3_indisponible.png'))
        pg.context.close()
        # un thème Cartes (nuit, jour) et les quatre autres, la fiche puis la vue
        for th in ['cartes-nuit', 'cartes-jour', 'cw-nato', 'cw-soviet', 'modern-nato', 'modern-east']:
            rr = RRImages(cal)
            pg, fr = ouvrir(br, rr, 1280, 800, theme=th)
            fiche(fr, 'bg-401', 35.62, 35.62)
            pg.screenshot(path=str(out / ('12_fiche_%s.png' % th)))
            if th in ('cartes-nuit', 'cartes-jour'):
                vue(pg, fr, 1)
                pg.screenshot(path=str(out / ('13_vue_%s.png' % th)))
            pg.context.close()
        # l'anglais
        rr = RRImages(cal)
        pg, fr = ouvrir(br, rr, 1280, 800, lang='en')
        fiche(fr, 'bg-402', 35.3, 35.75)
        pg.screenshot(path=str(out / '14_fiche_en_image_indisponible.png'))
        fiche(fr, 'bg-401', 35.62, 35.62)
        pg.screenshot(path=str(out / '15_fiche_en.png'))
        br.close()
    print(json.dumps(mesures, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
