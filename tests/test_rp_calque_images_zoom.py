"""Le zoom de la vue en grand d'une image du calque Battleground (Route Planner), et le bouton « Carte sur toute la fenêtre » enfoncé sous les six thèmes. Joué sur le shell construit (dist/dcs_mission_plan.html,
chromium), sans réseau, avec la Ready Room simulée de test_rp_calque_images.py. Le doigt est joué par des Pointer Events (deux pointeurs pour le pincement), la souris et le clavier par ceux de Playwright ; chaque geste attend un état.
1 la souris (molette, double clic, glisser), 2 le doigt (pincement, double toucher, glisser), 3 le clavier (+ - 0, Maj + flèches), 4 les boutons − et +, 5 les bornes et la remise à l'ajusté, 6 les flèches ‹ › estompées,
7 le bouton plein écran enfoncé dans les six thèmes."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_images, attendre_lu, attendre_style_pose  # noqa: E402
from test_rp_calque_images import (CHEMIN, HAS_PW, RRImg, browser, calque, close_contexts, entree, fiche, ouvrir, ouvrir_vue, png, attendre_vue, requetes_ok, vue)  # noqa: E402,F401
from test_rp_calque_battleground import attendre_bg  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ETAT = """() => { const m = document.querySelector('.cf-view'), i = m.querySelector('.cf-view-img'), q = s => m.querySelector(s);
  const r = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
  const vis = e => !e.hidden && e.getClientRects().length > 0;
  return { z: CFV.z, tx: Math.round(CFV.tx), ty: Math.round(CFV.ty), repere: vis(q('.cf-view-z')) ? q('.cf-view-z').textContent : null, fit: vis(q('.cf-view-fit')) ? q('.cf-view-fit').textContent : null,
    moins: vis(q('.cf-view-zout')) ? !q('.cf-view-zout').disabled : null, plus: vis(q('.cf-view-zin')) ? !q('.cf-view-zin').disabled : null, n: q('.cf-view-n').textContent,
    image: i ? r(i) : null, cadre: r(q('.cf-view-stage')), transform: i ? i.style.transform : null,
    navOpacite: getComputedStyle(q('.cf-view-next')).opacity, max: i ? Math.max(4, i.naturalWidth / i.offsetWidth) : null }; }"""
POINTEUR = """([type, id, x, y, ptype]) => { document.querySelector('.cf-view-stage').dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: ptype, isPrimary: id === 1, clientX: x, clientY: y, bubbles: true, cancelable: true, button: 0, buttons: type === 'pointerup' ? 0 : 1 })); }"""


def etat(fr):
    return fr.evaluate(ETAT)


def doigt(fr, type_, id_, x, y, ptype='touch'):
    fr.evaluate(POINTEUR, [type_, id_, x, y, ptype])


def attendre_fin(fr):
    attendre_style_pose(fr)                                        # la transition de .15 s est finie : aucune animation en cours


def calque_zoom():
    """La base de test, avec de vraies tailles : bg-401 image 1 en 2 400 × 1 600 (l'ajusté à 1 280 : 1 104 × 736, la borne ×4), bg-107 en 8 000 × 1 000 (la taille réelle dépasse ×4 : ×6,4)."""
    cal = calque()
    for x in cal['layers'][0]['items']:
        if x['id'] == 'bg-401':
            x['images'][0] = entree(png(2400, 1600, (60, 110, 170)))
        if x['id'] == 'bg-107':
            x['images'] = [entree(png(8000, 1000, (150, 128, 92)))]
    return cal


def vue_zoom(browser, w=1280, h=800, touch=False, lang='fr', id='bg-401', lat=35.62, lon=35.62):
    pg, fr, rr = ouvrir(browser, rr=RRImg(calque_zoom()), w=w, h=h, touch=touch, lang=lang)
    fiche(fr, id, lat, lon)
    if touch:
        fr.tap('.cf-popup .cf-f-img')
        attendre(fr, "!document.querySelector('.cf-view').hidden", 'la vue ouverte')
        attendre_vue(fr)
    else:
        ouvrir_vue(fr)
    attendre(fr, "document.querySelector('.cf-view-img') && document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    return pg, fr, rr


def centre(fr):
    c = fr.evaluate("() => { const r = document.querySelector('.cf-view-stage').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    return c


def souris(pg, fr, x, y):
    o = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    return o[0] + x, o[1] + y


# ---------------------------------------------------------------------------------------------------- 1 · la souris
def test_1_la_souris(browser):
    pg, fr, rr = vue_zoom(browser)
    e = etat(fr)
    assert e['z'] == 1 and e['repere'] is None and e['fit'] is None and e['image'] == [88, 52, 1104, 736]
    cx, cy = centre(fr)
    # molette : centrée sur le curseur (le point sous le curseur ne bouge pas)
    px, py = cx - 300, cy - 100
    x, y = souris(pg, fr, px, py)
    avant = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [px, py])
    pg.mouse.move(x, y)
    pg.mouse.wheel(0, -200)
    attendre(fr, 'CFV.z > 1.4', 'le zoom de la molette appliqué (×1,49)', lu='CFV.z'); attendre_style_pose(fr)
    e = etat(fr)
    assert 1.4 < e['z'] < 1.6 and e['repere'].startswith('×1,') and e['fit'] == 'Taille ajustée'      # exp(.4) ≈ ×1,49
    apres = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [px, py])
    assert abs(avant[0] - apres[0]) < 0.005 and abs(avant[1] - apres[1]) < 0.005, (avant, apres)
    # la molette vers le bas ramène, jamais sous l'ajusté
    pg.mouse.wheel(0, 2000)
    attendre(fr, 'CFV.z === 1', "la molette vers le bas ramenée à l'ajusté", lu='CFV.z'); attendre_style_pose(fr)
    e = etat(fr)
    assert e['z'] == 1 and e['repere'] is None and e['fit'] is None and e['tx'] == 0 and e['ty'] == 0 and e['transform'] == ''
    # double clic : ×2 à l'endroit cliqué, puis l'ajusté
    pg.mouse.dblclick(x, y)
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 2 and e['repere'] == '×2'
    apres = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [px, py])
    assert abs(avant[0] - apres[0]) < 0.01 and abs(avant[1] - apres[1]) < 0.01, (avant, apres)
    # glisser déplace l'image agrandie (la souris ne change pas d'image) ; elle reste bornée : elle couvre le cadre
    pg.mouse.move(*souris(pg, fr, cx, cy))
    pg.mouse.down()
    pg.mouse.move(*souris(pg, fr, cx + 5000, cy + 5000), steps=6)
    pg.mouse.up()
    attendre(fr, 'CFV.ptr.size === 0', 'le glissé fini (aucun pointeur posé)', lu='CFV.ptr.size'); attendre_style_pose(fr)
    e = etat(fr)
    assert e['n'] == '1 / 3' and e['z'] == 2
    i, c = e['image'], e['cadre']
    assert i[0] <= c[0] + 1 and i[1] <= c[1] + 1 and i[0] + i[2] >= c[0] + c[2] - 1 and i[1] + i[3] >= c[1] + c[3] - 1, e           # ni vide dans le cadre, ni plus de marge que nécessaire
    assert abs(i[0] - c[0]) <= 1 and abs(i[1] - c[1]) <= 1                                                                              # collée au bord, en haut à gauche
    # à l'ajusté la souris qui glisse ne change pas d'image
    pg.mouse.dblclick(*souris(pg, fr, cx, cy))
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    pg.mouse.move(*souris(pg, fr, cx, cy))
    pg.mouse.down()
    pg.mouse.move(*souris(pg, fr, cx - 400, cy), steps=6)
    pg.mouse.up()
    attendre(fr, 'CFV.ptr.size === 0', 'le glissé fini (aucun pointeur posé)', lu='CFV.ptr.size'); attendre_images(fr, 3)       # et il ne change pas d'image
    assert etat(fr)['n'] == '1 / 3' and etat(fr)['z'] == 1
    requetes_ok(pg, rr)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 2 · le doigt
def test_2_le_doigt(browser):
    pg, fr, rr = vue_zoom(browser, w=390, h=844, touch=True)
    e = etat(fr)
    assert e['z'] == 1 and e['cadre'][2] == 366
    assert fr.evaluate("() => [getComputedStyle(document.querySelector('.cf-view-stage')).touchAction, getComputedStyle(document.querySelector('.cf-view')).touchAction]") == ['none', 'none']
    ix, iy, iw, ih = e['image']
    tx, ty = ix + iw * 0.3, iy + ih * 0.5
    # double toucher : ×2 à l'endroit touché
    avant = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [tx, ty])
    for _ in range(2):
        doigt(fr, 'pointerdown', 1, tx, ty); doigt(fr, 'pointerup', 1, tx, ty)
        fr.wait_for_timeout(50)       # délai voulu : l'écart entre les deux touchers d'un double toucher (bien moins de 300 ms)
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 2 and e['repere'] == '×2'
    apres = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [tx, ty])
    assert abs(avant[0] - apres[0]) < 0.01, (avant, apres)
    # un second double toucher : retour à l'ajusté
    for _ in range(2):
        doigt(fr, 'pointerdown', 1, 200, 400); doigt(fr, 'pointerup', 1, 200, 400)
        fr.wait_for_timeout(50)       # délai voulu : l'écart entre les deux touchers d'un double toucher (bien moins de 300 ms)
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    # deux touchers trop espacés, ou trop éloignés : pas un double toucher
    doigt(fr, 'pointerdown', 1, 200, 400); doigt(fr, 'pointerup', 1, 200, 400)
    fr.wait_for_timeout(500)       # délai voulu : deux touchers espacés de plus de 300 ms ne sont pas un double toucher
    doigt(fr, 'pointerdown', 1, 200, 400); doigt(fr, 'pointerup', 1, 200, 400)
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    fr.wait_for_timeout(500)       # délai voulu : deux touchers espacés de plus de 300 ms ne sont pas un double toucher
    doigt(fr, 'pointerdown', 1, 100, 400); doigt(fr, 'pointerup', 1, 100, 400)
    doigt(fr, 'pointerdown', 1, 300, 400); doigt(fr, 'pointerup', 1, 300, 400)
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    assert pg.errs == []


def test_2_le_doigt_pincement_et_glisse(browser):
    pg, fr, rr = vue_zoom(browser, w=390, h=844, touch=True)
    e = etat(fr)
    zmax = e['max']
    mx, my = 190, 440
    avant = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [mx, my])
    doigt(fr, 'pointerdown', 1, mx - 20, my); doigt(fr, 'pointerdown', 2, mx + 20, my)
    for k in range(1, 5):
        doigt(fr, 'pointermove', 1, mx - 20 - k * 10, my); doigt(fr, 'pointermove', 2, mx + 20 + k * 10, my)
    e = etat(fr)
    assert abs(e['z'] - min(3.0, zmax)) < 0.01 and e['repere'] == '×3'                         # 40 → 120 px : ×3
    apres = fr.evaluate("([x, y]) => { const i = document.querySelector('.cf-view-img').getBoundingClientRect(); return [(x - i.left) / i.width, (y - i.top) / i.height]; }", [mx, my])
    assert abs(avant[0] - apres[0]) < 0.01 and abs(avant[1] - apres[1]) < 0.01, (avant, apres)          # centré entre les doigts
    # un doigt levé : l'autre déplace l'image, ne change pas d'image
    doigt(fr, 'pointerup', 2, mx + 60, my)
    for k in range(1, 6):
        doigt(fr, 'pointermove', 1, mx - 60 + k * 30, my)
    doigt(fr, 'pointerup', 1, mx + 90, my)
    e2 = etat(fr)
    assert e2['n'] == '1 / 3' and e2['tx'] > e['tx'] and e2['z'] == e['z']
    # agrandie, un glissé horizontal déplace l'image au lieu de changer d'image
    tx0 = e2['tx']
    doigt(fr, 'pointerdown', 1, 300, 400)
    for k in range(1, 7):
        doigt(fr, 'pointermove', 1, 300 - k * 30, 402)
    doigt(fr, 'pointerup', 1, 120, 402)
    attendre(fr, 'CFV.ptr.size === 0 && CFV.tx < arg', "le glissé agrandi fini, l'image déplacée", lu='[CFV.ptr.size, CFV.tx]', arg=tx0); attendre_style_pose(fr)
    e3 = etat(fr)
    assert e3['n'] == '1 / 3' and e3['tx'] < tx0
    # remis à l'ajusté, le même glissé change d'image
    fr.tap('.cf-view-fit')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    doigt(fr, 'pointerdown', 1, 300, 400)
    for k in range(1, 7):
        doigt(fr, 'pointermove', 1, 300 - k * 30, 402)
    doigt(fr, 'pointerup', 1, 120, 402)
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2, au glissé à l'ajusté")
    e = etat(fr)
    assert e['z'] == 1 and e['repere'] is None                                                 # changer d'image remet l'ajusté
    # un pincement ne change pas d'image à l'ajusté non plus : deux doigts, puis un doigt qui reste ne compte pas pour un glissé
    doigt(fr, 'pointerdown', 1, 150, 420); doigt(fr, 'pointerdown', 2, 230, 420)
    doigt(fr, 'pointerup', 2, 230, 420)
    doigt(fr, 'pointermove', 1, 20, 420)
    doigt(fr, 'pointerup', 1, 20, 420)
    attendre_images(fr, 3)       # le pincement ne doit pas avoir changé d'image
    assert etat(fr)['n'] == '2 / 3'
    requetes_ok(pg, rr)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 3 · le clavier
def test_3_le_clavier(browser):
    pg, fr, rr = vue_zoom(browser)
    pg.keyboard.press('+')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1.5 and etat(fr)['repere'] == '×1,5'
    for z in (2, 3, 4):
        pg.keyboard.press('=')                                       # = est le + sans Maj
        attendre_fin(fr)
        assert etat(fr)['z'] == z
    pg.keyboard.press('+')
    attendre_fin(fr)
    assert etat(fr)['z'] == 4                                        # la borne : l'image fait 2 400 px, la taille réelle est à ×2,2 : ×4
    pg.keyboard.press('-')
    attendre_fin(fr)
    assert etat(fr)['z'] == 3
    pg.keyboard.press('0')
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 1 and e['repere'] is None and e['fit'] is None and e['transform'] == ''
    pg.keyboard.press('-')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1                                        # jamais plus petit que l'ajusté
    # Ctrl + + reste au navigateur : rien ne bouge
    pg.keyboard.press('Control+=')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1
    # les flèches changent d'image, agrandie ou non, et remettent l'ajusté
    pg.keyboard.press('+')
    pg.keyboard.press('+')
    attendre_fin(fr)
    assert etat(fr)['z'] == 2
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2")
    assert etat(fr)['z'] == 1
    # Maj + flèches : à l'ajusté, rien (ni zoom ni changement d'image)
    pg.keyboard.press('Shift+ArrowRight')
    attendre_images(fr, 3)       # Maj + flèche ne doit rien avoir changé
    assert etat(fr)['n'] == '2 / 3' and etat(fr)['z'] == 1
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '1 / 3'", "l'image 1")
    attendre(fr, "document.querySelector('.cf-view-img') && document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    # agrandie : Maj + flèches déplacent l'image de 10 % du cadre, bornée ; les flèches seules changent d'image
    for _ in range(4):
        pg.keyboard.press('+')
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 4 and e['tx'] == 0 and e['ty'] == 0
    c = e['cadre']
    pg.keyboard.press('Shift+ArrowRight')
    attendre_fin(fr)
    e = etat(fr)
    assert e['n'] == '1 / 3' and abs(e['tx'] + c[2] * 0.1) <= 1 and e['ty'] == 0                  # → : on voit la suite à droite : l'image part à gauche
    pg.keyboard.press('Shift+ArrowDown')
    attendre_fin(fr)
    e = etat(fr)
    assert abs(e['ty'] + c[3] * 0.1) <= 1
    pg.keyboard.press('Shift+ArrowLeft')
    pg.keyboard.press('Shift+ArrowLeft')
    pg.keyboard.press('Shift+ArrowUp')
    pg.keyboard.press('Shift+ArrowUp')
    attendre_fin(fr)
    e = etat(fr)
    assert abs(e['tx'] - c[2] * 0.1) <= 1 and abs(e['ty'] - c[3] * 0.1) <= 1 and e['n'] == '1 / 3'
    for _ in range(60):
        pg.keyboard.press('Shift+ArrowRight')
    attendre_fin(fr)
    e = etat(fr)
    i = e['image']
    assert abs(i[0] + i[2] - (c[0] + c[2])) <= 1                                                  # bornée : le bord droit de l'image au bord droit du cadre
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 4 · les boutons − et +
def test_4_les_boutons_moins_et_plus(browser):
    pg, fr, rr = vue_zoom(browser)
    e = etat(fr)
    assert e['moins'] is False and e['plus'] is True and e['repere'] is None                       # toujours là dans la vue ; − grisé à l'ajusté ; le repère seulement agrandi
    mes = fr.evaluate("""() => ['.cf-view-zout', '.cf-view-zin', '.cf-view-fit'].map(s => { const b = document.querySelector(s), r = b.getBoundingClientRect(); return [s, b.getAttribute('aria-label'), b.title, r.width, r.height]; })""")
    assert mes[0][:3] == ['.cf-view-zout', 'Zoom arrière', 'Zoom arrière'] and mes[1][:3] == ['.cf-view-zin', 'Zoom avant', 'Zoom avant']
    assert mes[0][3] == 44 and mes[0][4] == 44 and mes[1][3] == 44 and mes[1][4] == 44
    # + : les paliers du clavier, au centre du cadre
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 1.5 and e['moins'] is True and e['tx'] == 0 and e['ty'] == 0 and e['repere'] == '×1,5'
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    assert etat(fr)['z'] == 2
    # centrés sur le milieu du cadre : l'image décalée garde son point central (le centre du cadre reste au même point de l'image)
    fr.evaluate("() => { CFV.tx = -150; CFV.ty = -90; cfZApply(false); }")
    p0 = fr.evaluate("() => { const s = document.querySelector('.cf-view-stage').getBoundingClientRect(), i = document.querySelector('.cf-view-img').getBoundingClientRect(); const x = s.left + s.width / 2, y = s.top + s.height / 2; return [(x - i.left) / i.width, (y - i.top) / i.height]; }")
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    p1 = fr.evaluate("() => { const s = document.querySelector('.cf-view-stage').getBoundingClientRect(), i = document.querySelector('.cf-view-img').getBoundingClientRect(); const x = s.left + s.width / 2, y = s.top + s.height / 2; return [(x - i.left) / i.width, (y - i.top) / i.height]; }")
    assert etat(fr)['z'] == 3 and abs(p0[0] - p1[0]) < 0.01 and abs(p0[1] - p1[1]) < 0.01, (p0, p1)
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 4 and e['plus'] is False and e['moins'] is True                                # + grisé à la borne
    assert fr.evaluate("() => document.querySelector('.cf-view').contains(document.activeElement) && !document.activeElement.disabled && !document.activeElement.hidden") is True       # le focus ne s'est pas perdu
    fr.click('.cf-view-zout')
    attendre_fin(fr)
    assert etat(fr)['z'] == 3 and etat(fr)['plus'] is True
    for _ in range(3):
        fr.click('.cf-view-zout')
        attendre_fin(fr)
    e = etat(fr)
    assert e['z'] == 1 and e['moins'] is False and e['repere'] is None and e['tx'] == 0
    assert fr.evaluate("() => document.querySelector('.cf-view').contains(document.activeElement) && !document.activeElement.disabled") is True
    # « Taille ajustée »
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    fr.click('.cf-view-fit')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1 and fr.evaluate("() => document.activeElement.className") == 'ui-close'
    # Tab : les boutons grisés sortent de l'ordre ; Tab reste piégé dans la vue
    vus = []
    for _ in range(8):
        pg.keyboard.press('Tab')
        vus.append(fr.evaluate("() => [document.querySelector('.cf-view').contains(document.activeElement), document.activeElement.className, document.activeElement.disabled]"))
    assert all(d for d, _, _ in vus) and not any(x for _, _, x in vus) and not any('zout' in c for _, c, _ in vus) and any('zin' in c for _, c, _ in vus), vus
    # la taille réelle au-delà de ×4 : une image de 8 000 px est à ×6,4
    pg.keyboard.press('Escape')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée')
    fiche(fr, 'bg-107', 35.350001, 36.150001)
    ouvrir_vue(fr)
    attendre(fr, "document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    mx = etat(fr)['max']
    assert 6.2 < mx < 6.6
    for _ in range(12):
        fr.click('.cf-view-zin') if etat(fr)['plus'] else None
    attendre_fin(fr)
    e = etat(fr)
    assert abs(e['z'] - mx) < 0.01 and e['plus'] is False
    # la case « Image indisponible » : ni − ni +, ni zoom
    pg.keyboard.press('Escape')
    fiche(fr, 'bg-402', 35.3, 35.75)
    attendre(fr, "!!document.querySelector('.cf-popup .cf-img-off')", 'la case')
    fr.evaluate("() => { const b = document.querySelector('.cf-popup .cf-f-img'); if (b) b.disabled = false; }")
    # la vue d'une image indisponible : la troisième de bg-401
    fiche(fr, 'bg-401', 35.62, 35.62)
    ouvrir_vue(fr)
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '3 / 3'", "l'image 3")
    attendre_vue(fr)
    e = etat(fr)
    assert fr.evaluate("() => !!document.querySelector('.cf-view .cf-img-off')") is True and e['moins'] is None and e['plus'] is None
    pg.keyboard.press('+')
    pg.mouse.wheel(0, -300)
    attendre_images(fr, 3)       # ni le + ni la molette ne doivent rien avoir changé
    assert etat(fr)['z'] == 1 and etat(fr)['repere'] is None
    assert pg.errs == []


def test_4_les_boutons_en_anglais(browser):
    pg, fr, rr = vue_zoom(browser, lang='en')
    assert fr.evaluate("() => ['.cf-view-zout', '.cf-view-zin', '.cf-view-fit'].map(s => [document.querySelector(s).getAttribute('aria-label'), document.querySelector(s).title])") == [['Zoom out', 'Zoom out'], ['Zoom in', 'Zoom in'], ['Fit to screen', '']]
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    e = etat(fr)
    assert e['repere'] == '×2' and e['fit'] == 'Fit to screen'
    fr.click('.cf-view-zout')
    attendre_fin(fr)
    assert etat(fr)['repere'] == '×1.5'                                                         # le point décimal en anglais
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 5 · les bornes et la remise à l'ajusté
def test_5_remise_a_l_ajuste(browser):
    pg, fr, rr = vue_zoom(browser)
    # jamais plus petit que l'ajusté, jamais plus grand que la borne, quelque geste que ce soit
    fr.evaluate("() => { cfZTo(0.2, 0, 0, false); }")
    assert etat(fr)['z'] == 1
    fr.evaluate("() => { cfZTo(1000, 0, 0, false); }")
    e = etat(fr)
    assert abs(e['z'] - e['max']) < 0.001 and e['max'] == 4
    # changer d'image remet l'ajusté
    pg.keyboard.press('ArrowRight')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2")
    e = etat(fr)
    assert e['z'] == 1 and e['tx'] == 0 and e['ty'] == 0 and e['repere'] is None and e['transform'] == ''
    # le bouton ‹ › aussi
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '1 / 3'", "l'image 1")
    attendre(fr, "document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    fr.click('.cf-view-next')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2, au bouton")
    assert etat(fr)['z'] == 1
    # fermer remet l'ajusté : la réouverture est à l'ajusté, sur la première image
    pg.keyboard.press('ArrowLeft')
    attendre(fr, "document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    assert etat(fr)['z'] == 1.5
    pg.keyboard.press('Escape')
    attendre(fr, "document.querySelector('.cf-view').hidden", 'la vue fermée')
    assert fr.evaluate('() => [CFV.z, CFV.tx, CFV.ty]') == [1, 0, 0]
    ouvrir_vue(fr)
    attendre(fr, "document.querySelector('.cf-view-img').naturalWidth > 0", "l'image lue")
    e = etat(fr)
    assert e['z'] == 1 and e['n'] == '1 / 3' and e['repere'] is None
    # une fenêtre redimensionnée reborne l'image agrandie
    fr.click('.cf-view-zin'); fr.click('.cf-view-zin'); fr.click('.cf-view-zin'); fr.click('.cf-view-zin')
    attendre_fin(fr)
    fr.evaluate("() => { CFV.tx = 99999; cfZApply(false); }")
    tx = etat(fr)['tx']
    pg.set_viewport_size({'width': 900, 'height': 700})
    attendre_lu(fr, lambda: etat(fr), lambda e: e['tx'] != tx, "l'image agrandie reprise par le cadre redimensionné"); attendre_style_pose(fr)
    e = etat(fr)
    i, c = e['image'], e['cadre']
    assert i[0] <= c[0] + 1 and i[0] + i[2] >= c[0] + c[2] - 1 and e['tx'] != tx
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 6 · les flèches ‹ › estompées
def test_6_les_fleches_estompees(browser):
    pg, fr, rr = vue_zoom(browser)
    assert etat(fr)['navOpacite'] == '1'
    fr.click('.cf-view-zin')
    attendre_fin(fr)
    assert float(etat(fr)['navOpacite']) < 0.5                                                  # estompées agrandie
    assert fr.evaluate("() => Array.from(document.querySelectorAll('.cf-view-nav')).every(b => !b.hidden && !b.disabled && b.getClientRects().length > 0)") is True       # toujours là, cliquables, focusables
    fr.focus('.cf-view-next')
    pg.keyboard.press('Shift')
    assert fr.evaluate("() => [document.activeElement.className, getComputedStyle(document.activeElement).opacity]") == ['cf-view-nav cf-view-next', '1']       # pleines au focus (clavier)
    fr.hover('.cf-view-prev')
    assert fr.evaluate("() => getComputedStyle(document.querySelector('.cf-view-prev')).opacity") == '1'                  # et au survol
    fr.click('.cf-view-next')
    attendre(fr, "document.querySelector('.cf-view-n').textContent === '2 / 3'", "l'image 2 : estompée, la flèche reste cliquable")
    assert etat(fr)['navOpacite'] == '1'                                                        # l'image revient à l'ajusté : flèches pleines
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 7 · le bouton « Carte sur toute la fenêtre » enfoncé, dans les six thèmes
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour']
CONTRASTE = """() => { const lum = c => { const m = c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
  const b = document.querySelector('.rp-full-btn'), cs = getComputedStyle(b), y = lum(cs.backgroundColor);
  const cr = c => { const x = lum(c); return Math.max(x, y) + .05 > 0 ? (Math.max(x, y) + .05) / (Math.min(x, y) + .05) : 0; };
  return { pressed: b.getAttribute('aria-pressed'), fond: cs.backgroundColor, icone: cr(cs.color), anneau: cr(cs.outlineColor), focus: b.matches(':focus-visible'), svg: !!b.querySelector('svg'), ariaLabel: b.getAttribute('aria-label') }; }"""


@pytest.mark.parametrize('theme', THEMES)
def test_7_le_bouton_plein_ecran_enfonce(browser, theme):
    pg, fr, rr = ouvrir(browser)
    pg.evaluate('(t) => setTheme(t)', theme)
    attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + theme, arg=theme)
    fr.click('.rp-full-btn')
    attendre(fr, "document.querySelector('.rp-full-btn').getAttribute('aria-pressed') === 'true'", 'le bouton enfoncé')
    pg.mouse.move(700, 500)
    fr.focus('.rp-full-btn')
    pg.keyboard.press('Shift')                                                                  # la modalité clavier : :focus-visible
    d = fr.evaluate(CONTRASTE)
    assert d['pressed'] == 'true' and d['svg'] and d['focus'] is True
    assert d['icone'] >= 3, d                                                                    # l'icône à 3 : 1 au moins sur son fond d'état enfoncé (avant : 1,06 sous Salle des cartes · jour)
    assert d['anneau'] >= 3, d                                                                   # l'anneau de focus aussi
    # au survol, enfoncé : même lisibilité
    fr.hover('.rp-full-btn')
    assert fr.evaluate(CONTRASTE)['icone'] >= 3
    # au repos (relâché) : l'icône sur le fond clair de Leaflet
    fr.click('.rp-full-btn')
    attendre(fr, "document.querySelector('.rp-full-btn').getAttribute('aria-pressed') === 'false'", 'le bouton relâché')
    pg.mouse.move(700, 500)
    assert fr.evaluate(CONTRASTE)['icone'] >= 7
    assert pg.errs == []
