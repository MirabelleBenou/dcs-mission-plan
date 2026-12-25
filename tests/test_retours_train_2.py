"""Les retours du kneeboard et nos tuiles, au navigateur, à 1 280 × 800 et 360 × 780 seulement : l'Emport pleine largeur et les réglages alignés du Flight Configurator, l'aperçu d'une page
du kneeboard, et l'édition et les passages de nos tuiles dans le Route Planner (fichier tuiles.json). Aucun réseau : le banc (Bench de test_rp_menaces) sert les tuiles et les fichiers tuiles.json.
Les contrôles passent par le DOM, les requêtes et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import base64
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tests' / 'fixtures' / 'rp_papier'))
from banc_attente import attendre  # noqa: E402
import test_bande_carte as BC  # noqa: E402
import test_kneeboard as KB  # noqa: E402
import test_rp_tuiles_syria as TS  # noqa: E402
from test_kneeboard import open_shell, open_tool, needs_pw, browser  # noqa: E402,F401
from test_rp_tuiles_syria import open_rp, close, choose, set_theatre, pose, serve_tiles, tile_urls, ALT, SAT, PT, TILE, CORS, JSON_CORS  # noqa: E402,F401

SIZES = [(1280, 800), (360, 780)]


# ------------------------------------------------------------------------------------------------------------------ l'Emport pleine largeur
@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_the_loadout_drawing_takes_the_width_of_the_box_and_the_list_is_below(browser, w, h):
    pg = open_shell(browser, w, h, groups=('fl',))
    fc = open_tool(pg, 'fc')
    attendre(fc, "!!document.getElementById('cmp-wrap') && document.getElementById('cmp-wrap').getBoundingClientRect().width > 0", "l'emport dessiné")
    g = fc.evaluate("""() => { const bc = document.querySelector('#blk-cmp > .fc-bc'), cs = getComputedStyle(bc), r = bc.getBoundingClientRect(),
        inner = r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - parseFloat(cs.borderLeftWidth) - parseFloat(cs.borderRightWidth),
        a = document.getElementById('cmp-wrap').getBoundingClientRect(), l = document.getElementById('cmp-list').getBoundingClientRect();
      return { dw: Math.abs(a.width - inner), below: l.top >= a.bottom - 1, left: Math.abs(l.left - a.left), lw: Math.abs(l.width - a.width) }; }""")
    assert g['dw'] <= 2 and g['below'], g
    assert pg.errs == []
    pg.context.close()


# ------------------------------------------------------------------------------------------------------------------ les réglages alignés
ROWS = """() => { const rows = new Map(); document.querySelectorAll('.fc-set > .ed-field').forEach(e => { const k = Math.round(e.getBoundingClientRect().top), i = e.querySelector('input:not([type=range])'), b = e.querySelector('.fc-bar');
  if (!rows.has(k)) rows.set(k, []); rows.get(k).push({ top: i.getBoundingClientRect().top, bottom: i.getBoundingClientRect().bottom, bar: b ? b.getBoundingClientRect().top : null, field: e.getBoundingClientRect().height,
    label: e.querySelector('label').textContent.trim(), lines: Math.round(e.querySelector('label').getBoundingClientRect().height / 15) }); }); return [...rows.values()]; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w,h', SIZES)
def test_the_settings_of_a_row_line_up_for_both_aircraft(browser, w, h, lang):
    pg = open_shell(browser, w, h, lang=lang, groups=('fl',))
    fc = open_tool(pg, 'fc')
    # le groupe d'exemple a deux Mi-24P ; la seconde unité devient un Ka-50 III (le cas de la capture : « Leurres · max 128 » sur une ligne)
    fc.evaluate("() => { changeUnitType(S.flights[0], 0, 1, { value: 'Ka-50_3' }); }")          # l'unité a des radios : la confirmation du changement de type
    attendre(fc, "!!document.querySelector('.ui-btn.primary.danger')", 'la confirmation du changement de type')
    fc.evaluate("() => document.querySelector('.ui-btn.primary.danger').click()")
    attendre(fc, "S.flights[0].units[1].type === 'Ka-50_3'", 'la seconde unité en Ka-50 III', lu='S.flights[0].units.map(u => u.type)')
    for ui, ty in ((0, 'Mi-24P'), (1, 'Ka-50_3')):
        fc.evaluate('(u) => { selectUnit(0, u); }', ui)
        attendre(fc, "!!document.querySelector('.fc-set') && selUnit().u.type === arg", "l'unité choisie, ses réglages", arg=ty)
        rows = fc.evaluate(ROWS)
        assert rows and sum(len(r) for r in rows) >= 3, rows
        for r in rows:
            assert max(c['top'] for c in r) - min(c['top'] for c in r) <= 1, (ty, w, lang, r)
            assert max(c['bottom'] for c in r) - min(c['bottom'] for c in r) <= 1, (ty, w, lang, r)
            bars = [c['bar'] for c in r if c['bar'] is not None]
            assert max(bars) - min(bars) <= 1, (ty, w, lang, r)
            assert max(c['field'] for c in r) - min(c['field'] for c in r) <= 1, (ty, w, lang, r)
            assert all(c['bar'] is None or c['bar'] >= c['bottom'] for c in r)         # la barre suit son champ
    assert pg.errs == []
    pg.context.close()


# ------------------------------------------------------------------------------------------------------------------ l'aperçu d'une page du kneeboard
PKG = {'fr': ' · telle qu’elle partira dans le paquet (JPEG 1 414 × 2 000)', 'en': ' · as it will go in the package (JPEG 1,414 × 2,000)'}
TXT = {'fr': {'img': 'Image · gardée dans ce navigateur', 'sent': 'Envoyée du Datacard Generator · perdue au rechargement', 'dg': 'Datacard Generator · fait à l’export',
              'bg': 'Briefing Generator · fait à l’export', 'absent': 'Image · absente de ce navigateur', 'lost': 'Envoyée du Briefing Generator · perdue : à renvoyer',
              'absentmsg': 'Cette page n’est pas dans ce navigateur.', 'lostmsg': 'Page perdue au rechargement : à renvoyer.', 'shell': 'Cette page se fait à l’export, dans la suite.',
              'card': 'Cette page ne se rend plus (la carte n’existe plus).', 'prev': '← Précédente', 'next': 'Suivante →'},
       'en': {'img': 'Image · kept in this browser', 'sent': 'Sent from the Datacard Generator · lost on reload', 'dg': 'Datacard Generator · made at export',
              'bg': 'Briefing Generator · made at export', 'absent': 'Image · not in this browser', 'lost': 'Sent from the Briefing Generator · lost: send it again',
              'absentmsg': 'This page is not in this browser.', 'lostmsg': 'Page lost on reload: send it again.', 'shell': 'This page is made at export, in the suite.',
              'card': 'This page can no longer be rendered (the card no longer exists).', 'prev': '← Previous', 'next': 'Next →'}}
# les URL d'objet créées et révoquées par le cadre du Flight Configurator, à partir de là
HOOK = """() => { window.__ou = { made: [], revoked: [] }; const C = URL.createObjectURL, R = URL.revokeObjectURL;
  URL.createObjectURL = function (b) { const u = C.apply(this, arguments); window.__ou.made.push(u); return u; };
  URL.revokeObjectURL = function (u) { window.__ou.revoked.push(u); return R.apply(this, arguments); }; }"""
LEFT_OVER = "() => window.__ou.made.filter(u => window.__ou.revoked.indexOf(u) < 0).sort()"
PAGE = """() => { const m = document.getElementById('kbv-modal'); if (!m) return null; const im = m.querySelector('.kbv-stage img'), msg = m.querySelector('.kbv-msg'), p = m.querySelector('.ui-panel').getBoundingClientRect(),
  r = im ? im.getBoundingClientRect() : null;
  return { n: m.querySelector('.kbv-n').textContent, title: m.querySelector('.kbv-t').textContent, state: m.querySelector('.kbv-s').textContent, pos: m.querySelector('.kbv-pos').textContent,
    prev: [m.querySelector('.kbv-prev').textContent, m.querySelector('.kbv-prev').disabled], next: [m.querySelector('.kbv-next').textContent, m.querySelector('.kbv-next').disabled],
    msg: msg ? msg.textContent : null, img: im ? [im.naturalWidth, im.naturalHeight, im.complete, im.currentSrc.slice(0, 5)] : null,
    rect: r ? [r.left, r.top, r.right, r.bottom] : null, panel: [p.left, p.top, p.right, p.bottom], win: [innerWidth, innerHeight],
    fits: !r || (r.left >= p.left - 1 && r.right <= p.right + 1 && r.top >= p.top - 1 && r.bottom <= p.bottom + 1 && r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth),
    ratio: r ? r.width / r.height : null, sw: document.documentElement.scrollWidth <= innerWidth }; }"""
SEND = """async (title) => { const c = document.createElement('canvas'); c.width = 1414; c.height = 2000; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 1414, 2000);
  x.fillStyle = '#a9c2a0'; x.fillRect(60, 60, 1294, 110); const b = await new Promise(r => c.toBlob(r, 'image/png')); return await window.MP_KB_RECEIVE('dg', [{ title: title, png: b }]); }"""


def preview_group(pg, fc):
    """Six pages : un fichier gardé (img), une page envoyée, une page du DG et une du BG (rendues par le shell), un fichier absent, une page envoyée perdue."""
    add_files = KB.add_files
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': KB.LAND}], 1)
    assert fc.evaluate(SEND, 'Carte envoyée') == {'n': 1, 'group': 'CAESAR'}
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 2", 'deux lignes')
    ref = pg.evaluate("async () => (await MP_KB_TOOL('dg', { op: 'list' })).cards.filter(c => c.cs === 'CAESAR')[0].ref")
    fc.evaluate("""(ref) => { const f = S.flights[S.sel.f];
      f.kneeboard = f.kneeboard.concat([{ id: 'kbD', src: 'dg', card: ref, cs: 'CAESAR', page: 1, title: 'Datacard CAESAR — page 1 sur 2' }, { id: 'kbB', src: 'bg', page: 1, title: 'Briefing STEPPE WIND — page 1' },
        { id: 'kbI', src: 'img', title: 'photo.png' }, { id: 'kbL', src: 'sent', tool: 'bg', title: 'Carte perdue' }]);
      KB.have.set('kbI', false); renderAll(); }""", ref)
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 6", 'les six lignes')


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w,h', SIZES)
def test_the_preview_of_a_kneeboard_page(browser, w, h, lang):
    X = TXT[lang]
    pg = open_shell(browser, w, h, lang=lang)
    fc = open_tool(pg, 'fc')
    preview_group(pg, fc)
    fc.evaluate(HOOK)
    work = fc.evaluate("() => JSON.stringify(S.flights)")                       # le travail : rien n'y change
    # la vignette garde son dessin (34 × 48) et sa zone de toucher fait 44 px de large au moins : un point 21 px de chaque côté de son centre est encore elle
    th = fc.evaluate("""() => { const e = document.querySelector('#blk-kb .kb-row:nth-child(1) .kb-th'); e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(), y = (r.top + r.bottom) / 2, cx = (r.left + r.right) / 2;
      return [Math.round(r.width), Math.round(r.height)].concat([cx - 21.5, cx + 21.5].map(x => { const o = document.elementFromPoint(x, y); return !!o && o.closest('.kb-th') === e; })); }""")
    assert th == [34, 48, True, True], th
    # toucher la vignette de la première ligne : la fenêtre, la page entière, l'en-tête
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-th').click()
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete", 'la page gardée affichée', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert fc.evaluate("() => document.getElementById('kbv-modal').classList.contains('ui-modal') && document.querySelectorAll('.ui-modal:not([hidden])').length") == 1
    assert (g['n'], g['title'], g['state'], g['pos']) == ('01', 'paysage.png', X['img'] + PKG[lang], '1 / 6'), g
    assert g['prev'] == [X['prev'], True] and g['next'] == [X['next'], False], g
    assert g['img'][:3] == [1414, 2000, True] and g['fits'] and abs(g['ratio'] - 1414 / 2000) < 0.01 and g['sw'], g           # la page entière, dans la fenêtre
    # les cibles : 44 px
    t44 = fc.evaluate("() => ['#kbv-modal .ui-close', '#kbv-modal .kbv-prev', '#kbv-modal .kbv-next'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    assert all(a >= 44 and b >= 44 for a, b in t44), t44
    # → la page envoyée (en mémoire)
    fc.locator('#kbv-modal .kbv-next').click()
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '2 / 6' && !!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete", 'la page envoyée', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['title'], g['state']) == ('02', 'Carte envoyée', X['sent'] + PKG[lang]) and g['img'][:3] == [1414, 2000, True] and g['fits'], g
    # → la page du DG, rendue par le shell, puis mise en JPEG 1 414 × 2 000 ; son URL d'objet est à elle
    pg.keyboard.press('ArrowRight')
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '3 / 6' && !!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete", 'la page du DG rendue', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['title'], g['state']) == ('03', 'Datacard CAESAR — page 1 sur 2', X['dg'] + PKG[lang]), g
    assert g['img'] == [1414, 2000, True, 'blob:'] and g['fits'] and g['prev'][1] is False, g
    dg_url = fc.evaluate("() => document.querySelector('#kbv-modal .kbv-stage img').src")
    assert dg_url in fc.evaluate(LEFT_OVER)
    # → la page du BG : l'URL de la page du DG est révoquée au changement de page
    pg.keyboard.press('ArrowRight')
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '4 / 6' && !!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete && document.querySelector('#kbv-modal .kbv-stage img').currentSrc.slice(0, 5) === 'blob:'",
             'la page du BG rendue', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['state']) == ('04', X['bg'] + PKG[lang]) and g['img'][:3] == [1414, 2000, True], g
    assert dg_url not in fc.evaluate(LEFT_OVER) and dg_url in fc.evaluate("() => window.__ou.revoked")
    # → le fichier absent, puis la page envoyée perdue : le texte à la place de l'image
    fc.locator('#kbv-modal .kbv-next').click()
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '5 / 6' && !!document.querySelector('#kbv-modal .kbv-msg')", 'le fichier absent', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['state'], g['msg'], g['img']) == ('05', X['absent'] + PKG[lang], X['absentmsg'], None), g
    pg.keyboard.press('ArrowRight')
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '6 / 6' && !!document.querySelector('#kbv-modal .kbv-msg')", 'la page perdue', lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['state'], g['msg']) == ('06', X['lost'] + PKG[lang], X['lostmsg']), g
    # au bout, Suivante est inactive et → ne fait rien
    assert g['next'][1] is True and g['prev'][1] is False
    pg.keyboard.press('ArrowRight')
    assert fc.evaluate(PAGE)['pos'] == '6 / 6'
    pg.keyboard.press('ArrowLeft')
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '5 / 6'", 'la page précédente')
    # Échap ferme : la fenêtre part, le travail ne change pas, aucune URL d'objet créée depuis l'ouverture ne reste (celles des vignettes, plus anciennes, ne sont pas touchées)
    pg.keyboard.press('Escape')
    attendre(fc, "!document.getElementById('kbv-modal')", 'la fenêtre fermée')
    assert fc.evaluate("() => JSON.stringify(S.flights)") == work
    assert fc.evaluate(LEFT_OVER) == [], fc.evaluate(LEFT_OVER)
    assert fc.evaluate("() => document.activeElement.closest('.kb-row') && document.activeElement.closest('.kb-row').getAttribute('data-kb')") == fc.evaluate("() => kbLines(S.flights[S.sel.f])[0].id")       # le focus revient à la ligne d'où l'on est venu
    # le titre d'une ligne ouvre aussi ; la croix ferme ; le fond ferme ; le retour du téléphone ferme
    fc.locator('#blk-kb .kb-row:nth-child(3) .kb-tx').click()
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos') && document.querySelector('#kbv-modal .kbv-pos').textContent === '3 / 6'", 'la page 3 ouverte par son titre')
    fc.locator('#kbv-modal .ui-close').click()
    attendre(fc, "!document.getElementById('kbv-modal')", 'fermée par la croix')
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-tx').click()
    attendre(fc, "!!document.getElementById('kbv-modal')", 'rouverte')
    attendre(fc, 'KBV.md && performance.now() - KBV.md.at > 400', "la garde du fond passée (le fond ne ferme qu'après le geste qui a ouvert : 400 ms)", lu='KBV.md && performance.now() - KBV.md.at')
    fc.evaluate("() => document.querySelector('#kbv-modal .ui-backdrop').click()")
    attendre(fc, "!document.getElementById('kbv-modal')", 'fermée par le fond')
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-tx').click()
    attendre(fc, "!!document.getElementById('kbv-modal')", 'rouverte pour le retour')
    attendre(pg, "history.state && history.state.mp === 2", "le niveau « fenêtre » posé par le shell", lu='history.state')
    pg.evaluate('() => history.back()')
    attendre(fc, "!document.getElementById('kbv-modal')", 'fermée par le retour du téléphone', delai=20000)
    assert fc.evaluate(LEFT_OVER) == []
    assert fc.evaluate("() => JSON.stringify(S.flights)") == work
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_preview_outside_the_shell_and_with_a_page_that_no_longer_renders(browser, lang):
    X = TXT[lang]
    pg = open_shell(browser, 1280, 800, lang=lang)
    fc = open_tool(pg, 'fc')
    preview_group(pg, fc)
    # la carte de la datacard n'existe plus : la raison de l'export (kb.why.card)
    fc.evaluate("() => { const l = kbLines(S.flights[S.sel.f]).find(x => x.id === 'kbD'); l.card = 'nope'; l.cs = 'AUTRE'; }")
    fc.locator('#blk-kb .kb-row:nth-child(3) .kb-th').click()
    attendre(fc, "document.querySelector('#kbv-modal .kbv-msg').textContent === arg", 'la page qui ne se rend plus', arg=X['card'], lu='(' + PAGE + ')()')
    assert fc.evaluate(PAGE)['img'] is None
    pg.keyboard.press('Escape')
    attendre(fc, "!document.getElementById('kbv-modal')", 'fermée')
    # hors du shell : les pages du BG et du DG se font à l'export
    fc.evaluate("() => { window.kbInShell = () => false; }")
    fc.locator('#blk-kb .kb-row:nth-child(4) .kb-th').click()
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-msg') && document.querySelector('#kbv-modal .kbv-msg').textContent === arg", 'hors du shell', arg=X['shell'], lu='(' + PAGE + ')()')
    pg.keyboard.press('ArrowLeft')
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '3 / 6' && document.querySelector('#kbv-modal .kbv-msg').textContent === arg", 'le DG aussi', arg=X['shell'])
    assert pg.errs == []
    pg.context.close()


CONTRAST_SEL = '#kbv-modal .kbv-n, #kbv-modal .kbv-t, #kbv-modal .kbv-s, #kbv-modal .kbv-msg, #kbv-modal .kbv-pos, #kbv-modal .kbv-nav .ui-btn:not(:disabled), #kbv-modal .ui-close'


@needs_pw
@pytest.mark.parametrize('w,h', [(1280, 800), (360, 780), (345, 590)])
def test_the_preview_keeps_its_contrast_in_the_four_themes(browser, w, h):
    pg = open_shell(browser, w, h)
    fc = open_tool(pg, 'fc')
    fc.evaluate(KB.SEED_LINES)
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 6", 'les six lignes')
    fc.locator('#blk-kb .kb-row:nth-child(6) .kb-th').click()          # le fichier absent : le texte à la place de l'image
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-msg')", 'le texte du fichier absent')
    for th in ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east'):
        fc.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        cs = fc.evaluate(KB.CONTRAST, CONTRAST_SEL)
        assert len(cs) >= 6 and min(cs) >= 4.5, (th, cs)
    pg.keyboard.press('Escape')
    assert pg.errs == []
    pg.context.close()


# ------------------------------------------------------------------------------------------------------------------ nos tuiles : l'édition et les passages
def doc(layer, ed, ext, passages=None, **over):
    d = {'format': 'dcs-tiles-layer-v1', 'couche': layer.split('-')[0], 'theatre': 'syria', 'edition': ed, 'ext': ext, 'zones': [], 'nom': 'inconnu',
         'passages': passages if passages is not None else [
             {'nom': 'large', 'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': [[30.2, 27.7], [39.3, 44.1]]},
             {'nom': 'fin', 'minNativeZoom': 14, 'maxNativeZoom': 15, 'bounds': [[31.0, 32.1], [38.25, 41.15]]}]}
    d.update(over)
    return d


EDITIONS = {'alt-syria': ('20261121', 'png'), 'sat-syria': ('20261128', 'webp')}
WIDE = [[30.2, 27.7], [39.3, 44.1]]
FINE = [[31.0, 32.1], [38.25, 41.15]]


class Files:
    """Les fichiers tuiles.json du banc : dossier de la couche → (statut, corps) ; held : les réponses gardées jusqu'à release()."""
    def __init__(self):
        self.docs = {k: (200, json.dumps(doc(k, *v))) for k, v in EDITIONS.items()}
        self.hold = False
        self.held = []
        self.hold_tiles = False          # les tuiles aussi : gardées jusqu'à release_tiles()
        self.tiles_held = []

    def release(self):
        for route, st, body in self.held:
            route.fulfill(status=st, headers=JSON_CORS, body=body)
        self.held = []

    def release_tiles(self):
        self.hold_tiles = False
        for route in self.tiles_held:
            route.fulfill(status=200, headers=CORS, body=TILE)
        self.tiles_held = []


def serve(pg, files):
    base = pg.bench.handler

    def h(route):
        url = route.request.url
        if url.startswith(PT + 'alt-syria/') or url.startswith(PT + 'sat-syria/'):
            pg.bench.log.append(url)
            if url.endswith('/tuiles.json'):
                st, body = files.docs.get(url[len(PT):].split('/')[0], (404, ''))
                if files.hold:
                    files.held.append((route, st, body))
                    return
                return route.fulfill(status=st, headers=JSON_CORS, body=body)
            if files.hold_tiles:
                files.tiles_held.append(route)
                return
            return route.fulfill(status=200, headers=CORS, body=TILE)
        return base(route)
    pg.unroute('**/*')
    pg.route('**/*', h)


LAYERS = "__RP.baseLayers.map(l => [l.options.minNativeZoom, l.options.maxNativeZoom, l.options.maxZoom, l.options.minZoom, l.options.bounds[0].concat(l.options.bounds[1]), l._url])"


def layers(fr, n):
    attendre(fr, "__RP.baseLayers.length === arg", '%d couches posées' % n, arg=n, lu="__RP.baseLayers.map(l => l._url)", delai=20000)
    return fr.evaluate(LAYERS)


def asked(pg, name):
    return [u for u in pg.bench.log if u == PT + name + '/tuiles.json']


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_a_file_with_two_passes_gives_two_layers_with_their_zooms_bounds_and_edition_and_is_read_once(browser, w, h):
    pg, fr = open_rp(browser, w, h, touch=w < 700)
    files = Files()
    serve(pg, files)
    assert fr.evaluate("S.theatre") == 'Syria'
    # Carte DCS : une couche par passage, dans l'ordre du fichier ; le second prend son minNativeZoom pour minZoom
    choose(fr, 'dcs')
    got = layers(fr, 2)
    assert got == [[8, 13, 18, 0, WIDE[0] + WIDE[1], ALT + '{z}/{x}/{y}.png?e=20261121'], [14, 15, 18, 14, FINE[0] + FINE[1], ALT + '{z}/{x}/{y}.png?e=20261121']], got
    # Satellite : son édition, son extension
    choose(fr, 'sat')
    got = layers(fr, 2)
    assert [g[5] for g in got] == [SAT + '{z}/{x}/{y}.webp?e=20261128'] * 2 and [g[:4] for g in got] == [[8, 13, 18, 0], [14, 15, 18, 14]], got
    # deux changements de fond de plus : toujours une seule requête du fichier par couche
    choose(fr, 'dcs')
    layers(fr, 2)
    choose(fr, 'sat')
    layers(fr, 2)
    assert len(asked(pg, 'alt-syria')) == 1 and len(asked(pg, 'sat-syria')) == 1, [u for u in pg.bench.log if u.endswith('tuiles.json')]
    # les tuiles : celles du passage large (z8-z13) partout où il est servi, celles du fin (z14-z15) dans son emprise seule, toutes avec ?e=
    choose(fr, 'dcs')
    layers(fr, 2)
    n0 = len(pg.bench.log)
    pose(fr, 33.5, 36.3, 12)
    z12 = tile_urls(pg.bench.log, n0)
    assert z12 and all('/12/' in u and u.endswith('.png?e=20261121') for u in z12), z12[:3]
    n1 = len(pg.bench.log)
    pose(fr, 36.2, 37.2, 15)                       # dans l'emprise du passage fin : z13 (large, agrandi) et z15 (fin)
    zs = {int(u[len(ALT):].split('/')[0]) for u in tile_urls(pg.bench.log, n1)}
    assert zs == {13, 15} and all(u.endswith('.png?e=20261121') for u in tile_urls(pg.bench.log, n1))
    n2 = len(pg.bench.log)
    pose(fr, 30.6, 29.0, 15)                       # dans le large, hors du fin (au sud de 31,00 N) : pas de z15
    zs = {int(u[len(ALT):].split('/')[0]) for u in tile_urls(pg.bench.log, n2)}
    assert zs == {13}, zs
    n3 = len(pg.bench.log)
    pose(fr, 28.0, 29.0, 12, attend=False)         # hors de tout passage : rien
    assert tile_urls(pg.bench.log, n3) == [], tile_urls(pg.bench.log, n3)
    # la même attribution qu'avant
    assert TS.ED_FR in TS.attribution(fr).replace(' ', ' ')
    assert pg.errs == []
    close(pg)


@needs_pw
def test_without_a_file_or_with_a_file_that_is_not_valid_it_is_todays_layer_without_an_edition(browser):
    pg, fr = open_rp(browser)
    files = Files()
    files.docs['alt-syria'] = (404, '')                              # pas de fichier
    files.docs['sat-syria'] = (200, json.dumps(doc('sat-syria', '20261128', 'webp', format='autre')))      # un fichier qui n'est pas le contrat
    serve(pg, files)
    today = lambda d, e: [[8, 15, 18, 0, FINE[0] + FINE[1], d + '{z}/{x}/{y}.' + e]]
    choose(fr, 'dcs')
    attendre(fr, "OT.asked.size === 0 && __RP.baseLayers.length === 1", 'la lecture finie')
    assert layers(fr, 1) == today(ALT, 'png')
    choose(fr, 'sat')
    attendre(fr, "OT.asked.size === 0 && __RP.baseLayers.length === 1", 'la lecture finie')
    assert layers(fr, 1) == today(SAT, 'webp')
    n0 = len(pg.bench.log)
    pose(fr, 33.5, 36.3, 12)
    assert tile_urls(pg.bench.log, n0) and not [u for u in tile_urls(pg.bench.log, n0) if '?e=' in u]
    # un échec ne se garde pas : le fond choisi de nouveau relit le fichier, et le trouve quand il est là
    files.docs['alt-syria'] = (200, json.dumps(doc('alt-syria', '20261122', 'png')))
    choose(fr, 'dcs')
    got = layers(fr, 2)
    assert got[0][5] == ALT + '{z}/{x}/{y}.png?e=20261122', got
    assert len(asked(pg, 'alt-syria')) == 2 and len(asked(pg, 'sat-syria')) == 1
    assert fr.evaluate("S.ui.layer") == 'dcs' and pg.errs == []
    close(pg)


BAD = [
    ('format inconnu', lambda d: d.update(format='dcs-tiles-layer-v2')),
    ('pas de format', lambda d: d.pop('format')),
    ('édition mal écrite', lambda d: d.update(edition='2026-11-21')),
    ('édition d\'un seul chiffre de trop', lambda d: d.update(edition='202611211')),
    ('suffixe en majuscule', lambda d: d.update(edition='20261121-B')),
    ('extension d\'une autre couche', lambda d: d.update(ext='webp')),
    ('aucun passage', lambda d: d.update(passages=[])),
    ('passages n\'est pas un tableau', lambda d: d.update(passages={'a': 1})),
    ('minNativeZoom au-dessus de maxNativeZoom', lambda d: d['passages'][0].update(minNativeZoom=14, maxNativeZoom=13)),
    ('zoom hors de 0 à 22', lambda d: d['passages'][1].update(maxNativeZoom=23)),
    ('zoom décimal', lambda d: d['passages'][0].update(maxNativeZoom=13.5)),
    ('niveaux natifs qui se chevauchent', lambda d: d['passages'][1].update(minNativeZoom=13)),
    ('du plus fin au plus large', lambda d: d['passages'].reverse()),
    ('emprise renversée', lambda d: d['passages'][0].update(bounds=[[39.3, 27.7], [30.2, 44.1]])),
    ('emprise hors du globe', lambda d: d['passages'][0].update(bounds=[[30.2, 27.7], [99.0, 44.1]])),
    ('emprise sans nombres', lambda d: d['passages'][0].update(bounds=[['a', 27.7], [39.3, 44.1]])),
    ('emprise sans second coin', lambda d: d['passages'][0].update(bounds=[[30.2, 27.7]])),
    ('un passage sans emprise', lambda d: d['passages'][0].pop('bounds')),
]


@needs_pw
def test_every_rule_of_the_file_is_checked_and_an_unknown_field_is_ignored(browser):
    pg, fr = open_rp(browser)
    serve(pg, Files())
    good = doc('alt-syria', '20261121-b', 'png')
    own = "THEATRE_TILES.Syria.alt"
    ok = fr.evaluate("([d, own]) => ownTilesClean(d, THEATRE_TILES.Syria.alt)", [good, own])
    assert ok == {'edition': '20261121-b', 'passages': [{'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': WIDE}, {'minNativeZoom': 14, 'maxNativeZoom': 15, 'bounds': FINE}]}, ok
    for name, mut in BAD:
        d = json.loads(json.dumps(good))
        mut(d)
        assert fr.evaluate("(d) => ownTilesClean(d, THEATRE_TILES.Syria.alt)", d) is None, name
    assert fr.evaluate("() => [null, 3, 'x', [], {}].map(d => ownTilesClean(d, THEATRE_TILES.Syria.alt))") == [None] * 5
    assert pg.errs == []
    close(pg)


@needs_pw
def test_when_the_file_arrives_late_the_layers_are_made_again_and_the_view_does_not_move(browser):
    pg, fr = open_rp(browser)
    files = Files()
    files.hold = True
    serve(pg, files)
    choose(fr, 'dcs')
    attendre(fr, "OT.asked.size === 1", 'la lecture en cours')
    assert layers(fr, 1) == [[8, 15, 18, 0, FINE[0] + FINE[1], ALT + '{z}/{x}/{y}.png']]          # avant la lecture : la couche de base
    pose(fr, 34.4, 36.1, 11)
    view = fr.evaluate("(() => { const c = __RP.map.getCenter(); return [c.lat, c.lng, __RP.map.getZoom()]; })()")
    assert len(files.held) == 1
    files.release()
    got = layers(fr, 2)
    assert got[0][5] == ALT + '{z}/{x}/{y}.png?e=20261121' and got[1][3] == 14, got
    assert fr.evaluate("(() => { const c = __RP.map.getCenter(); return [c.lat, c.lng, __RP.map.getZoom()]; })()") == view
    # le fond a changé pendant la lecture : le fichier arrive, mais ce fond n'est plus posé : rien n'est refait
    files.hold = True
    choose(fr, 'sat')
    attendre(fr, "OT.asked.size === 1", 'la lecture du Satellite en cours')
    choose(fr, 'topo')
    assert len(files.held) == 1
    files.release()
    attendre(fr, "OT.got.has('sat-syria')", 'le fichier du Satellite lu')
    assert fr.evaluate("[S.ui.layer, __RP.baseLayers.length, __RP.baseLayers.every(l => l._url.indexOf('syria') < 0)]") == ['topo', 1, True]
    assert pg.errs == []
    close(pg)


@needs_pw
def test_the_other_theatres_and_the_other_bases_are_as_before_and_ask_for_no_file(browser):
    pg, fr = open_rp(browser)
    serve(pg, Files())
    set_theatre(fr, 'Caucasus')
    choose(fr, 'dcs')
    attendre(fr, "__RP.baseLayers.length > 0 && S.theatre === 'Caucasus'", 'la Carte DCS du Caucase')
    choose(fr, 'sat-reel')       # « Sat réel » (Esri) : « Sat DCS » est grisé hors de Syria
    choose(fr, 'topo')
    fr.evaluate("delete THEATRE_TILES.GermanyCW")        # GermanyCW a nos tuiles (THEATRE_TILES) : pour un théâtre sans fichier tuiles.json, on retire l'entrée, il reste le chemin du miroir
    set_theatre(fr, 'GermanyCW')
    choose(fr, 'dcs')
    attendre(fr, "S.theatre === 'GermanyCW' && S.ui.layer === 'dcs' && __RP.baseLayers.length >= 3", 'les couches de la Carte DCS de GermanyCW', lu='[S.theatre, S.ui.layer, __RP.baseLayers.length]')
    assert [u for u in pg.bench.log if u.endswith('/tuiles.json')] == []
    assert fr.evaluate("__RP.baseLayers.every(l => l._url.indexOf('?e=') < 0)")
    assert fr.evaluate("OT.got.size + OT.asked.size") == 0
    # de retour sur Syria : la Carte DCS lit son fichier (une fois) ; Topo et la grille n'en lisent aucun, ni celui du Satellite tant qu'on ne le choisit pas
    set_theatre(fr, 'Syria')
    choose(fr, 'topo')
    choose(fr, 'grid')
    assert [u[len(PT):] for u in pg.bench.log if u.endswith('/tuiles.json')] == ['alt-syria/tuiles.json']
    assert pg.errs == []
    close(pg)


# ------------------------------------------------------------------------------------------------------------------ l'aperçu : un seul rendu à la fois, une page pas encore lue, la boîte qui change, l'export du paquet
RENDER_HOOK = """() => { const T = window.MP_KB_TOOL; window.__kt = { calls: [], hold: true, held: [] };
  window.MP_KB_TOOL = function (tool, arg) { if (arg && arg.op === 'render') { window.__kt.calls.push(tool); if (window.__kt.hold) return new Promise(res => window.__kt.held.push(() => res(T.apply(window, [tool, arg])))); }
    return T.apply(this, arguments); }; }"""
RELEASE = "() => { window.__kt.hold = false; window.__kt.held.splice(0).forEach(f => f()); }"


@needs_pw
def test_the_preview_renders_one_page_at_a_time_and_closing_launches_none(browser):
    pg = open_shell(browser, 1280, 800)
    fc = open_tool(pg, 'fc')
    fc.evaluate(HOOK)
    fc.evaluate("""() => { const f = S.flights[S.sel.f]; f.kneeboard = ['A', 'B', 'C', 'D', 'E'].map((c, i) => ({ id: 'bg' + c, src: 'bg', page: 1, title: 'Briefing page ' + c })); renderAll(); }""")
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 5", 'les cinq pages du BG')
    pg.evaluate(RENDER_HOOK)
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-th').click()
    attendre(pg, "window.__kt.calls.length === 1", 'le premier rendu parti')
    for _ in range(3):                                            # trois « Suivante » pendant ce rendu
        fc.locator('#kbv-modal .kbv-next').click()
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '4 / 5'", 'la page 4 demandée')
    assert pg.evaluate("() => window.__kt.calls.length") == 1             # aucun rendu doublé
    pg.evaluate(RELEASE)                                           # le rendu revient périmé : seule la page courante est rendue
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete && document.querySelector('#kbv-modal .kbv-t').textContent === 'Briefing page D'",
             'la page 4 rendue', lu='(' + PAGE + ')()')
    assert pg.evaluate("() => window.__kt.calls.length") == 2
    assert fc.evaluate("() => KBV.busy") is False
    # un rendu en cours, l'aperçu se ferme : il n'en part aucun autre, et rien n'est gardé
    pg.evaluate("() => { window.__kt.hold = true; }")
    fc.locator('#kbv-modal .kbv-next').click()
    attendre(pg, "window.__kt.calls.length === 3", 'le rendu de la page 5 parti')
    pg.keyboard.press('Escape')
    attendre(fc, "!document.getElementById('kbv-modal')", 'fermé pendant le rendu')
    pg.evaluate(RELEASE)
    attendre(fc, "!KBV.busy", 'le rendu abandonné revenu')
    assert pg.evaluate("() => window.__kt.calls.length") == 3
    assert fc.evaluate(LEFT_OVER) == [], fc.evaluate(LEFT_OVER)
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_a_kept_page_not_yet_read_says_so_once_and_is_drawn_when_its_image_arrives(browser, lang):
    pg = open_shell(browser, 1280, 800, lang=lang)
    fc = open_tool(pg, 'fc')
    fc.evaluate("""() => { const f = S.flights[S.sel.f]; f.kneeboard = [{ id: 'kbR', src: 'img', title: 'carte.png' }]; KB.reading.add('kbR'); renderAll(); }""")      # la lecture de l'image est en cours : elle n'arrive pas
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 1", 'la ligne')
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-th').click()
    want = {'fr': 'Rendu de la page…', 'en': 'Rendering the page…'}[lang]
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-msg') && document.querySelector('#kbv-modal .kbv-msg').textContent === arg", 'le message posé', arg=want, lu='(' + PAGE + ')()')
    fc.evaluate("() => { document.querySelector('#kbv-modal .kbv-msg').__mark = 1; }")
    fc.wait_for_timeout(450)                    # délai voulu : plus de quatre fois l'ancienne relecture (100 ms) : le message n'a pas été redessiné
    assert fc.evaluate("() => document.querySelector('#kbv-modal .kbv-msg').__mark") == 1
    # l'image est lue : la boîte se redessine (kbPaintSoon) et l'aperçu avec elle
    fc.evaluate("""async () => { const c = document.createElement('canvas'); c.width = 100; c.height = 140; const x = c.getContext('2d'); x.fillStyle = '#c8d0b8'; x.fillRect(0, 0, 100, 140);
      const b = await new Promise(r => c.toBlob(r, 'image/jpeg')); KB.reading.delete('kbR'); KB.have.set('kbR', true); kbSetImage('kbR', b); kbPaintSoon(); }""")
    attendre(fc, "!!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete && document.querySelector('#kbv-modal .kbv-stage img').naturalWidth === 100", "l'image arrivée affichée", lu='(' + PAGE + ')()')
    assert fc.evaluate("() => !document.querySelector('#kbv-modal .kbv-msg')")
    pg.keyboard.press('Escape')
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_open_preview_follows_the_box_its_lines_its_received_pages_and_the_language(browser):
    pg = open_shell(browser, 1280, 800)
    fc = open_tool(pg, 'fc')
    preview_group(pg, fc)
    fc.locator('#blk-kb .kb-row:nth-child(2) .kb-th').click()                  # la page envoyée : la deuxième des six
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '2 / 6' && !!document.querySelector('#kbv-modal .kbv-stage img') && document.querySelector('#kbv-modal .kbv-stage img').complete", 'la page 2', lu='(' + PAGE + ')()')
    fc.evaluate("() => { document.querySelector('#kbv-modal .kbv-stage img').__mark = 1; }")
    # une ligne avant la sienne est retirée : « 1 / 5 », Précédente inactive ; la page ne se redessine pas
    fc.evaluate("() => { const s = kbSel(), L = kbLines(s.f).slice(); L.splice(0, 1); kbSetLines(s.f, L); kbChanged(null); }")
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '1 / 5'", 'un rang de moins')
    g = fc.evaluate(PAGE)
    assert (g['n'], g['title'], g['prev'][1], g['next'][1]) == ('01', 'Carte envoyée', True, False), g
    assert fc.evaluate("() => document.querySelector('#kbv-modal .kbv-stage img').__mark") == 1
    # une page reçue : « 1 / 6 »
    assert fc.evaluate(SEND, 'Reçue pendant l’aperçu') == {'n': 1, 'group': 'CAESAR'}
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '1 / 6'", 'une page de plus')
    # la langue : les textes de l'aperçu suivent
    fc.evaluate("() => setLang('en')")
    attendre(fc, "document.querySelector('#kbv-modal .kbv-next').textContent === arg", 'la langue suivie', arg=TXT['en']['next'], lu='(' + PAGE + ')()')
    g = fc.evaluate(PAGE)
    assert (g['state'], g['prev'][0], g['title']) == (TXT['en']['sent'] + PKG['en'], TXT['en']['prev'], 'Carte envoyée'), g
    # la page change de rang (↓) : « 2 / 6 »
    fc.evaluate("() => { const s = kbSel(), L = kbLines(s.f).slice(), x = L[0]; L[0] = L[1]; L[1] = x; kbSetLines(s.f, L); kbChanged(null); }")
    attendre(fc, "document.querySelector('#kbv-modal .kbv-pos').textContent === '2 / 6'", 'la page a changé de rang')
    assert fc.evaluate(PAGE)['title'] == 'Carte envoyée'
    # la page disparaît : l'aperçu se ferme, le travail reste celui de la boîte
    fc.evaluate("() => { const s = kbSel(), id = document.querySelector('#kbv-modal') && KBV.md.id, L = kbLines(s.f).filter(l => l.id !== id); kbSetLines(s.f, L); kbChanged(null); }")
    attendre(fc, "!document.getElementById('kbv-modal')", "l'aperçu fermé : sa page n'existe plus")
    assert fc.evaluate("() => document.querySelectorAll('#blk-kb .kb-row').length") == 5
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_during_the_package_export_the_thumbnail_and_the_title_do_not_open_anything(browser):
    pg = open_shell(browser, 1280, 800)
    fc = open_tool(pg, 'fc')
    preview_group(pg, fc)
    sel = "Array.from(document.querySelectorAll('#blk-kb .kb-th, #blk-kb .kb-tx')).map(e => [e.getAttribute('aria-disabled'), getComputedStyle(e).cursor])"
    assert fc.evaluate("() => " + sel) == [[None, 'zoom-in']] * 12
    fc.evaluate("() => { KB.busy = true; renderKb(); }")                        # l'état que kbExport pose, le temps de l'export
    assert fc.evaluate("() => " + sel) == [['true', 'default']] * 12
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-th').click()
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-tx').click(force=True)          # Playwright tient aria-disabled pour « non actif » : le geste est forcé, il ne doit rien ouvrir
    assert fc.evaluate("() => !document.getElementById('kbv-modal')")
    fc.evaluate("() => { KB.busy = false; renderKb(); }")
    assert fc.evaluate("() => " + sel) == [[None, 'zoom-in']] * 12
    fc.locator('#blk-kb .kb-row:nth-child(1) .kb-th').click()
    attendre(fc, "!!document.getElementById('kbv-modal')", "l'aperçu rouvert après l'export")
    pg.keyboard.press('Escape')
    assert pg.errs == []
    pg.context.close()


# ------------------------------------------------------------------------------------------------------------------ une bande de carte pendant la lecture du fichier tuiles.json
@needs_pw
def test_a_file_that_arrives_during_a_strip_changes_nothing_in_the_sheet_and_the_layers_follow_after(browser, tmp_path):
    pg = BC.open_shell(browser, 1280, 800)
    fr = BC.open_rp(pg)
    files = Files()
    files.hold = True
    serve(pg, files)
    fr.evaluate("() => { OT.asked.clear(); OT.got.clear(); S.ui.layer = 'topo'; persistState(); setBase(); }")      # l'exemple s'ouvre sur la Carte DCS ; ce test part de Topo, avant le choix du fond
    choose(fr, 'dcs')
    attendre(fr, "OT.asked.size === 1", 'la lecture en cours', lu='[OT.asked.size, OT.got.size]')
    assert len(files.held) == 1
    assert layers(fr, 1)[0][5] == ALT + '{z}/{x}/{y}.png'                     # la couche de base : pas de « ?e= »
    BC.menu_and_window(fr)
    BC.only(fr, [4])
    files.hold_tiles = True                                       # les tuiles de la planche sont retenues : la bande reste en cours
    n0 = len(pg.bench.log)
    with pg.expect_download(timeout=120000) as dl:
        fr.locator('#bnd-zip').click()
        attendre(fr, "BND.busy && /^Planche \\d sur \\d…$/.test(document.getElementById('bnd-zip').textContent)", 'la bande en cours', delai=30000, lu="[BND.busy, document.getElementById('bnd-zip').textContent]")
        files.release()                                           # le fichier arrive pendant la bande
        attendre(fr, "OT.got.has('alt-syria') && OT.late === 'alt-syria'", 'le fichier lu, les couches mises en attente', lu='[[...OT.got.keys()], OT.late, BND.busy]')
        assert fr.evaluate("() => [BND.busy, __RP.baseLayers.length, __RP.baseLayers[0]._url]") == [True, 1, ALT + '{z}/{x}/{y}.png']      # rien n'est refait pendant la bande
        held = [r.request.url for r in files.tiles_held]
        assert held and not [u for u in held + pg.bench.log[n0:] if '?e=' in u and not u.endswith('/tuiles.json')], held          # les tuiles de la planche : aucune n'a l'édition
        files.release_tiles()
    path = tmp_path / dl.value.suggested_filename
    dl.value.save_as(path)
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'la bande finie', delai=60000)
    # la planche a son fond : le bleu des tuiles du banc, loin du tracé
    sheet = BC.sheets_of(path)
    assert len(sheet) == 1 and BC.jpeg_size(sheet[0][2]) == (1414, 2000)
    px = fr.evaluate(BC.PIXELS, [base64.b64encode(sheet[0][2]).decode(), [(250, 600), (1150, 900), (250, 1500), (1150, 1500)]])
    blue = [c for c in px if all(abs(a - b) <= 40 for a, b in zip(c, (40, 120, 200)))]
    assert len(blue) >= 3, px
    # à la fin de la bande : les couches sont refaites, avec l'édition et les deux passages
    got = layers(fr, 2)
    assert got[0][5] == ALT + '{z}/{x}/{y}.png?e=20261121' and got[1][3] == 14, got
    assert fr.evaluate("() => OT.late") == ''
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_file_that_arrives_during_an_image_export_waits_for_its_end(browser):
    pg, fr = open_rp(browser)
    files = Files()
    files.hold = True
    serve(pg, files)
    choose(fr, 'dcs')
    attendre(fr, "OT.asked.size === 1", 'la lecture en cours')
    fr.evaluate("() => { EXP.busy = true; }")                      # l'état du RP pendant un export en image
    files.release()
    attendre(fr, "OT.late === 'alt-syria'", 'les couches mises en attente', lu='[[...OT.got.keys()], OT.late]')
    assert fr.evaluate("() => __RP.baseLayers.length") == 1
    fr.evaluate("() => { EXP.busy = false; ownTilesLate(); }")        # la fin de l'export
    got = layers(fr, 2)
    assert got[0][5] == ALT + '{z}/{x}/{y}.png?e=20261121', got
    assert fr.evaluate("() => OT.late") == ''
    assert pg.errs == []
    close(pg)
