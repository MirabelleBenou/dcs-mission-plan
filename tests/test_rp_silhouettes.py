"""« Affichage » › Symboles › Dessin du Route Planner : « OTAN » (milsymbol, comme avant) ou « Silhouettes » (symbol_silhouettes_block.py : un dessin par code du catalogue, dans une pastille
dont la forme dit le camp), joué sur le Route Planner construit (chromium, un seul navigateur, sans réseau). Les contrôles passent par le DOM, les canevas et les fichiers, jamais par
une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import banc_outil  # noqa: E402
import banc_stockage  # noqa: E402
import test_bande_carte as bande  # noqa: E402
from banc_attente import attendre, attendre_images, viser  # noqa: E402
from test_fichier_presets_kneeboard import save_work  # noqa: E402
from test_rp_menaces import browser, needs_pw, open_rp  # noqa: E402,F401
from test_rp_profil_mission_map import ouvre, profil  # noqa: E402,F401

CAMPS = ['F', 'H', 'N', 'U']
CODES = ['GPUCI---', 'GPUCIZ--', 'GPUCA---', 'GPUCR---', 'GPUCF---', 'GPUCD---', 'GPUCVR--', 'GPUCE---', 'GPUSS---',
         'GPEVATH-', 'GPEVAI--', 'GPEWMS--', 'GPEWAH--', 'GPESR---',
         'APMF----', 'APMFF---', 'APMFA---', 'APMFB---', 'APMFC---', 'APMH----', 'APMHA---', 'CPSPR---']
COLOURS = {'F': '#1f4fa8', 'H': '#c8102e', 'N': '#2e7d32', 'U': '#8a6700'}
LAT, LON = 35.45, 36.25


def sidc(side, code, ech='-'):
    s = list((('G' if code[0] == 'C' else 'S') + side + code + '---------------')[:15])
    s[11] = ech
    return ''.join(s)


def sym(i, side='F', code='GPEVATH-', lat=LAT, lon=LON, name='', formation='', ech='-', style='fill', size='m'):
    return {'id': 's%s' % i, 'type': 'symbol', 'name': name, 'lat': lat, 'lon': lon, 'sidc': sidc(side, code, ech), 'style': style, 'size': size, 'formation': formation}


def poser(fr, items, kind='drawn'):
    """Remplace les calques par un calque de ces objets, et redessine la carte."""
    fr.evaluate("""([items, kind]) => {
        CF_LAYERS.length = 0;
        CF_LAYERS.push({ id: 'L1', name: 'x', visible: true, source: { kind: kind, file: '' }, items: items.map(cfItem) });
        drawLayers();
    }""", [items, kind])


def dessin(fr, v):
    """Le réglage posé comme par le menu (dspSetSymSet)."""
    fr.evaluate('(v) => dspSetSymSet(v)', v)
    assert fr.evaluate('DISP.symSet') == v


def menu(fr, ouvert=True):
    fr.evaluate("(o) => { if (DSP.open !== o) document.getElementById('btn-display').click(); }", ouvert)
    attendre(fr, 'DSP.open === arg', 'le menu Affichage %s' % ('ouvert' if ouvert else 'fermé'), arg=ouvert)


SEG = """() => [...document.querySelectorAll('#dsp-panel [data-ss]')].map(b => [b.getAttribute('data-ss'), b.textContent, b.getAttribute('role'), b.getAttribute('aria-checked'), b.classList.contains('on')])"""
POINT_AMBRE = "!document.getElementById('dsp-dot').hidden"
# le HTML de l'icône de chaque symbole dessiné, dans l'ordre des objets
ICONES = """() => cfGroup.getLayers().filter(l => l.options && l.options.icon && /\\bms-ic\\b/.test(l.options.icon.options.className)).map(l => { const o = l.options.icon.options;
  return { cls: o.className, html: o.html, size: o.iconSize, anchor: o.iconAnchor }; })"""


# ---------- 1. le réglage : OTAN par défaut, gardé, le point ambre, le clavier ----------
@needs_pw
def test_the_setting_defaults_to_nato_is_kept_and_shows_the_amber_dot(browser):
    pg, fr = open_rp(browser)
    assert fr.evaluate('DISP.symSet') == 'nato' and fr.evaluate(POINT_AMBRE) is False
    menu(fr)
    assert fr.evaluate(SEG) == [['nato', 'OTAN', 'radio', 'true', True], ['sil', 'Silhouettes', 'radio', 'false', False]]
    rangee = fr.evaluate("""() => { const r = document.querySelector('#dsp-panel [data-ss]').closest('.dsp-urow');
        return [r.previousElementSibling.getAttribute('data-k'), r.previousElementSibling.textContent.trim(), r.querySelector('.ui-lbl').textContent, r.nextElementSibling.getAttribute('data-k'),
          r.querySelector('.dsp-seg').getAttribute('role'), r.querySelector('.dsp-seg').getAttribute('aria-label')]; }""")
    assert rangee == ['sym', 'Symboles', 'Dessin', 'cf', 'radiogroup', 'Dessin']
    fr.locator('#dsp-panel [data-ss=sil]').click()
    attendre(fr, "DISP.symSet === 'sil' && DSP.open", 'Silhouettes choisi, le panneau resté ouvert')
    assert [x[3] for x in fr.evaluate(SEG)] == ['false', 'true'] and fr.evaluate(POINT_AMBRE) is True
    assert json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))['symSet'] == 'sil'
    # la case « Symboles » décochée : la rangée reste active
    fr.locator('#dsp-panel [data-k=sym]').click()
    attendre(fr, 'DISP.sym === false', 'les symboles masqués')
    assert fr.evaluate("() => [...document.querySelectorAll('#dsp-panel [data-ss]')].every(b => !b.disabled && !b.hasAttribute('aria-disabled'))")
    fr.locator('#dsp-panel [data-k=sym]').click()
    attendre(fr, 'DISP.sym === true', 'les symboles montrés')
    # au clavier, comme les autres segments
    fr.locator('#dsp-panel [data-ss=sil]').focus()
    pg.keyboard.press('ArrowLeft')
    assert fr.evaluate("document.activeElement.getAttribute('data-ss')") == 'nato'
    pg.keyboard.press('Enter')
    attendre(fr, "DISP.symSet === 'nato'", 'OTAN choisi au clavier')
    assert fr.evaluate(POINT_AMBRE) is False
    pg.keyboard.press('ArrowRight')
    pg.keyboard.press(' ')
    attendre(fr, "DISP.symSet === 'sil' && DSP.open", 'Silhouettes choisi au clavier')

    # le choix se garde au rechargement
    def pret(p):
        banc_outil.attendre_rp_ouvert(p, p.wait_for_selector('#iframe-rp').content_frame())
    banc_stockage.reopen(pg, pret, outil='rp')
    fr = pg.query_selector('#iframe-rp').content_frame()
    assert fr.evaluate('DISP.symSet') == 'sil' and fr.evaluate(POINT_AMBRE) is True
    # une valeur inconnue, ou absente, rend OTAN
    for stored in ('{"symSet":"app6"}', '{"symSet":true}', '{}'):
        fr.evaluate("(s) => { DISP.symSet = 'sil'; localStorage.setItem('rp_display_v1', s); loadDisplay(); }", stored)
        assert fr.evaluate('DISP.symSet') == 'nato', stored
    # en anglais
    fr.evaluate("setLang('en')")
    menu(fr)
    assert [x[1] for x in fr.evaluate(SEG)] == ['NATO', 'Silhouettes']
    assert fr.evaluate("() => { const r = document.querySelector('#dsp-panel [data-ss]').closest('.dsp-urow'); return [r.previousElementSibling.textContent.trim(), r.querySelector('.ui-lbl').textContent, t('clr.sym')]; }") == ['Symbols', 'Style', 'Symbols']
    assert pg.errs == []


# ---------- 2. les 22 symboles, les quatre camps, les deux dessins ----------
TOUS = """([codes, camps]) => { const out = [];
  ['nato', 'sil'].forEach(set => { DISP.symSet = set; camps.forEach(side => codes.forEach(code => ['fill', 'line'].forEach(style => {
    const r = symRender({ sidc: symSidc(side, code, '-'), style: style, name: '', formation: '' }, 34), x = { set: set, side: side, code: code, style: style, svg: r.svg, w: r.w, h: r.h, ax: r.ax, ay: r.ay };
    if (set === 'sil') { const d = document.createElement('div'); d.innerHTML = r.svg; const gs = d.querySelector('svg').children, f = gs[1].firstElementChild;
      x.badge = [f.tagName, f.getAttribute('d'), f.getAttribute('stroke-dasharray')]; x.fill = gs[1].getAttribute('fill'); x.ink = d.querySelector('svg').style.color; x.drawing = gs[2].innerHTML;
      const g = SIL.g[code], want = document.createElement('div'); want.innerHTML = '<svg>' + (typeof g === 'string' ? g : g[side] || g.N) + '</svg>'; x.own = want.querySelector('svg').innerHTML === x.drawing; }
    out.push(x); }))); });
  DISP.symSet = 'nato';
  return { rows: out, catalogue: [].concat(...SYM.categories.map(c => c.symboles.map(s => s.code))), drawings: Object.keys(SIL.g) }; }"""
BADGE = {'F': ['circle', None, None], 'H': ['path', 'M50 -9 109 50 50 109 -9 50z', None], 'N': ['rect', None, None], 'U': ['circle', None, '11 7']}


@needs_pw
def test_every_symbol_of_every_side_draws_in_both_styles(browser):
    pg, fr = open_rp(browser)
    got = fr.evaluate(TOUS, [CODES, CAMPS])
    assert got['catalogue'] == CODES and sorted(got['drawings']) == sorted(CODES)
    rows = got['rows']
    assert len(rows) == 22 * 4 * 2 * 2
    for r in rows:
        key = (r['set'], r['side'], r['code'], r['style'])
        assert r['svg'].startswith('<svg') and 'undefined' not in r['svg'] and 'NaN' not in r['svg'] and r['w'] > 0 and r['h'] > 0, key
    sil = {(r['side'], r['code'], r['style']): r for r in rows if r['set'] == 'sil'}
    for (side, code, style), r in sil.items():
        assert r['badge'] == BADGE[side], (side, code, r['badge'])
        assert r['own'] and r['drawing'], (side, code)
        assert (r['ax'], r['ay']) == (r['w'] / 2, r['h'] / 2)
        colour = fr.evaluate("(c) => { const e = document.createElement('i'); e.style.color = c; return e.style.color; }", COLOURS[side])
        if style == 'fill':
            assert r['fill'] == COLOURS[side] and r['ink'] == 'rgb(255, 255, 255)', (side, code)
        else:
            assert r['fill'] == '#f6f0dd' and r['ink'] == colour, (side, code)
    # l'appareil suit le camp : l'ami et l'ennemi diffèrent ; neutre et inconnu panachés (Hind, CH-47, A-10, MiG-29) ; les autres dessins ne changent pas
    d = {(side, code): r['drawing'] for (side, code, style), r in sil.items() if style == 'fill'}
    mixed = {'APMHA---': 'H', 'APMH----': 'F', 'APMFA---': 'F', 'APMFF---': 'H'}
    for code, side in mixed.items():
        assert d[('F', code)] != d[('H', code)], code
        assert d[('N', code)] == d[('U', code)] == d[(side, code)], code
    assert d[('F', 'GPUCVR--')] != d[('H', 'GPUCVR--')]
    for code in set(CODES) - set(mixed) - {'GPUCVR--'}:
        inner = {d[(side, code)] for side in CAMPS}
        assert len(inner) == 1, code
    assert pg.errs == []


# ---------- 3 et 4. OTAN comme avant ; un symbole hors du catalogue reste OTAN ----------
ATTENDU = """([items]) => items.map(it => { const o = { size: { s: 26, m: 34, l: 44 }[it.size], uniqueDesignation: it.name };
  if (it.sidc.slice(2, 5) === 'GPU') o.higherFormation = it.formation;
  o.colorMode = 'Medium'; o.infoColor = '#1a1a1a';
  if (it.style === 'line') { o.fill = false; o.strokeWidth = 4; o.monoColor = { F: '#1f4fa8', H: '#c8102e', N: '#2e7d32', U: '#a07800' }[it.sidc[1]]; }
  const sy = new ms.Symbol(it.sidc, o), z = sy.getSize(), a = sy.getAnchor();
  return { cls: 'ms-ic', html: sy.asSVG(), size: [z.width, z.height], anchor: [a.x, a.y] }; })"""


@needs_pw
def test_in_nato_the_map_is_the_milsymbol_svg_to_the_byte(browser):
    pg, fr = open_rp(browser)
    items = [sym(0, 'H', 'GPUCI---', name='1/33', formation='33', ech='E'), sym(1, 'F', 'APMHA---', name='AH', size='s'),
             sym(2, 'N', 'GPUSS---', style='line', size='l'), sym(3, 'U', 'CPSPR---', name='<b>x</b>')]
    attendu = fr.evaluate(ATTENDU, [items])
    poser(fr, items)
    assert fr.evaluate(ICONES) == attendu
    # et de retour d'un aller en silhouettes
    dessin(fr, 'sil')
    assert [x['cls'] for x in fr.evaluate(ICONES)] == ['ms-ic sil-ic'] * 4
    dessin(fr, 'nato')
    assert fr.evaluate(ICONES) == attendu
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('kind', ['drawn', 'file'])
def test_a_symbol_outside_the_catalogue_stays_nato(browser, kind):
    pg, fr = open_rp(browser)
    dessin(fr, 'sil')
    items = [sym(0, 'H', 'GPUCIA--', name='PARA'), sym(1, 'F', 'GPEVATH-', name='T')]
    attendu = fr.evaluate(ATTENDU, [items])
    poser(fr, items, kind)
    out = fr.evaluate(ICONES)
    assert out[0] == attendu[0]
    assert out[1]['cls'] == 'ms-ic sil-ic' and 'class="sil-t sil-n">T</span>' in out[1]['html']
    # un camp hors F, H, N, U : le modèle ne le lit pas ; le dessin le laisserait en OTAN
    autre = fr.evaluate("""() => { const it = { sidc: 'SAGPEVATH------', style: 'fill', name: '', formation: '' }, r = symRender(it, 34);
        return [r.labels, r.svg === new ms.Symbol(it.sidc, symOpts(it.sidc, 'fill', 34, '', '')).asSVG(), cfItem(Object.assign({ id: 'a', type: 'symbol', lat: 1, lon: 1 }, it))]; }""")
    assert autre == [None, True, None]
    assert pg.errs == []


# ---------- 5. les textes d'une silhouette ----------
TEXTES = """() => Object.fromEntries([...document.querySelectorAll('.leaflet-layers-pane .ms-ic')].map(el => {
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom, cx: r.left + r.width / 2, cy: r.top + r.height / 2 }; };
  const tags = Object.fromEntries([...el.querySelectorAll('.sil-t')].map(s => { const cs = getComputedStyle(s);
    return [s.className.split(' ')[1], { txt: s.textContent, kids: s.children.length, box: box(s), css: [cs.backgroundColor, cs.color, cs.padding, cs.fontSize, cs.fontWeight, cs.textShadow, cs.pointerEvents] }]; }));
  return [el.getAttribute('data-cf-id').slice(1), { svg: box(el.querySelector('svg')), tags: tags, title: el.getAttribute('title') }]; }))"""


@needs_pw
def test_the_name_the_formation_and_the_echelon_of_a_silhouette(browser):
    pg, fr = open_rp(browser)
    dessin(fr, 'sil')
    poser(fr, [sym('full', 'H', 'GPUCI---', LAT, LON, name='<b>x</b>', formation='33', ech='E'),
               sym('friend', 'F', 'GPUCR---', LAT, LON + .1, name='RECO', formation='4', ech='D'),
               sym('bare', 'F', 'GPUCA---', LAT - .1, LON),
               sym('equip', 'H', 'GPEVATH-', LAT - .1, LON + .1, name='T-72', formation='9', ech='F'),
               sym('blank', 'N', 'GPUSS---', LAT - .2, LON, name='  ', formation='  ')])
    viser(fr, LAT - .1, LON + .05, 10)
    attendre_images(fr, 2)
    got = fr.evaluate(TEXTES)
    assert {k: {c: v['txt'] for c, v in g['tags'].items()} for k, g in got.items()} == {
        'full': {'sil-e': 'Cie', 'sil-n': '<b>x</b>', 'sil-f': '33'}, 'friend': {'sil-e': 'Pel', 'sil-n': 'RECO', 'sil-f': '4'},
        'bare': {}, 'equip': {'sil-n': 'T-72'}, 'blank': {}}
    assert got['full']['title'] == '<b>x</b>'
    for k in ('full', 'friend'):
        svg, tags = got[k]['svg'], got[k]['tags']
        assert all(v['kids'] == 0 for v in tags.values())
        for v in tags.values():
            assert v['css'] == ['rgba(240, 232, 214, 0.86)', 'rgb(31, 28, 22)', '0px 4px', '12px', '600', 'none', 'none'], v['css']
        n, f, e = tags['sil-n']['box'], tags['sil-f']['box'], tags['sil-e']['box']
        assert n['r'] <= svg['l'] and abs(n['cy'] - svg['cy']) <= 1, (n, svg)
        assert f['l'] >= svg['r'] and abs(f['cy'] - svg['cy']) <= 1, (f, svg)
        assert e['b'] <= svg['t'] and abs(e['cx'] - svg['cx']) <= 1, (e, svg)
    # l'étiquette ne prend pas le toucher
    n = got['full']['tags']['sil-n']['box']
    assert fr.evaluate("([x, y]) => !document.elementFromPoint(x, y).closest('.ms-ic')", [n['cx'], n['cy']])
    # l'échelon suit la langue
    fr.evaluate("setLang('en')")
    attendre(fr, "[...document.querySelectorAll('.leaflet-layers-pane .sil-e')].map(e => e.textContent).join() === 'Coy,Plt'", 'les échelons en anglais')
    assert pg.errs == []


# ---------- 6. l'ancre et le toucher ----------
@needs_pw
def test_the_centre_of_the_badge_is_on_the_point_and_a_click_opens_the_sheet(browser):
    pg, fr = open_rp(browser)
    dessin(fr, 'sil')
    cas = [(side, size) for side in CAMPS for size in ('s', 'm', 'l')]
    items = [sym(i, side, 'APMHA---' if i % 2 else 'GPUCI---', LAT - .06 * (i // 4), LON + .09 * (i % 4), name='n%d' % i, size=size) for i, (side, size) in enumerate(cas)]
    poser(fr, items)
    viser(fr, LAT - .06, LON + .135, 10)
    attendre_images(fr, 2)
    ecarts = fr.evaluate("""(items) => items.map(it => { const el = document.querySelector('[data-cf-id="' + it.id + '"]'), badge = el.querySelector('svg').children[1].firstElementChild.getBoundingClientRect();
        const p = map.latLngToContainerPoint([it.lat, it.lon]), m = map.getContainer().getBoundingClientRect();
        return [badge.left + badge.width / 2 - m.left - p.x, badge.top + badge.height / 2 - m.top - p.y, badge.width]; })""", items)
    assert len(ecarts) == 12 and all(abs(dx) <= 1 and abs(dy) <= 1 and w > 20 for dx, dy, w in ecarts), ecarts
    assert [round(w) for _, _, w in ecarts[:3]] == sorted(round(w) for _, _, w in ecarts[:3])          # P, M, G
    # le clic ouvre la fiche du symbole
    fr.locator('[data-cf-id="s4"] svg').click()
    attendre(fr, "!!document.querySelector('.cf-popup')", 'la fiche ouverte')
    assert 'n4' in fr.evaluate("document.querySelector('.cf-popup').textContent")
    assert pg.errs == []


# ---------- 7. la grille du catalogue ----------
GRILLE = """() => [...document.querySelectorAll('#dr-sheet .ms-cat button')].map(b => { const s = b.querySelector('svg'); return { code: b.getAttribute('data-v'), html: s.outerHTML, sil: !!s.style.getPropertyValue('--fond') }; })"""


@needs_pw
def test_the_catalogue_grid_follows_the_setting_and_the_sheet_stays_open(browser):
    pg, fr = open_rp(browser)
    poser(fr, [sym('a', 'H', 'GPEWMS--', name='SA-8')])
    fr.evaluate("setTapMode('draw')")
    attendre(fr, "tapMode === 'draw'", 'le mode Dessin')
    fr.evaluate("() => { drSelect('L1', 'sa'); DR.sheet = true; drSyncUi(); }")
    attendre(fr, "!document.getElementById('dr-sheet').hidden && !!document.querySelector('#dr-sheet .ms-cat')", 'la fiche du symbole')
    fr.locator('#dr-sheet [data-f=cat][data-v=air]').click()
    nato = fr.evaluate(GRILLE)
    assert [x['code'] for x in nato] == CODES[14:21] and not any(x['sil'] for x in nato)
    menu(fr)
    fr.locator('#dsp-panel [data-ss=sil]').click()
    attendre(fr, "DISP.symSet === 'sil'", 'Silhouettes')
    sil = fr.evaluate(GRILLE)
    assert fr.evaluate("DSP.open && DR.sheet && !document.getElementById('dr-sheet').hidden && DR.sel.id === 'sa'")
    assert [x['code'] for x in sil] == [x['code'] for x in nato] and all(x['sil'] and 'M50 -9 109 50 50 109 -9 50z' in x['html'] for x in sil)      # le camp choisi : ennemi
    fr.locator('#dsp-panel [data-ss=nato]').click()
    attendre(fr, "DISP.symSet === 'nato'", 'OTAN')
    assert fr.evaluate(GRILLE) == nato
    assert pg.errs == []


# ---------- 8. une bande de carte en silhouettes ----------
ESPION = """() => { window.__asCanvas = 0; const a = ms.Symbol.prototype.asCanvas; ms.Symbol.prototype.asCanvas = function (s) { window.__asCanvas++; return a.call(this, s); };
  window.__lu = [];
  const draw = window.bndDrawLayers;
  window.bndDrawLayers = (g, geo, cache) => {
    draw(g, geo, cache);
    const m = g.getTransform(), s = geo.s, px = (x, y) => Array.from(g.getImageData(Math.round(m.a * x + m.c * y + m.e), Math.round(m.b * x + m.d * y + m.f), 1, 1).data).slice(0, 3);
    CF_LAYERS[0].items.forEach(it => {
      const q = bndP(geo, it.lat, it.lon), r = symRender(it, symPx(it.size)), y = q.y, lx = q.x - (r.w / 2 + 3) * s;
      /* la pastille, à côté du dessin : à 48 unités du centre sur les 128 d'un losange */
      const badge = px(q.x - 0.375 * r.w * s, y);
      /* l'étiquette du nom : son papier et son encre */
      let ink = 0, paper = 0;
      for (let dx = 2; dx < 26; dx++) for (let dy = -6; dy <= 6; dy++) { const c = px(lx - dx * s, y + dy * s); if (c[0] < 90 && c[1] < 90 && c[2] < 90) ink++; if (c[0] > 228 && c[1] > 220 && c[2] > 200) paper++; }
      window.__lu.push({ badge: badge, ink: ink, paper: paper });
    });
  }; }"""


@needs_pw
def test_a_map_strip_draws_the_silhouettes_without_milsymbol_canvas(browser):
    pg = bande.open_shell(browser, 1280, 800)
    fr = bande.open_rp(pg)
    a, b = bande.ROUTE['points'][2], bande.ROUTE['points'][3]
    poser(fr, [sym('t', 'H', 'GPEVATH-', (a['lat'] + b['lat']) / 2, (a['lon'] + b['lon']) / 2 + .03, name='MMMM', size='l')])
    dessin(fr, 'sil')
    fr.evaluate(ESPION)
    bande.menu_and_window(fr)
    bande.only(fr, [3])
    with pg.expect_download(timeout=120000) as dl:
        fr.locator('#bnd-zip').click()
    dl.value.path()
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'la bande rendue', delai=60000)
    assert fr.evaluate('window.__asCanvas') == 0
    lu = fr.evaluate('window.__lu')
    assert len(lu) == 1 and bande.near(lu[0]['badge'], bande.rgb(COLOURS['H']), 12), lu
    assert lu[0]['ink'] > 10 and lu[0]['paper'] > 40, lu
    # témoin : en OTAN, le même tracé passe par asCanvas
    dessin(fr, 'nato')
    fr.evaluate("""() => { const cv = document.createElement('canvas'); cv.width = cv.height = 100;
        const r = symRender(CF_LAYERS[0].items[0], 44); cv.getContext('2d').drawImage(r.canvas(1), 0, 0); }""")
    assert fr.evaluate('window.__asCanvas') == 1
    assert pg.errs == []


# ---------- 9. le fichier de travail ----------
@needs_pw
def test_the_work_file_is_the_same_in_both_styles(browser):
    pg, fr = open_rp(browser, shell=True)
    poser(fr, [sym('a', 'H', 'GPUCI---', name='1/33', formation='33', ech='E')])
    fr.evaluate('persistLayers()')
    files = []
    for v in ('sil', 'nato'):
        dessin(fr, v)
        d = json.loads(save_work(pg))
        del d['createdAt']
        files.append(d)
    assert files[0] == files[1]
    texte = json.dumps(files[0])
    assert 'route_layers_v1' in files[0]['keys'] and 'symSet' not in texte and 'rp_display_v1' not in texte


# ---------- 10. le profil Mission Map ----------
@needs_pw
def test_the_mission_map_profile_has_no_row_and_no_silhouette(ouvre):
    pg = ouvre(seed=('mm.rp_display_v1', '{"symSet":"sil"}'))
    assert pg.evaluate('DISP.symSet') == 'sil'                          # la clé est lue, sans effet
    poser(pg, [sym('a', 'H', 'GPEVATH-', name='T')])
    icones = pg.evaluate(ICONES)
    assert [x['cls'] for x in icones] == ['ms-ic'] and pg.evaluate("document.querySelectorAll('.sil-ic, .sil-t').length") == 0
    assert icones[0]['html'] == pg.evaluate("new ms.Symbol(CF_LAYERS[0].items[0].sidc, symOpts(CF_LAYERS[0].items[0].sidc, 'fill', 34, 'T', '')).asSVG()")
    menu(pg)
    assert pg.evaluate("[document.querySelectorAll('#dsp-panel [data-ss]').length, !!document.querySelector('#dsp-panel [data-k=sym]')]") == [0, True]
    assert pg.evaluate(POINT_AMBRE) is False
    assert pg.errs == []
