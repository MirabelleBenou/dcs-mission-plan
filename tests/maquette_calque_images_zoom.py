"""La maquette du lot calque-images-zoom (étape 1) : le zoom de la vue en grand d'une image du calque Battleground, et le bouton « Carte sur toute la fenêtre » enfoncé sous les six thèmes.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : la Ready Room est simulée, ses images servies par la route de test (voir maquette_calque_images.py, dont ce script reprend le faux calque).
Ce n'est pas un test (pas de test_ au début du nom) :
    python3 -B tests/maquette_calque_images_zoom.py <dossier de sortie> <dossier des clichés « avant »> <partie>
  partie « avant » : le bouton enfoncé sur le dist tel qu'il est (à lancer AVANT de corriger le CSS) : écrit les clichés « avant » dans le dossier des clichés ;
  partie « apres » : le bouton enfoncé sur le dist corrigé, assemblé avec les clichés « avant » (une planche par thème) ; partie « zoom » : les images du zoom ; « tout » : « apres » puis « zoom ».
Les gestes du doigt sont des Pointer Events simulés (deux pointeurs pour le pincement), la souris et le clavier ceux de Playwright."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import maquette_calque_images as M  # noqa: E402
from banc_attente import attendre  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour']


# ---------------------------------------------------------------------------------------------------- l'image de la maquette : plus fine que celle de la première maquette, pour que le zoom ait quelque chose à montrer
def navire_flanc_fin():
    """Le navire de flanc en 2 400 × 1 600 : un numéro de coque et une inscription, trop petits à l'ajusté, lisibles agrandis."""
    im, d, hor = M._mer(2400, 1600, (176, 196, 214))
    s = 2
    y = hor + 70 * s
    d.polygon([(180 * s, y), (1040 * s, y), (980 * s, y + 70 * s), (250 * s, y + 70 * s)], fill=(88, 96, 104))
    d.rectangle([420 * s, y - 80 * s, 760 * s, y], fill=(120, 128, 134))
    d.rectangle([520 * s, y - 150 * s, 650 * s, y - 80 * s], fill=(132, 140, 146))
    d.rectangle([575 * s, y - 230 * s, 590 * s, y - 150 * s], fill=(70, 74, 80))
    d.line([(450 * s, y - 80 * s), (330 * s, y)], fill=(70, 74, 80), width=10)
    d.rectangle([760 * s, y - 40 * s, 900 * s, y], fill=(104, 112, 118))
    for k in range(5):                                                                    # les hublots
        d.ellipse([470 * s + k * 50 * s, y - 55 * s, 490 * s + k * 50 * s, y - 35 * s], fill=(40, 46, 52))
    f_gros, f_petit = ImageFont.load_default(size=44), ImageFont.load_default(size=22)
    d.text((300 * s, y + 18 * s), 'F 17', fill=(236, 236, 236), font=f_gros)               # le numéro de coque : lisible à l'ajusté à peine
    d.text((545 * s, y - 135 * s), 'CIC · RADAR 3D', fill=(30, 34, 38), font=f_petit)       # l'inscription du poste : seulement agrandie
    d.text((200 * s, y + 92 * s), 'WARSHIP #1 · CAP 090 · 15 KT', fill=(230, 230, 230), font=f_petit)
    return im


# ---------------------------------------------------------------------------------------------------- les clichés du bouton plein écran
# le contraste de l'icône (couleur du bouton) et de l'anneau de focus (couleur du contour) contre le fond du bouton, en ratio WCAG
CONTRASTE = """() => { const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
  const b = document.querySelector('.rp-full-btn'), cs = getComputedStyle(b), y = lum(cs.backgroundColor);
  const cr = c => { const x = lum(c); return +((Math.max(x, y) + .05) / (Math.min(x, y) + .05)).toFixed(2); };
  return { icone: cs.color, fond: cs.backgroundColor, contraste_icone: cr(cs.color), anneau: cs.outlineColor, anneau_visible: b.matches(':focus-visible'), contraste_anneau: cr(cs.outlineColor) }; }"""


def cliche_bouton(pg, fr, chemin, pad=8):
    """Le groupe de commandes en haut à gauche de la carte (zoom, loupe, plein écran), rogné."""
    r = fr.evaluate("""() => { const b = document.querySelector('.leaflet-top.leaflet-left').getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; }""")
    o = fr.frame_element().bounding_box()
    clip = {'x': max(0, o['x'] + r[0] - pad), 'y': max(0, o['y'] + r[1] - pad), 'width': 44 + 2 * pad + 60, 'height': r[3] + 2 * pad}
    pg.screenshot(path=str(chemin), clip=clip)


def partie_bouton(br, cal, clips, phase, mesures):
    """Pour chaque thème : le bouton enfoncé (clic), cliché rogné ; en « apres », la planche avant | après | repos."""
    for th in THEMES:
        rr = M.RRImages(cal)
        pg, fr = M.ouvrir(br, rr, 1280, 800, theme=th)
        cliche_bouton(pg, fr, clips / ('repos_%s.png' % th))
        fr.click('.rp-full-btn')
        attendre(fr, "document.querySelector('.rp-full-btn').getAttribute('aria-pressed') === 'true'", 'le bouton enfoncé')
        pg.mouse.move(700, 500)                                    # le curseur ne survole pas le bouton
        fr.wait_for_timeout(250)
        cliche_bouton(pg, fr, clips / ('%s_%s.png' % (phase, th)))
        fr.focus('.rp-full-btn')
        pg.keyboard.press('Shift')                                 # la modalité clavier : :focus-visible
        mesures.setdefault('bouton_enfonce', {})[th + '_' + phase] = fr.evaluate(CONTRASTE)
        pg.mouse.move(700, 500)
        if th == 'cartes-jour':
            pg.set_viewport_size({'width': 1024, 'height': 768})   # la tablette de la demande
            fr.wait_for_timeout(400)
            pg.screenshot(path=str(clips / ('tablette_%s_%s.png' % (phase, th))))
        pg.context.close()


def planche(clips, sortie):
    """Une planche par thème : le bouton enfoncé avant | après | au repos, agrandi ×3 ; et la capture entière de la tablette, avant et après."""
    f = ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf', 15)
    for th in THEMES:
        cols = [('avant (enfoncé)', 'avant_%s.png' % th), ('après (enfoncé)', 'apres_%s.png' % th), ('au repos', 'repos_%s.png' % th)]
        ims = [Image.open(clips / n).convert('RGB') for _, n in cols]
        ims = [i.resize((i.width * 3, i.height * 3), Image.NEAREST) for i in ims]
        w, h = sum(i.width for i in ims) + 20 * (len(ims) + 1), max(i.height for i in ims) + 20 + 34
        out = Image.new('RGB', (w, h), (58, 58, 58))
        d = ImageDraw.Draw(out)
        x = 20
        for (lbl, _), i in zip(cols, ims):
            d.text((x, 8), lbl + ' · ' + th, fill=(240, 240, 240), font=f)
            out.paste(i, (x, 34))
            x += i.width + 20
        out.save(sortie / ('20_bouton_%s.png' % th))
    for ph, nom in (('avant', '21_tablette_cartes-jour_avant.png'), ('apres', '22_tablette_cartes-jour_apres.png')):
        Image.open(clips / ('tablette_%s_cartes-jour.png' % ph)).save(sortie / nom)


# ---------------------------------------------------------------------------------------------------- les gestes du zoom
POINTEUR = """([type, id, k, x, y, ptype]) => { const st = document.querySelector('.cf-view-stage');
  st.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: ptype, isPrimary: id === k, clientX: x, clientY: y, bubbles: true, cancelable: true, button: 0, buttons: type === 'pointerup' ? 0 : 1 })); }"""
ETAT = """() => { const im = document.querySelector('.cf-view-img'), st = document.querySelector('.cf-view-stage'), z = document.querySelector('.cf-view-z'), f = document.querySelector('.cf-view-fit');
  const r = e => { if (!e || e.hidden || !e.getClientRects().length) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
  return { z: CFV.z, tx: Math.round(CFV.tx), ty: Math.round(CFV.ty), repere: z.hidden ? null : z.textContent, bouton: f.hidden ? null : f.textContent, image: r(im), cadre: r(st), repere_r: r(z), bouton_r: r(f), n: document.querySelector('.cf-view-n').textContent }; }"""


def doigt(fr, type_, id_, x, y, ptype='touch'):
    fr.evaluate(POINTEUR, [type_, id_, 1, x, y, ptype])


def ouvrir_vue(pg, fr, tactile=False):
    if tactile:
        fr.tap('.cf-popup .cf-f-img')
    else:
        fr.click('.cf-popup .cf-f-img')
    attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue en grand ouverte')
    attendre(fr, "(() => { const x = document.querySelector('.cf-view .cf-view-img'); return !!x && x.complete && x.naturalWidth > 0; })()", "l'image lue")
    fr.wait_for_timeout(150)


def attendre_z(fr, ok='true'):
    fr.wait_for_timeout(260)                                       # la transition de .15 s est finie


def partie_zoom(br, cal, out, mesures):
    M.navire_flanc = navire_flanc_fin
    cal = M.faux_calque()
    # ---- 1 280 × 800 : la souris et le clavier
    rr = M.RRImages(cal)
    pg, fr = M.ouvrir(br, rr, 1280, 800)
    M.fiche(fr, 'bg-401', 35.62, 35.62)
    ouvrir_vue(pg, fr)
    mesures['1280_ajuste'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '01_vue_1280_ajuste.png'))
    box = fr.evaluate(ETAT)['image']
    cx, cy = box[0] + box[2] * 0.3, box[1] + box[3] * 0.62                       # le numéro de coque, en bas à gauche de l'image
    o = fr.frame_element().bounding_box()
    pg.mouse.dblclick(o['x'] + cx, o['y'] + cy)
    attendre_z(fr)
    mesures['1280_x2_dblclic'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '02_vue_1280_x2.png'))
    pg.mouse.move(o['x'] + cx, o['y'] + cy)
    for _ in range(6):
        pg.mouse.wheel(0, -120)
        fr.wait_for_timeout(40)
    attendre_z(fr)
    mesures['1280_x4_molette'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '03_vue_1280_x4.png'))
    pg.mouse.move(o['x'] + 640, o['y'] + 420)                                    # glisser : l'image part vers le haut à droite
    pg.mouse.down()
    pg.mouse.move(o['x'] + 1100, o['y'] + 200, steps=8)
    pg.mouse.up()
    fr.wait_for_timeout(150)
    mesures['1280_x4_deplacee'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '04_vue_1280_x4_deplacee.png'))
    pg.keyboard.press('0')
    attendre_z(fr)
    mesures['1280_apres_0'] = fr.evaluate(ETAT)
    pg.keyboard.press('+')
    pg.keyboard.press('+')
    attendre_z(fr)
    mesures['1280_apres_plus_plus'] = fr.evaluate(ETAT)
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2")
    attendre_z(fr)
    mesures['1280_image_suivante'] = fr.evaluate(ETAT)
    mesures['demandes_images'] = len(rr.imgs)
    pg.context.close()
    # ---- 390 × 844 : le doigt
    rr = M.RRImages(cal)
    pg, fr = M.ouvrir(br, rr, 390, 844, touch=True)
    M.fiche(fr, 'bg-401', 35.62, 35.62)
    ouvrir_vue(pg, fr, tactile=True)
    pg.screenshot(path=str(out / '05_vue_390_ajuste.png'))
    e = fr.evaluate(ETAT)
    mesures['390_ajuste'] = e
    ix, iy, iw, ih = e['image']
    # double toucher : ×2 à l'endroit touché (le numéro de coque), puis un second double toucher : retour à l'ajusté
    tx, ty = ix + iw * 0.3, iy + ih * 0.62
    for _ in range(2):
        doigt(fr, 'pointerdown', 1, tx, ty); doigt(fr, 'pointerup', 1, tx, ty)
        fr.wait_for_timeout(60)
    attendre_z(fr)
    mesures['390_x2_double_toucher'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '06_vue_390_x2.png'))
    for _ in range(2):
        doigt(fr, 'pointerdown', 1, 200, 400); doigt(fr, 'pointerup', 1, 200, 400)
        fr.wait_for_timeout(60)
    attendre_z(fr)
    mesures['390_retour_ajuste'] = fr.evaluate(ETAT)
    # pincement : deux doigts de part et d'autre du numéro de coque, qui s'écartent
    mx, my = tx, ty
    doigt(fr, 'pointerdown', 1, mx - 20, my); doigt(fr, 'pointerdown', 2, mx + 20, my)
    for k in range(1, 9):
        doigt(fr, 'pointermove', 1, mx - 20 - k * 6, my); doigt(fr, 'pointermove', 2, mx + 20 + k * 6, my)
    fr.wait_for_timeout(100)
    mesures['390_pincement_en_cours'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '07_vue_390_pincement.png'))
    doigt(fr, 'pointerup', 2, mx + 68, my); doigt(fr, 'pointerup', 1, mx - 68, my)
    fr.wait_for_timeout(100)
    mesures['390_pincement_fini'] = fr.evaluate(ETAT)
    # un doigt déplace l'image agrandie (et ne change pas d'image)
    doigt(fr, 'pointerdown', 1, 280, 330)
    for k in range(1, 9):
        doigt(fr, 'pointermove', 1, 280 - k * 25, 330 + k * 14)
    doigt(fr, 'pointerup', 1, 80, 442)
    fr.wait_for_timeout(100)
    mesures['390_deplacee'] = fr.evaluate(ETAT)
    pg.screenshot(path=str(out / '08_vue_390_deplacee.png'))
    # le bouton « Taille ajustée »
    fr.tap('.cf-view-fit')
    attendre_z(fr)
    mesures['390_bouton_ajuste'] = fr.evaluate(ETAT)
    # à l'ajusté un glissé horizontal change d'image
    doigt(fr, 'pointerdown', 1, 300, 400)
    for k in range(1, 7):
        doigt(fr, 'pointermove', 1, 300 - k * 30, 402)
    doigt(fr, 'pointerup', 1, 120, 402)
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2 par le glissé")
    mesures['390_glisse_ajuste'] = fr.evaluate(ETAT)
    pg.context.close()
    # ---- l'anglais, et la vue agrandie sous les deux thèmes Cartes
    for th, lang, nom in (('cw-nato', 'en', '09_vue_1280_x2_en.png'), ('cartes-nuit', 'fr', '10_vue_1280_x2_cartes-nuit.png'), ('cartes-jour', 'fr', '11_vue_1280_x2_cartes-jour.png')):
        rr = M.RRImages(cal)
        pg, fr = M.ouvrir(br, rr, 1280, 800, lang=lang, theme=th)
        M.fiche(fr, 'bg-401', 35.62, 35.62)
        ouvrir_vue(pg, fr)
        pg.keyboard.press('+')
        pg.keyboard.press('+')
        attendre_z(fr)
        pg.screenshot(path=str(out / nom))
        pg.context.close()


def main(sortie, clips, partie):
    from playwright.sync_api import sync_playwright
    out, clips = Path(sortie), Path(clips)
    out.mkdir(parents=True, exist_ok=True)
    clips.mkdir(parents=True, exist_ok=True)
    cal = M.faux_calque()
    mesures = {}
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        if partie == 'avant':
            partie_bouton(br, cal, clips, 'avant', mesures)
        if partie in ('apres', 'tout'):
            partie_bouton(br, cal, clips, 'apres', mesures)
            planche(clips, out)
        if partie in ('zoom', 'tout'):
            partie_zoom(br, cal, out, mesures)
        br.close()
    print(json.dumps(mesures, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:4])
