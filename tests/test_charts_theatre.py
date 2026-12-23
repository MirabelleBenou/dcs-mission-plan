"""La rangée des théâtres de la fenêtre « + Charts… » du Briefing Generator (lot mp-charts-theatre) : quatorze boutons en tête du corps de la fenêtre, au dessin des catégories d'armes du Flight Configurator
(.tbm-cats / .tbm-cat) ; un clic montre les terrains d'un autre théâtre, le théâtre de la mission porte un point et la fenêtre s'ouvre toujours sur lui.
Joué sur le shell construit (chromium ; aucun réseau : sous l'adresse publique, le banc sert un index dcs-fiches-v1 par théâtre et ses pages). Les contrôles passent par le DOM, jamais par une capture."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from test_bg_charts import CONTRAST as _CONTRAST, PORT, PT, browser, close_contexts, open_bg, open_window, choose, needs_pw  # noqa: E402,F401

# CONTRAST du banc, qui lit en plus « color(srgb r g b / a) » : le texte d'un bouton choisi est un color-mix, que Chromium rend ainsi
CONTRAST = _CONTRAST.replace("const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;",
                             "const k = s.match(/color\\(srgb ([^)]+)\\)/); if (k) { const q = k[1].split('/'), v = q[0].trim().split(/\\s+/).map(x => Number(x) * 255); return [v[0], v[1], v[2], q.length > 1 ? Number(q[1]) : 1]; } const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;")
assert CONTRAST != _CONTRAST
THEATRES = ['Caucasus', 'GermanyCW', 'Syria', 'PersianGulf', 'Normandy', 'TheChannel', 'Nevada', 'MarianaIslands', 'MarianaIslandsWWII', 'Kola', 'SinaiMap', 'Iraq', 'Afghanistan', 'Falklands']
NAMES_FR = ['Caucase', 'Allemagne (guerre froide)', 'Syrie', 'Golfe Persique', 'Normandie', 'Manche', 'Nevada', 'Mariannes', 'Mariannes 1944', 'Kola', 'Sinaï', 'Irak', 'Afghanistan', 'Atlantique Sud']
NAMES_EN = ['Caucasus', 'Cold War Germany', 'Syria', 'Persian Gulf', 'Normandy', 'The Channel', 'Nevada', 'Mariana Islands', 'Mariana Islands WWII', 'Kola', 'Sinai', 'Iraq', 'Afghanistan', 'South Atlantic']
SYRIA = '{"theatre":"Syria"}'
INDEXES = {
    'Caucasus': {'Batumi': ['10-9', '10-9A']},
    'Syria': {'Ramat David': ['10-9', '10-9A']},
    'GermanyCW': {'Ahlhorn': ['10-9', '10-9A'], 'Bremerhaven': ['10-9']},
}
ROW = """() => { const r = document.querySelector('#ac-body > .ac-th'); if (!r) return null;
  return { first: document.getElementById('ac-body').firstElementChild === r, role: r.getAttribute('role'), label: r.getAttribute('aria-label'), cls: r.className,
           ids: Array.from(r.querySelectorAll('[data-acth]'), b => b.getAttribute('data-acth')), n: r.children.length,
           names: Array.from(r.querySelectorAll('[data-acth]'), b => Array.from(b.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('')),
           pressed: Array.from(r.querySelectorAll('[aria-pressed="true"]'), b => b.getAttribute('data-acth')),
           types: Array.from(r.querySelectorAll('button'), b => b.type + ':' + b.className),
           dots: Array.from(r.querySelectorAll('.c'), c => [c.parentElement.getAttribute('data-acth'), c.textContent, c.getAttribute('aria-hidden'), c.parentElement.getAttribute('title')]),
           titles: r.querySelectorAll('[title]').length }; }"""
HEAD = "() => { const h = document.querySelector('#ac-body .kb-achead'); return h ? h.textContent : null; }"


class Host:
    """L'hôte de la suite sous l'adresse publique : l'index de Caucasus, Syria et GermanyCW (les autres théâtres : 404, « pas encore de charts »), leurs pages ; hold : les théâtres dont l'index reste retenu
    (la route gardée dans held) jusqu'à release(). Tout le reste du réseau est refusé."""
    def __init__(self, hold=()):
        self.log, self.other, self.hold, self.held = [], [], set(hold), {}

    def index(self, th):
        fiches = {n: {'pages': [{'titre': t, 'fichier': n.lower().replace(' ', '_') + '_' + t.lower() + '.png'} for t in ts]} for n, ts in INDEXES[th].items()}
        return json.dumps({'format': 'dcs-fiches-v1', 'theatre': th, 'edition': 'AC-V1.9.0', 'fiches': fiches})

    def reply(self, route, th, name):
        cors = {'Access-Control-Allow-Origin': '*'}
        if th not in INDEXES:
            return route.fulfill(status=404, headers=cors, body='')
        if name == 'index.json':
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'application/json'}, body=self.index(th))
        if name.endswith('.png'):
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'image/png'}, body=PORT)
        return route.fulfill(status=404, headers=cors, body='')

    def handler(self, route):
        url = route.request.url
        if url.startswith(('file:', 'data:', 'blob:')):
            return route.continue_()
        if not url.startswith(PT + 'fiches/'):
            self.other.append(url)
            return route.abort()
        self.log.append(url)
        th, _, name = url[len(PT + 'fiches/'):].partition('/')
        if name == 'index.json' and th in self.hold:
            self.held[th] = route
            return None
        return self.reply(route, th, name)

    def release(self, th):
        route = self.held.pop(th)
        self.hold.discard(th)
        self.reply(route, th, 'index.json')


def start(browser, host=None, lang='fr', w=1280, h=800, theatre=SYRIA):
    host = host or Host()
    pg, fr = open_bg(browser, w, h, 'full', lang=lang, host=host, theatre=theatre)
    open_window(fr, w < 700)
    return pg, fr, host


def wait_head(fr, text):
    attendre(fr, "(() => { const h = document.querySelector('#ac-body .kb-achead'); return !!h && h.textContent.indexOf(arg) === 0; })()", "l'en-tête « %s »" % text, arg=text, lu=HEAD)


def pressed(fr):
    return fr.evaluate("() => Array.from(document.querySelectorAll('#ac-body .ac-th [aria-pressed=\"true\"]'), b => b.getAttribute('data-acth'))")


def click_theatre(fr, th, touch=False):
    b = fr.locator('#ac-body [data-acth="%s"]' % th)
    b.tap() if touch else b.click()


# ---------------------------------------------------------------------------------------------------- C2
@needs_pw
def test_the_window_opens_on_a_row_of_the_fourteen_theatres_with_the_mission_one_marked_and_one_request(browser):
    pg, fr, host = start(browser)
    wait_head(fr, 'Syrie · édition')
    row = fr.evaluate(ROW)
    assert row['first'] and row['role'] == 'group' and row['label'] == 'Théâtre' and row['cls'] == 'tbm-cats ac-th', row
    assert row['ids'] == THEATRES and row['n'] == 14 and row['names'] == NAMES_FR, row
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#ac-body [data-acth]'), b => b.textContent.replace('●', '')) ") == NAMES_FR
    assert fr.evaluate("() => CP_THEATRES.map(cpThName)") == NAMES_FR
    assert row['pressed'] == ['Syria'] and row['types'] == ['button:tbm-cat'] * 14, row
    assert row['dots'] == [['Syria', '●', 'true', 'Théâtre de la mission']] and row['titles'] == 1, row
    assert host.log == [PT + 'fiches/Syria/index.json'] and host.other == []
    attendre(fr, "document.activeElement.id === 'kb-q'", 'le focus à la recherche')
    # (e) un clic sur le théâtre déjà choisi : rien
    click_theatre(fr, 'Syria')
    assert pressed(fr) == ['Syria'] and host.log == [PT + 'fiches/Syria/index.json'] and fr.evaluate("() => !!document.getElementById('kb-q')")
    assert pg.errs == []


@needs_pw
def test_a_click_on_another_theatre_shows_its_airfields_and_adds_its_charts_from_its_folder(browser):
    pg, fr, host = start(browser)
    wait_head(fr, 'Syrie · édition')
    assert fr.evaluate("() => document.getElementById('ac-go').disabled") is True
    click_theatre(fr, 'GermanyCW')
    wait_head(fr, 'Allemagne (guerre froide) · édition')
    assert pressed(fr) == ['GermanyCW'] and fr.evaluate(ROW)['dots'] == [['Syria', '●', 'true', 'Théâtre de la mission']]
    assert fr.evaluate("() => [document.getElementById('ac-go').textContent, document.getElementById('ac-go').disabled]") == ['Ajouter 0 charts', True]
    assert host.log == [PT + 'fiches/Syria/index.json', PT + 'fiches/GermanyCW/index.json']
    base = fr.evaluate("() => state.charts.length")
    choose(fr, 'ahlhorn', 'Ahlhorn')
    attendre(fr, "document.querySelectorAll('#ac-body .kb-acpp img.kb-acok').length === 2", 'les deux vignettes chargées')
    seen = len(host.log)                                  # les deux index et les vignettes du terrain choisi
    fr.locator('#ac-go').click()
    attendre(fr, "state.charts.length === arg + 2 && document.getElementById('ac-modal').hidden", 'deux charts ajoutées, la fenêtre fermée', arg=base, delai=30000)
    assert fr.evaluate("(n) => state.charts.slice(n).map(c => c.name)", base) == ['Ahlhorn · 10-9', 'Ahlhorn · 10-9A']
    pages = [PT + 'fiches/GermanyCW/ahlhorn_10-9.png', PT + 'fiches/GermanyCW/ahlhorn_10-9a.png']
    assert sorted(host.log[2:seen]) == pages and host.log[seen:] == pages, host.log          # les vignettes puis les pages ajoutées, du dossier du théâtre choisi
    assert pg.errs == []


@needs_pw
def test_a_theatre_change_clears_the_field_and_the_pages_keeps_the_search_and_an_unknown_index_keeps_the_row(browser):
    pg, fr, host = start(browser)
    wait_head(fr, 'Syrie · édition')
    choose(fr, 'ramat', 'Ramat David')                                     # (c) un terrain choisi sur Syria
    assert fr.evaluate("() => [AC.md.fiche, AC.md.sel.size]") == ['Ramat David', 2]
    click_theatre(fr, 'Caucasus')
    wait_head(fr, 'Caucase · édition')
    assert fr.evaluate("() => [AC.md.fiche, AC.md.sel.size, document.querySelectorAll('#ac-body [data-kbap]').length, document.getElementById('ac-go').textContent, document.getElementById('ac-go').disabled]") == ['', 0, 0, 'Ajouter 0 charts', True]
    assert fr.evaluate("() => document.getElementById('kb-q').value") == 'ramat'          # (d) la saisie est gardée
    fr.locator('#kb-q').fill('bat')
    click_theatre(fr, 'GermanyCW')
    wait_head(fr, 'Allemagne (guerre froide) · édition')
    assert fr.evaluate("() => [document.getElementById('kb-q').value, AC.md.q]") == ['bat', 'bat']
    # (h) Iraq : pas d'index (404) : l'en-tête d'aujourd'hui, la rangée présente
    click_theatre(fr, 'Iraq')
    wait_head(fr, 'Irak · pas encore de charts pour ce théâtre')
    row = fr.evaluate(ROW)
    assert row['first'] and row['ids'] == THEATRES and row['pressed'] == ['Iraq'], row
    assert host.log.count(PT + 'fiches/Iraq/index.json') == 1 and pg.errs == []


@needs_pw
def test_closed_and_reopened_the_window_is_on_the_mission_theatre_and_the_mission_is_never_written(browser):
    pg, fr, host = start(browser)
    wait_head(fr, 'Syrie · édition')
    click_theatre(fr, 'Caucasus')
    wait_head(fr, 'Caucase · édition')
    fr.locator('#ac-cancel').click()
    attendre(fr, "document.getElementById('ac-modal').hidden && AC.mission === ''", 'fermée, la mission remise à vide')
    assert fr.evaluate("() => document.getElementById('ac-body').children.length") == 0
    assert pg.evaluate("() => localStorage.getItem('mp_theatre_v1')") == SYRIA
    open_window(fr)
    wait_head(fr, 'Syrie · édition')
    assert pressed(fr) == ['Syria'] and fr.evaluate(ROW)['dots'] == [['Syria', '●', 'true', 'Théâtre de la mission']]
    assert pg.evaluate("() => localStorage.getItem('mp_theatre_v1')") == SYRIA
    assert host.log == [PT + 'fiches/Syria/index.json', PT + 'fiches/Caucasus/index.json']          # l'index de Syria vient du cache de la session
    assert pg.errs == []


@needs_pw
def test_the_answer_of_a_theatre_left_behind_sets_nothing_the_race(browser):
    host = Host(hold=['Syria'])
    pg, fr, host = start(browser, host=host)
    attendre(fr, "!!document.querySelector('#ac-body .ac-th')", 'la rangée, avant toute réponse')
    assert fr.evaluate("() => AC.md.idx === null") and host.log == [PT + 'fiches/Syria/index.json']
    click_theatre(fr, 'Caucasus')
    wait_head(fr, 'Caucase · édition')
    host.release('Syria')                                                  # l'index de Syria arrive après celui de Caucase
    fr.evaluate("() => CP_IDX.get('Syria').then(() => new Promise(r => setTimeout(r, 100)))")
    assert fr.evaluate(HEAD).startswith('Caucase · édition')
    assert fr.evaluate("() => [AC.md.th, AC.md.idx.theatre, AC.md.err]") == ['Caucasus', 'Caucasus', False]
    assert pressed(fr) == ['Caucasus'] and fr.evaluate("() => Object.keys(AC.md.idx.fiches)") == ['Batumi']
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- C3
@needs_pw
def test_in_english_the_row_has_its_labels_and_a_language_change_recomposes_it_with_the_chosen_theatre(browser):
    pg, fr, host = start(browser, lang='en')
    wait_head(fr, 'Syria · edition')
    row = fr.evaluate(ROW)
    assert row['label'] == 'Theatre' and row['names'] == NAMES_EN and row['pressed'] == ['Syria'], row
    assert row['dots'] == [['Syria', '●', 'true', "The mission's theatre"]], row
    assert fr.evaluate("() => CP_THEATRES.map(cpThName)") == NAMES_EN
    click_theatre(fr, 'GermanyCW')
    wait_head(fr, 'Cold War Germany · edition')
    fr.evaluate("() => setLang('fr')")
    attendre(fr, "document.querySelector('#ac-body .ac-th').getAttribute('aria-label') === 'Théâtre' && document.getElementById('ac-title').textContent === 'Pages de DCS Airfield Charts'", 'la rangée en français')
    row = fr.evaluate(ROW)
    assert row['names'] == NAMES_FR and row['pressed'] == ['GermanyCW'] and row['dots'] == [['Syria', '●', 'true', 'Théâtre de la mission']], row
    assert fr.evaluate(HEAD).startswith('Allemagne (guerre froide) · édition')
    fr.evaluate("() => setLang('en')")
    attendre(fr, "document.querySelector('#ac-body .ac-th').getAttribute('aria-label') === 'Theatre' && document.querySelector('#ac-body .ac-th [title]').getAttribute('title') === \"The mission's theatre\"", 'la rangée en anglais')
    assert fr.evaluate(ROW)['pressed'] == ['GermanyCW'] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- C4
@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (360, 800)])
def test_on_a_phone_every_theatre_button_is_44_px_high_and_the_row_fits_the_panel(browser, w, h):
    pg, fr, host = start(browser, w=w, h=h)
    wait_head(fr, 'Syrie · édition')
    r = fr.evaluate("""() => { const row = document.querySelector('#ac-body .ac-th'), body = document.getElementById('ac-body').getBoundingClientRect(), p = document.querySelector('#ac-modal .ui-panel').getBoundingClientRect(),
        rr = row.getBoundingClientRect(), bs = Array.from(row.querySelectorAll('.tbm-cat'), b => b.getBoundingClientRect());
      return { n: bs.length, minH: Math.min.apply(null, bs.map(b => b.height)), maxRight: Math.max.apply(null, bs.map(b => b.right)), minLeft: Math.min.apply(null, bs.map(b => b.left)), rowH: Math.round(rr.height),
               rowRight: rr.right, bodyRight: body.right, panelRight: p.right, panelLeft: p.left, over: row.scrollWidth > row.clientWidth + 1, lines: new Set(bs.map(b => Math.round(b.top))).size, coarse: matchMedia('(pointer: coarse)').matches }; }""")
    print('C4 %dx%d : rangée %d px de haut sur %d lignes' % (w, h, r['rowH'], r['lines']))
    assert r['coarse'] and r['n'] == 14 and r['minH'] >= 44, r
    assert r['maxRight'] <= r['rowRight'] + 0.5 and r['maxRight'] <= r['bodyRight'] + 0.5 and r['maxRight'] <= r['panelRight'] + 0.5 and r['minLeft'] >= r['panelLeft'] and not r['over'], r
    assert r['lines'] >= 2, r                                              # la rangée passe à la ligne
    click_theatre(fr, 'Caucasus', touch=True)                              # le doigt aussi
    wait_head(fr, 'Caucase · édition')
    assert pressed(fr) == ['Caucasus'] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- C5
@needs_pw
def test_the_row_reads_well_in_the_four_themes_text_4_5_and_dot_3(browser):
    pg, fr, host = start(browser)
    wait_head(fr, 'Syrie · édition')
    rep = {}
    for state_name, theatre in (('mission choisie', None), ('autre choisi', 'Caucasus')):
        if theatre:
            click_theatre(fr, theatre)
            wait_head(fr, 'Caucase · édition')
        for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):
            fr.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
            txt = fr.evaluate(CONTRAST, '#ac-body .ac-th .tbm-cat')
            dot = fr.evaluate(CONTRAST, '#ac-body .ac-th .tbm-cat .c')
            assert len(txt) == 14 and len(dot) == 1, (th, txt, dot)
            rep[(state_name, th)] = (min(txt), dot[0])
            assert min(txt) >= 4.5, (state_name, th, 'texte', txt)
            assert dot[0] >= 3, (state_name, th, 'point', dot)
    for k, v in rep.items():
        print('C5 %-16s %-12s texte %.2f : 1  point %.2f : 1' % (k[0], k[1], v[0], v[1]))
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- C6
def test_the_manual_says_the_row_in_french_and_in_english_to_the_byte():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    fr = 'ceux qui n’ont pas encore de chart y sont grisés. Une rangée de théâtres, en tête de la fenêtre, montre les terrains d’un autre théâtre ; celui de la mission y porte un point, et la fenêtre s’ouvre toujours sur lui. Les pages'
    en = 'those without a chart yet are greyed out. A row of theatres at the top of the window shows the airfields of another theatre; the mission’s theatre carries a dot there, and the window always opens on it. The pages'
    src = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert src.count(fr) == 1 and src.count(en) == 1
    assert fm.count(fr.replace(' ;', '\u202f;')) == 1 and fm.count(en) == 1          # la construction met une espace fine insécable avant le « ; » français
