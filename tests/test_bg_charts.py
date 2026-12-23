"""« + Charts… » du Briefing Generator (lot mp-bg-charts) : les pages de DCS Airfield Charts que sert l'hôte de la suite deviennent des charts du briefing, dans les deux formats, par la fenêtre que le
Flight Configurator partage (le bloc charts_pick_block.py, un seul code).
Hors navigateur : le bloc est le même texte, une fois, dans les pages du Briefing Generator et du Flight Configurator, et ses noms gardés y sont.
Au navigateur (le shell construit, chromium ; aucun réseau : sous l'adresse publique, le banc sert un index dcs-fiches-v1 et ses pages), à 1 280 × 800 et 390 × 844, brief Avancé et Standard : la section et ses numéros,
les deux boutons côte à côte, aucune requête avant « + Charts… », l'index du théâtre de mp_theatre_v1 (Caucasus sans clé), la recherche par nom et par OACI, le terrain choisi (toutes ses pages cochées), « Ajouter 2 charts »,
les charts nommées et leur image JPEG compressée dans l'éditeur, l'aperçu et le stockage, les pages du Standard après les photos, les échecs (l'index en 404, rouvert : relu ; une page en 404 : rien d'ajouté), la fenêtre fermée
pendant l'ajout, l'anglais. Les contrôles passent par le DOM et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_stockage  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
import charts_pick_block  # noqa: E402
from charts_pick_block import build_block as cp_block, build_css as cp_css  # noqa: E402
from test_rp_menaces import PT, png  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
BG = (ROOT / 'dist' / 'dcs_briefing_generator.html').read_text(encoding='utf-8')
FC = (ROOT / 'dist' / 'dcs_flight_configurator.html').read_text(encoding='utf-8')
SIZES = [(1280, 800), (390, 844)]
FMTS = ['full', 'simple']
PORT = png(150, 212, lambda x, y: (30, 30, 200, 255))              # une page portrait, bleue
WIDE = png(2400, 60, lambda x, y: (200, 30, 30, 255))              # une page plus large que 1 600 px : la compression la ramène à 1 600
INDEXES = {
    'Caucasus': {'Batumi': ['10-9', '10-9A'], 'Kobuleti': ['10-9']},
    'Syria': {'Ramat David': ['10-9', '10-9A'], 'Akrotiri': ['10-9']},
}


def index_of(th):
    fiches = {n: {'pages': [{'titre': t, 'fichier': (n.lower().replace(' ', '_') + '_' + t.lower() + '.png')} for t in ts]} for n, ts in INDEXES[th].items()}
    return {'format': 'dcs-fiches-v1', 'theatre': th, 'edition': 'AC-V1.9.0', 'fiches': fiches}


class Host:
    """L'hôte de la suite sous l'adresse publique : l'index dcs-fiches-v1 de chaque théâtre et ses pages ; index=False : l'index répond 503 ; bad : les pages dont le nom contient ce texte répondent 404.
    Tout le reste du réseau est refusé."""
    def __init__(self, index=True, bad=''):
        self.log, self.other, self.index, self.bad = [], [], index, bad

    def handler(self, route):
        url = route.request.url
        if url.startswith(('file:', 'data:', 'blob:')):
            return route.continue_()
        cors = {'Access-Control-Allow-Origin': '*'}
        if not url.startswith(PT + 'fiches/'):
            self.other.append(url)
            return route.abort()
        self.log.append(url)
        rest = url[len(PT + 'fiches/'):]
        th, _, name = rest.partition('/')
        if th not in INDEXES:
            return route.fulfill(status=404, headers=cors, body='')
        if name == 'index.json':
            if not self.index:
                return route.fulfill(status=503, headers=cors, body='')
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'application/json'}, body=json.dumps(index_of(th)))
        if name.endswith('.png') and not (self.bad and self.bad in name):
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'image/png'}, body=WIDE if name.endswith('10-9a.png') else PORT)
        return route.fulfill(status=404, headers=cors, body='')


CONTEXTS = []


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
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def tab_of(fmt, sec):
    return {'full': {'charts': 'annexes', 'meta': 'meta'}, 'simple': {'charts': 's-photos', 'meta': 'meta'}}[fmt][sec]


def open_bg(br, w, h, fmt='full', lang='fr', host=None, theatre=None):
    host = host or Host()
    touch = w < 700
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **(dict(has_touch=True, is_mobile=True) if touch else {}))
    ctx.add_init_script("try{ if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1','%s'); }catch(e){}" % lang)
    ctx.route('**/*', host.handler)
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs, pg.host = [], host
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'mc')
    pg.evaluate("(t) => { if (t === null) localStorage.removeItem('mp_theatre_v1'); else localStorage.setItem('mp_theatre_v1', t); }", theatre)
    card = pg.locator('#card-bg')
    card.scroll_into_view_if_needed()
    card.tap() if touch else card.click()
    fr = attendre_outil(pg, 'bg', delai=30000)
    attendre_images(fr, 2)
    if fmt != fr.evaluate("() => state.meta.format"):
        fr.evaluate("(f) => setFormat(f)", fmt)
    if w <= 1100:
        fr.evaluate("(t) => setActiveTab(t)", tab_of(fmt, 'charts'))
    attendre(fr, "!previewTimer && document.querySelectorAll('#preview .page').length >= 1", "l'aperçu affiché")
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"charts\"]').open = true; }")          # la section est repliée au départ sur grand écran
    host.log.clear()
    host.other.clear()
    return pg, fr


def open_window(fr, touch=False):
    btn = fr.locator('#chart-ac')
    btn.scroll_into_view_if_needed()
    btn.tap() if touch else btn.click()
    attendre(fr, "!document.getElementById('ac-modal').hidden", 'la fenêtre « + Charts… » ouverte')


def toast(fr):
    return fr.evaluate("() => { const e = document.querySelector('.toast.show'); return e ? e.textContent : null; }")


def choose(fr, query, name):
    fr.locator('#kb-q').fill(query)
    attendre(fr, "document.querySelectorAll('#ac-body .kb-acf').length === 1 && document.querySelector('#ac-body .kb-acn').textContent === arg", '%s trouvé' % name, arg=name,
             lu="Array.from(document.querySelectorAll('#ac-body .kb-acn'), e => e.textContent)")
    fr.locator('#ac-body .kb-acf').click()
    attendre(fr, "document.querySelectorAll('#ac-body [data-kbap]').length >= 1", 'les pages du terrain')


def img_size(fr, url):
    return fr.evaluate("(u) => new Promise(r => { const i = new Image(); i.onload = () => r([i.naturalWidth, i.naturalHeight]); i.onerror = () => r(null); i.src = u; })", url)


# ---------------------------------------------------------------------------------------------------- hors navigateur
def test_the_block_is_the_same_text_once_in_the_bg_and_the_fc_pages_and_keeps_its_names():
    for html in (BG, FC):
        assert html.count(cp_block()) == 1 and html.count(cp_css()) == 1
    b = cp_block()
    for kept in ("class=\"kb-acf\" data-kbf=", "data-kbap=", 'id="kb-q"', '"kb.ac.title"', '"kb.ac.fail"', '"kb.ac.nochart"', '"kb.ac.none"', '"kb.ac.count"', "kb-acpg", "kb-acpp", "kb-acpc"):
        assert kept in b
    for key in ('kb.ac.title', 'kb.ac.head', 'kb.ac.field', 'kb.ac.ph', 'kb.ac.af', 'kb.ac.heli', 'kb.ac.pages', 'kb.ac.fail', 'kb.ac.nochart', 'kb.ac.none', 'kb.ac.count'):
        assert b.count('"%s"' % key) == 2           # le texte, en français et en anglais
    # le bloc a deux fetch (l'index, une page) ; le BG n'en a pas d'autres (son contrôle à la construction le dit), le FC en garde deux autres (ses plans)
    assert len(re.findall(r'\bfetch\(', b)) == 2


@pytest.mark.parametrize('injected', [
    "const n = state.charts.length;",
    "const t0 = S.theatre;",
    "const m = KB.md;",
    "const g = GS.x;",
    "showToast('x');",
    "window.showToast('x');",
    "localStorage.getItem('k');",
    "sessionStorage.getItem('k');",
    "const w = `${state.theatre}`;",
])
def test_the_build_check_of_the_block_refuses_a_read_of_a_tool_global(injected, monkeypatch):
    real, blk = charts_pick_block._JS, cp_block()
    charts_pick_block.verify(BG)                      # le bloc tel quel passe : verify() quitte par SystemExit sinon
    monkeypatch.setattr(charts_pick_block, '_JS', real.replace('function cpTf(', injected + '\nfunction cpTf(', 1))
    assert cp_block() != blk
    with pytest.raises(SystemExit) as e:
        charts_pick_block.verify(BG.replace(blk, cp_block()))
    assert 'charts à choisir' in str(e.value)


# ---------------------------------------------------------------------------------------------------- le navigateur
@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
@pytest.mark.parametrize('w,h', SIZES)
def test_the_section_the_numbers_and_the_two_buttons_side_by_side_and_no_request_before_the_window(browser, fmt, w, h):
    pg, fr = open_bg(browser, w, h, fmt)
    sec = fr.evaluate("() => { const d = document.querySelector('#editor > details.ed-section[data-section=\"charts\"]'); return { fmt: d.getAttribute('data-fmt'), shown: d.getClientRects().length > 0 }; }")
    assert sec == {'fmt': None, 'shown': True}
    ids = fr.evaluate("() => bgFmtSections().map(d => d.dataset.section)")
    assert ids == (['header', 's-situation', 's-mission', 's-coord', 's-photos', 'charts', 'meta'] if fmt == 'simple' else
                   ['header', 'cover', 'sitac', 'mission', 'radio', 'phases', 'roster', 'charts', 'annexes', 'wing', 'meta'])
    shown = lambda s: fr.evaluate("(s) => Array.from(document.querySelectorAll('#editor > details.ed-section[data-section=\"' + s + '\"] > summary > span[data-i18n]')).filter(x => x.getClientRects().length > 0).map(x => x.textContent)", s)
    assert shown('charts') == ['06 CHARTS' if fmt == 'simple' else '08 CHARTS']
    fr.evaluate("(t) => setActiveTab(t)", tab_of(fmt, 'meta')) if w <= 1100 else None
    meta = fr.evaluate("(f) => document.querySelector('#editor > details.ed-section[data-section=\"meta\"] > summary > span[data-fmt=\"' + f + '\"]').textContent", fmt)         # (seule dans son onglet, la section n'a pas de titre à l'écran)
    assert meta == ('07 MÉTADONNÉES' if fmt == 'simple' else '11 MÉTADONNÉES')
    fr.evaluate("(t) => setActiveTab(t)", tab_of(fmt, 'charts')) if w <= 1100 else None
    fr.evaluate("() => { const d = document.querySelector('#editor > details.ed-section[data-section=\"charts\"]'); d.open = true; }")
    r = fr.evaluate("""() => { const a = document.getElementById('chart-add'), c = document.getElementById('chart-ac'), ra = a.getBoundingClientRect(), rc = c.getBoundingClientRect(), ed = document.getElementById('editor').getBoundingClientRect();
      return { texts: [a.textContent, c.textContent], same: Math.abs(ra.top - rc.top) < 2, order: ra.left < rc.left, w: [Math.round(ra.width), Math.round(rc.width)], h: [Math.round(ra.height), Math.round(rc.height)],
               inside: ra.left >= ed.left - 1 && rc.right <= ed.right + 1 && ra.right <= ed.right + 1, over: document.getElementById('editor').scrollWidth > document.getElementById('editor').clientWidth + 1, stacked: rc.top >= ra.bottom - 1 }; }""")
    assert r['texts'] == ['+ Ajouter une chart', '+ Charts…'] and r['inside'] and not r['over'] and min(r['h']) >= 44, r
    assert r['same'] and r['order'] if w == 1280 else (r['same'] or r['stacked']), r           # à 1 280 : côte à côte ; à 390 : sur une ligne ou deux
    assert pg.host.log == [] and pg.host.other == []                      # rien n'est demandé avant « + Charts… »
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
@pytest.mark.parametrize('w,h', SIZES)
def test_the_window_reads_the_index_of_the_theatre_searches_by_name_and_icao_and_adds_two_charts_kept_after_a_reload(browser, fmt, w, h):
    touch = w < 700
    pg, fr = open_bg(browser, w, h, fmt)
    base = fr.evaluate("() => state.charts.length")
    open_window(fr, touch)
    assert pg.host.log == [PT + 'fiches/Caucasus/index.json']             # sans clé de théâtre : Caucasus ; une requête, à l'ouverture
    attendre(fr, "!!document.getElementById('kb-q') && document.activeElement.id === 'kb-q'", 'la recherche prête, le focus dessus')
    ui = fr.evaluate("""() => { const m = document.getElementById('ac-modal'), p = m.querySelector('.ui-panel'), r = p.getBoundingClientRect();
      return { role: m.getAttribute('role'), modal: m.getAttribute('aria-modal'), panel: p.className, title: document.getElementById('ac-title').textContent, head: document.querySelector('#ac-body .kb-achead').textContent,
               ph: document.getElementById('kb-q').placeholder, go: [document.getElementById('ac-go').textContent, document.getElementById('ac-go').disabled], fits: r.left >= 0 && r.right <= innerWidth + 0.5 }; }""")
    assert ui == {'role': 'dialog', 'modal': 'true', 'panel': 'ui-panel kb-acp', 'title': 'Pages de DCS Airfield Charts', 'head': 'Caucase · édition AC-V1.9.0, servie par l’hôte de la suite',
                  'ph': 'Nom ou indicatif OACI', 'go': ['Ajouter 0 charts', True], 'fits': True}, ui
    choose(fr, 'UGSB', 'Batumi')                                       # l'indicatif OACI
    choose(fr, 'bátùmi', 'Batumi')                                     # le nom, sans accents
    assert fr.evaluate("() => document.querySelector('#ac-body .kb-ack').textContent") == 'aérodrome · 10-9, 10-9A'
    assert fr.evaluate("() => [Array.from(document.querySelectorAll('#ac-body [data-kbap]'), c => c.checked), document.getElementById('ac-go').textContent, document.getElementById('ac-go').disabled]") == [[True, True], 'Ajouter 2 charts', False]
    fr.locator('#ac-body [data-kbap="1"]').uncheck()
    assert fr.evaluate("() => document.getElementById('ac-go').textContent") == 'Ajouter 1 chart'
    fr.locator('#ac-body [data-kbap="0"]').uncheck()
    assert fr.evaluate("() => document.getElementById('ac-go').disabled") is True
    fr.locator('#ac-body [data-kbap="0"]').check()
    fr.locator('#ac-body [data-kbap="1"]').check()
    assert fr.evaluate("() => document.getElementById('ac-go').textContent") == 'Ajouter 2 charts'
    attendre(fr, "document.querySelectorAll('#ac-body .kb-acpp img.kb-acok').length === 2", 'les deux vignettes chargées')
    seen = len(pg.host.log)                               # l'index et les vignettes du terrain choisi
    fr.locator('#ac-go').click()
    attendre(fr, "state.charts.length === arg + 2 && document.getElementById('ac-modal').hidden", 'deux charts ajoutées, la fenêtre fermée', arg=base, delai=30000,
             lu="[state.charts.length, document.getElementById('ac-modal').hidden]")
    got = fr.evaluate("(n) => state.charts.slice(n).map(c => [c.name, c.img.slice(0, 23), c.img.length])", base)
    assert [g[0] for g in got] == ['Batumi · 10-9', 'Batumi · 10-9A'] and all(g[1] == 'data:image/jpeg;base64,' and g[2] > 200 for g in got), got
    assert img_size(fr, fr.evaluate("(n) => state.charts[n].img", base)) == [150, 212]               # compressée comme une image importée (JPEG)
    assert img_size(fr, fr.evaluate("(n) => state.charts[n + 1].img", base + 0))[0] == 1600           # une page plus large que 1 600 px y est ramenée
    pages = [PT + 'fiches/Caucasus/batumi_10-9.png', PT + 'fiches/Caucasus/batumi_10-9a.png']
    assert pg.host.log[0] == PT + 'fiches/Caucasus/index.json' and sorted(pg.host.log[1:seen]) == pages and pg.host.log[seen:] == pages
    # l'éditeur et l'aperçu
    attendre(fr, "!previewTimer", "l'aperçu refait")
    ed = fr.evaluate("() => Array.from(document.querySelectorAll('#charts-list .ed-img-card')).map(c => [c.querySelector('.chart-name-inp').value, !!c.querySelector('img')])")
    assert ed[-2:] == [['Batumi · 10-9', True], ['Batumi · 10-9A', True]]
    pv = fr.evaluate("(n) => [0, 1].map(k => { const e = document.querySelector('#preview [data-bgp=\"charts.' + (n + k) + '.name\"]'); const pgx = e.closest('.page'); return [e.textContent, !!pgx.querySelector('img'), e.getAttribute('data-bgk')]; })", base)
    assert pv == [['Batumi · 10-9', True, 't'], ['Batumi · 10-9A', True, 't']]
    # gardées au rechargement
    attendre(fr, "JSON.parse(localStorage.getItem('briefing_state_v2')).charts.length === arg + 2", 'les charts écrites au stockage', arg=base)
    banc_stockage.reopen(pg, lambda p: p.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('.ui-vsplit'); }", arg='bg', timeout=90000), gone=(), outil='bg')
    fr = attendre_outil(pg, 'bg', delai=60000)
    attendre(fr, "state.charts.length === arg + 2", 'les deux charts après le rechargement', arg=base, lu='state.charts.length')
    assert fr.evaluate("(n) => state.charts.slice(n).map(c => [c.name, c.img.indexOf('data:image/jpeg') === 0])", base) == [['Batumi · 10-9', True], ['Batumi · 10-9A', True]]
    assert pg.errs == []


@needs_pw
def test_the_standard_has_its_chart_pages_after_the_photos_and_each_opens_the_section(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    fr.evaluate("""() => { const J = 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=';
      state.photos = [{ title: 'P1', img: J, caption: '' }, { title: 'P2', img: J, caption: '' }, { title: 'P3', img: J, caption: '' }];
      state.charts = [{ name: 'Batumi · 10-9', img: J }, { name: '', img: '' }, { name: 'Kobuleti · 10-9', img: J }]; renderEditorBindings(); renderPreview(); }""")
    attendre(fr, '!previewTimer', "l'aperçu refait")
    pages = fr.evaluate("""() => Array.from(document.querySelectorAll('#preview .page')).map(p => { const s = p.querySelector('.p-section'); return [s ? s.textContent.trim() : '', s ? (s.getAttribute('data-bgp') || '') : '', s ? (s.getAttribute('data-bgz') || '') : '', p.querySelector('.p-subsection') ? p.querySelector('.p-subsection').textContent : '']; })""")
    kinds = [p[0] for p in pages]
    last = kinds.index(next(k for k in kinds if k.startswith('CHART')))
    assert [p[0] for p in pages[last:]] == ['CHART · AÉROPORT 1', 'CHART · AÉROPORT 3'] and pages[last][1:] == ['charts.0', 'charts', 'Batumi · 10-9'] and pages[last + 1][1:] == ['charts.2', 'charts', 'Kobuleti · 10-9'], pages
    assert all(not k.startswith('CHART') for k in kinds[:last]) and len([k for k in kinds[:last] if 'PHOTO' in k.upper()]) == 2        # les deux pages de photos, avant
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#preview .page')).length") == last + 2
    # cliquables vers la section
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"charts\"]').open = false; }")
    fr.locator('#preview [data-bgp="charts.2"][data-bgk="ed"]').click()
    attendre(fr, "document.querySelector('#editor > details.ed-section[data-section=\"charts\"]').open", 'la section des charts ouverte par un clic sur la page')
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
def test_the_standard_and_the_advanced_charts_pages_are_the_same_page(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fr.evaluate("""() => { const J = 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=';
      state.charts = [{ name: 'Batumi · 10-9', img: J }]; renderEditorBindings(); renderPreview(); }""")
    attendre(fr, '!previewTimer', "l'aperçu refait")
    html = fr.evaluate("() => { const e = document.querySelector('#preview [data-bgp=\"charts.0\"]'); return e.closest('.page').querySelector('.p-body, .p-frame, .p-imgframe') ? e.closest('.page').innerHTML.replace(/<img[^>]*>/g, '<img>') : ''; }")
    assert 'CHART OPS' in html and 'data-bgp="charts.0.name"' in html and 'data-bgp="charts.0.img"' in html and 'data-bgz="charts"' in html, html[:400]
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
def test_an_index_in_404_says_so_and_is_read_again_and_a_page_in_404_adds_nothing(browser, fmt):
    host = Host(index=False)
    pg, fr = open_bg(browser, 1280, 800, fmt, host=host)
    open_window(fr)
    attendre(fr, "!!document.querySelector('#ac-body .kb-acerr')", "l'échec dit dans la fenêtre")
    assert fr.evaluate("() => [document.getElementById('ac-title').textContent, document.querySelector('#ac-body .kb-acerr').textContent, document.getElementById('ac-go').disabled, !!document.getElementById('kb-q')]") == \
        ['Pages de DCS Airfield Charts', 'Les pages de Charts ne se lisent pas (hôte injoignable ou index illisible).', True, False]
    fr.locator('#ac-cancel').click()
    attendre(fr, "document.getElementById('ac-modal').hidden && document.activeElement.id === 'chart-ac'", 'fermée, le focus revenu au bouton')
    host.index = True                                      # l'échec n'est pas retenu : l'index est relu
    open_window(fr)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert host.log == [PT + 'fiches/Caucasus/index.json'] * 2
    # une page en 404 : rien n'est ajouté, la fenêtre reste ouverte, un message
    host.bad = '10-9a'
    base = fr.evaluate("() => state.charts.length")
    choose(fr, 'batumi', 'Batumi')
    fr.locator('#ac-go').click()
    attendre(fr, "!!document.querySelector('.toast.show.err')", 'le message d’échec', delai=30000)
    assert toast(fr) == 'Les pages de Charts ne se lisent pas (hôte injoignable ou index illisible).'
    assert fr.evaluate("() => [state.charts.length, document.getElementById('ac-modal').hidden, document.getElementById('ac-go').disabled, document.querySelectorAll('#ac-body [data-kbap]:checked').length]") == [base, False, False, 2]
    host.bad = ''                                          # la fenêtre est restée : on peut recommencer
    fr.locator('#ac-go').click()
    attendre(fr, "state.charts.length === arg + 2 && document.getElementById('ac-modal').hidden", 'les deux charts ajoutées au second essai', arg=base, delai=30000)
    assert pg.errs == []


@needs_pw
def test_a_window_closed_during_the_adding_adds_nothing_and_escape_closes_it(browser):
    host = Host()
    pg, fr = open_bg(browser, 1280, 800, 'full', host=host)
    base = fr.evaluate("() => state.charts.length")
    # la compression est retenue jusqu'à ce que le test la lâche : l'ajout reste en cours le temps de fermer la fenêtre
    fr.evaluate("() => { const o = compressImageFile; window.__done = 0; window.__gate = new Promise(r => { window.__open = r; }); window.compressImageFile = f => window.__gate.then(() => o(f)).then(x => { window.__done++; return x; }); }")
    open_window(fr)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Terrain')
    choose(fr, 'batumi', 'Batumi')
    attendre(fr, "document.querySelectorAll('#ac-body .kb-acpp img.kb-acok').length === 2", 'les deux vignettes chargées')
    seen = len(host.log)
    fr.locator('#ac-go').click()
    attendre(fr, "AC.md && AC.md.busy && document.getElementById('ac-go').disabled", "l'ajout en cours")
    fr.locator('#ac-cancel').click()
    attendre(fr, "document.getElementById('ac-modal').hidden && AC.md === null", 'la fenêtre fermée')
    fr.evaluate("() => window.__open()")
    attendre(fr, "window.__done === 2", "l'ajout allé au bout, les deux pages lues", lu='window.__done', delai=30000)
    attendre(fr, "!previewTimer", 'au repos')
    assert fr.evaluate("() => state.charts.length") == base and [u for u in host.log[seen:] if u.endswith('.png')] == [PT + 'fiches/Caucasus/batumi_10-9.png', PT + 'fiches/Caucasus/batumi_10-9a.png']
    # Échap ferme la fenêtre, le focus revient au bouton
    open_window(fr)
    pg.keyboard.press('Escape')
    attendre(fr, "document.getElementById('ac-modal').hidden && document.activeElement.id === 'chart-ac'", 'Échap : fermée, le focus au bouton')
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('stored,asked', [('{"theatre":"Syria"}', 'Syria'), ('{"theatre":"Narnia"}', 'Caucasus'), ('{"theatre":3}', 'Caucasus'), ('pas du json', 'Caucasus')])
def test_the_theatre_is_the_one_of_mp_theatre_v1_when_it_is_one_of_the_fourteen_else_caucasus(browser, stored, asked):
    pg, fr = open_bg(browser, 1280, 800, 'simple', theatre=stored)
    assert pg.evaluate("() => localStorage.getItem('mp_theatre_v1')") == stored
    open_window(fr)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert pg.host.log == [PT + 'fiches/%s/index.json' % asked]
    assert fr.evaluate("() => document.querySelector('#ac-body .kb-achead').textContent") == ('Syrie' if asked == 'Syria' else 'Caucase') + ' · édition AC-V1.9.0, servie par l’hôte de la suite'
    if asked == 'Syria':
        choose(fr, 'LLRD', 'Ramat David')
        fr.locator('#ac-go').click()
        attendre(fr, "state.charts.length >= 2 && document.getElementById('ac-modal').hidden", 'les deux pages de Ramat David', delai=30000)
        assert fr.evaluate("() => state.charts.slice(-2).map(c => c.name)") == ['Ramat David · 10-9', 'Ramat David · 10-9A']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
@pytest.mark.parametrize('w,h', SIZES)
def test_in_english_the_title_the_buttons_the_numbers_and_add_2_charts(browser, fmt, w, h):
    touch = w < 700
    pg, fr = open_bg(browser, w, h, fmt, lang='en')
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"charts\"]').open = true; }")
    assert fr.evaluate("() => [document.getElementById('chart-add').textContent, document.getElementById('chart-ac').textContent]") == ['+ Add chart', '+ Charts…']
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#editor > details.ed-section[data-section=\"charts\"] > summary > span[data-i18n]')).filter(x => x.getClientRects().length > 0).map(x => x.textContent)") == \
        ['06 CHARTS' if fmt == 'simple' else '08 CHARTS']
    open_window(fr, touch)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Field')
    assert fr.evaluate("""() => [document.getElementById('ac-title').textContent, document.querySelector('#ac-body .kb-achead').textContent, document.getElementById('kb-q').placeholder,
      document.querySelector('#ac-body label.ui-lbl').textContent, document.getElementById('ac-cancel').textContent, document.getElementById('ac-close').getAttribute('aria-label')]""") == \
        ['DCS Airfield Charts pages', 'Caucasus · edition AC-V1.9.0, served by the suite’s host', 'Name or ICAO code', 'Field', 'Cancel', 'Close']
    choose(fr, 'batumi', 'Batumi')
    assert fr.evaluate("() => [document.querySelector('#ac-body .kb-ack').textContent, document.querySelector('#ac-body .ui-field:last-child .ui-lbl').textContent, document.getElementById('ac-go').textContent]") == \
        ['airfield · 10-9, 10-9A', 'Batumi pages', 'Add 2 charts']
    fr.locator('#ac-body [data-kbap="1"]').uncheck()
    assert fr.evaluate("() => document.getElementById('ac-go').textContent") == 'Add 1 chart'
    fr.locator('#ac-cancel').click()
    assert pg.errs == []


@needs_pw
def test_a_language_change_with_the_window_open_recomposes_it(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_window(fr)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Terrain')
    choose(fr, 'batumi', 'Batumi')
    fr.evaluate("() => setLang('en')")
    attendre(fr, "document.getElementById('ac-title').textContent === 'DCS Airfield Charts pages' && document.getElementById('ac-go').textContent === 'Add 2 charts' && !!document.querySelector('#ac-body [data-kbf][aria-pressed=\"true\"]')",
             'la fenêtre en anglais, le terrain gardé', lu="[document.getElementById('ac-title').textContent, document.getElementById('ac-go').textContent]")
    assert pg.errs == []


CONTRAST = """(sel) => { const rgba = s => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const v = m[1].split(',').map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
  const lum = c => { const f = x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  return Array.from(document.querySelectorAll(sel)).filter(e => e.getClientRects().length).map(e => { const chain = []; for (let p = e; p; p = p.parentElement) chain.unshift(p);
    let bg = [255, 255, 255]; chain.forEach(p => { const c = rgba(getComputedStyle(p).backgroundColor); if (c && c[3] > 0) bg = bg.map((v, i) => v * (1 - c[3]) + c[i] * c[3]); });
    const fg = rgba(getComputedStyle(e).color), a = fg[3], col = bg.map((v, i) => v * (1 - a) + fg[i] * a), l1 = lum(col), l2 = lum(bg);
    return Math.round((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05) * 100) / 100; }); }"""


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_the_window_reads_well_in_the_four_themes_the_touch_targets_are_44_px_and_it_fits_the_screen(browser, w, h):
    pg, fr = open_bg(browser, w, h, 'full')
    open_window(fr, w < 700)
    attendre(fr, "!!document.getElementById('kb-q')", 'le champ Terrain')
    choose(fr, 'batumi', 'Batumi')
    for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):            # le contraste de la fenêtre (4,5 : 1 au moins), dans les quatre thèmes
        fr.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        for sel in ('#ac-body .kb-achead', '#ac-body .kb-acn', '#ac-body .kb-ack', '#ac-body .kb-acpc', '#ac-body .kb-acpp', '#ac-body .ui-lbl', '#ac-title'):
            cs = fr.evaluate(CONTRAST, sel)
            assert cs and min(cs) >= 4.5, (th, sel, cs)
    fr.evaluate('() => document.body.setAttribute("data-theme", "cw-nato")')
    r = fr.evaluate("""() => { const q = s => Array.from(document.querySelectorAll(s)), p = document.querySelector('#ac-modal .ui-panel').getBoundingClientRect(), pg = document.querySelector('#ac-body .kb-acpp').getBoundingClientRect();
      return { min: Math.min.apply(null, q('#ac-body .kb-acf, #ac-body .kb-acpc, #ac-go, #ac-cancel, #ac-close').map(e => Math.round(e.getBoundingClientRect().height))), fits: p.left >= 0 && p.right <= innerWidth + 0.5 && p.bottom <= innerHeight + 0.5,
               page: [Math.round(pg.width), Math.round(pg.height)] }; }""")
    assert r['min'] >= 44 and r['fits'] and r['page'] == [84, 119], r
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('fmt', FMTS)
def test_the_focus_goes_back_to_the_button_even_when_the_opener_was_the_body(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt, host=Host())
    # Safari et Firefox macOS : le clic ne donne pas le focus au bouton, l'élément actif est body
    fr.evaluate("() => { document.activeElement.blur(); acOpen(); }")
    attendre(fr, "!document.getElementById('ac-modal').hidden && AC.opener && AC.opener.id === 'chart-ac'", 'ouverte, le repli sur le bouton')
    fr.locator('#ac-cancel').click()
    attendre(fr, "document.getElementById('ac-modal').hidden && document.activeElement.id === 'chart-ac'", 'fermée, le focus au bouton')
    assert pg.errs == []
