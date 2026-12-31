"""Flight Configurator : les armes d'une station rangées par catégorie, comme le menu de l'éditeur de DCS (forme C), et la rangée de catégories de la liste au thème (ui_block.py, data-tbm-cats).
La table des catégories est celle de Mission Tools (data/weapon_categories.json, recopiée à l'octet). Joué par le shell construit (dist/dcs_mission_plan.html, chromium, requêtes externes bloquées) ;
les contrôles passent par le DOM, jamais par une capture. Aucun nombre d'armes n'est figé ici hors les stations témoins : les comptes se lisent dans WEAPON_CATEGORIES et AIRCRAFT_PYLONS."""
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from _navigateur import CHROMIUM
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_element_stable, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"

TABLE_SHA256 = '35b8a3ab23340e748a4247bd214c18fef405297508b8f15c66d8c5878a1ff1cd'     # data/weapon_categories.json, à l'octet de Mission Tools
README_SHA256 = '22a80ee9dd8c5dfe0f23f256f115ff795a4dd43cd07d8dcdc0fd99153fc4f5ae'
PLATE_SVG_SHA256 = '0f37865dfca6765ccd5a82e2bb7c92366f5634c40b82763be66d904251698095'      # les deux dessins de la planche du FC dans le manuel ; seul le nom du paquet en anglais y a changé (paquet_CAESAR.zip → package_CAESAR.zip, deux fois), puis le signe « ░ » ôté de l'étiquette « PAQUET DE VOL » / « FLIGHT PACKAGE » (deux lignes), puis le sélecteur d'outil de la barre dessiné encadré (un cadre de 12 × 12 devant l'outil, les éléments suivants décalés de 8), puis (lot mp-lde-fichiers) le bouton « Ouvrir… » dessiné sans chevron, puis (lot mp-fc-emport-recopie) le bouton « Recopier sur les autres unités du groupe » dessiné en pleine largeur sous la rangée « Partir de » de la boîte de l'emport, dans les deux planches (la boîte plus haute de 18), puis (échelle des tailles) le nom de l'outil dessiné dans la barre à la place de son sous-titre, les éléments suivants décalés de 12, puis le bouton de la barre dit « Remettre », le reste est octet pour octet celui d'avant
# C7 : le panneau ouvert d'une liste sans l'attribut (uid remplacés) : sha256 de l'outerHTML ; fc_utype et dg_type mesurés après la charte : seul le « top » du panneau a bougé (les étiquettes de champ, passées à la police d'interface, sont plus hautes de 3 px, les champs plus bas)
C7_BASE = {'fc_utype': '5ca1588cdd568157289f26731f99546f6dd6f3aff550bbd50f25d37b20c28cd2', 'fc_st7': 'a745e0752168428419f58cfc829ac80e3a175b9b920aedc366f8fc65e675765b',
           'dg_type': '91928f4d907e171ec5420c0fdb417f9b788494686d19ce5221f35873cd5f99cc'}   # les empreintes de la base (75cf7eb) rejouées avec « top » normalisé dans panel_sha : la position du panneau n'est pas son contenu (la boîte « Importer » du lot mp-lde-fichiers décale la liste du DG)

EDITOR = {'BOMBS': 'BOMBS', 'MISSILES': 'AG MISSILES', 'ROCKETS': 'ROCKETS', 'AIR-TO-AIR': 'AA MISSILES', 'FUEL TANKS': 'FUEL TANKS', 'PODS': 'PODS'}


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


CATS = json.loads(read('data/weapon_categories.json'))
PYL = json.loads(read('data/aircraft_pylons.json'))
CAT_OF = CATS['clsids']
ORDER = [c['id'] for c in CATS['categories'] if c['id'] != 'CLEAN']
LABEL = {c['id']: c['editor'] for c in CATS['categories']}


def cat_of(c):
    return CAT_OF.get(c, '')


# ----- les fichiers, sans navigateur -----

def test_the_table_and_the_readme_are_the_expected_files_and_the_page_embeds_the_table():
    raw = (ROOT / 'data' / 'weapon_categories.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == TABLE_SHA256
    assert hashlib.sha256((ROOT / 'data' / 'README.md').read_bytes()).hexdigest() == README_SHA256
    assert [c['id'] for c in CATS['categories']] == ['BOMBS', 'MISSILES', 'ROCKETS', 'AIR-TO-AIR', 'FUEL TANKS', 'PODS', 'CLEAN']
    assert [c['editor'] for c in CATS['categories'] if c['id'] != 'CLEAN'] == list(EDITOR.values())
    fc = read('dist/dcs_flight_configurator.html')
    assert fc.count(raw.decode('utf-8').rstrip('\n')) == 1
    assert re.search(r"/\* WEAPON_CATEGORIES:BEGIN \*/\nconst WEAPON_CATEGORIES = ", fc)
    assert "('WEAPON_CATEGORIES', 'weapon_categories.json')]" in read('build_flight_configurator.py')
    # chaque CLSID de la table est rangé dans une catégorie connue
    assert set(CAT_OF.values()) <= {c['id'] for c in CATS['categories']}


def test_the_theme_list_block_carries_the_row_of_categories_in_the_six_modules():
    sys.path.insert(0, str(ROOT))
    import ui_block
    blk, css = ui_block.build_tbm_block(), ui_block.build_tbm_css()
    for d in ('briefing_generator', 'datacard_generator', 'flight_configurator', 'hq', 'recon_station', 'route_planner'):
        html = read('dist/dcs_%s.html' % d)
        assert blk in html and css in html and html.count('function tbmCat(') == 1, d
    assert "data-tbm-cats=\"<toutes>\"" in blk


def test_the_field_manual_legend_of_the_loadout_has_both_sentences_and_the_drawing_is_unchanged():
    fr = 'Les armes de chaque station sont rangées par catégorie, dans l’ordre et sous les noms du menu de l’éditeur de DCS. Une liste de plus de 12 armes porte une recherche et, si elle mêle au moins deux catégories, une rangée de catégories en tête : en toucher une ne garde que ses armes.'
    en = 'Each station’s weapons are ranked by category, in the order and under the names of the DCS editor’s menu. A list of more than 12 weapons has a search and, when it mixes two categories or more, a row of categories at the top: tapping one keeps only its weapons.'
    src = read('fm_planches_block.py')
    assert ('la liste des armes permises. ' + fr + ' La masse') in src and ('the list of permitted weapons. ' + en + ' The loadout mass') in src
    fm = read('dist/dcs_field_manual.html')
    flat = re.sub(r'\s+', ' ', fm)         # le build coupe les lignes du manuel
    assert flat.count(fr) == 1 and flat.count(en) == 1
    import fm_planches_block
    plate = fm_planches_block.build_plate_fc()
    flat_plate = re.sub(r'\s+', ' ', plate)
    assert fr in flat_plate and en in flat_plate
    svgs = re.findall(r'<svg\b.*?</svg>', plate, re.S)
    assert len(svgs) == 2 and hashlib.sha256(''.join(svgs).encode('utf-8')).hexdigest() == PLATE_SVG_SHA256
    assert 'Ouvrir…' in flat_plate and 'Ouvrir… ▾' not in flat_plate and 'Ouvrir ▾' not in flat_plate and 'Open… ▾' not in flat_plate        # le bouton « Ouvrir… » est dessiné sans chevron (lot mp-lde-fichiers)


# ----- le navigateur -----

@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


CONTEXTS = []


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def shell(br, w, h, lang='fr', touch=False):
    opts = {'viewport': {'width': w, 'height': h}, 'locale': lang + '-' + lang.upper()}
    if touch:
        opts.update(has_touch=True, is_mobile=True, device_scale_factor=2)
    ctx = br.new_context(**opts)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.on('console', lambda m: pg.errs.append('console: ' + m.text[:200]) if m.type == 'error' else None)
    pg.goto(SHELL, wait_until='commit')
    pg.wait_for_function("() => typeof window.MP_WORK_EXAMPLE === 'function' && !!document.getElementById('card-hq')", timeout=60000)
    attendre_shell(pg, 60000)        # un état (le shell chargé), plus 1,3 s fixes
    return pg


def examples(pg):
    for g in ('mc', 'fl'):
        exemple(pg, g)        # rend vrai quand les clés du groupe sont écrites : plus 0,8 s fixes


def open_tool(pg, tid, wait=2600, touch=False):
    card = pg.locator('#card-' + tid)
    card.scroll_into_view_if_needed()
    card.tap() if touch else card.click()
    pg.wait_for_selector('#iframe-' + tid, state='attached')
    fr = attendre_outil(pg, tid, delai=30000)        # un état (le cadre chargé, sa barre posée, deux images), plus `wait` ms fixes
    attendre_images(fr, 2)
    return fr


def _console(pg):
    pg.on('console', lambda m: pg.errs.append('console: ' + m.text[:200]) if m.type == 'error' else None)


def outil_seul(br, tid, w=1280, h=800, lang='fr', touch=False):
    """L'outil par son fichier (banc_outil), sans le shell : ces tests lisent les listes de l'outil, pas ce qui le relie au shell. Rend (page, cadre)."""
    kw = dict(device_scale_factor=2) if touch else {}
    return banc_outil.ouvert(br, tid, w, h, groupe=('mc', 'fl'), lang=lang, touch=touch, contextes=CONTEXTS, avant=_console, **kw)


def fc_frame(br, w=1280, h=800, lang='fr', touch=False):
    return outil_seul(br, 'fc', w, h, lang, touch)


# Pose un type et un emport (un objet { station: CLSID } ou null) sur l'unité choisie et redessine le composeur
SET_JS = """([ty, py]) => { const su = selUnit(); su.u.type = ty; su.u.loadout = py ? makeLoadout(ty, { key: '~empty', label: 'x', src: '' }, py, null) : null; renderRight(); return true; }"""
# Les enfants d'un <select> de station : une option (value, texte) ou un groupe (label, options) ; ses attributs
KIDS_JS = """(st) => { const s = document.querySelector('#blk-cmp select.cmp-sel[data-st="' + st + '"]');
  return { cats: s.getAttribute('data-tbm-cats'), search: s.hasAttribute('data-search'), empty: s.getAttribute('data-search-empty'), aria: s.getAttribute('aria-label'),
    kids: [...s.children].map(c => c.tagName === 'OPTGROUP' ? { label: c.label, opts: [...c.children].map(o => o.value) } : { value: c.value, text: c.textContent }),
    values: [...s.options].map(o => o.value), sel: s.value, attrs: [...s.attributes].map(a => a.name).filter(n => n !== 'data-tbm-src') }; }"""
ROW_HTML_JS = "(st) => document.querySelector('#blk-cmp .cmp-row[data-st=\"' + st + '\"]').outerHTML"


def trigger(fr, st):
    return fr.locator('#blk-cmp .cmp-row[data-st="%s"] .tbm-trigger' % st)


def open_list(pg, fr, st, touch=False):
    t = trigger(fr, st)
    t.scroll_into_view_if_needed()
    t.tap() if touch else t.click()
    fr.wait_for_selector('.tbm-panel')
    attendre_element_stable(fr, '.tbm-panel')


def labels(rows):
    return [r['label'] for r in rows]


def station_allowed(ty, st):
    return [PYL['clsids'][i] for i in PYL['types'][ty][st]]


def expected_groups(allowed):
    """Ce que la règle donne pour une station : (CLEAN, groupes [(étiquette, [clsid])]) ; les armes à plat quand elles ne mêlent pas deux catégories."""
    clean = [c for c in allowed if cat_of(c) == 'CLEAN']
    rest = [c for c in allowed if cat_of(c) != 'CLEAN']
    groups = [(LABEL[k] if k else 'OTHER', [c for c in rest if cat_of(c) == k]) for k in ORDER + ['']]
    return clean, rest, [g for g in groups if g[1]]


# ----- C2, C3 : les options d'une station (FR et EN) -----

@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_options_of_a_station_are_ranked_by_category_and_other_stations_are_as_before(browser, lang):
    pg, fr = fc_frame(browser, lang=lang)
    none_txt, offtable, nowep = {'fr': ('— vide —', '(hors table)', 'Aucune arme'), 'en': ('— empty —', '(not in table)', 'No weapon')}[lang]
    fr.evaluate(SET_JS, ['Mi-24P', None])
    # (a) la station 2 : six groupes
    a = fr.evaluate(KIDS_JS, '2')
    assert a['cats'] == 'ALL' and a['search'] and a['empty'] == nowep
    assert a['kids'][0] == {'value': '', 'text': none_txt}
    groups = a['kids'][1:]
    assert [g['label'] for g in groups] == ['BOMBS', 'AG MISSILES', 'ROCKETS', 'AA MISSILES', 'FUEL TANKS', 'PODS'] and [len(g['opts']) for g in groups] == [5, 3, 9, 3, 1, 1]
    allowed = station_allowed('Mi-24P', '2')
    assert sorted(a['values']) == sorted([''] + allowed) and len(allowed) == 22
    for g, (lab, items) in zip(groups, expected_groups(allowed)[2]):
        assert g['opts'] == items, lab               # dans chaque groupe, l'ordre de la base (p.allowed)
    assert a['attrs'] == ['class', 'data-st', 'aria-label', 'data-tbm-cats', 'data-search', 'data-search-empty']      # les attributs neufs, après aria-label
    # (b) la station 1 : deux groupes, aucune recherche ; 7 et 8 : la ligne de la base
    b = fr.evaluate(KIDS_JS, '1')
    assert b['cats'] == 'ALL' and not b['search'] and b['empty'] is None
    assert [(g['label'], len(g['opts'])) for g in b['kids'][1:]] == [('AG MISSILES', 4), ('AA MISSILES', 1)]
    for st in ('7', '8'):
        k = fr.evaluate(KIDS_JS, st)
        assert k['cats'] is None and not k['search'] and k['attrs'] == ['class', 'data-st', 'aria-label'] and all('value' in x for x in k['kids']), st
        html = fr.evaluate(ROW_HTML_JS, st)
        assert '<optgroup' not in html and 'data-search' not in html and 'data-tbm-cats' not in html
    # (c) F-4E-45MC, station 3 : l'option vide, NO PYLON hors groupe, puis quatre groupes
    fr.evaluate(SET_JS, ['F-4E-45MC', None])
    c = fr.evaluate(KIDS_JS, '3')
    assert c['kids'][0]['value'] == '' and c['kids'][1]['value'] == '<CLEAN>' and c['kids'][1]['text'] == 'NO PYLON'
    assert [(g['label'], len(g['opts'])) for g in c['kids'][2:]] == [('BOMBS', 62), ('AG MISSILES', 20), ('ROCKETS', 29), ('PODS', 9)]
    assert c['cats'] == 'ALL' and c['search']
    # (d) F-100D, station 3
    fr.evaluate(SET_JS, ['F-100D', None])
    d = fr.evaluate(KIDS_JS, '3')
    assert d['kids'][1]['value'] == '<CLEAN>' and d['kids'][1]['text'] == 'NO PYLON'
    assert [(g['label'], len(g['opts'])) for g in d['kids'][2:]] == [('BOMBS', 29), ('AG MISSILES', 2), ('AA MISSILES', 16), ('FUEL TANKS', 2), ('PODS', 2)]
    # (e) un emport de départ hors table, puis hors menu, sur la station 2 du Mi-24P : son option reste la première, hors groupe, choisie
    off_menu = PYL['clsids'][PYL['offMenu'][0]]
    for clsid, word in (('{pas-dans-la-table}', offtable), (off_menu, {'fr': '(hors menu de DCS)', 'en': '(not offered by DCS)'}[lang])):
        fr.evaluate(SET_JS, ['Mi-24P', {'2': {'CLSID': clsid}}])
        e = fr.evaluate(KIDS_JS, '2')
        assert e['kids'][0]['value'] == clsid and e['kids'][0]['text'].endswith(word) and e['sel'] == clsid, e['kids'][0]
        assert e['kids'][1] == {'value': '', 'text': none_txt} and len(e['kids'][2:]) == 6 and all('label' in g for g in e['kids'][2:])
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_other_is_the_last_group_for_a_weapon_the_table_does_not_know(browser, lang):
    pg, fr = fc_frame(browser, lang=lang)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    bomb = next(c for c, k in CAT_OF.items() if k == 'BOMBS')
    rocket = next(c for c, k in CAT_OF.items() if k == 'ROCKETS')
    got = fr.evaluate("""([b, r]) => { const html = cmpRowHtml({ n: '1', allowed: [b, r, '{inconnu}'] }, null), d = document.createElement('div'); d.innerHTML = html;
      const s = d.querySelector('select'); return { cat: cmpCat('{inconnu}'), catB: cmpCat(b), none: cmpCat(''), cats: s.getAttribute('data-tbm-cats'),
        groups: [...s.querySelectorAll('optgroup')].map(g => ({ label: g.label, opts: [...g.children].map(o => o.value) })), search: s.hasAttribute('data-search') }; }""", [bomb, rocket])
    assert got['cat'] == '' and got['catB'] == 'BOMBS' and got['none'] == ''
    assert [g['label'] for g in got['groups']] == ['BOMBS', 'ROCKETS', 'OTHER'] and got['groups'][2]['opts'] == ['{inconnu}']
    assert got['cats'] == 'ALL' and not got['search']
    # la table fixe la place de chaque catégorie ; CLEAN n'a pas de groupe, quelle que soit sa place dans la liste
    clean = next(c for c, k in CAT_OF.items() if k == 'CLEAN')
    got = fr.evaluate("""([b, r, c]) => { const d = document.createElement('div'); d.innerHTML = cmpRowHtml({ n: '1', allowed: [r, c, b] }, null); const s = d.querySelector('select');
      return [...s.children].map(x => x.tagName === 'OPTGROUP' ? x.label : x.value); }""", [bomb, rocket, clean])
    assert got == ['', clean, 'BOMBS', 'ROCKETS']
    assert pg.errs == []


@needs_pw
def test_every_station_of_every_type_follows_the_rule_from_the_tables(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    rows = fr.evaluate("""() => { const out = [], keep = CMP.type; PAYLOAD_TYPES.forEach(ty => { CMP.type = ty; (payloadPylons(ty) || []).forEach(p => {
        const d = document.createElement('div'); d.innerHTML = cmpRowHtml(p, null); const s = d.querySelector('select');
        out.push({ ty, n: p.n, allowed: p.allowed, cats: s.getAttribute('data-tbm-cats'), search: s.hasAttribute('data-search'), empty: s.getAttribute('data-search-empty'),
          kids: [...s.children].map(c => c.tagName === 'OPTGROUP' ? { label: c.label, opts: [...c.children].map(o => o.value) } : { value: c.value }), html: d.innerHTML }); }); }); CMP.type = keep; return out; }""")
    assert len(rows) > 500
    n_grouped = n_flat = n_search = 0
    for r in rows:
        allowed = r['allowed']
        clean, rest, groups = expected_groups(allowed)
        flat = [k['value'] for k in r['kids'] if 'value' in k]
        assert flat[:1 + len(clean)] == [''] + clean, (r['ty'], r['n'])                       # l'option vide, puis CLEAN hors groupe, dans l'ordre de p.allowed
        if len(groups) >= 2:
            n_grouped += 1
            assert flat == [''] + clean, (r['ty'], r['n'])
            assert r['cats'] == 'ALL' and [(k['label'], k['opts']) for k in r['kids'] if 'label' in k] == groups, (r['ty'], r['n'])
        else:
            n_flat += 1
            assert r['cats'] is None and '<optgroup' not in r['html'] and flat[1 + len(clean):] == rest, (r['ty'], r['n'])
        want_search = len(allowed) > 12
        n_search += want_search
        assert r['search'] == want_search and (r['empty'] == 'Aucune arme') == want_search, (r['ty'], r['n'], len(allowed))
        if not clean and len(groups) < 2 and len(allowed) <= 12:        # une station sans aucun de ces cas : la ligne est celle de la base (les options à plat, dans l'ordre)
            assert [k['value'] for k in r['kids']] == [''] + allowed, (r['ty'], r['n'])
    assert n_grouped > 0 and n_flat > 0 and n_search > 0
    assert pg.errs == []


# ----- C4 : la liste ouverte, à la souris -----

def visible_opts(fr):
    return fr.evaluate("""() => [...document.querySelectorAll('.tbm-panel .tbm-opt')].filter(li => !li.classList.contains('tbm-off')).map(li => ({ i: Number(li.getAttribute('data-i')), text: li.textContent }))""")


def option_info(fr, st):
    """Les options du <select> d'une station : index, valeur, libellé, groupe."""
    return fr.evaluate("""(st) => [...document.querySelector('#blk-cmp select.cmp-sel[data-st="' + st + '"]').options].map((o, i) => ({ i, value: o.value, label: o.label, group: o.parentNode.tagName === 'OPTGROUP' ? o.parentNode.label : null }))""", st)


def norm(x):
    import unicodedata
    return ''.join(ch for ch in unicodedata.normalize('NFD', x) if not unicodedata.combining(ch)).lower()


def cat_buttons(fr):
    return fr.evaluate("() => [...document.querySelectorAll('.tbm-panel .tbm-cats .tbm-cat')].map(b => ({ text: b.textContent, pressed: b.getAttribute('aria-pressed') }))")


def click_cat(fr, label):
    fr.locator('.tbm-panel .tbm-cats .tbm-cat', has_text=re.compile(r'^%s\b' % re.escape(label))).first.click()


@needs_pw
def test_the_open_list_has_the_row_of_categories_and_each_button_keeps_only_its_group(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    # (a)
    open_list(pg, fr, '2')
    order = fr.evaluate("() => [...document.querySelector('.tbm-panel').children].map(c => c.className)")
    assert order == ['tbm-head', 'tbm-search', 'tbm-cats', 'tbm-list']
    assert fr.evaluate("() => { const c = document.querySelector('.tbm-cats'); return [c.getAttribute('role'), c.getAttribute('aria-label'), [...c.children].every(b => b.type === 'button' && b.className === 'tbm-cat' && b.tabIndex === -1)]; }") == ['group', 'ALL', True]
    assert cat_buttons(fr) == [{'text': t, 'pressed': 'true' if k == 0 else 'false'} for k, t in enumerate(['ALL', 'BOMBS 5', 'AG MISSILES 3', 'ROCKETS 9', 'AA MISSILES 3', 'FUEL TANKS 1', 'PODS 1'])]
    assert fr.evaluate("() => [...document.querySelectorAll('.tbm-cat .c')].map(c => c.textContent)") == ['5', '3', '9', '3', '1', '1']
    opts = option_info(fr, '2')
    assert len(visible_opts(fr)) == len(opts)
    # (b) ROCKETS : l'option vide et les roquettes, un titre de groupe
    click_cat(fr, 'ROCKETS')
    vis = visible_opts(fr)
    assert [o['i'] for o in vis] == [o['i'] for o in opts if o['group'] in (None, 'ROCKETS')] and len(vis) == 10
    assert fr.evaluate("() => [...document.querySelectorAll('.tbm-panel .tbm-group')].filter(g => !g.classList.contains('tbm-off')).map(g => g.textContent)") == ['ROCKETS']
    assert [b['pressed'] for b in cat_buttons(fr)] == ['false', 'false', 'false', 'true', 'false', 'false', 'false']
    assert fr.evaluate("() => document.activeElement && document.activeElement.className") == 'tbm-q'     # le bouton ne prend pas le focus
    assert fr.evaluate("() => !!document.querySelector('.tbm-panel')")                                   # le clic ne ferme pas la liste
    assert fr.evaluate("() => document.querySelector('select.cmp-sel[data-st=\"2\"]').value") == ''        # et ne choisit rien
    q = 'S-8'
    fr.locator('.tbm-q').fill(q)
    want_base = [o['i'] for o in opts if o['value'] != '' and q.lower() in norm(o['label'])]
    want = [i for i in want_base if opts[i]['group'] == 'ROCKETS']
    assert want and len(want) < len(want_base) or want == want_base
    assert [o['i'] for o in visible_opts(fr)] == want
    click_cat(fr, 'ALL')                                         # la saisie est gardée
    assert fr.locator('.tbm-q').input_value() == q
    assert [o['i'] for o in visible_opts(fr)] == want_base
    # une saisie sans résultat dans la catégorie : la ligne neutre
    click_cat(fr, 'PODS')
    assert fr.evaluate("() => document.querySelector('.tbm-msg').textContent") == 'Aucune arme'
    # (c) ROCKETS, saisie vidée : les flèches ne passent que par des options visibles ; Entrée pose l'arme
    click_cat(fr, 'ROCKETS')
    fr.locator('.tbm-q').fill('')
    assert [o['i'] for o in visible_opts(fr)] == [o['i'] for o in opts if o['group'] in (None, 'ROCKETS')]
    active = "() => { const a = document.querySelector('.tbm-opt.active'); return a ? { i: Number(a.getAttribute('data-i')), off: a.classList.contains('tbm-off') } : null; }"
    pg.keyboard.press('ArrowDown')
    assert fr.evaluate(active)['i'] == 0                                   # l'option vide est la première visible
    seen = []
    for _ in range(4):
        pg.keyboard.press('ArrowDown')
        a = fr.evaluate(active)
        assert a and not a['off'], a
        seen.append(a['i'])
    assert all(opts[i]['group'] == 'ROCKETS' for i in seen) and seen == sorted(seen) and len(set(seen)) == 4
    pg.keyboard.press('Enter')
    attendre(fr, "!document.querySelector('.tbm-panel')", 'la liste fermée par Entrée', lu="!!document.querySelector('.tbm-panel')")
    chosen = fr.evaluate("() => { const r = document.querySelector('#blk-cmp .cmp-row[data-st=\"2\"]'); return { v: r.querySelector('select').value, kg: r.querySelector('.cmp-kg').textContent }; }")
    assert chosen['v'] == opts[seen[-1]]['value'] and chosen['kg'] != ''
    assert fr.evaluate("() => !document.querySelector('.tbm-panel')")
    # (d) station 3 : ROCKETS, Échap, réouverture : le choix est gardé, le filtre appliqué
    open_list(pg, fr, '3')
    click_cat(fr, 'ROCKETS')
    pg.keyboard.press('Escape')
    assert fr.evaluate("() => !document.querySelector('.tbm-panel')")
    open_list(pg, fr, '3')
    assert [(b['text'].split(' ')[0], b['pressed']) for b in cat_buttons(fr)] == [(k, 'true' if k == 'ROCKETS' else 'false') for k in ('ALL', 'BOMBS', 'ROCKETS', 'FUEL', 'PODS')]
    o3 = option_info(fr, '3')
    assert [o['i'] for o in visible_opts(fr)] == [o['i'] for o in o3 if o['group'] in (None, 'ROCKETS')]
    pg.keyboard.press('Escape')
    # une autre station garde son propre choix : ALL
    open_list(pg, fr, '4')
    assert cat_buttons(fr)[0]['pressed'] == 'true'
    pg.keyboard.press('Escape')
    # (e) station 1 : cinq armes en deux groupes, ni recherche ni rangée
    open_list(pg, fr, '1')
    assert fr.evaluate("() => [!!document.querySelector('.tbm-cats'), !!document.querySelector('.tbm-search'), document.querySelectorAll('.tbm-group').length]") == [False, False, 2]
    assert pg.errs == []


@needs_pw
def test_the_row_stays_under_the_search_and_the_active_option_never_hides_under_it(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['F-4E-45MC', None])
    open_list(pg, fr, '3')
    assert fr.evaluate("() => [...document.querySelector('.tbm-panel').children].map(c => c.className)") == ['tbm-head', 'tbm-search', 'tbm-cats', 'tbm-list']
    geo = """() => { const p = document.querySelector('.tbm-panel'), s = document.querySelector('.tbm-search').getBoundingClientRect(), c = document.querySelector('.tbm-cats').getBoundingClientRect(), r = p.getBoundingClientRect();
      return { sTop: s.top, sBottom: s.bottom, cTop: c.top, cBottom: c.bottom, pTop: r.top, pBottom: r.bottom, scrollTop: p.scrollTop, max: p.scrollHeight - p.clientHeight, sticky: getComputedStyle(document.querySelector('.tbm-cats')).position, top: document.querySelector('.tbm-cats').style.top }; }"""
    g0 = fr.evaluate(geo)
    assert g0['sticky'] == 'sticky' and g0['max'] > 200
    fr.evaluate("() => { const p = document.querySelector('.tbm-panel'); p.scrollTop = p.scrollHeight; }")
    g1 = fr.evaluate(geo)
    assert g1['scrollTop'] > 100 and abs(g1['cTop'] - g1['sBottom']) <= 1 and g1['cTop'] >= g1['pTop'] and g1['cBottom'] <= g1['pBottom'], g1
    print('mesures C4f', json.dumps({k: g1[k] for k in ('sBottom', 'cTop', 'cBottom', 'pTop', 'pBottom', 'scrollTop')}))
    # le clavier, jusqu'en bas puis jusqu'en haut : l'option active n'est jamais sous la rangée ni sous le bas du panneau
    pg.keyboard.press('ArrowDown')
    under = """() => { const a = document.querySelector('.tbm-opt.active'), p = document.querySelector('.tbm-panel').getBoundingClientRect(), c = document.querySelector('.tbm-cats').getBoundingClientRect(), r = a.getBoundingClientRect();
      return { top: r.top - c.bottom, bottom: p.bottom - r.bottom, i: Number(a.getAttribute('data-i')) }; }"""
    n = fr.evaluate("() => document.querySelector('select.cmp-sel[data-st=\"3\"]').options.length")
    worst = 1e9
    for k in range(n):
        u = fr.evaluate(under)
        worst = min(worst, u['top'], u['bottom'])
        assert u['top'] >= -1 and u['bottom'] >= -1, u
        assert u['i'] == k, u
        if k < n - 1:
            pg.keyboard.press('ArrowDown')
    for k in range(n - 1):
        pg.keyboard.press('ArrowUp')
        u = fr.evaluate(under)
        worst = min(worst, u['top'], u['bottom'])
        assert u['top'] >= -1 and u['bottom'] >= -1, u
    print('mesures C4f clavier : marge la plus faible', worst, 'px sur', n, 'options')
    # PODS : l'option vide, NO PYLON et les nacelles
    pg.keyboard.press('Escape')
    open_list(pg, fr, '3')
    click_cat(fr, 'PODS')
    o3 = option_info(fr, '3')
    vis = visible_opts(fr)
    assert [o['i'] for o in vis] == [o['i'] for o in o3 if o['group'] in (None, 'PODS')] and len(vis) == 2 + 9
    assert [o['text'] for o in vis[:2]] == ['— vide —', 'NO PYLON']
    assert pg.errs == []


# ----- C5 : au téléphone -----

@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (360, 800)])
def test_on_a_phone_the_buttons_are_44_px_wrap_inside_the_panel_and_never_take_the_focus(browser, w, h):
    pg, fr = fc_frame(browser, w, h, touch=True)
    fr.evaluate(SET_JS, ['F-4E-45MC', None])
    open_list(pg, fr, '3', touch=True)
    m = fr.evaluate("""() => { const p = document.querySelector('.tbm-panel').getBoundingClientRect(), bs = [...document.querySelectorAll('.tbm-cat')].map(b => { const r = b.getBoundingClientRect(); return { t: b.textContent, w: r.width, h: r.height, right: r.right, left: r.left, top: r.top }; });
      return { panelLeft: p.left, panelRight: p.right, bs, rows: new Set(bs.map(b => Math.round(b.top))).size, coarse: matchMedia('(pointer: coarse)').matches }; }""")
    assert m['coarse'] and len(m['bs']) == 5
    assert all(b['w'] >= 44 and b['h'] >= 44 for b in m['bs']), m['bs']
    assert all(b['right'] <= m['panelRight'] + 0.5 and b['left'] >= m['panelLeft'] - 0.5 for b in m['bs']), m
    print('mesures C5 %dx%d' % (w, h), json.dumps({'rows': m['rows'], 'panel': [m['panelLeft'], m['panelRight']], 'min': [min(b['w'] for b in m['bs']), min(b['h'] for b in m['bs'])], 'maxRight': max(b['right'] for b in m['bs'])}))
    # le champ touché, puis un bouton touché : le focus reste dans le champ
    fr.locator('.tbm-q').tap()
    assert fr.evaluate("() => document.activeElement.className") == 'tbm-q'
    for label in ('PODS', 'BOMBS', 'ALL'):
        fr.locator('.tbm-cats .tbm-cat', has_text=re.compile(r'^%s\b' % label)).first.tap()
        attendre_images(fr, 3)       # le focus ne doit pas avoir quitté le champ
        assert fr.evaluate("() => document.activeElement.className") == 'tbm-q', label
        assert fr.evaluate("() => !!document.querySelector('.tbm-panel')")
    fr.locator('.tbm-cats .tbm-cat', has_text=re.compile(r'^PODS\b')).first.tap()
    attendre(fr, "[...document.querySelectorAll('.tbm-opt')].filter(li => !li.classList.contains('tbm-off')).length === 11", 'les 11 options de PODS visibles', lu="[...document.querySelectorAll('.tbm-opt')].filter(li => !li.classList.contains('tbm-off')).length")
    assert fr.evaluate("() => [...document.querySelectorAll('.tbm-opt')].filter(li => !li.classList.contains('tbm-off')).length") == 2 + 9
    assert pg.errs == []


# ----- C6 : le contraste -----

def lum(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def parse_color(s):
    s = s.strip()
    m = re.fullmatch(r'rgba?\(([^)]*)\)', s)
    if m:
        v = [float(x) for x in re.split(r'[ ,/]+', m.group(1).strip()) if x]
        return (v[0], v[1], v[2], v[3] if len(v) > 3 else 1.0)
    m = re.fullmatch(r'color\(srgb ([^)]*)\)', s)
    if m:
        v = [float(x) for x in re.split(r'[ /]+', m.group(1).strip()) if x]
        return (v[0] * 255, v[1] * 255, v[2] * 255, v[3] if len(v) > 3 else 1.0)
    raise AssertionError('couleur illisible : ' + s)


def over(fg, bg):
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3)) + (1.0,)


def ratio(fg, bg):
    fg = over(fg, bg)
    a, b = lum(fg), lum(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east']
COLORS_JS = """() => { const cs = (e) => getComputedStyle(e), row = document.querySelector('.tbm-cats'), bs = [...document.querySelectorAll('.tbm-cat')];
  const free = bs.find(b => b.getAttribute('aria-pressed') === 'false' && b.querySelector('.c')), on = bs.find(b => b.getAttribute('aria-pressed') === 'true' && b.querySelector('.c'));
  return { row: cs(row).backgroundColor, free: cs(free).color, freeBg: cs(free).backgroundColor, c: cs(free.querySelector('.c')).color, on: cs(on).color, onBg: cs(on).backgroundColor,
    onC: cs(on.querySelector('.c')).color, theme: document.body.getAttribute('data-theme') }; }"""


@needs_pw
def test_the_buttons_hold_4_5_to_1_in_the_four_themes(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    out = []
    for th in THEMES:
        fr.evaluate("(th) => document.body.setAttribute('data-theme', th)", th)
        open_list(pg, fr, '2')
        click_cat(fr, 'BOMBS')                 # un bouton pressé qui porte un nombre : « BOMBS 5 » sur le fond du pressé
        col = fr.evaluate(COLORS_JS)
        assert col['theme'] == th
        row = parse_color(col['row'])
        assert row[3] == 1.0
        free_bg = over(parse_color(col['freeBg']), row)
        on_bg = over(parse_color(col['onBg']), row)
        r = {'texte': ratio(parse_color(col['free']), free_bg), 'nombre': ratio(parse_color(col['c']), free_bg), 'pressé': ratio(parse_color(col['on']), on_bg),
             'nombre pressé': ratio(parse_color(col['onC']), on_bg)}
        out.append((th, r))
        print('contraste', th, {k: round(v, 2) for k, v in r.items()})
        for k, v in r.items():
            assert v >= 4.5, (th, k, v, col)
        pg.keyboard.press('Escape')
    assert len(out) == 4
    assert pg.errs == []


# ----- C7 : une liste sans l'attribut ne change pas -----

def normalize_panel(h):
    h = re.sub(r'tbm-(list|panel)-[^"\s]+', r'tbm-\1-U', h)
    h = re.sub(r'(style="[^"]*?)\btop: [\d.]+px;?\s*', r'\1', h)       # la position du panneau dépend de la mise en page, pas de son contenu
    h = re.sub(r'((?:id|aria-activedescendant)=")tbm-[^"]*?-(\d+)"', r'\1tbm-U-\2"', h)
    return h


PANEL_JS = """(sel) => { const s = document.querySelector(sel), b = s.previousElementSibling; b.click(); const p = document.querySelector('.tbm-panel'), h = p.outerHTML; tbmClose(false); return h; }"""


def panel_sha(fr, sel):
    return hashlib.sha256(normalize_panel(fr.evaluate(PANEL_JS, sel)).encode('utf-8')).hexdigest()


@needs_pw
def test_lists_without_the_attribute_have_the_panel_they_had(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    got = {'fc_utype': panel_sha(fr, 'select[data-k="utype"]'), 'fc_st7': panel_sha(fr, '#blk-cmp select.cmp-sel[data-st="7"]')}
    html = fr.evaluate(PANEL_JS, 'select[data-k="utype"]')
    assert 'tbm-group' in html and 'tbm-search' in html and 'tbm-cats' not in html                 # (a) des groupes et la recherche, sans rangée
    pg2, dg = outil_seul(browser, 'dg')            # le Datacard Generator : une seconde fenêtre (deux fenêtres, pas plus)
    got['dg_type'] = panel_sha(dg, 'select[data-gs="u.0.type"]')
    html = dg.evaluate(PANEL_JS, 'select[data-gs="u.0.type"]')
    assert html.count('class="tbm-opt"') > 12 and 'tbm-search' in html and 'tbm-cats' not in html   # (c) la liste des types du Datacard Generator : plus de 12 choix
    print('empreintes C7', json.dumps(got))
    assert got == C7_BASE
    assert pg.errs == [] and pg2.errs == []
