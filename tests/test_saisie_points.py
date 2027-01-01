"""La position d'un point saisie sur sa ligne (Route Planner), et le bloc commun point_entry_block.py (Route Planner et Datacard Generator).
Sans navigateur (node, sur GEO_BLOCK et READNUM_BLOCK du Route Planner, projection_block.build_block() et point_entry_block.build_block()) : peLegPos (cap vrai sans grille, Distance, déclinaison, valeurs refusées,
sans branche actuelle) et peDistText. Au navigateur (le shell construit, chromium, aucun réseau ; un seul lancement, une fenêtre à la fois) : à 1 280 × 860 en français, la route d'exemple (un bloc par point,
l'en-tête des colonnes en tête de chaque bloc, plus de boîte « Ajouter »), les coordonnées, le Cap et la Dist. tapés, « + Point » et « + Réf. », les phrases d'aide ; à 390 × 844 au doigt en anglais, la disposition
de la ligne Position. Les contrôles passent par le DOM, jamais par une capture."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_fenetre  # noqa: E402
from build_route_planner import GEO_BLOCK, READNUM_BLOCK  # noqa: E402
from point_entry_block import build_block as pe_block  # noqa: E402
from projection_block import build_block as projection_block  # noqa: E402
from test_route_heures import browser, needs_pw, open_rp, shell  # noqa: E402,F401

needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
NO_GRID = 'MarianaIslandsWWII'                       # un théâtre sans projection : le cap vrai est celui du grand cercle
HELP_ROUTE_FR = 'Touchez la carte pour ajouter un point, ou « + Point » puis tapez sa position\u202f; glissez un point pour le déplacer, sauf en mode Lire\u202f; le « + » d\'une branche insère un point.'
HELP_REFS_FR = 'Choisissez « Réf. » en haut de la carte, puis touchez la carte, ou « + Réf. » puis tapez sa position\u202f; glissez une référence pour la déplacer.'


# ---------------------------------------------------------------------------------------------------- le bloc, sans navigateur
def node(js):
    """Exécute `js` (les blocs chargés) sous node ; rend ce que `out` a reçu, en JSON."""
    prog = GEO_BLOCK + READNUM_BLOCK + projection_block() + pe_block() + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


A = {'lat': 13.48, 'lon': 144.8}


def leg(js_call):
    """Appelle peLegPos (`js_call` est la liste de ses arguments après le théâtre et la base) ; rend le point, le cap et la distance qu'il a avec A, ou None."""
    return node("const a = %s; const p = peLegPos(%r, a, %s); out(p ? { p: p, c: legCalc(a, p) } : null);" % (json.dumps(A), NO_GRID, js_call))


@needs_node
def test_peLegPos_course_and_distance_without_a_grid():
    r = leg("{ brg: 10, km: 30 }, 'course', '045', '', null, false")                        # un Cap garde la distance actuelle
    assert r and abs(r['c']['brg'] - 45) < 1e-6 and abs(r['c']['km'] - 30) < 1e-6
    r = leg("{ brg: 90, km: 12 }, 'distance', '', '45', null, false")                       # une Dist. garde le cap actuel
    assert r and abs(r['c']['brg'] - 90) < 1e-6 and abs(r['c']['km'] - 45) < 1e-6
    r = leg("{ brg: 90, km: 12 }, 'distance', '', '10', null, true")                        # en NM : × 1,852
    assert r and abs(r['c']['brg'] - 90) < 1e-6 and abs(r['c']['km'] - 18.52) < 1e-6
    r = leg("{ brg: 90, km: 12 }, 'distance', '', '4,5', null, false")                      # la virgule décimale
    assert r and abs(r['c']['km'] - 4.5) < 1e-6
    r = leg("{ brg: 10, km: 30 }, 'course', '003', '', -5, false")                          # le cap saisi est magnétique : la déclinaison de −5° donne un cap grille de 358
    assert r and abs(r['c']['brg'] - 358) < 1e-6 and abs(r['c']['km'] - 30) < 1e-6
    r = leg("{ brg: 10, km: 30 }, 'course', '358', '', 5, false")                           # +5° : 363 % 360 = 3
    assert r and abs(r['c']['brg'] - 3) < 1e-6
    for bad in ("'course', '361', ''", "'course', 'abc', ''", "'course', '', ''", "'distance', '', '0'", "'distance', '', ''", "'distance', '', 'x'"):
        assert leg("{ brg: 10, km: 30 }, %s, null, false" % bad) is None, bad                  # hors bornes ou illisible
    # sans branche actuelle : un Cap sans distance ne fait rien, un Cap et une distance posent le point, une Dist. avec un cap lisible aussi
    assert leg("null, 'course', '045', '', null, false") is None
    r = leg("null, 'course', '045', '30', null, false")
    assert r and abs(r['c']['brg'] - 45) < 1e-6 and abs(r['c']['km'] - 30) < 1e-6
    r = leg("null, 'distance', '045', '30', null, false")
    assert r and abs(r['c']['brg'] - 45) < 1e-6 and abs(r['c']['km'] - 30) < 1e-6
    assert leg("null, 'distance', '', '30', null, false") is None


@needs_node
def test_peLegPos_follows_the_grid_of_a_theatre_with_a_projection():
    out = node("const a = { lat: 35.4, lon: 38.9 }; const p = peLegPos('Syria', a, { brg: 0, km: 50 }, 'course', '090', '', null, false); out({ g: gridBrg('Syria', a, p), km: legCalc(a, p).km });")
    assert abs(out['g'] - 90) < 1e-4 and abs(out['km'] - 50) < 1e-6                          # le cap saisi est le cap grille


@needs_node
def test_peDistText():
    assert node("out([peDistText(30.04, false, 'fr'), peDistText(30.04, false, 'en'), peDistText(154.4, false, 'fr'), peDistText(99.96, false, 'en'), peDistText(18.52, true, 'en'), peDistText(0, false, 'fr')]);") == \
        ['30,0', '30.0', '154', '100', '10.0', '0,0']


# ---------------------------------------------------------------------------------------------------- le navigateur, 1 280 × 860, français
NAV_LEGS = "() => [...document.querySelectorAll('#nav-body tr.leg')].map(r => [...r.querySelectorAll('td[colspan=\"2\"], td.r')].map(e => e.textContent))"
POS = "(a) => { const e = document.querySelector('%s .pt-pos[data-i=\"' + a[0] + '\"] [data-pk=\"' + a[1] + '\"]'); return e ? [e.value, e.disabled] : null; }"
REFUS = "(a) => { const e = document.querySelector(a), m = e.getAttribute('aria-describedby'); return [e.value, e.getAttribute('aria-invalid'), m ? document.getElementById(m).textContent : null]; }"
SPY = "() => { window.__t = []; const o = showToast; showToast = (m, op) => { window.__t.push([m, op && op.type]); return o(m, op); }; }"


def d3(s):
    import re
    m = re.search(r'(\d{3})\s*°', s)
    return m.group(1) if m else None


def type_in(fr, pg, sel, text):
    """Taper `text` dans le champ `sel` et le valider par Entrée (l'évènement change)."""
    el = fr.locator(sel)
    el.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text)
    pg.keyboard.press('Enter')


def pos_sel(kind, i, pk):
    return '%s .pt-pos[data-i="%d"] [data-pk="%s"]' % ('#pts' if kind == 'wp' else '#refs', i, pk)


@needs_pw
def test_position_line_of_every_point_and_reference_with_a_mouse(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    n = fr.evaluate("() => S.points.length")
    assert n == 6 and fr.evaluate("() => S.refs.length") == 3
    # 3. un bloc par point : l'en-tête, la rangée, la ligne Position, la ligne d'heure ; plus d'en-tête hors d'un bloc, plus de boîte « Ajouter »
    assert fr.evaluate("() => [...document.querySelectorAll('#pts > .pt-blk')].map(b => [...b.children].map(c => c.className.split(' ')[0]).join(','))") == ['pt-head,pt-row,pt-pos,pt-tm'] * 6
    assert fr.evaluate("() => [...document.querySelectorAll('#panel > .ed-section[data-section=\"route\"] .pt-head, #panel > .ed-section[data-section=\"refs\"] .pt-head')].filter(h => !h.closest('.pt-blk, .ref-blk')).length") == 0
    assert fr.evaluate("() => [!!document.getElementById('add-block'), document.querySelectorAll('[data-addmode]').length, !!document.getElementById('add-coord-in'), !!document.getElementById('alt-unit'), !!document.getElementById('spd-unit'), !!document.getElementById('ref-head'), !!document.getElementById('alt-unit2')]") == [False, 0, False, False, False, False, False]
    assert fr.evaluate("() => { const p = document.getElementById('pts').nextElementSibling; return [p.classList.contains('pts-add'), p.firstElementChild.id, p.children.length, document.getElementById('refs').nextElementSibling.matches('.pts-add > #btn-add-ref')]; }")[:3] == [True, 'btn-add-wp', 1]
    assert fr.evaluate("() => document.querySelectorAll('#btn-add-ref').length + document.querySelectorAll('#btn-add-wp').length") == 2
    # 4. le point 0 : Cap et Dist. grisés ; le point 1 : ceux de la branche 1 du tableau de Navigation ; Coordonnées = toMGRS du point
    assert fr.evaluate(POS % '#pts', [0, 'cap']) == ['', True] and fr.evaluate(POS % '#pts', [0, 'dist']) == ['', True]
    legs = fr.evaluate(NAV_LEGS)
    for i in range(1, 6):
        cap, dist = fr.evaluate(POS % '#pts', [i, 'cap']), fr.evaluate(POS % '#pts', [i, 'dist'])
        assert cap[1] is False and dist[1] is False
        assert cap[0] == d3(legs[i - 1][0]) and legs[i - 1][1].startswith(dist[0] + ' '), (i, cap, dist, legs[i - 1])
        assert fr.evaluate(POS % '#pts', [i, 'coord'])[0] == fr.evaluate("(i) => toMGRS(S.points[i].lat, S.points[i].lon)", i)
    fr.evaluate(SPY)
    # 5. des coordonnées décimales au point 2, validées par Entrée : le point bouge, la route est écrite, le champ garde le focus et montre le MGRS
    type_in(fr, pg, pos_sel('wp', 2, 'coord'), '35.1, 33.2')
    attendre(fr, "S.points[2].lat === 35.1 && S.points[2].lon === 33.2", 'le point 2 à 35.1, 33.2', lu='[S.points[2].lat, S.points[2].lon]')
    st = fr.evaluate("() => JSON.parse(localStorage.getItem('route_state_v1')).points[2]")
    assert (st['lat'], st['lon']) == (35.1, 33.2)
    foc = fr.evaluate("(a) => { const e = document.activeElement; return [e.matches(a), e.value, toMGRS(35.1, 33.2), S.points[2].name]; }", pos_sel('wp', 2, 'coord'))
    assert foc[0] is True and foc[1] == foc[2]
    assert fr.evaluate("() => document.querySelector('#pts .pt-blk[data-i=\"2\"]').classList.contains('sel')") is True      # le point bouge comme au glisser : il est choisi
    # un MGRS tapé : le même point à 1 m près
    mg = fr.evaluate("() => toMGRS(35.2, 33.3)")
    type_in(fr, pg, pos_sel('wp', 2, 'coord'), mg)
    attendre(fr, "legCalc(S.points[2], { lat: 35.2, lon: 33.3 }).km < 0.0015", 'le point 2 au MGRS tapé, à 1 m près', lu='legCalc(S.points[2], { lat: 35.2, lon: 33.3 }).km')
    # un texte illisible : la saisie reste, le champ marqué, la raison sous la ligne, aucun toast, le point n'a pas bougé ; Échap rend la valeur
    before = fr.evaluate("() => [S.points[2].lat, S.points[2].lon]")
    shown = fr.evaluate(POS % '#pts', [2, 'coord'])[0]
    fr.evaluate("() => { window.__t = []; }")
    type_in(fr, pg, pos_sel('wp', 2, 'coord'), 'xyz')
    ex = fr.evaluate("() => toMGRS(S.points[2].lat, S.points[2].lon)")
    assert fr.evaluate(REFUS, pos_sel('wp', 2, 'coord')) == ['xyz', 'true', '⚠ Coordonnées non reconnues. Exemple : ' + ex]
    assert fr.evaluate("() => window.__t") == []
    pg.keyboard.press('Escape')
    assert fr.evaluate(REFUS, pos_sel('wp', 2, 'coord')) == [shown, None, None]
    assert fr.evaluate(POS % '#pts', [2, 'coord'])[0] == shown and fr.evaluate("() => [S.points[2].lat, S.points[2].lon]") == before
    # 6. un Cap au point 2 : la branche 2 lit 045 et garde sa distance d'avant ; puis une Dist. : 045 et 30,0 ; le point 3 n'a pas bougé
    d_before = fr.evaluate(NAV_LEGS)[1][1]
    p3 = fr.evaluate("() => [S.points[3].lat, S.points[3].lon]")
    type_in(fr, pg, pos_sel('wp', 2, 'cap'), '045')
    attendre(fr, "(() => { const c = document.querySelectorAll('#nav-body tr.leg')[1].querySelector('td[colspan=\"2\"]').textContent; return /045\\s*°/.test(c); })()", 'la branche 2 à 045')
    legs = fr.evaluate(NAV_LEGS)
    assert d3(legs[1][0]) == '045' and legs[1][1] == d_before
    assert fr.evaluate(POS % '#pts', [2, 'cap'])[0] == '045'
    type_in(fr, pg, pos_sel('wp', 2, 'dist'), '30')
    attendre(fr, "document.querySelectorAll('#nav-body tr.leg')[1].querySelector('td.r').textContent.startsWith('30,0')", 'la branche 2 à 30,0')
    legs = fr.evaluate(NAV_LEGS)
    assert d3(legs[1][0]) == '045' and legs[1][1].startswith('30,0')
    assert fr.evaluate(POS % '#pts', [2, 'dist'])[0] == '30,0' and fr.evaluate("() => [S.points[3].lat, S.points[3].lon]") == p3
    # la branche d'après (point 3) lit sa nouvelle ligne : ses Cap et Dist. ont suivi le point 2
    assert fr.evaluate(POS % '#pts', [3, 'cap'])[0] == d3(fr.evaluate(NAV_LEGS)[2][0])
    # un Cap illisible : la saisie reste, marquée ; Échap rend la valeur
    fr.evaluate("() => { window.__t = []; }")
    type_in(fr, pg, pos_sel('wp', 2, 'cap'), 'abc')
    assert fr.evaluate(REFUS, pos_sel('wp', 2, 'cap')) == ['abc', 'true', '⚠ Cap de 0 à 360.'] and fr.evaluate("() => window.__t") == []
    pg.keyboard.press('Escape')
    assert fr.evaluate(REFUS, pos_sel('wp', 2, 'cap')) == ['045', None, None]
    # 11. le focus dans le champ Dist. du point 2, un texte tapé sans change ; le point 2 déplacé par le code, les rangées rafraîchies : le champ garde le texte tapé, le reste suit
    fr.locator(pos_sel('wp', 2, 'dist')).click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type('99')
    fr.evaluate("() => { S.points[2].lat += 0.01; syncRows(); }")
    assert fr.evaluate(POS % '#pts', [2, 'dist'])[0] == '99'
    assert fr.evaluate(POS % '#pts', [2, 'coord'])[0] == fr.evaluate("() => toMGRS(S.points[2].lat, S.points[2].lon)")
    assert fr.evaluate(POS % '#pts', [3, 'cap'])[0] == fr.evaluate("() => legInfo(S.points[2], S.points[3]).cap")
    fr.evaluate("(a) => { const e = document.querySelector(a); e.value = peDistText(legInfo(S.points[1], S.points[2]).km, false, 'fr'); e.blur(); }", pos_sel('wp', 2, 'dist'))       # le texte tapé est rendu sans évènement change
    # 7. le point 1 choisi, « + Point » : un point au rang 2, à INSERT_AT de l'ancienne branche 1-2, le focus dans son champ Coordonnées, texte choisi
    a, b = fr.evaluate("() => [[S.points[1].lat, S.points[1].lon], [S.points[2].lat, S.points[2].lon]]")
    fr.locator('#pts .pt-blk[data-i="1"] .pt-num').click()
    attendre(fr, "sel === 1", 'le point 1 choisi', lu='sel')
    fr.locator('#btn-add-wp').click()
    attendre(fr, "S.points.length === 7", 'un point de plus', lu='S.points.length')
    q = fr.evaluate("() => [S.points[2].lat, S.points[2].lon]")
    assert q == pytest.approx([a[0] + (b[0] - a[0]) * 0.28, a[1] + (b[1] - a[1]) * 0.28], abs=2e-7)
    assert fr.evaluate("() => [S.points[3].lat, S.points[3].lon]") == b
    foc = fr.evaluate("(a) => { const e = document.activeElement; return [e.matches(a), e.selectionStart, e.selectionEnd, e.value.length]; }", pos_sel('wp', 2, 'coord'))
    assert foc[0] is True and foc[1] == 0 and foc[2] == foc[3] > 0
    # aucun point choisi : le point va à la fin, exactement aux coordonnées du dernier point (une branche nulle)
    fr.evaluate("() => { sel = -1; selR = -1; }")
    prev = fr.evaluate("() => [S.points[6].lat, S.points[6].lon]")
    fr.locator('#btn-add-wp').click()
    attendre(fr, "S.points.length === 8", 'un point de plus, à la fin', lu='S.points.length')
    assert fr.evaluate("() => [S.points[7].lat, S.points[7].lon]") == prev
    assert fr.evaluate("(a) => document.activeElement.matches(a)", pos_sel('wp', 7, 'coord')) is True
    # 12. « + Point » sans point choisi : le point neuf aux coordonnées du dernier (une branche nulle), Cap et Dist. vides
    fr.evaluate("() => { sel = -1; selR = -1; window.__t = []; }")
    fr.locator('#btn-add-wp').click()
    attendre(fr, "S.points.length === 9", 'un point de plus, au même endroit', lu='S.points.length')
    assert fr.evaluate("() => legCalc(S.points[7], S.points[8]).km") == 0
    f9 = fr.evaluate("() => ['cap', 'dist'].map(k => { const e = document.querySelector('#pts .pt-pos[data-i=\"8\"] [data-pk=\"' + k + '\"]'); return [e.value, e.disabled, e.placeholder]; })")
    assert f9 == [['', False, '\u2014'], ['', False, '\u2014']]
    p8 = fr.evaluate("() => [S.points[8].lat, S.points[8].lon]")
    type_in(fr, pg, pos_sel('wp', 8, 'cap'), '045')                                              # une seule valeur lisible : ni toast ni retour, le point ne bouge pas, 045 reste
    assert fr.evaluate("() => window.__t") == [] and fr.evaluate("() => [S.points[8].lat, S.points[8].lon]") == p8
    assert fr.evaluate(POS % '#pts', [8, 'cap']) == ['045', False]
    type_in(fr, pg, pos_sel('wp', 8, 'dist'), '30')
    attendre(fr, "document.querySelectorAll('#nav-body tr.leg')[7].querySelector('td.r').textContent.startsWith('30,0')", 'la branche 8 à 30,0')
    legs = fr.evaluate(NAV_LEGS)
    assert d3(legs[7][0]) == '045' and legs[7][1].startswith('30,0') and fr.evaluate("() => window.__t") == []
    shown6 = fr.evaluate(POS % '#pts', [6, 'cap'])[0]
    type_in(fr, pg, pos_sel('wp', 6, 'cap'), '400')                                              # un Cap hors bornes sur un autre point : la saisie reste, marquée ; Échap rend la valeur
    assert fr.evaluate(REFUS, pos_sel('wp', 6, 'cap')) == ['400', 'true', '⚠ Cap de 0 à 360.'] and fr.evaluate("() => window.__t") == []
    pg.keyboard.press('Escape')
    assert fr.evaluate(POS % '#pts', [6, 'cap'])[0] == shown6
    # 8. les références : un bloc par référence (en-tête, rangée, ligne Position), Cap et Dist. grisés ; des coordonnées tapées la déplacent
    fr.locator('#panel > .ed-section[data-section="refs"] .ed-head').click()
    attendre(fr, "document.querySelector('#panel > .ed-section[data-section=\"refs\"]').dataset.open === 'true'", 'la section des références ouverte')
    assert fr.evaluate("() => [...document.querySelectorAll('#refs > .ref-blk')].map(b => [...b.children].map(c => c.className.split(' ')[0]).join(','))") == ['pt-head,pt-row,pt-pos'] * 3
    assert all(fr.evaluate(POS % '#refs', [i, pk]) == ['', True] for i in range(3) for pk in ('cap', 'dist'))
    assert fr.evaluate(POS % '#refs', [1, 'coord'])[1] is False
    type_in(fr, pg, pos_sel('ref', 1, 'coord'), '35.3, 33.4')
    attendre(fr, "S.refs[1].lat === 35.3 && S.refs[1].lon === 33.4", 'la référence B à 35.3, 33.4', lu='[S.refs[1].lat, S.refs[1].lon]')
    assert fr.evaluate("() => [selR, sel]") == [1, -1]
    fr.locator('#btn-add-ref').click()
    attendre(fr, "S.refs.length === 4", 'une référence de plus', lu='S.refs.length')
    assert fr.evaluate("(a) => document.activeElement.matches(a)", pos_sel('ref', 3, 'coord')) is True
    # 13. une référence choisie : son bloc porte sel, un seul
    assert fr.evaluate("() => [...document.querySelectorAll('#refs .ref-blk.sel')].map(b => b.dataset.i)") == ['3']
    fr.locator('#refs .ref-blk[data-i="1"] .pt-num').click()
    attendre(fr, "selR === 1", 'la référence B choisie', lu='selR')
    assert fr.evaluate("() => [...document.querySelectorAll('#refs .ref-blk.sel')].map(b => b.dataset.i)") == ['1']
    # 9. les phrases d'aide, au caractère près
    assert fr.evaluate("() => [document.querySelector('[data-i18n=\"help.route\"]').textContent, document.querySelector('[data-i18n=\"help.refs\"]').textContent]") == [HELP_ROUTE_FR, HELP_REFS_FR]
    # 14. à 400 × 800 à la souris : le filet pointillé qui sépare deux points est sur l'en-tête du deuxième point, pas sur sa rangée
    pg.set_viewport_size({'width': 400, 'height': 800})
    attendre_fenetre(pg, 400, 800)
    d = fr.evaluate("() => [[...document.querySelectorAll('#pts > .pt-blk > .pt-head.pts')].map(h => getComputedStyle(h).borderTopStyle), [...document.querySelectorAll('#pts .pt-row.pts')].map(r => getComputedStyle(r).borderTopStyle)]")
    assert d[0][0] == 'none' and set(d[0][1:]) == {'dashed'} and set(d[1]) == {'none'}
    # 7 (suite). une route vidée, puis « + Point » : un point au centre de la carte, à 1 px près à l'écran
    fr.evaluate("() => { S.points.splice(0); sel = -1; selR = -1; afterEdit(true); }")
    attendre(fr, "S.points.length === 0 && document.querySelectorAll('#pts .pt-blk').length === 0", 'la route vidée', lu='S.points.length')
    fr.evaluate("() => document.getElementById('btn-add-wp').click()")
    attendre(fr, "S.points.length === 1", 'un point au centre de la carte', lu='S.points.length')
    px = fr.evaluate("() => { const m = __RP.map, q = m.latLngToContainerPoint([S.points[0].lat, S.points[0].lon]), s = m.getSize(); return [q.x - s.x / 2, q.y - s.y / 2]; }")
    assert abs(px[0]) <= 1 and abs(px[1]) <= 1, px
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- le navigateur, 390 × 844 au doigt, anglais
@needs_pw
def test_position_line_on_a_phone_in_english(browser):
    pg = shell(browser, 390, 844, touch=True, lang='en')
    fr = open_rp(pg)
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"route\"]').click()")       # au téléphone, l'outil s'ouvre sur Carte : les points sont dans l'onglet Route
    m = fr.evaluate("""() => { const rows = [...document.querySelectorAll('#pts .pt-pos')];
      return rows.map(r => { const q = s => r.querySelector(s), box = e => { const b = e.getBoundingClientRect(); return { l: b.left, t: b.top, w: b.width, h: b.height }; };
        const words = [...r.querySelectorAll('.pt-tm-w')].map(w => w.innerText), co = q('[data-pk="coord"]'), ca = q('[data-pk="cap"]'), di = q('[data-pk="dist"]'), n = q('.pt-tm-n');
        return { words: words, co: box(co), ca: box(ca), di: box(di), n: box(n), row: box(r), cut: [co, ca, di].map(e => e.scrollWidth > e.clientWidth), over: r.scrollWidth > r.clientWidth, rowOver: [...r.children].some(c => c.getBoundingClientRect().right > r.getBoundingClientRect().right + 0.5),
          h: [co, ca, di].map(e => e.getBoundingClientRect().height), fs: getComputedStyle(co).fontSize }; }); }""")
    assert len(m) == 6
    for r in m:
        assert r['words'] == ['Hdg', 'Dist.']                                              # les mots, sans capitales forcées (C26)
        assert r['co']['t'] < r['ca']['t'] - 5 and abs(r['ca']['t'] - r['di']['t']) <= 1    # les coordonnées sur une ligne, Cap et Dist. dessous, sur la même ligne
        assert abs(r['ca']['w'] - r['di']['w']) <= 1                                        # les deux champs de même largeur
        assert abs(r['n']['h'] - (r['ca']['t'] + r['ca']['h'] - r['co']['t'])) <= 1 and abs(r['n']['w'] - 44) <= .5       # la cellule vide sur les deux lignes, 44 px de large
        assert not any(r['cut']) and r['over'] is False and r['rowOver'] is False           # rien ne déborde, le MGRS n'est pas coupé dans son champ
        assert all(abs(h - 44) <= 1 for h in r['h']) and r['fs'] == '16px'                  # 44 px de haut et 16 px au doigt
    assert pg.errs == []
