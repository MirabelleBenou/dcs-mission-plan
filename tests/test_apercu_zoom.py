"""Le plein écran de l'aperçu au téléphone (apercu_zoom_block.py), Briefing Generator et Datacard Generator : la taille d'ouverture, la barre du bas et ses bornes, le glissé, deux doigts, deux touchers,
le bloc choisi et « Modifier » sur une page défilée et agrandie, ce qui redessine, la sortie, le seuil de 720 px, l'export à l'octet, rien d'écrit.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), à 360 × 740 au doigt ; les doigts sont ceux du protocole de Chromium (horodatés : un double toucher ne dépend pas de la vitesse de la machine) ;
les contrôles passent par le DOM, jamais par une capture."""
import hashlib
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apercu_zoom_block  # noqa: E402
from banc_attente import attendre, attendre_images  # noqa: E402
from test_lisibilite import browser, shell, ouvre, needs_pw  # noqa: E402,F401
TOOLS = ['bg', 'dg']
PAGE = {'bg': '#preview .page', 'dg': '#preview .dc-sheet'}
PW = {'bg': 794, 'dg': 1000}
OPEN = {'bg': 0.8, 'dg': 0.62}
FULL = {'bg': 'bgFullSet', 'dg': 'dgFullSet'}
IS_FULL = {'bg': 'BG_FULL', 'dg': 'DG_FULL'}
EXIT = {'bg': {'fr': 'Revenir à l’éditeur (Échap)', 'en': 'Back to the editor (Esc)'}, 'dg': {'fr': 'Revenir à l’éditeur (Échap)', 'en': 'Back to the editor (Esc)'}}
MARK = {'bg': '.bge-go', 'dg': '.dge-go'}
FRAME = {'bg': '.bge-box.on', 'dg': '.dge-box.on'}
STORE = "() => JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]))"

VUE = """(a) => { const [sel, pw] = a, w = document.getElementById('preview-wrap'), cs = getComputedStyle(w), wr = w.getBoundingClientRect(), bar = document.querySelector('.az-bar'), br = bar.getBoundingClientRect();
  const page = document.querySelector('#bg-full-btn, #dg-full-btn'), b = k => bar.querySelector('[data-az="' + k + '"]');
  const pages = [...document.querySelectorAll(sel)].map(p => { const r = p.getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height, b: r.bottom }; });
  return { on: document.body.classList.contains('az-on'), bar: getComputedStyle(bar).display !== 'none', lvl: bar.querySelector('.az-lvl').textContent, s: pages[0].w / pw, pages: pages,
    avail: w.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), pl: parseFloat(cs.paddingLeft), pt: parseFloat(cs.paddingTop), clear: w.classList.contains('fb-clear'),
    wl: wr.left, wt: wr.top, wb: wr.bottom, cw: w.clientWidth, ch: w.clientHeight, sw: w.scrollWidth, sl: w.scrollLeft, st: w.scrollTop,
    barTop: br.top, barBottom: br.bottom, barH: br.height, barW: br.width, vh: innerHeight, vw: innerWidth,
    pageBtn: getComputedStyle(page).display !== 'none' && page.getBoundingClientRect().width > 0,
    out: b('out').disabled, inn: b('in').disabled, fit: b('fit').textContent,
    sizes: [...bar.querySelectorAll('button')].map(x => { const r = x.getBoundingClientRect(); return [r.width, r.height, r.left, r.right, r.bottom]; }) }; }"""
# le point de la page i (en px de la page à l'échelle 1) sous le point (x, y) de l'écran
POINT = "([sel, pw, i, x, y]) => { const r = document.querySelectorAll(sel)[i].getBoundingClientRect(), s = r.width / pw; return [(x - r.left) / s, (y - r.top) / s, s]; }"
STABLE = """() => { const w = document.getElementById('preview-wrap'), k = w.scrollTop + '|' + w.scrollLeft, avant = window.__az; window.__az = k; return avant === k; }"""


def vue(fr, tool):
    return fr.evaluate(VUE, [PAGE[tool], PW[tool]])


def point(fr, tool, i, x, y):
    return fr.evaluate(POINT, [PAGE[tool], PW[tool], i, x, y])


def meme_point(a, b, tol=3):
    """Deux lectures de point() : le même endroit de la page, à tol pixels d'écran près."""
    return abs(a[0] - b[0]) * b[2] <= tol and abs(a[1] - b[1]) * b[2] <= tol


def stable(fr):
    fr.evaluate("() => { window.__az = null; }")
    attendre(fr, "(%s)()" % STABLE, 'le défilement au repos', polling=100)


class Doigts:
    """Les touchers du protocole de Chromium : ils passent par le navigateur (glissé natif, zoom natif, clic d'un toucher)."""

    def __init__(self, pg):
        self.cdp = pg.context.new_cdp_session(pg)
        self.t = time.time()

    def _envoie(self, kind, pts, dt=0.02):
        self.t += dt
        self.cdp.send('Input.dispatchTouchEvent', {'type': kind, 'timestamp': self.t, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(pts)]})

    def toucher(self, x, y, apres=1.0):
        self._envoie('touchStart', [(x, y)], apres)
        self._envoie('touchEnd', [], 0.05)

    def deux_touchers(self, x, y, x2=None, y2=None):
        self.toucher(x, y)
        self.toucher(x if x2 is None else x2, y if y2 is None else y2, apres=0.1)

    def glisser(self, fr, x0, y0, x1, y1, pas=12):
        """Le glissé natif, à l'heure de la machine et une image par pas (des horodatages à venir fausseraient le défilement du navigateur)."""
        def envoie(kind, pts):
            self.cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': 0} for x, y in pts]})
            attendre_images(fr, 1)
        envoie('touchStart', [(x0, y0)])
        for k in range(1, pas + 1):
            envoie('touchMove', [(x0 + (x1 - x0) * k / pas, y0 + (y1 - y0) * k / pas)])
        envoie('touchEnd', [])

    def pincer(self, cx, cy, d0, d1, vers=None, pas=10, chaque=None):
        """Deux doigts de part et d'autre de (cx, cy), écartés de d0 puis de d1 ; vers : où va leur milieu ; chaque() : lu après chaque pas."""
        vx, vy = vers or (cx, cy)
        self._envoie('touchStart', [(cx - d0 / 2, cy)], 1.0)
        self._envoie('touchStart', [(cx - d0 / 2, cy), (cx + d0 / 2, cy)])
        lus = []
        for k in range(1, pas + 1):
            mx, my, d = cx + (vx - cx) * k / pas, cy + (vy - cy) * k / pas, d0 + (d1 - d0) * k / pas
            self._envoie('touchMove', [(mx - d / 2, my), (mx + d / 2, my)])
            if chaque:
                lus.append(chaque())
        self._envoie('touchEnd', [])
        return lus


def ouvrir(br, tool, w=360, h=740, touch=True, lang='fr'):
    pg = shell(br, w, h, touch=touch, lang=lang)
    fr = ouvre(pg, [tool])[tool]
    assert pg.locator('#iframe-%s' % tool).bounding_box()['x'] == 0 and pg.locator('#iframe-%s' % tool).bounding_box()['y'] == 0       # les points de l'outil sont ceux de l'écran
    if w < 1024:
        fr.evaluate("() => setActiveTab('preview')")
    attendre(fr, "document.querySelectorAll(arg).length >= 1 && document.getElementById('preview-wrap').clientWidth > 0", "l'aperçu affiché", arg=PAGE[tool])
    attendre_images(fr, 3)
    return pg, fr


def plein(fr, tool, on=True):
    fr.evaluate("(o) => %s(o)" % FULL[tool], on)
    attendre(fr, '%s === arg' % IS_FULL[tool], 'le plein écran %s' % on, arg=on)
    attendre_images(fr, 3)


def barre(pg, fr, doigts, act):
    b = fr.locator('.az-bar [data-az="%s"]' % act).bounding_box()
    doigts.toucher(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    attendre_images(fr, 2)


def pct(v):
    return '%d\u00a0%%' % round(v * 100)


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_it_opens_readable_on_the_page_looked_at_with_the_bar_at_the_bottom(browser, tool):
    pg, fr = ouvrir(browser, tool)
    v = vue(fr, tool)
    assert not v['on'] and not v['bar'] and v['pageBtn'] and v['sw'] <= v['cw'] and abs(v['s'] - v['avail'] / PW[tool]) < 0.002, v           # hors plein écran : rien ne change
    store = fr.evaluate(STORE)
    # la deuxième page est celle qu'on regarde : le plein écran s'ouvre sur son haut, à gauche
    fr.evaluate("(sel) => { const w = document.getElementById('preview-wrap'), p = document.querySelectorAll(sel)[1]; w.scrollTop += p.getBoundingClientRect().top - w.getBoundingClientRect().top - 60; }", PAGE[tool])
    stable(fr)
    b = fr.locator('#%s-full-btn' % tool).bounding_box()
    Doigts(pg).toucher(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    attendre(fr, '%s === true' % IS_FULL[tool], 'le bouton ouvre le plein écran')
    attendre_images(fr, 3)
    v = vue(fr, tool)
    assert v['on'] and v['bar'] and abs(v['s'] - OPEN[tool]) < 0.001 and v['lvl'] == pct(OPEN[tool]), v
    assert v['sl'] == 0 and abs(v['pages'][1]['t'] - v['wt'] - v['pt']) <= 1.5 and abs(v['pages'][1]['l'] - v['wl'] - v['pl']) <= 1, v
    assert v['sw'] > v['cw'] and not v['pageBtn'] and not v['clear'] and v['pt'] < 54, v             # la page déborde à droite ; ni bouton sur la page ni bande vide
    # la barre : en bas, quatre boutons d'au moins 44 px dans l'écran, l'aperçu s'arrête au-dessus
    assert abs(v['barBottom'] - v['vh']) < 1 and v['barW'] == v['vw'] and abs(v['wb'] - v['barTop']) < 1, v
    assert len(v['sizes']) == 4 and all(w >= 44 and h >= 44 and left >= 0 and right <= v['vw'] and bottom <= v['vh'] - 7 for w, h, left, right, bottom in v['sizes']), v['sizes']
    names = fr.evaluate("() => [...document.querySelectorAll('.az-bar button')].map(x => x.getAttribute('aria-label') || x.textContent)")
    assert names == ['Réduire', 'Agrandir', 'Page entière', EXIT[tool]['fr']], names
    assert fr.evaluate("() => { const b = document.querySelector('.az-bar'); return [b.getAttribute('role'), b.getAttribute('aria-label')]; }") == ['group', 'Zoom de la page']
    assert fr.evaluate("() => document.querySelector('.az-exit').innerHTML === document.querySelector('#bg-full-btn, #dg-full-btn').innerHTML")     # l'icône du bouton de la page
    assert fr.evaluate("() => !document.querySelector('#preview .az-bar') && getComputedStyle(document.body).touchAction") == 'pan-x pan-y'
    assert fr.evaluate(STORE) == store and pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_the_buttons_zoom_by_steps_between_the_whole_page_and_150(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    fr.evaluate("() => { const w = document.getElementById('preview-wrap'); w.scrollTop = 400; w.scrollLeft = 100; }")
    stable(fr)
    niveau = OPEN[tool]
    for _ in range(6):
        v = vue(fr, tool)
        assert abs(v['s'] - niveau) < 0.001 and v['lvl'] == pct(niveau), (niveau, v)
        if v['inn']:
            break
        cx, cy = v['wl'] + v['cw'] / 2, v['wt'] + v['ch'] / 2
        avant = point(fr, tool, 0, cx, cy)
        barre(pg, fr, d, 'in')
        assert meme_point(point(fr, tool, 0, cx, cy), avant), (niveau, avant, point(fr, tool, 0, cx, cy))        # le centre reste en place
        niveau = min(1.5, niveau * 1.25)
    v = vue(fr, tool)
    assert abs(v['s'] - 1.5) < 0.001 and v['inn'] and not v['out'] and v['lvl'] == pct(1.5), v
    barre(pg, fr, d, 'out')
    assert abs(vue(fr, tool)['s'] - 1.2) < 0.001 and not vue(fr, tool)['inn']
    barre(pg, fr, d, 'fit')
    v = vue(fr, tool)
    fit = v['avail'] / PW[tool]
    assert abs(v['s'] - fit) < 0.001 and v['lvl'] == pct(fit) and v['out'] and not v['inn'] and v['sl'] == 0 and v['sw'] <= v['cw'] + 1, v
    assert abs(v['pages'][0]['w'] - v['avail']) < 1, v                  # la page entière : la largeur de l'écran
    barre(pg, fr, d, 'in')
    assert abs(vue(fr, tool)['s'] - fit * 1.25) < 0.001 and not vue(fr, tool)['out']
    barre(pg, fr, d, 'out')
    assert vue(fr, tool)['out']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_one_finger_drags_and_two_fingers_zoom_the_page_only(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    store = fr.evaluate(STORE)
    d.glisser(fr, 300, 400, 80, 400)
    stable(fr)
    v = vue(fr, tool)
    assert v['sl'] > 100 and v['st'] < 20, v
    d.glisser(fr, 200, 550, 200, 250)
    stable(fr)
    v2 = vue(fr, tool)
    assert v2['st'] > v['st'] + 100 and abs(v2['sl'] - v['sl']) < 20, (v, v2)
    assert fr.evaluate("(s) => document.querySelectorAll(s).length", MARK[tool]) == 0                  # un glissé n'ouvre rien
    # deux doigts : en continu, le point sous les doigts reste sous eux
    avant = point(fr, tool, 0, 180, 400)
    niveaux = d.pincer(180, 400, 100, 140, chaque=lambda: vue(fr, tool)['s'])
    assert niveaux == sorted(niveaux) and len(set(round(x, 3) for x in niveaux)) >= 6, niveaux
    v = vue(fr, tool)
    assert abs(v['s'] - OPEN[tool] * 1.4) < 0.01 and v['lvl'] == pct(v['s']), v
    assert meme_point(point(fr, tool, 0, 180, 400), avant), (avant, point(fr, tool, 0, 180, 400))
    avant = point(fr, tool, 0, 180, 400)
    d.pincer(180, 400, 140, 140, vers=(150, 350))                  # les doigts se déplacent : le point les suit
    assert meme_point(point(fr, tool, 0, 150, 350), avant), (avant, point(fr, tool, 0, 150, 350))
    d.pincer(180, 400, 60, 300)
    assert abs(vue(fr, tool)['s'] - 1.5) < 0.001 and vue(fr, tool)['inn']
    d.pincer(180, 400, 300, 40)
    v = vue(fr, tool)
    assert abs(v['s'] - v['avail'] / PW[tool]) < 0.001 and v['out'], v
    assert pg.evaluate("visualViewport.scale") == 1                    # le navigateur n'a pas zoomé la page de l'outil
    assert fr.evaluate("(s) => document.querySelectorAll(s).length", MARK[tool]) == 0
    assert fr.evaluate(STORE) == store
    # le témoin : hors plein écran, les mêmes doigts zooment le navigateur, comme avant
    plein(fr, tool, False)
    d.pincer(180, 400, 60, 240)
    attendre(pg, "visualViewport.scale > 1.05", 'le navigateur zoome hors plein écran', polling=100)
    assert pg.errs == []


# deux points, l'un sous l'autre à 20 px, dans deux blocs différents de l'aperçu, loin du bas de la zone
DEUX_BLOCS = {
    'bg': """(x) => { const bloc = y => { const a = bgeMarked(document.elementFromPoint(x, y)); return a ? bgeBlock(a) : null; }, wr = bgeWrap().getBoundingClientRect();
      for (let y = wr.top + 30; y < wr.top + wr.height * 0.6; y += 2) { const a = bloc(y), b = bloc(y + 20); if (a && b && a !== b) { window.__a = a; return y; } } return null; }""",
    'dg': """(x) => { const bloc = y => dgeZone(document.elementFromPoint(x, y)), wr = dgeWrap().getBoundingClientRect();
      for (let y = wr.top + 30; y < wr.top + wr.height * 0.6; y += 2) { const a = bloc(y), b = bloc(y + 20); if (a && b && a !== b) { window.__a = a; return y; } } return null; }""",
}
MARQUE = {'bg': "() => !!BGE.mark && bgeBlock(BGE.mark.a) === window.__a", 'dg': "() => !!DGE.mark && DGE.mark.g.zone === window.__a"}


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_two_taps_toggle_the_size_and_one_tap_acts_at_once(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    store = fr.evaluate(STORE)
    y = fr.evaluate(DEUX_BLOCS[tool], 30)
    assert y is not None
    avant = point(fr, tool, 0, 30, y)
    d.toucher(30, y)
    assert fr.evaluate("(s) => document.querySelectorAll(s).length", MARK[tool]) == 1 and fr.evaluate(MARQUE[tool])          # sans attente : le toucher a agi
    assert abs(vue(fr, tool)['s'] - OPEN[tool]) < 0.001
    d.toucher(30, y + 20, apres=0.1)                                   # le second, sur un autre bloc : il agrandit ou réduit, et ne le choisit pas
    attendre_images(fr, 3)
    v = vue(fr, tool)
    assert abs(v['s'] - v['avail'] / PW[tool]) < 0.001 and v['lvl'] == pct(v['s']), v
    assert fr.evaluate(MARQUE[tool])
    # deux touchers encore : la taille d'ouverture, le point touché restant sous le doigt (en hauteur ; en largeur, la page entière n'a rien à gauche)
    avant = point(fr, tool, 0, 30, y)
    d.deux_touchers(30, y)
    attendre_images(fr, 3)
    v = vue(fr, tool)
    assert abs(v['s'] - OPEN[tool]) < 0.001, v
    apres = point(fr, tool, 0, 30, y)
    assert abs(apres[1] - avant[1]) * apres[2] <= 3 and abs(apres[0] - avant[0]) * apres[2] <= 3, (avant, apres)
    # deux touchers éloignés dans le temps ou sur l'écran : deux touchers simples
    d.toucher(30, y)
    d.toucher(30, y, apres=0.6)
    d.toucher(200, y, apres=0.1)
    attendre_images(fr, 2)
    assert abs(vue(fr, tool)['s'] - OPEN[tool]) < 0.001
    assert fr.evaluate(STORE) == store and pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_the_second_tap_never_presses_edit(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    y = fr.evaluate(DEUX_BLOCS[tool], 30)
    d.toucher(30, y)
    m = fr.locator(MARK[tool]).bounding_box()
    x = m['x'] + m['width'] / 2
    d.deux_touchers(x, m['y'] - 10, x, m['y'] + 6)                     # le premier au-dessus du bouton, le second dessus
    attendre_images(fr, 3)
    assert fr.evaluate('() => %s' % IS_FULL[tool]) is True
    v = vue(fr, tool)
    assert v['on'] and abs(v['s'] - v['avail'] / PW[tool]) < 0.001, v
    assert pg.errs == []


# la valeur touchée : son élément, le champ de l'éditeur qui doit la recevoir, sa valeur dans le document
CASE = {'bg': '#preview [data-bgp="sitac.points.1"]', 'dg': '#preview section[data-block="times"] .dc-tv >> nth=2'}
BLOC = {'bg': "() => { const r = BGE.mark && bgeBlock(BGE.mark.a).getBoundingClientRect(); return r ? [r.left, r.top, r.width, r.height] : null; }",
        'dg': "() => { const r = DGE.mark && DGE.mark.g.zone.getBoundingClientRect(); return r ? [r.left, r.top, r.width, r.height] : null; }"}
FOCUS = {'bg': "(() => { const c = document.querySelector('#editor [data-list=\"sitac.points\"]'), f = c && c.children[1] && c.children[1].querySelector('textarea'); return !!f && f === document.activeElement && f.getClientRects().length > 0 && f.closest('details.ed-section').open; })()",
         'dg': "document.activeElement.dataset.path === 'times.2.value' && document.activeElement.getClientRects().length > 0 && document.activeElement.closest('details.ed-section').open"}
VALEUR = {'bg': "() => state.sitac.points[1]", 'dg': "() => curCard().times[2].value"}


def entoure(fr, tool):
    """Le cadre est autour du bloc choisi, à la taille qu'il a maintenant."""
    b = fr.evaluate(BLOC[tool])
    f = fr.locator(FRAME[tool]).bounding_box()
    assert b and f and abs(f['x'] - (b[0] - 3)) <= 2 and abs(f['y'] - (b[1] - 3)) <= 2 and abs(f['width'] - (b[2] + 6)) <= 2 and abs(f['height'] - (b[3] + 6)) <= 2, (b, f)
    return b


def bouton_dans_la_largeur(fr, tool):
    v, m = vue(fr, tool), fr.locator(MARK[tool]).bounding_box()
    assert m['x'] >= v['wl'] - 0.5 and m['x'] + m['width'] <= v['wl'] + v['cw'] + 0.5 and m['height'] >= 44, (m, v)


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_on_a_scrolled_and_zoomed_page_the_mark_follows_and_edit_writes_the_right_field(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    barre(pg, fr, d, 'in')
    barre(pg, fr, d, 'in')
    el = fr.locator(CASE[tool]).first
    el.evaluate("e => { const w = document.getElementById('preview-wrap'), r = e.getBoundingClientRect(), wr = w.getBoundingClientRect(); w.scrollLeft += r.left - wr.left - 40; w.scrollTop += r.top - wr.top - 120; }")
    stable(fr)
    v = vue(fr, tool)
    assert v['st'] > 0, v
    b = el.bounding_box()
    before = fr.evaluate(VALEUR[tool])
    d.toucher(b['x'] + min(b['width'] / 2, 60), b['y'] + b['height'] / 2)
    attendre(fr, "document.querySelectorAll(arg).length === 1", 'le bouton paru', arg=MARK[tool])
    assert fr.evaluate("() => document.querySelectorAll('.bge-ed, .dge-ed').length") == 0           # rien ne s'écrit sur place
    entoure(fr, tool)
    bouton_dans_la_largeur(fr, tool)
    barre(pg, fr, d, 'out')                                          # la barre ne désélectionne pas ; cadre et bouton suivent le zoom
    assert fr.locator(MARK[tool]).count() == 1
    entoure(fr, tool)
    bouton_dans_la_largeur(fr, tool)
    avant = entoure(fr, tool)
    fr.evaluate("() => { const w = document.getElementById('preview-wrap'); w.scrollLeft += 30; w.scrollTop += 50; }")
    stable(fr)
    apres = entoure(fr, tool)                                           # et le défilement
    assert abs(apres[1] - avant[1] + 50) <= 1.5, (avant, apres)
    m = fr.locator(MARK[tool])
    m.evaluate("e => { const w = document.getElementById('preview-wrap'), r = e.getBoundingClientRect(), wr = w.getBoundingClientRect(); if (r.bottom > wr.bottom - 4) w.scrollTop += r.bottom - wr.bottom + 8; if (r.top < wr.top + 4) w.scrollTop -= wr.top - r.top + 8; }")
    stable(fr)
    mb = m.bounding_box()
    d.toucher(mb['x'] + mb['width'] / 2, mb['y'] + mb['height'] / 2)
    attendre(fr, FOCUS[tool], 'la section ouverte et le bon champ focalisé', lu="document.activeElement.outerHTML.slice(0, 120)")
    assert fr.evaluate('() => %s' % IS_FULL[tool]) is False and not vue(fr, tool)['bar']
    assert fr.evaluate(VALEUR[tool]) == before
    pg.keyboard.press('Control+A')
    pg.keyboard.type('12:34' if tool == 'dg' else 'ZOOM TEST')
    pg.keyboard.press('Tab')
    attendre(fr, '(%s)() === arg' % VALEUR[tool], 'la valeur écrite dans le bon champ', arg='12:34' if tool == 'dg' else 'ZOOM TEST', lu='(%s)()' % VALEUR[tool])
    assert pg.errs == []


REDESSINE = {'bg': "() => { const f = document.querySelector('#editor [data-bind=\"meta.docRef\"]'); f.value = 'ZOOM-REF'; f.dispatchEvent(new Event('input', { bubbles: true })); f.dispatchEvent(new Event('change', { bubbles: true })); }",
             'dg': "() => { const f = document.querySelector('#editor [data-path=\"meta.docRef\"]'); f.value = 'ZOOM-REF'; f.dispatchEvent(new Event('input', { bubbles: true })); f.dispatchEvent(new Event('change', { bubbles: true })); }"}


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_a_redraw_keeps_the_zoom_and_the_place(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    barre(pg, fr, d, 'in')
    barre(pg, fr, d, 'in')
    niveau = OPEN[tool] * 1.25 * 1.25
    fr.evaluate("(sel) => { const w = document.getElementById('preview-wrap'), p = document.querySelectorAll(sel)[1]; w.scrollTop += p.getBoundingClientRect().top - w.getBoundingClientRect().top + 150; w.scrollLeft = 90; }", PAGE[tool])
    stable(fr)
    v = vue(fr, tool)
    x, y = v['wl'] + 1, v['wt'] + 1
    endroit = point(fr, tool, 1, x, y)

    def verifie(quoi, lang='fr'):
        attendre_images(fr, 4)
        stable(fr)
        u = vue(fr, tool)
        assert u['on'] and u['bar'] and abs(u['s'] - niveau) < 0.001 and u['lvl'] == (pct(niveau) if lang == 'fr' else '%d%%' % round(niveau * 100)), (quoi, u)
        la = point(fr, tool, 1, x, y)
        assert meme_point(la, endroit, 4), (quoi, endroit, la, u['sl'], u['st'])

    fr.evaluate("() => { window.__page = document.querySelector('#preview > *'); }")
    fr.evaluate(REDESSINE[tool])
    attendre(fr, "!window.__page.isConnected && document.getElementById('preview').textContent.indexOf('ZOOM-REF') >= 0", 'une saisie validée redessine')
    verifie('saisie')
    for th in ('modern-nato', 'cw-nato'):
        pg.evaluate("(t) => setTheme(t)", th)
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème', arg=th, polling=100)
        verifie('thème ' + th)
    pg.set_viewport_size({'width': 640, 'height': 360})
    attendre(fr, "innerWidth === 640", 'la rotation', polling=100)
    verifie('rotation')
    pg.set_viewport_size({'width': 360, 'height': 740})
    attendre(fr, "innerWidth === 360", 'le retour', polling=100)
    verifie('rotation retour')
    fr.evaluate("() => { window.__page = document.querySelector('#preview > *'); setLang('en'); }")
    attendre(fr, "!window.__page.isConnected", "la langue redessine")
    verifie('langue', 'en')
    names = fr.evaluate("() => [...document.querySelectorAll('.az-bar button')].map(x => x.getAttribute('aria-label') || x.textContent).concat(document.querySelector('.az-bar').getAttribute('aria-label'))")
    assert names == ['Zoom out', 'Zoom in', 'Whole page', EXIT[tool]['en'], 'Page zoom'], names
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_leaving_forgets_the_zoom_and_nothing_is_written(browser, tool):
    pg, fr = ouvrir(browser, tool)
    d = Doigts(pg)
    store = fr.evaluate(STORE)
    hors = vue(fr, tool)
    plein(fr, tool)
    barre(pg, fr, d, 'in')
    d.glisser(fr, 300, 400, 100, 300)
    stable(fr)
    barre(pg, fr, d, 'exit')
    attendre(fr, '%s === false' % IS_FULL[tool], 'la sortie de la barre')
    attendre_images(fr, 3)
    v = vue(fr, tool)
    assert not v['on'] and not v['bar'] and v['pageBtn'] and v['clear'] and v['sl'] == 0 and v['sw'] <= v['cw'] and abs(v['s'] - hors['s']) < 0.001 and v['pt'] == hors['pt'], (hors, v)
    plein(fr, tool)
    v = vue(fr, tool)
    assert v['on'] and abs(v['s'] - OPEN[tool]) < 0.001 and v['sl'] == 0, v
    barre(pg, fr, d, 'fit')
    pg.keyboard.press('Escape')                                       # Échap quitte aussi
    attendre(fr, '%s === false' % IS_FULL[tool], 'Échap')
    plein(fr, tool)
    assert abs(vue(fr, tool)['s'] - OPEN[tool]) < 0.001
    assert fr.evaluate(STORE) == store and pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_from_720_px_nothing_changes_and_coming_back_opens_again(browser, tool):
    pg, fr = ouvrir(browser, tool, 720, 900)
    plein(fr, tool)
    v = vue(fr, tool)
    assert not v['on'] and not v['bar'] and v['pageBtn'] and abs(v['s'] - min(1.5, v['avail'] / PW[tool])) < 0.002, v          # 720 px : la règle d'avant
    pg.set_viewport_size({'width': 719, 'height': 900})
    attendre(fr, "document.body.classList.contains('az-on')", "vers l'étroit", polling=100)
    attendre_images(fr, 3)
    v = vue(fr, tool)
    fit = v['avail'] / PW[tool]
    assert v['bar'] and not v['pageBtn'] and abs(v['s'] - max(OPEN[tool], fit)) < 0.001 and v['out'] == (fit >= OPEN[tool]), v         # la taille d'ouverture, jamais sous la page entière
    barre(pg, fr, Doigts(pg), 'in')
    pg.set_viewport_size({'width': 720, 'height': 900})
    attendre(fr, "!document.body.classList.contains('az-on')", 'vers le large', polling=100)
    attendre_images(fr, 4)
    v = vue(fr, tool)
    assert not v['bar'] and v['pageBtn'] and v['sl'] == 0 and abs(v['s'] - min(1.5, v['avail'] / PW[tool])) < 0.002, v
    pg.set_viewport_size({'width': 600, 'height': 900})
    attendre(fr, "document.body.classList.contains('az-on')", "à nouveau étroit", polling=100)
    attendre_images(fr, 3)
    v = vue(fr, tool)
    assert abs(v['s'] - OPEN[tool]) < 0.001 and v['lvl'] == pct(OPEN[tool]) and v['sl'] == 0, v
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_a_narrow_window_with_a_mouse_marks_the_block_and_writes_nothing_in_place(browser, tool):
    pg, fr = ouvrir(browser, tool, 719, 900, touch=False)
    plein(fr, tool)
    assert vue(fr, tool)['on']
    fr.locator(CASE[tool]).first.click()
    attendre(fr, "document.querySelectorAll(arg).length === 1", 'le bouton paru', arg=MARK[tool])
    assert fr.evaluate("() => document.querySelectorAll('.bge-ed, .dge-ed').length") == 0
    entoure(fr, tool)
    fr.locator('.az-bar [data-az="in"]').click()
    attendre_images(fr, 3)
    entoure(fr, tool)
    assert pg.errs == []


PNG = {'bg': "async () => { const b = await renderPageToPng(document.querySelector('#preview .page')); return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', await b.arrayBuffer()))).join(); }",
       'dg': "async () => { const b = await renderPageToPng(allExportPages()[0].html); return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', await b.arrayBuffer()))).join(); }"}
SOLO = {'bg': 'dcs_briefing_generator.html', 'dg': 'dcs_datacard_generator.html'}


def pdf(pg):
    return hashlib.sha256(re.sub(rb'/(CreationDate|ModDate) \([^)]*\)', b'', pg.pdf(format='A4', print_background=True))).hexdigest()


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_the_png_and_the_print_do_not_move_by_a_byte(browser, tool, tmp_path):
    pg, fr = ouvrir(browser, tool)
    ref = fr.evaluate(PNG[tool])
    plein(fr, tool)
    assert fr.evaluate(PNG[tool]) == ref
    fr.evaluate("() => { for (let i = 0; i < 2; i++) document.querySelector('.az-bar [data-az=in]').click(); }")
    assert fr.evaluate(PNG[tool]) == ref
    fr.evaluate("() => document.querySelector('.az-bar [data-az=fit]').click()")
    assert fr.evaluate(PNG[tool]) == ref
    # l'impression (le PDF) : l'outil seul, sans sa garde « ouvrez Mission Plan » (pg.pdf n'imprime que la page du haut)
    html, n = re.subn(r'<script data-lang-key="[^"]*">.*?</script>', '', (ROOT / 'dist' / SOLO[tool]).read_text(encoding='utf-8'), count=1, flags=re.S)
    assert n == 1
    (tmp_path / SOLO[tool]).write_text(html, encoding='utf-8')
    solo = pg.context.new_page()
    solo.goto((tmp_path / SOLO[tool]).as_uri(), timeout=90000)
    attendre(solo, "document.querySelectorAll(arg).length >= 1", "l'aperçu de l'outil seul", arg=PAGE[tool], delai=60000)
    solo.evaluate("() => setActiveTab('preview')")
    attendre_images(solo, 3)
    ref = pdf(solo)
    attendre_images(solo, 3)
    plein(solo, tool)
    assert pdf(solo) == ref
    attendre_images(solo, 3)
    solo.evaluate("() => { for (let i = 0; i < 2; i++) document.querySelector('.az-bar [data-az=in]').click(); const w = document.getElementById('preview-wrap'); w.scrollTop = 300; w.scrollLeft = 120; }")
    stable(solo)
    avant = vue(solo, tool)
    assert pdf(solo) == ref
    attendre_images(solo, 5)
    apres = vue(solo, tool)                                           # imprimer ne perd ni le niveau ni l'endroit
    assert apres['on'] and apres['lvl'] == avant['lvl'] and abs(apres['sl'] - avant['sl']) <= 2 and abs(apres['st'] - avant['st']) <= 2, (avant, apres)


def taille(pg, fr, tool, w, h):
    """Change la fenêtre et attend que l'aperçu se soit reposé."""
    pg.set_viewport_size({'width': w, 'height': h})
    attendre(fr, "innerWidth === arg", 'la largeur %d' % w, arg=w, polling=100)
    attendre_images(fr, 4)
    stable(fr)
    return vue(fr, tool)


def entiere(v, tool):
    return abs(v['s'] - v['avail'] / PW[tool]) < 0.001 and v['out'] and v['sl'] == 0


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
@pytest.mark.parametrize('geste', ['bouton', 'deux touchers', 'moins', 'deux doigts'])
def test_the_whole_page_stays_whole_through_rotation_and_redraw(browser, tool, geste):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    if geste == 'bouton':
        barre(pg, fr, d, 'fit')
    elif geste == 'deux touchers':
        d.deux_touchers(30, fr.evaluate(DEUX_BLOCS[tool], 30))
    elif geste == 'moins':
        for _ in range(8):
            if vue(fr, tool)['out']:
                break
            barre(pg, fr, d, 'out')
    else:
        d.pincer(180, 400, 300, 40)
    attendre_images(fr, 3)
    assert entiere(vue(fr, tool), tool), vue(fr, tool)
    for w, h in ((667, 375), (360, 740)):
        v = taille(pg, fr, tool, w, h)
        assert entiere(v, tool), (w, v)
    fr.evaluate("() => { window.__page = document.querySelector('#preview > *'); }")
    fr.evaluate(REDESSINE[tool])
    attendre(fr, "!window.__page.isConnected", 'une saisie validée redessine')
    attendre_images(fr, 3)
    assert entiere(vue(fr, tool), tool), vue(fr, tool)
    barre(pg, fr, d, 'in')                                            # le zoom suivant part de l'échelle affichée, et « page entière » n'est plus
    v = vue(fr, tool)
    niveau = v['avail'] / PW[tool] * 1.25
    assert abs(v['s'] - niveau) < 0.001, v
    v = taille(pg, fr, tool, 667, 375)
    assert abs(v['s'] - max(niveau, v['avail'] / PW[tool])) < 0.001, v
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_the_wanted_level_comes_back_with_the_width(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    for w in (700, 360):
        v = taille(pg, fr, tool, w, 740)
        assert abs(v['s'] - max(OPEN[tool], v['avail'] / PW[tool])) < 0.001, (w, v)
    assert abs(v['s'] - OPEN[tool]) < 0.001 and v['lvl'] == pct(OPEN[tool]), v
    assert pg.errs == []


ACTIF = """() => { const a = document.activeElement; return [a.id || a.dataset.az || a.tagName, a.matches(':focus-visible'), getComputedStyle(a).outlineStyle]; }"""


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_the_focus_goes_to_what_replaces_the_focused_button(browser, tool):
    pg, fr = ouvrir(browser, tool)
    page = '%s-full-btn' % tool
    d = Doigts(pg)
    # au doigt : le focus suit, sans contour
    b = fr.locator('#' + page).bounding_box()
    d.toucher(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    attendre(fr, '%s === true' % IS_FULL[tool], 'le plein écran')
    attendre_images(fr, 3)
    assert fr.evaluate(ACTIF) == ['exit', False, 'none'], fr.evaluate(ACTIF)
    barre(pg, fr, d, 'exit')
    attendre(fr, '%s === false' % IS_FULL[tool], 'la sortie')
    attendre_images(fr, 3)
    assert fr.evaluate(ACTIF) == [page, False, 'none'], fr.evaluate(ACTIF)
    # au clavier : entrée, bornes, sortie par le bouton puis par Échap
    for sortie in ('bouton', 'Échap'):
        fr.locator('#' + page).focus()
        pg.keyboard.press('Enter')
        attendre(fr, '%s === true' % IS_FULL[tool], 'le plein écran au clavier')
        attendre_images(fr, 3)
        assert fr.evaluate(ACTIF)[0] == 'exit'
        if sortie == 'bouton':
            for act, autre in (('in', 'out'), ('out', 'in')):
                fr.locator('.az-bar [data-az="%s"]' % act).focus()
                for _ in range(10):
                    if fr.evaluate(ACTIF)[0] != act:
                        break
                    pg.keyboard.press('Enter')
                    attendre_images(fr, 2)
                assert fr.evaluate(ACTIF)[0] == autre and fr.locator('.az-bar [data-az="%s"]' % act).is_disabled(), (act, fr.evaluate(ACTIF))
            fr.locator('.az-bar [data-az="exit"]').focus()
            pg.keyboard.press('Enter')
        else:
            pg.keyboard.press('Escape')
        attendre(fr, '%s === false' % IS_FULL[tool], 'la sortie par %s' % sortie)
        attendre_images(fr, 3)
        assert fr.evaluate(ACTIF)[0] == page, (sortie, fr.evaluate(ACTIF))
    # sans le focus, rien ne le prend
    fr.evaluate("() => document.activeElement.blur()")
    plein(fr, tool)
    assert fr.evaluate(ACTIF)[0] == 'BODY'
    plein(fr, tool, False)
    assert fr.evaluate(ACTIF)[0] == 'BODY' and pg.errs == []


CLE = {'bg': 'briefing_state_v2', 'dg': 'datacard_state_v1'}
# tant que l'outil masqué n'a pas redessiné, « un autre » écrit de nouveau le document (une écriture de l'outil arrivée après la première la recouvrirait)
AILLEURS = """([cle, tool]) => { const w = document.getElementById('iframe-' + tool).contentWindow; if (!w.__page.isConnected) return true;
  const d = JSON.parse(localStorage.getItem(cle)), ref = 'AILLEURS-' + Date.now(), voit = o => { if (o && typeof o === 'object') for (const k in o) { if (k === 'docRef') o[k] = ref; else voit(o[k]); } };
  voit(d); localStorage.setItem(cle, JSON.stringify(d)); return false; }"""


@needs_pw
@pytest.mark.parametrize('tool,w,h,full', [('bg', 360, 740, True), ('dg', 360, 740, True), ('bg', 360, 740, False), ('bg', 1280, 800, False)])
def test_a_preview_redrawn_while_the_tool_is_hidden_keeps_its_size_and_place(browser, tool, w, h, full):
    """Par le shell : retour à l'accueil, thème changé, et le document écrit par un autre (ce que fait HQ ou un autre onglet) : l'outil masqué redessine son aperçu."""
    pg, fr = ouvrir(browser, tool, w, h, touch=w < 720)
    fr.evaluate(REDESSINE[tool])                                      # le document est enregistré
    attendre(fr, "(localStorage.getItem(arg) || '').indexOf('ZOOM-REF') >= 0", 'le document enregistré', arg=CLE[tool])
    if full:
        plein(fr, tool)
        barre(pg, fr, Doigts(pg), 'out')                              # 0,64 : surtout pas 1,0, la largeur d'un aperçu sans échelle
    fr.evaluate("(full) => { const w = document.getElementById('preview-wrap'); w.scrollTop = 300; if (full) w.scrollLeft = 80; }", full)
    stable(fr)
    etat = "(sel) => { const w = document.getElementById('preview-wrap'), r = document.querySelector(sel).getBoundingClientRect(); return [r.width, r.left, r.top, w.scrollLeft, w.scrollTop]; }"
    avant = fr.evaluate(etat, PAGE[tool])
    fr.evaluate("() => { window.__page = document.querySelector('#preview > *'); }")
    pg.evaluate("() => goHub()")
    attendre(fr, "document.getElementById('preview-wrap').clientWidth === 0", "l'outil masqué", polling=100)
    pg.evaluate("() => setTheme('modern-nato')")
    attendre(pg, AILLEURS, "l'aperçu redessiné, outil masqué", arg=[CLE[tool], tool], polling=1000)
    pg.evaluate("(m) => openModule(m)", tool)
    attendre(fr, "document.getElementById('preview-wrap').clientWidth > 0", "l'outil revenu", polling=100)
    attendre_images(fr, 4)
    stable(fr)
    apres = fr.evaluate(etat, PAGE[tool])
    assert abs(apres[0] - avant[0]) < 1, (avant, apres)
    if full:
        assert all(abs(a - b) <= 3 for a, b in zip(avant, apres)), (avant, apres)
        v = vue(fr, tool)
        assert v['on'] and v['lvl'] == pct(OPEN[tool] / 1.25), v
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('tool', TOOLS)
def test_whole_page_with_a_block_chosen_on_the_right_keeps_edit_in_view(browser, tool):
    pg, fr = ouvrir(browser, tool)
    plein(fr, tool)
    d = Doigts(pg)
    barre(pg, fr, d, 'in')
    barre(pg, fr, d, 'in')
    el = fr.locator(CASE[tool]).first
    el.evaluate("e => { const w = document.getElementById('preview-wrap'), r = e.getBoundingClientRect(), wr = w.getBoundingClientRect(); w.scrollLeft += r.right - wr.right + 20; w.scrollTop += r.top - wr.top - 120; }")
    stable(fr)
    assert vue(fr, tool)['sl'] > 0
    b = el.bounding_box()
    d.toucher(min(b['x'] + b['width'] - 10, 340), b['y'] + b['height'] / 2)
    attendre(fr, "document.querySelectorAll(arg).length === 1", 'le bouton paru', arg=MARK[tool])
    barre(pg, fr, d, 'fit')
    v = vue(fr, tool)
    assert v['sl'] == 0, v
    entoure(fr, tool)
    bouton_dans_la_largeur(fr, tool)
    assert pg.errs == []


def test_one_text_for_both_tools():
    blk, css = apercu_zoom_block.build_block(), apercu_zoom_block.build_css()
    for f in SOLO.values():
        d = (ROOT / 'dist' / f).read_text(encoding='utf-8')
        assert d.count(blk) == 1 and d.count(css) == 1
    assert "const AZ_TEXTS = {\n  fr: { 'az.in': 'Agrandir', 'az.out': 'Réduire', 'az.fit': 'Page entière', 'az.bar': 'Zoom de la page' },\n  en: { 'az.in': 'Zoom in', 'az.out': 'Zoom out', 'az.fit': 'Whole page', 'az.bar': 'Page zoom' }\n};" in blk
