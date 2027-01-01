"""Route Planner au téléphone (MP-V2.1.0+18) : la pastille des menaces disparaît au décochage, se pose en bas à droite, 6 px au-dessus du « i » des crédits de la carte, part repliée (« ± » montre « − » et « + ») ;
la carte en grand (cadre d'export, dessin) garde son centre et son zoom ; avec le Profil du sol ouvert (au doigt comme à la souris), la pastille ne passe jamais sur les boutons de mode : 6 px au-dessus du « i » des crédits si elle n'en recouvre aucun, sinon 6 px sous les boutons de mode si la place le permet (sur le bout des crédits), sinon elle se cache (915 × 412, 844 × 390, 740 × 360 : carte de 36 ou 54 px) et revient à la fermeture du profil ; grand écran : rien ne change.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : le banc de test_rp_menaces sert le relief. Les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import (browser, display, needs_pw, open_rp, open_rp_qui_ecoute, ready, setup, sym)  # noqa: E402,F401
from test_rp_profil import tick  # noqa: E402
import banc_stockage  # noqa: E402
from test_rp_profil_plafond import open_t, start  # noqa: E402
from banc_attente import (attendre, attendre_element_stable, attendre_images, attendre_mise_en_page, attendre_rp, attendre_shell, attendre_theatre, attendre_vue_stable, cadre_export, poser_mode,  # noqa: E402
                          quitter_rp, revenir_rp, viser)

BOX = """() => { const q = s => document.querySelector(s), b = q('#rp-thr'), cs = getComputedStyle(b), r = b.getBoundingClientRect(), m = q('#map').getBoundingClientRect();
  return { hidden: b.hidden, display: cs.display, w: r.width, h: r.height, pill: b.classList.contains('thr-pill'), style: b.getAttribute('style'), mapw: m.width, bottom: parseFloat(cs.bottom) }; }"""
GAP = """() => { const q = s => document.querySelector(s), b = q('#rp-thr').getBoundingClientRect(), a = q('.rp-info').getBoundingClientRect(), m = q('#map').getBoundingClientRect();
  const hit = (x, y) => x.left < y.right && y.left < x.right && x.top < y.bottom && y.top < x.bottom;
  const ctl = Array.from(document.querySelectorAll('#map .leaflet-control, #map .rp-search-btn, #map #tapmode, #map .rl-bar, #map [role=status], #map [role=alert]')).filter(e => !e.contains(q('#rp-thr'))).map(e => e.getBoundingClientRect()).filter(e => e.width > 0 && e.height > 0);
  return { gap: a.top - b.bottom, ah: m.bottom - a.top, over: ctl.filter(e => hit(e, b)).length, inside: b.top >= m.top && b.left >= m.left && b.right <= m.right && b.bottom <= m.bottom }; }"""
FOLD = """() => { const q = s => document.querySelector(s), b = q('#rp-thr'), f = q('#rp-thr .thr-fold'), r = e => { const x = e.getBoundingClientRect(); return [Math.round(x.width * 10) / 10, Math.round(x.height * 10) / 10]; };
  const vis = Array.from(b.querySelectorAll('.thr-b')).filter(e => getComputedStyle(e).display !== 'none');
  return { pill: r(b), fold: f ? r(f) : null, text: f ? f.textContent : null, exp: f ? f.getAttribute('aria-expanded') : null, label: f ? f.getAttribute('aria-label') : null,
    focus: !!f && document.activeElement === f, steps: vis.map(e => [e.textContent].concat(r(e))), v: (q('#thr-v') || {}).textContent, title: b.querySelector('.thr-t').textContent, shut: b.classList.contains('thr-shut'),
    sepf: f ? getComputedStyle(f).borderLeftWidth : null, sepb: (b.querySelector('.thr-b') ? getComputedStyle(b.querySelector('.thr-b')).borderLeftWidth : null), range: !!q('#thr-range') }; }"""
STORE = "() => JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]))"


def tick_threats(fr, pg):
    display(fr, pg, True)
    want = not fr.evaluate("DISP.threats")
    fr.evaluate("document.querySelector('#dsp-panel [data-k=threats]').click()")
    attendre(fr, "DISP.threats === arg && document.getElementById('rp-thr').hidden === !arg", 'la case Menaces %s et le cartouche %s' % (('cochée', 'affiché') if want else ('décochée', 'caché')),
             lu='[DISP.threats, document.getElementById("rp-thr").hidden]', arg=want)
    attendre_images(fr, 2)
    display(fr, pg, False)


def tick_relief(fr, pg):
    display(fr, pg, True)
    want = not fr.evaluate("DISP.relief")
    fr.evaluate("document.querySelector('#dsp-panel [data-k=relief]').click()")
    attendre(fr, 'DISP.relief === arg', 'la case Relief %s' % ('cochée' if want else 'décochée'), arg=want)
    attendre_images(fr, 2)
    display(fr, pg, False)


def settle(pg, n=3):
    for _ in range(n):
        pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def gap_ok(g, line=False):
    """Un attendu par cas : au-dessus du « i », 6 px ; ou, quand la place manque entre le « i » et les boutons de mode (line=True), sur la ligne du « i », son bas aligné sur le sien : le haut du « i » est 28 px au-dessus du bas de la pastille."""
    return abs(g['gap'] + 28) <= 1.5 if line else abs(g['gap'] - 6) <= 1


def gap(fr):
    return fr.evaluate(GAP)


def tap_on(pg, fr, sel):
    off = pg.evaluate("(() => { const f = document.getElementById('iframe-rp').getBoundingClientRect(); return [f.left, f.top]; })()")
    c = fr.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", sel)
    pg.touchscreen.tap(off[0] + c[0], off[1] + c[1])
    attendre_images(fr, 2)       # le toucher est traité, la mise en page suit


# ---------- règle 1 : décoché, la pastille disparaît ----------
@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (360, 780), (412, 860), (1280, 800)])
def test_unticked_the_box_is_not_shown_pill_included(browser, w, h):
    pg, fr = open_rp(browser, w=w, h=h)
    setup(fr, [sym(0, 'sa-8')])
    on = fr.evaluate(BOX)
    assert on['hidden'] is False and on['display'] != 'none' and on['w'] > 0 and on['h'] > 0 and on['pill'] == (w < 760)
    for step in range(2):
        tick_threats(fr, pg)
        off = fr.evaluate(BOX)
        assert off['hidden'] is True and off['display'] == 'none' and off['w'] == 0 and off['h'] == 0, (step, off)
        tick_threats(fr, pg)
        again = fr.evaluate(BOX)
        assert again['hidden'] is False and again['display'] == on['display'] and again['w'] == on['w'] and again['h'] == on['h'], (step, again)
    # les autres conditions d'affichage ne changent pas : le dessin, la règle et l'export le cachent encore ; le retour le rend
    for mode in ('draw', 'ruler'):
        fr.evaluate("(m) => setTapMode(m)", mode)
        assert fr.evaluate("document.getElementById('rp-thr').hidden") is True and fr.evaluate(BOX)['display'] == 'none', mode
    fr.evaluate("setTapMode('read')")
    assert fr.evaluate(BOX)['display'] == on['display']
    fr.evaluate("expOpen()")
    assert fr.evaluate(BOX)['display'] == 'none'
    fr.evaluate("expClose()")
    assert fr.evaluate(BOX)['display'] == on['display']
    assert pg.errs == []
    pg.context.close()


# ---------- règle 2 : 6 px au-dessus du « i » des crédits, la mesure suit ----------
@needs_pw
@pytest.mark.parametrize('w,h', [(345, 348), (360, 780), (412, 860)])       # 345 x 348 : au téléphone la carte a toute la place ; à 348 px de haut elle mesure les 220 px qu'elle avait à 590
def test_the_pill_sits_6px_above_the_map_credits_i_in_both_languages_with_and_without_relief(browser, w, h):
    pg, fr = open_rp(browser, w=w, h=h, lang='fr')
    setup(fr, [sym(0, 'sa-8')])
    assert fr.evaluate(BOX)['pill'] is True
    seen = set()
    for lang in ('fr', 'en'):
        fr.evaluate("(l) => setLang(l)", lang)
        for relief in (False, True, False):
            if fr.evaluate("DISP.relief") != relief:
                tick_relief(fr, pg)
            settle(pg)
            g = gap(fr)
            seen.add(g['ah'])
            assert gap_ok(g) and g['over'] == 0 and g['inside'] is True, (w, lang, relief, g)
    # la mention change de hauteur pendant que la pastille est affichée : elle suit
    h0 = gap(fr)['ah']
    fr.evaluate("document.querySelector('.rp-info').click()")                      # les crédits ouverts : le « i » monte au-dessus de la mention, la pastille avec lui
    # huit répétitions à 12 px font la hauteur que quatorze faisaient à 10 px : la pastille passe encore sur la ligne du « i » sans la couvrir
    fr.evaluate("__RP.map.attributionControl.addAttribution('Données de test, ' + 'une très longue mention de carte, '.repeat(8))")
    settle(pg)
    g = gap(fr)
    assert g['ah'] > h0 + 5 and gap_ok(g, line=(w, h) == (345, 348)) and g['over'] == 0, (h0, g)       # la mention ouverte monte : sur la carte de 345 × 220 la place manque, la pastille passe sur la ligne du « i »
    fr.evaluate("__RP.map.attributionControl.removeAttribution('Données de test, ' + 'une très longue mention de carte, '.repeat(8))")
    settle(pg)
    g = gap(fr)
    fr.evaluate("document.querySelector('.rp-info').click()")
    settle(pg)
    g = gap(fr)
    assert g['ah'] == h0 and gap_ok(g), (h0, g)
    # le fond de carte change : la mention aussi, la pastille suit
    ids = fr.evaluate("LAYER_IDS.filter(i => i !== S.ui.layer)")
    for i in ids[:3]:
        fr.evaluate("(i) => dspSetBase(i)", i)
        settle(pg)
        g = gap(fr)
        assert gap_ok(g) and g['over'] == 0, (i, g)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_pill_follows_the_credits_when_the_phone_turns_and_the_wide_box_is_left_alone(browser):
    pg, fr = open_rp(browser, w=360, h=780)
    setup(fr, [sym(0, 'sa-8')])
    assert gap_ok(gap(fr))
    # paysage étroit (740 de large) : toujours une pastille
    pg.set_viewport_size({'width': 740, 'height': 360})
    settle(pg, 5)
    b = fr.evaluate(BOX)
    g = gap(fr)
    assert b['pill'] is True and b['mapw'] < 760 and gap_ok(g, line=True) and g['over'] == 0, (b, g)       # paysage : la carte est basse, la pastille est sur la ligne du « i »
    # 915 × 412 : la carte est large (915 px) mais basse (140 px) : le cartouche large (150 px, plus 28 px de marge et 10 px en haut) n'y tient pas, c'est la pastille, calée sur les crédits, toute dans la carte
    pg.set_viewport_size({'width': 915, 'height': 412})
    settle(pg, 5)
    b = fr.evaluate(BOX)
    g = gap(fr)
    assert b['pill'] is True and b['mapw'] >= 760 and gap_ok(g, line=True) and g['over'] == 0 and g['inside'] is True, (b, g)
    assert fr.evaluate("getComputedStyle(document.querySelector('#rp-thr .thr-t')).color") == 'rgb(200, 146, 58)'       # le titre : l'ambre lisible, sur une carte claire aussi
    # 780 × 582 (au doigt dans ce test : le contexte s'est ouvert à 360 px) : la carte est large (780 px) mais de 223 px : sous le zoom, la loupe et la carte en grand (bas à 218 px), le cartouche large ne tient pas (150,5 + 28 + 224 > 223) : c'est la pastille, sans recouvrement d'un contrôle du haut à gauche
    pg.set_viewport_size({'width': 780, 'height': 582})
    settle(pg, 5)
    b = fr.evaluate(BOX)
    c = fr.evaluate(CTL_OVER)
    assert b['pill'] is True and b['mapw'] >= 760 and c['n'] >= 2 and c['over'] == 0, (b, c)
    assert fr.evaluate("document.getElementById('rp-thr').classList.contains('thr-low')") is False
    # même largeur, 780 px, carte de plus de 403 px (fenêtre de 780 × 1 100 ; ce contexte, ouvert à 360 px, est au doigt : contrôles de 44 px, bas à 218 px, il faut 150,5 + 28 + 224 = 403 px ; à la souris 347 px suffisent) : le cartouche large est laissé tel quel (ni classe, ni style en ligne, ni écart propre à la pastille)
    pg.set_viewport_size({'width': 780, 'height': 1100})
    settle(pg, 5)
    attendre(fr, "!document.getElementById('rp-thr').classList.contains('thr-pill')", 'le cartouche large sur une carte de plus de 346 px', lu="[document.getElementById('map').clientHeight, document.getElementById('rp-thr').className, THR.cardH, thrCtlBottom(document.getElementById('map'))]")
    b = fr.evaluate(BOX)
    assert fr.evaluate("document.getElementById('map').clientHeight") >= 403
    bottom_over = fr.evaluate("""() => { const b = document.getElementById('rp-thr').getBoundingClientRect(); return Array.from(document.querySelectorAll('.leaflet-bottom .leaflet-control')).map(e => e.getBoundingClientRect())
      .filter(r => r.width > 0 && r.height > 0 && r.left < b.right && b.left < r.right && r.top < b.bottom && b.top < r.bottom).length; }""")
    assert b['pill'] is False and b['style'] is None and b['bottom'] == 28 and b['mapw'] >= 760 and bottom_over == 0, (b, bottom_over)
    assert fr.evaluate("document.getElementById('rp-thr').className") == ''
    assert fr.evaluate(CTL_OVER)['over'] == 0
    assert fr.evaluate("getComputedStyle(document.querySelector('#rp-thr .thr-t')).color") == 'rgb(200, 146, 58)'
    assert fr.evaluate("(() => { const b = document.getElementById('rp-thr').getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect(); return b.top >= m.top + 10 && b.bottom <= m.bottom - 28 + 0.5; })()")
    pg.set_viewport_size({'width': 360, 'height': 780})
    settle(pg, 5)
    assert fr.evaluate(BOX)['pill'] is True and gap_ok(gap(fr))
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_wide_box_is_the_same_as_before_at_1280_and_1440(browser):
    for w, h in ((1280, 800), (1440, 900)):
        pg, fr = open_rp(browser, w=w, h=h)
        setup(fr, [sym(0, 'sa-8')])
        r = fr.evaluate("""() => { const b = document.getElementById('rp-thr'), cs = getComputedStyle(b), q = b.getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect();
          return { cls: b.className, style: b.getAttribute('style'), left: q.left - m.left, bottom: m.bottom - q.bottom, w: q.width, h: q.height, cb: cs.bottom, disp: cs.display, kids: b.children.length,
            fold: !!b.querySelector('.thr-fold'), btn: b.querySelectorAll('.thr-b').length, range: !!document.getElementById('thr-range') }; }""")
        assert r['cls'] == '' and r['style'] is None and r['left'] == 36 and r['bottom'] == 28 and r['w'] == 280 and r['cb'] == '28px' and r['fold'] is False and r['btn'] == 0 and r['range'] is True, r
        assert fr.evaluate("getComputedStyle(document.querySelector('#rp-thr .thr-t')).color") == 'rgb(200, 146, 58)'       # le titre en ambre lisible (5 : 1 sur le fond du cartouche posé sur une carte blanche)
        pg.context.close()


CTL_OVER = """() => { const b = document.getElementById('rp-thr'), r = b.getBoundingClientRect(), hit = (x, y) => x.left < y.right && y.left < x.right && x.top < y.bottom && y.top < x.bottom;
  const cs = Array.from(document.querySelectorAll('.leaflet-top.leaflet-left .leaflet-control')).map(e => e.getBoundingClientRect()).filter(e => e.width > 0 && e.height > 0);
  return { pill: b.classList.contains('thr-pill'), hidden: b.hidden, n: cs.length, over: cs.filter(e => hit(e, r)).length }; }"""


@needs_pw
def test_a_map_too_short_for_the_wide_box_below_the_top_left_controls_gets_the_pill_not_the_box_over_them(browser):
    """780 × 582 au doigt, profil refermé, une menace active : le cartouche large passerait sur le zoom, la loupe et la carte en grand ; c'est la pastille, qui n'en recoupe aucun. 1 440 × 900 à la souris : le cartouche large."""
    for lang in ('fr', 'en'):
        pg, fr = open_t(browser, 780, 582, True, lang)
        setup(fr, [sym(0, 'sa-8')])
        settle(pg, 5)
        r = fr.evaluate(CTL_OVER)
        assert r['hidden'] is False and r['pill'] is True and r['n'] >= 2 and r['over'] == 0, (lang, r)
        assert pg.errs == []
        pg.context.close()
    # 780 × 582 à la souris : la même règle ; sur la même largeur, une carte de 347 px ou plus (fenêtre de 780 × 900) garde le cartouche large
    pg, fr = open_t(browser, 780, 582, False, 'fr')
    setup(fr, [sym(0, 'sa-8')])
    settle(pg, 5)
    r = fr.evaluate(CTL_OVER)
    assert r['pill'] is True and r['n'] >= 2 and r['over'] == 0, r
    pg.set_viewport_size({'width': 780, 'height': 900})
    settle(pg, 5)
    attendre(fr, "!document.getElementById('rp-thr').classList.contains('thr-pill')", 'le cartouche large sur une carte de 347 px ou plus', lu="[document.getElementById('map').clientHeight, document.getElementById('rp-thr').className]")
    r = fr.evaluate(CTL_OVER)
    assert fr.evaluate("document.getElementById('map').clientHeight") >= 347 and r['pill'] is False and r['over'] == 0, r
    assert pg.errs == []
    pg.context.close()
    for lang in ('fr', 'en'):
        pg, fr = open_t(browser, 1440, 900, False, lang)
        setup(fr, [sym(0, 'sa-8')])
        settle(pg, 5)
        r = fr.evaluate(CTL_OVER)
        assert r['hidden'] is False and r['pill'] is False and r['over'] == 0, (lang, r)
        assert pg.errs == []
        pg.context.close()


# ---------- règle 3 : repliée par défaut ----------
@needs_pw
def test_the_pill_starts_folded_and_the_plus_minus_button_unfolds_and_folds_by_touch_and_keyboard(browser):
    pg, fr = open_rp(browser, w=345, h=590)
    setup(fr, [sym(0, 'sa-8')])
    ls0, ss0, disp0 = fr.evaluate(STORE), pg.evaluate(STORE), fr.evaluate("JSON.stringify(DISP)")
    f = fr.evaluate(FOLD)
    assert f['pill'][1] == 44 and f['fold'] == [44, 44] and f['text'] == '±' and f['exp'] == 'false' and f['label'] == 'Régler la hauteur' and f['steps'] == [] and f['shut'] is True and f['range'] is False, f
    assert f['title'] == 'MENACES' and f['v'] == '30 m sol'
    folded_w = f['pill'][0]
    # un toucher déplie
    tap_on(pg, fr, '#rp-thr .thr-fold')
    f = fr.evaluate(FOLD)
    assert f['text'] == '‹' and f['exp'] == 'true' and f['label'] == 'Replier' and f['focus'] is True and f['shut'] is False, f
    assert f['steps'] == [['−', 44, 44], ['+', 44, 44]] and f['fold'] == [44, 44] and f['pill'][1] == 44 and f['pill'][0] == folded_w + 88 and f['sepf'] == f['sepb'] == '1px', f
    # un toucher replie
    tap_on(pg, fr, '#rp-thr .thr-fold')
    f = fr.evaluate(FOLD)
    assert f['text'] == '±' and f['exp'] == 'false' and f['focus'] is True and f['steps'] == [] and f['pill'][0] == folded_w, f
    # le clavier : Entrée déplie, Espace replie, le focus reste
    fr.evaluate("document.querySelector('#rp-thr .thr-fold').focus()")
    pg.keyboard.press('Enter')
    attendre(fr, "document.querySelector('#rp-thr .thr-fold').getAttribute('aria-expanded') === 'true'", "le cartouche des menaces déplié (aria-expanded)", lu="document.querySelector('#rp-thr .thr-fold').getAttribute('aria-expanded')")
    f = fr.evaluate(FOLD)
    assert f['exp'] == 'true' and f['text'] == '‹' and f['focus'] is True and len(f['steps']) == 2, f
    attendre_element_stable(fr, '#rp-thr')       # la remise en page d'Entrée rejoue un mouvement de souris : entre l'appui et le relâchement d'Espace, il ôterait le clic
    pg.keyboard.press('Space')
    attendre(fr, "document.querySelector('#rp-thr .thr-fold').getAttribute('aria-expanded') === 'false'", "le cartouche des menaces replié (aria-expanded)", lu="document.querySelector('#rp-thr .thr-fold').getAttribute('aria-expanded')")
    f = fr.evaluate(FOLD)
    assert f['exp'] == 'false' and f['text'] == '±' and f['focus'] is True and f['steps'] == [], f
    # le clic de la souris
    fr.evaluate("document.querySelector('#rp-thr .thr-fold').click()")
    assert fr.evaluate(FOLD)['exp'] == 'true'
    # le geste d'état n'a rien écrit : le stockage de la page et celui de l'outil sont ceux d'avant (ni DISP, ni fichier de travail)
    assert fr.evaluate(STORE) == ls0 and pg.evaluate(STORE) == ss0
    assert fr.evaluate("JSON.stringify(DISP)") == disp0
    # « − » et « + » font ce qu'ils font : la hauteur monte d'un cran
    fr.evaluate("document.querySelector('#rp-thr .thr-b[data-d=\"1\"]').click()")
    assert fr.evaluate("[DISP.thrStep, document.getElementById('thr-v').textContent]") == [3, '60 m sol']
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_fold_button_says_it_in_english_and_a_recalculation_keeps_the_state(browser):
    pg, fr = open_rp(browser, w=360, h=780)
    setup(fr, [sym(0, 'sa-8')])
    fr.evaluate("setLang('en')")
    settle(pg)
    f = fr.evaluate(FOLD)
    assert f['label'] == 'Set the height' and f['text'] == '±' and f['title'] == 'THREATS' and f['v'] == '30 m AGL', f
    fr.evaluate("document.querySelector('#rp-thr .thr-fold').click()")
    f = fr.evaluate(FOLD)
    assert f['label'] == 'Fold' and f['text'] == '‹' and f['exp'] == 'true' and [s[0] for s in f['steps']] == ['−', '+'], f
    assert fr.evaluate("[...document.querySelectorAll('#rp-thr .thr-b')].map(e => e.getAttribute('aria-label'))") == ['Lower', 'Higher']
    # la langue, les unités, l'état du relief, la hauteur maximale : le cartouche est refait, l'état courant reste
    fr.evaluate("setLang('fr')")
    settle(pg)
    f = fr.evaluate(FOLD)
    assert f['exp'] == 'true' and f['label'] == 'Replier' and f['text'] == '‹' and len(f['steps']) == 2 and f['v'] == '30 m sol', f
    fr.evaluate("S.units.altitude = 'ft'; renderAll();")
    settle(pg)
    f = fr.evaluate(FOLD)
    assert f['exp'] == 'true' and len(f['steps']) == 2 and f['v'].endswith('ft sol'), f
    fr.evaluate("S.units.altitude = 'm'; renderAll();")
    tick_relief(fr, pg)
    settle(pg)
    assert fr.evaluate(FOLD)['exp'] == 'true'
    assert fr.evaluate("document.querySelectorAll('#rp-thr .thr-fold').length") == 1
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_every_opening_of_the_route_planner_starts_folded(browser):
    pg, fr = open_rp(browser, w=360, h=780, shell=True)
    setup(fr, [sym(0, 'sa-8')])
    fr.evaluate("document.querySelector('#rp-thr .thr-fold').click()")
    assert fr.evaluate(FOLD)['exp'] == 'true'
    # le shell réaffiche l'outil : repliée
    quitter_rp(pg, 'dg')
    revenir_rp(pg, fr)
    f = fr.evaluate(FOLD)
    assert f['exp'] == 'false' and f['text'] == '±' and f['steps'] == [], f
    # le rechargement : repliée
    fr.evaluate("document.querySelector('#rp-thr .thr-fold').click()")
    assert fr.evaluate(FOLD)['exp'] == 'true'
    banc_stockage.reopen(pg, attendre_shell, outil='rp')                           # le théâtre de l'exemple, lu au stockage, est celui d'avant (la perte de stockage du banc est rattrapée)
    pg.evaluate("openModule('rp')")
    fr2 = attendre_rp(pg)
    assert fr2.evaluate("__RP.thr.open") is False                                   # en mémoire, à la création du cartouche : repliée
    if fr2.evaluate("S.theatre") != 'Syria':                                         # le théâtre de l'exemple n'est pas toujours déjà écrit au rechargement
        fr2.evaluate("(id) => { const s = document.getElementById('theatre'); s.value = id; s.dispatchEvent(new Event('change', { bubbles: true })); }", 'Syria')
        attendre_theatre(fr2, 'Syria')
        attendre_images(fr2, 2)
    setup(fr2, [sym(0, 'sa-8')])
    f = fr2.evaluate(FOLD)
    assert f['exp'] == 'false' and f['text'] == '±' and f['steps'] == [], f
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_without_the_tint_the_pill_has_no_button_and_nothing_changes(browser):
    pg, fr = open_rp(browser, w=360, h=780, doc=False)
    setup(fr, [sym(0, 'sa-8')], wait=False)
    attendre(fr, "__RP.thr.state === 'err' && __RP.thr.jobs.size === 0", "les menaces en erreur faute de relief (state 'err', aucun calcul en cours)", lu='[__RP.thr.state, __RP.thr.jobs.size]')
    attendre_images(fr, 2)
    r = fr.evaluate("""() => { const b = document.getElementById('rp-thr'); return { state: __RP.thr.state, pill: b.classList.contains('thr-pill'), shut: b.classList.contains('thr-shut'), hidden: b.hidden,
      fold: !!b.querySelector('.thr-fold'), btn: b.querySelectorAll('button').length, src: b.querySelector('.thr-src').textContent, h: b.getBoundingClientRect().height }; }""")
    assert r['state'] == 'err' and r['pill'] is True and r['shut'] is False and r['hidden'] is False and r['fold'] is False and r['btn'] == 0 and r['h'] == 44 and r['src'], r
    g = gap(fr)
    assert gap_ok(g) and g['over'] == 0, g
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_fold_glyphs_have_a_contrast_of_4_5_on_the_pill_in_the_four_themes(browser):
    pg, fr = open_rp(browser, w=360, h=780)
    setup(fr, [sym(0, 'sa-8')])
    js = """(th) => { document.body.setAttribute('data-theme', th);
      const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
      const num = s => s.match(/[\\d.]+/g).map(Number), b = document.getElementById('rp-thr'), f = b.querySelector('.thr-fold');
      const bg = num(getComputedStyle(b).backgroundColor), a = bg.length > 3 ? bg[3] : 1, fg = num(getComputedStyle(f).color);
      const out = {};
      [[255, 255, 255], [240, 232, 214], [0, 0, 0]].forEach(m => { const c = [0, 1, 2].map(i => a * bg[i] + (1 - a) * m[i]), l1 = lum(fg), l2 = lum(c); out[m.join(',')] = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); });
      return out; }"""
    for th in ('cw-nato', 'cw-soviet', 'modern-east', 'modern-nato'):
        for state in (False, True):
            fr.evaluate("(o) => { const f = document.querySelector('#rp-thr .thr-fold'); if ((f.getAttribute('aria-expanded') === 'true') !== o) f.click(); }", state)
            c = fr.evaluate(js, th)
            assert min(c.values()) >= 4.5, (th, state, c)
    assert pg.errs == []
    pg.context.close()


# ---------- règle 4 : la carte en grand garde son centre ----------
VIEW = "() => { const m = __RP.map, c = m.getCenter(), s = m.getSize(); return { lat: c.lat, lng: c.lng, z: m.getZoom(), w: s.x, h: s.y }; }"
DRIFT = """([a, b]) => { const m = __RP.map; return m.project(L.latLng(a.lat, a.lng), a.z).distanceTo(m.project(L.latLng(b.lat, b.lng), a.z)); }"""


def aim(fr, pg):
    viser(fr, 34.2, 36.0, 9)


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_the_big_map_keeps_its_centre_and_zoom_in_and_out_for_the_export_and_the_drawing(browser, w, h):
    pg, fr = open_rp(browser, w=w, h=h)
    setup(fr, [sym(0, 'sa-8')])
    aim(fr, pg)
    v0 = fr.evaluate(VIEW)
    for kind in ('export', 'draw'):
        if kind == 'export':
            cadre_export(fr, True)
        else:
            poser_mode(fr, 'draw')
        vin = fr.evaluate(VIEW)
        assert vin['h'] > v0['h'] + 20, (kind, v0, vin)                      # la carte a bien pris de la hauteur
        assert vin['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, vin]) <= 1, (kind, 'entrée', v0, vin, fr.evaluate(DRIFT, [v0, vin]))
        if kind == 'export':
            cadre_export(fr, False)
        else:
            poser_mode(fr, 'read')
        vout = fr.evaluate(VIEW)
        assert abs(vout['h'] - v0['h']) <= 1
        assert vout['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, vout]) <= 1, (kind, 'sortie', v0, vout, fr.evaluate(DRIFT, [v0, vout]))
    # l'export puis le dessin l'un dans l'autre : le centre reste
    poser_mode(fr, 'draw')
    cadre_export(fr, True)
    assert fr.evaluate(DRIFT, [v0, fr.evaluate(VIEW)]) <= 1
    cadre_export(fr, False)
    poser_mode(fr, 'read')
    vend = fr.evaluate(VIEW)
    assert vend['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, vend]) <= 1 and abs(vend['h'] - v0['h']) <= 1
    # le cadre d'export se calcule comme à la base, sur la vue recentrée : au plus grand qui tient, centré dans la place au-dessus de la barre
    cadre_export(fr, True)
    e = fr.evaluate("() => ({ r: EXP.rect, W: document.getElementById('map').clientWidth })")
    assert e['r'] and abs(e['r']['x'] - round((e['W'] - e['r']['w']) / 2)) <= 1
    fr.evaluate("expClose()")
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_dragging_the_handle_keeps_the_top_left_corner_as_before(browser):
    pg, fr = open_rp(browser, w=720, h=900)       # la poignée n'existe qu'à partir de 720 px
    setup(fr, [sym(0, 'sa-8')])
    aim(fr, pg)
    tl0 = fr.evaluate("(() => { const p = __RP.map.containerPointToLatLng([0, 0]); return [p.lat, p.lng]; })()")
    v0 = fr.evaluate(VIEW)
    off = pg.evaluate("(() => { const f = document.getElementById('iframe-rp').getBoundingClientRect(); return [f.left, f.top]; })()")
    c = fr.evaluate("(() => { const r = document.getElementById('rp-split').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    x, y = off[0] + c[0], off[1] + c[1]
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(x, y + 30, steps=4)
    pg.mouse.move(x, y + 60, steps=4)
    pg.mouse.up()
    attendre_mise_en_page(fr)       # la poignée lâchée, la carte a pris sa hauteur et sa vue est stable
    v1 = fr.evaluate(VIEW)
    assert v1['h'] > v0['h'] + 20, (v0, v1)
    pt = fr.evaluate("(tl) => { const p = __RP.map.latLngToContainerPoint(L.latLng(tl[0], tl[1])); return [p.x, p.y]; }", tl0)
    assert abs(pt[0]) <= 1 and abs(pt[1]) <= 1, pt                                    # le coin haut gauche est resté en place
    assert fr.evaluate(DRIFT, [v0, v1]) > 20                                          # le centre, lui, a glissé : c'est le comportement de la base
    assert pg.errs == []
    pg.context.close()


# ---------- le texte et le numéro ----------
def test_the_field_manual_says_it():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    rp = fm[fm.index('<section id="page-rp"'):fm.index('<!-- /page-rp -->')]
    assert 'quand la carte est basse ou étroite (au téléphone, par exemple), c’est une pastille repliée, en bas à droite au-dessus du «\u202fi\u202f» des crédits de la carte\u202f: <strong>±</strong> y montre <strong>−</strong> et <strong>+</strong>.' in rp
    assert "when the map is short or narrow (on a phone, for instance) it is a folded pill at the bottom right, above the map credits’ “i”: <strong>±</strong> shows <strong>−</strong> and <strong>+</strong>." in rp
    assert 'une pastille avec <strong>−</strong>' not in rp and 'it is a pill with' not in rp
    rpd = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
    for k in ('thr.set', 'thr.fold'):
        assert rpd.count("    '%s': '" % k) == 2, k
    css = rpd[rpd.index('#rp-thr.thr-pill {'):]
    assert css.index('#rp-thr[hidden] { display: none; }') > css.index('#rp-thr.thr-pill {') and '!important' not in css[css.index('#rp-thr[hidden]'):css.index('#rp-thr[hidden]') + 60]


# ---------- règle 2 (décision) : calée à droite, rien ne recouvre aucun contrôle de la carte ----------
NEAR = """() => { const q = s => document.querySelector(s), b = q('#rp-thr').getBoundingClientRect(), m = q('#map').getBoundingClientRect();
  const hit = (x, y) => x.left < y.right && y.left < x.right && x.top < y.bottom && y.top < x.bottom;
  const els = Array.from(document.querySelectorAll('#map .leaflet-control, #map .rp-search-btn, #map #tapmode, #map .rl-bar, #map [role=status], #map [role=alert]')).filter(e => !e.contains(q('#rp-thr')) && e.getBoundingClientRect().width > 0);
  const d = els.map(e => { const r = e.getBoundingClientRect(); return { over: hit(r, b), dy: Math.max(r.top - b.bottom, b.top - r.bottom), dx: Math.max(r.left - b.right, b.left - r.right), cls: String(e.className).slice(0, 30) }; });
  return { right: Math.round((m.right - b.right) * 10) / 10, over: d.filter(x => x.over).map(x => x.cls), near: d.filter(x => !x.over).sort((x, y) => Math.max(x.dx, x.dy) - Math.max(y.dx, y.dy))[0] || null }; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (360, 640), (360, 780), (412, 732), (740, 360), (600, 268)])       # 600 x 268 : la carte de 140 px qu'avait la fenêtre de 600 x 360
def test_the_pill_sits_at_the_right_and_covers_no_map_control_folded_or_unfolded(browser, w, h):
    pg, fr = open_rp(browser, w=w, h=h)
    setup(fr, [sym(0, 'sa-8')])
    for lang in ('fr', 'en'):
        fr.evaluate("(l) => setLang(l)", lang)
        for open_ in (False, True):
            fr.evaluate("(o) => { const f = document.querySelector('#rp-thr .thr-fold'); if ((f.getAttribute('aria-expanded') === 'true') !== o) f.click(); }", open_)
            settle(pg)
            n = fr.evaluate(NEAR)
            g = gap(fr)
            line = (w, h) == (600, 268)       # carte basse : la pastille est sur la ligne du « i », à 8 px à sa gauche (le « i » à 10 px du bord, 28 px de large : 46 px du bord)
            assert fr.evaluate(BOX)['pill'] is True and abs(n['right'] - (46 if line else 8)) <= 1 and n['over'] == [] and g['inside'] is True and gap_ok(g, line=line), (w, h, lang, open_, n, g)
    assert pg.errs == []
    pg.context.close()


# ---------- règle 4 : le centre pris quand la carte a une taille ----------
@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_the_big_map_keeps_its_centre_when_the_tool_is_left_and_come_back_to_during_the_drawing(browser, w, h):
    pg, fr = open_rp(browser, w=w, h=h, shell=True)
    setup(fr, [sym(0, 'sa-8')])
    aim(fr, pg)
    v0 = fr.evaluate(VIEW)
    poser_mode(fr, 'draw')
    quitter_rp(pg, 'dg')
    revenir_rp(pg, fr)
    v1 = fr.evaluate(VIEW)
    assert fr.evaluate("tapMode") == 'read' and v1['z'] == v0['z'] and abs(v1['h'] - v0['h']) <= 1 and fr.evaluate(DRIFT, [v0, v1]) <= 1, (v0, v1, fr.evaluate(DRIFT, [v0, v1]))
    # l'export : le cadre RESTE ouvert quand le shell cache puis réaffiche le RP (mesuré) ; la carte reste en grand, le centre aussi ; la fermeture rend la hauteur
    cadre_export(fr, True)
    quitter_rp(pg, 'dg')
    assert fr.evaluate("EXP.on") is True
    revenir_rp(pg, fr)
    assert fr.evaluate("EXP.on") is True and fr.evaluate("document.body.classList.contains('rp-mapfull-exp')")
    vo = fr.evaluate(VIEW)
    assert vo['h'] > v0['h'] + 20 and vo['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, vo]) <= 1, (v0, vo)
    cadre_export(fr, False)
    v2 = fr.evaluate(VIEW)
    assert abs(v2['h'] - v0['h']) <= 1 and v2['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, v2]) <= 1, (v0, v2)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_above_1100_px_the_big_map_calls_no_move_at_all(browser):
    pg, fr = open_rp(browser, w=1280, h=800)
    setup(fr, [sym(0, 'sa-8')])
    aim(fr, pg)
    fr.evaluate("window.__ev = {}; ['movestart', 'moveend'].forEach(n => __RP.map.on(n, () => { __ev[n] = (__ev[n] || 0) + 1; }))")
    for a, b in ((lambda: cadre_export(fr, True), lambda: cadre_export(fr, False)), (lambda: poser_mode(fr, 'draw'), lambda: poser_mode(fr, 'read'))):
        a()
        b()
    assert fr.evaluate("window.__ev") == {}
    assert pg.errs == []
    pg.context.close()


# ---------- règle 4 : la vue pendant que l'outil est caché ----------
def _hidden_path(browser, w, h, kind, ecoute=False):
    pg, fr = (open_rp_qui_ecoute if ecoute else open_rp)(browser, w=w, h=h, shell=True)
    setup(fr, [sym(0, 'sa-8')])
    aim(fr, pg)
    v0 = fr.evaluate(VIEW)
    if kind.startswith('exp'):
        cadre_export(fr, True)
    else:
        poser_mode(fr, 'draw')
    if kind.endswith('pan'):
        fr.evaluate("__RP.map.panBy([0, 100], { animate: false })")
        attendre_mise_en_page(fr)
    vin = fr.evaluate(VIEW)
    quitter_rp(pg, 'dg')
    return pg, fr, v0, vin


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_drawing_then_another_tool_changes_the_theatre_then_back_the_map_frames_the_new_theatre(browser, w, h):
    pg, fr, v0, vin = _hidden_path(browser, w, h, 'draw', ecoute=True)         # l'autre outil écrit le théâtre : le cadre doit entendre les évènements storage
    pg.evaluate("localStorage.setItem('mp_theatre_v1', JSON.stringify({ theatre: 'Caucasus' }))")
    attendre_theatre(fr, 'Caucasus', polling=100)             # l'évènement storage est traité dans l'outil caché (un cadre caché ne reçoit pas d'images de rendu : lecture toutes les 100 ms)
    revenir_rp(pg, fr)
    attendre_theatre(fr, 'Caucasus')
    attendre_vue_stable(fr)                                   # le nouveau théâtre est cadré : le centre et le zoom ne bougent plus
    r = fr.evaluate("() => { const c = __RP.map.getCenter(), t = theatreOf('Caucasus'); return { th: S.theatre, tap: tapMode, z: __RP.map.getZoom(), tz: t.z, dist: __RP.map.project(c, t.z).distanceTo(__RP.map.project(L.latLng(t.c[0], t.c[1]), t.z)) }; }")
    assert r['th'] == 'Caucasus' and r['tap'] == 'read' and r['z'] == r['tz'] and r['dist'] <= 1, r        # le cadrage du nouveau théâtre, comme à la base
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_drawing_then_another_tool_writes_the_route_then_back_the_view_is_the_one_the_base_gives(browser, w, h):
    pg, fr, v0, vin = _hidden_path(browser, w, h, 'draw', ecoute=True)         # l'autre outil écrit la route : le cadre doit entendre les évènements storage
    pg.evaluate("(() => { const s = JSON.parse(localStorage.getItem('route_state_v1')); (s.points || []).forEach(p => { p.lat += 1.0; p.lon += 1.5; }); localStorage.setItem('route_state_v1', JSON.stringify(s)); })()")
    attendre(fr, "JSON.stringify(S.points.map(p => [p.lat, p.lon])) === JSON.stringify((JSON.parse(localStorage.getItem('route_state_v1')).points || []).map(p => [p.lat, p.lon]))",
             "la route relue dans l'outil caché (les points de S sont ceux du stockage)", lu='[S.points.map(p => [p.lat, p.lon]), JSON.parse(localStorage.getItem("route_state_v1")).points.map(p => [p.lat, p.lon])]', polling=100)
    revenir_rp(pg, fr)
    v1 = fr.evaluate(VIEW)
    # le banc joue ce chemin (rpReloadSoon) : à la base la vue n'est pas recadrée sur la route, elle reste celle d'avant le dessin ; la livraison donne la même
    assert fr.evaluate("tapMode") == 'read' and v1['z'] == v0['z'] and fr.evaluate(DRIFT, [v0, v1]) <= 1, (v0, v1)
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_drawing_moved_by_100px_then_another_tool_then_back_the_last_seen_view_is_kept(browser, w, h):
    pg, fr, v0, vin = _hidden_path(browser, w, h, 'drawpan')
    assert fr.evaluate(DRIFT, [v0, vin]) > 50
    revenir_rp(pg, fr)
    v1 = fr.evaluate(VIEW)
    assert fr.evaluate("tapMode") == 'read' and v1['z'] == v0['z'] and abs(v1['h'] - v0['h']) <= 1 and fr.evaluate(DRIFT, [vin, v1]) <= 1, (vin, v1, fr.evaluate(DRIFT, [vin, v1]))
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (915, 412)])
def test_export_moved_by_100px_then_another_tool_then_back_and_closed_the_last_seen_view_is_kept(browser, w, h):
    pg, fr, v0, vin = _hidden_path(browser, w, h, 'exppan')
    assert fr.evaluate(DRIFT, [v0, vin]) > 50
    revenir_rp(pg, fr)
    assert fr.evaluate("EXP.on") is True
    v1 = fr.evaluate(VIEW)
    assert fr.evaluate(DRIFT, [vin, v1]) <= 1, (vin, v1)
    cadre_export(fr, False)
    v2 = fr.evaluate(VIEW)
    assert abs(v2['h'] - v0['h']) <= 1 and v2['z'] == v0['z'] and fr.evaluate(DRIFT, [vin, v2]) <= 1, (vin, v2)
    assert pg.errs == []
    pg.context.close()


# ---------- le Profil du sol ouvert : cachée si la carte est plus basse qu'elle, entière en haut de la carte sinon ----------
OPEN_MEASURE = """() => { const q = s => document.querySelector(s), b = q('#rp-thr'), r = b.getBoundingClientRect(), m = q('#map').getBoundingClientRect(), a = q('.rp-info').getBoundingClientRect();
  const hit = (x, y) => x.left < y.right && y.left < x.right && x.top < y.bottom && y.top < x.bottom;
  const ctl = Array.from(document.querySelectorAll('#map .leaflet-control, #map .rp-search-btn, #map #tapmode, #map .rl-bar, #map [role=status], #map [role=alert]')).filter(e => !e.contains(b) && !e.closest('.leaflet-control-attribution'))
    .filter(e => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0).filter(e => hit(e.getBoundingClientRect(), r)).map(e => String(e.className).slice(0, 30));
  const tb = q('.toolbar'), tbr = tb ? tb.getBoundingClientRect() : null;
  const at = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && b.contains(e); };
  const bh = Array.from(b.querySelectorAll('.thr-b, .thr-fold')).filter(e => getComputedStyle(e).display !== 'none').map(e => [e.textContent, e.getBoundingClientRect().height]);
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + 1);
  return { pill: b.classList.contains('thr-pill'), vis: getComputedStyle(b).visibility, low: b.classList.contains('thr-low'), maph: m.height, rect: [r.left, r.top, r.width, r.height], inside: r.top >= m.top - 0.5 && r.bottom <= m.bottom + 0.5, gap: a.top - r.bottom,
    over: ctl, overTb: !!tbr && hit(tbr, r), hitTop: at(r.left + r.width / 2, r.top + 1), hitCentre: at(r.left + r.width / 2, r.top + r.height / 2), seen: top ? (top.id || String(top.className)).slice(0, 24) : null, bh: bh,
    tap: (() => { const t = q('#tapmode'), x = t && t.getBoundingClientRect(); return x && x.width > 0 ? x.bottom : null; })(), zones: document.querySelectorAll('#map path.leaflet-interactive, #map canvas, #map .leaflet-tile-pane img').length, zoneLayer: !!(__RP.thr.zone), up: b.classList.contains('thr-up'),
    btnLow: Array.from(b.querySelectorAll('.thr-b, .thr-fold')).filter(e => getComputedStyle(e).display !== 'none').map(e => { const q2 = e.getBoundingClientRect(); return [4, 8, 12].map(d => { const t2 = document.elementFromPoint(q2.left + q2.width / 2, q2.bottom - d); return !!t2 && b.contains(t2); }); }) }; }"""
THR_ITEMS = [sym(0, 'sa-6', name='S6')]


def unfold(fr, pg, on):
    fr.evaluate("(o) => { const f = document.querySelector('#rp-thr .thr-fold'); if ((f.getAttribute('aria-expanded') === 'true') !== o) f.click(); }", on)
    settle(pg, 4)


@needs_pw
@pytest.mark.parametrize('touch', [True, False])
@pytest.mark.parametrize('w,h', [(915, 412), (844, 390), (740, 360)])
def test_with_the_ground_profile_open_the_pill_hides_on_a_low_map_and_comes_back_with_the_profile_closed(browser, w, h, touch):
    pg, fr = start(browser, w, h, touch=touch, items=THR_ITEMS)
    settle(pg, 4)
    for fold_open in (False, True):
        unfold(fr, pg, fold_open)
        m = fr.evaluate(OPEN_MEASURE)
        assert m['pill'] is True and m['low'] is True and m['vis'] == 'hidden' and m['hitCentre'] is False and m['hitTop'] is False, (w, h, touch, fold_open, m)
        assert fr.evaluate("document.querySelector('#rp-thr .thr-fold').getAttribute('aria-expanded')") == ('true' if fold_open else 'false')        # le repli est gardé
        assert m['zoneLayer'] is True and fr.evaluate("!!document.querySelector('#map .leaflet-threats-pane canvas')"), (w, h, m)             # la zone reste dessinée : le dessin des menaces lui-même
    unfold(fr, pg, False)
    tick(fr, pg, on=False)                       # le profil se ferme : la carte reprend sa hauteur, la pastille revient
    settle(pg, 5)
    for fold_open in (False, True):
        unfold(fr, pg, fold_open)
        m = fr.evaluate(OPEN_MEASURE)
        assert m['pill'] is True and m['low'] is False and m['vis'] == 'visible' and gap_ok(m, line=touch) and m['inside'] is True and m['over'] == [] and m['overTb'] is False and m['hitCentre'] is True, (w, h, touch, fold_open, m)
    unfold(fr, pg, False)
    tick(fr, pg, on=True)                        # et se cache de nouveau à la réouverture
    settle(pg, 5)
    m = fr.evaluate(OPEN_MEASURE)
    assert m['low'] is True and m['vis'] == 'hidden' and m['hitCentre'] is False, (w, h, touch, m)
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('touch', [True, False])
def test_with_the_ground_profile_open_at_780_the_pill_never_covers_the_mode_buttons(browser, touch):
    pg, fr = start(browser, 780, 582 + 26, touch=touch, items=THR_ITEMS)         # à la base : 582 px de haut. La ligne d'état de la sauvegarde (26 px sous la barre ; l'exemple chargé n'est pas sauvegardé) prend de la place à la carte : la fenêtre en a 26 de plus, la carte reste au moins aussi haute qu'à la base (116 px au doigt contre 109)
    settle(pg, 4)
    assert fr.evaluate("() => Math.round(document.getElementById('app').getBoundingClientRect().top)") == 86
    for fold_open in (False, True):
        unfold(fr, pg, fold_open)
        m = fr.evaluate(OPEN_MEASURE)
        assert m['pill'] is True and m['low'] is False and m['vis'] == 'visible' and m['rect'][3] == 44 and m['inside'] is True, (touch, fold_open, m)
        assert m['over'] == [] and m['overTb'] is False and m['hitTop'] is True and m['hitCentre'] is True, (touch, fold_open, m)       # ni #tapmode, ni un autre contrôle (hors crédits), ni la barre
        assert m['bh'] and all(abs(x[1] - 44) <= 0.5 for x in m['bh']), (touch, fold_open, m)
        assert [x[0] for x in m['bh']] == (['−', '+', '‹'] if fold_open else ['±']), (touch, fold_open, m)
        assert abs(m['gap'] + 28) <= 1.5 and m['up'] is False, (touch, fold_open, m)       # la place manque entre le « i » et les boutons de mode : sur la ligne du « i », son bas aligné sur le sien, sans la classe
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_with_the_ground_profile_open_on_a_large_screen_nothing_changes(browser):
    pg, fr = start(browser, 1280, 800, touch=False, items=THR_ITEMS)
    settle(pg, 4)
    m = fr.evaluate(OPEN_MEASURE)
    assert m['low'] is False and m['vis'] == 'visible' and m['inside'] is True and m['over'] == [], m
    if m['pill']:
        assert gap_ok(m), m
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_hidden_pill_leaves_no_thr_low_on_the_wide_box_when_the_window_grows(browser):
    pg, fr = start(browser, 915, 412, touch=True, items=THR_ITEMS)
    settle(pg, 4)
    m = fr.evaluate(OPEN_MEASURE)
    assert m['pill'] is True and m['low'] is True and m['vis'] == 'hidden', m
    pg.set_viewport_size({'width': 1280, 'height': 800})
    settle(pg, 6)
    m = fr.evaluate(OPEN_MEASURE)
    assert m['pill'] is False and m['low'] is False and m['up'] is False and m['vis'] == 'visible', m
    assert pg.errs == []
    pg.context.close()
