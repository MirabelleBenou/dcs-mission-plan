"""La table des pylônes recopiée de Mission Tools (c1f2617) : les emports que l'éditeur de DCS ne propose pas, et les noms de station de l'éditeur de DCS.
Des règles, pas des faits du lot. Joué par le shell construit (dist/dcs_mission_plan.html, chromium, requêtes externes bloquées) ; le texte du dist/ par python et node.
Les contrôles passent par le DOM et les fichiers, jamais par une capture."""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
TABLE_SHA256 = '1863462588ccb59afed93e0f9f76a85f18002ba4609f2607cd42ae5fbbc3f7fb'


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


def embedded_table(dist):
    """La constante AIRCRAFT_PYLONS d'un dist/, lue comme du JSON."""
    html = read('dist/' + dist)
    i = html.index('const AIRCRAFT_PYLONS = ') + len('const AIRCRAFT_PYLONS = ')
    return json.JSONDecoder().raw_decode(html[i:])[0]


SOURCE = json.loads(read('data/aircraft_pylons.json'))


# ----- la table, sans navigateur -----

def test_the_table_is_the_one_of_mission_tools_byte_for_byte_in_the_flight_configurator():
    raw = (ROOT / 'data' / 'aircraft_pylons.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == TABLE_SHA256
    assert embedded_table('dcs_flight_configurator.html') == SOURCE
    assert read('dist/dcs_flight_configurator.html').count(raw.decode('utf-8').rstrip('\n')) == 1       # le texte même, pas seulement la valeur


def test_no_off_menu_weapon_is_listed_on_a_station_in_either_module():
    for dist in ('dcs_flight_configurator.html', 'dcs_datacard_generator.html'):
        tab = embedded_table(dist)
        names = {SOURCE['clsids'][i] for i in SOURCE['offMenu']}
        assert len(names) == len(SOURCE['offMenu']) > 0
        for ty, sts in tab['types'].items():
            for n, lst in sts.items():
                assert not names & {tab['clsids'][i] for i in lst}, (dist, ty, n)
    for ty, sts in SOURCE['types'].items():
        for n, lst in sts.items():
            assert not set(SOURCE['offMenu']) & set(lst), (ty, n)


def test_an_off_menu_weapon_weighs_nothing_and_every_label_names_a_station_of_its_type():
    for i in SOURCE['offMenu']:
        assert SOURCE['weights'][i] == 0
    assert SOURCE['labels'] and all(ty in SOURCE['types'] for ty in SOURCE['labels'])
    for ty, lab in SOURCE['labels'].items():
        assert all(n in SOURCE['types'][ty] and isinstance(v, str) and v for n, v in lab.items()), ty


def test_the_datacard_generator_keeps_the_labels_of_its_types_and_the_stations_and_weights_of_the_source():
    dg = embedded_table('dcs_datacard_generator.html')
    assert dg['types'], 'aucun type'
    for ty, sts in dg['types'].items():
        assert {n: [dg['clsids'][i] for i in lst] for n, lst in sts.items()} == {n: [SOURCE['clsids'][i] for i in lst] for n, lst in SOURCE['types'][ty].items()}, ty
        assert dg['labels'].get(ty) == SOURCE['labels'].get(ty), ty
    assert set(dg['labels']) == {ty for ty in SOURCE['labels'] if ty in dg['types']}
    src_w = dict(zip(SOURCE['clsids'], SOURCE['weights']))
    assert all(src_w[c] == w for c, w in zip(dg['clsids'], dg['weights']))


@needs_node
def test_station_label_gives_the_name_else_the_number():
    html = read('dist/dcs_flight_configurator.html')
    i = html.index('function stationLabel(type, n) {')
    fn = html[i:html.index('\n}\n', i) + 3]
    prog = ("const payloadHas = (o, k) => Object.prototype.hasOwnProperty.call(o, k);\nconst AIRCRAFT_PYLONS = %s;\n%s\n"
            "console.log(JSON.stringify([stationLabel('Mi-24P', 1), stationLabel('Mi-24P', '7'), stationLabel('Mi-24P', 9), stationLabel('A-10C', 3), stationLabel('nope', 1), stationLabel('F-4E-45MC', 4)]));") % (json.dumps({'labels': SOURCE['labels']}), fn)
    r = subprocess.run(['node', '-'], input=prog, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [SOURCE['labels']['Mi-24P']['1'], SOURCE['labels']['Mi-24P']['7'], '9', '3', '1', SOURCE['labels']['F-4E-45MC']['4']]


def test_the_i18n_of_the_off_menu_suffix_exists_in_both_languages_of_the_flight_configurator():
    src = read('build_flight_configurator.py')
    assert len(re.findall(r"'cmp\.offMenu': '[^']+'", src)) == 2 and src.count("t(payloadOffMenu(current) ? 'cmp.offMenu' : 'cmp.offTable')") == 1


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


def shell(br, w, h, lang='fr'):
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    pg.wait_for_function("() => typeof window.MP_WORK_EXAMPLE === 'function' && !!document.getElementById('card-hq')", timeout=60000)
    pg.wait_for_timeout(1300)
    return pg


def examples(pg):
    for g in ('mc', 'fl'):
        pg.evaluate('(g) => window.MP_WORK_EXAMPLE(g)', g)
        pg.wait_for_timeout(800)


def open_tool(pg, tid, wait=2600):
    card = pg.locator('#card-' + tid)
    card.scroll_into_view_if_needed()
    card.click()
    pg.wait_for_selector('#iframe-' + tid, state='attached')
    pg.wait_for_timeout(wait)
    return pg.query_selector('#iframe-' + tid).content_frame()


def fc_frame(br, w=1280, h=900, lang='fr'):
    pg = shell(br, w, h, lang)
    examples(pg)
    return pg, open_tool(pg, 'fc')


# Pose un type et un emport (un objet { station: CLSID } ou null) sur l'unité choisie et redessine le composeur
SET_JS = """([ty, py]) => { const su = selUnit(); su.u.type = ty; su.u.loadout = py ? makeLoadout(ty, { key: '~empty', label: 'x', src: '' }, py, null) : null; renderRight(); return true; }"""
ROWS_JS = """() => [...document.querySelectorAll('#blk-cmp .cmp-row')].map(r => { const s = r.querySelector('select'), o = s.options[0];
  return { n: r.getAttribute('data-st'), sn: r.querySelector('.sn').textContent, aria: s.getAttribute('aria-label'), sel: s.value, opts: [...s.options].map(x => x.textContent), kg: r.querySelector('.cmp-kg').textContent,
           rule: (r.querySelector('.cmp-rule') || {}).textContent || null, mirror: (r.querySelector('.cmp-mirror') || {}).textContent || null, nomirror: (r.querySelector('.cmp-nomirror') || {}).textContent || null }; })"""


def clsid_of(fr, idx):
    return fr.evaluate('(i) => AIRCRAFT_PYLONS.clsids[i]', idx)


@needs_pw
def test_an_off_menu_weapon_already_on_the_loadout_shows_with_its_suffix_at_zero_kg_and_is_written_as_it_came(browser):
    for lang, suffix in (('fr', '(hors menu de DCS)'), ('en', '(not offered by DCS)')):
        pg, fr = fc_frame(browser, lang=lang)
        got = fr.evaluate("""() => { const out = [], ty = 'A-10C'; const pyl = payloadPylons(ty), first = pyl[0].n;
          AIRCRAFT_PYLONS.offMenu.forEach(i => { const c = AIRCRAFT_PYLONS.clsids[i], py = {}; py[first] = { CLSID: c };
            const su = selUnit(); su.u.type = ty; su.u.loadout = makeLoadout(ty, { key: '~empty', label: 'x', src: '' }, py, null); renderRight();
            const row = document.querySelector('#blk-cmp .cmp-row[data-st="' + first + '"]'), sel = row.querySelector('select');
            const lib = [...sel.options].map(o => o.textContent), inList = payloadPylons(ty)[0].allowed.indexOf(c) >= 0;
            out.push({ c, first: lib[0], kg: row.querySelector('.cmp-kg').textContent, value: sel.value, inList, written: buildPayload(ty, cleanPylons(selUnit().u.loadout.pylons)).pylons }); });
          return out; }""")
        assert len(got) == 11
        for g in got:
            assert g['first'].endswith(suffix) and not g['inList'] and g['value'] == g['c'], g
            assert g['kg'] == '0 kg', g
            assert list(g['written'].values()) == [{'CLSID': g['c']}], g
        assert pg.errs == []


@needs_pw
def test_a_weapon_on_a_station_the_table_forgot_keeps_its_row_and_is_written_as_it_came(browser):
    pg, fr = fc_frame(browser)
    ids = fr.evaluate("() => ({ clsids: AIRCRAFT_PYLONS.clsids, off: AIRCRAFT_PYLONS.offMenu, w: AIRCRAFT_PYLONS.weights })")
    stations = {'SA342Mistral': ['1', '2', '3', '4'], 'SA342Minigun': ['1']}
    for ty, sts in stations.items():
        assert fr.evaluate('(ty) => payloadPylons(ty).map(p => p.n)', ty) and all(s not in fr.evaluate('(ty) => payloadPylons(ty).map(p => p.n)', ty) for s in sts)
        off = [c for c in (ids['clsids'][i] for i in ids['off'])]
        py = {s: {'CLSID': off[k % len(off)]} for k, s in enumerate(sts)}
        fr.evaluate("([ty, py]) => { const su = selUnit(); su.u.type = ty; su.u.loadout = makeLoadout(ty, { key: '~empty', label: 'x', src: '' }, py, null); renderRight(); }", [ty, py])
        rows = fr.evaluate(ROWS_JS)
        by = {r['n']: r for r in rows}
        assert [r['n'] for r in rows] == sorted(by, key=int)                   # dans l'ordre des numéros
        for s in sts:
            assert s in by and by[s]['sel'] == py[s]['CLSID'], (ty, s)
            assert by[s]['opts'][0].endswith('(hors menu de DCS)'), by[s]['opts']
            assert by[s]['kg'] == '0 kg'
            assert len(by[s]['opts']) == 2                                      # « (hors menu de DCS) » et « — vide — » : rien d'autre n'est proposé
        written = fr.evaluate("() => buildPayload(selUnit().u.type, cleanPylons(selUnit().u.loadout.pylons)).pylons")
        assert written == py
        # le composeur n'en perd aucun quand on pose autre chose ailleurs, et « vide » le retire
        other = by[next(n for n in by if n not in sts)]['n']
        fr.evaluate("(n) => { const s = payloadPylons(selUnit().u.type).filter(p => p.n === n)[0]; cmpChoose(n, s.allowed[0]); }", other)
        assert all(fr.evaluate("(s) => cmpClsid(selUnit().u.loadout, s)", s) == py[s]['CLSID'] for s in sts)
    # une arme de la table sur une station oubliée : « (hors table) », sa masse si elle est connue
    fr.evaluate("""() => { const su = selUnit(); su.u.type = 'SA342Mistral'; su.u.loadout = makeLoadout('SA342Mistral', { key: '~empty', label: 'x', src: '' }, { '1': { CLSID: payloadPylons('SA342Mistral')[0].allowed[0] } }, null); renderRight(); }""")
    r1 = {r['n']: r for r in fr.evaluate(ROWS_JS)}['1']
    assert r1['opts'][0].endswith('(hors table)') and re.fullmatch(r'[\d  ]+ kg|—', r1['kg']), r1
    assert pg.errs == []


@needs_pw
def test_off_menu_and_forgotten_loadouts_are_read_from_a_work_file_and_come_out_unchanged(browser):
    pg = shell(browser, 1280, 900)
    examples(pg)
    fr = open_tool(pg, 'fc')
    off = fr.evaluate("() => AIRCRAFT_PYLONS.offMenu.map(i => AIRCRAFT_PYLONS.clsids[i])")
    # l'emport reçu par le préréglage ou la copie de départ : la copie d'une unité garde ses stations oubliées
    fr.evaluate("""([ty, c]) => { const su = selUnit(); su.u.type = ty; su.u.loadout = makeLoadout(ty, { key: '~empty', label: 'x', src: '' }, { '1': { CLSID: c } }, null); renderRight(); }""", ['SA342Mistral', off[0]])
    got = fr.evaluate("() => { const lo = selUnit().u.loadout; const copy = copyLoadout('SA342Mistral', lo, 'x'); return { copy: copy.pylons, mine: lo.pylons, snap: loSnap(lo).pylons }; }")
    assert got['copy'] == got['mine'] == got['snap'] == {'1': {'CLSID': off[0]}}
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', [(1280, 800), (412, 915)])
def test_every_station_is_named_as_the_dcs_editor_names_it_and_keyed_by_its_number(browser, w, h):
    pg, fr = fc_frame(browser, w, h)
    got = fr.evaluate("""([setjs]) => { const out = []; const set = new Function('ty', 'selUnit', 'makeLoadout', 'renderRight', 'const su = selUnit(); su.u.type = ty; su.u.loadout = null; renderRight();');
      Object.keys(AIRCRAFT_PYLONS.labels).forEach(ty => { set(ty, selUnit, makeLoadout, renderRight);
        const keys = Object.keys(AIRCRAFT_PYLONS.types[ty]).sort((a, b) => Number(a) - Number(b)), rows = [...document.querySelectorAll('#blk-cmp .cmp-row')];
        const cells = [...document.querySelectorAll('#blk-cmp .cmp-st')], list = document.getElementById('cmp-list'), longest = Math.max.apply(null, keys.map(k => stationLabel(ty, k).length));
        out.push({ ty, keys, ids: rows.map(r => r.getAttribute('data-st')), small: CMP.small, sn: list.style.getPropertyValue('--sn'), longest,
          rows: rows.map(r => { const s = r.querySelector('.sn'), sel = r.querySelector('select'), n = r.getAttribute('data-st');
            return { n, txt: s.textContent, want: stationLabel(ty, n), aria: sel.getAttribute('aria-label'), wantAria: tf('lo.pylon', stationLabel(ty, n)), selSt: sel.getAttribute('data-st'), fit: s.scrollWidth <= s.clientWidth, rowFit: r.scrollWidth <= r.clientWidth + 1, left: s.getBoundingClientRect().right <= sel.getBoundingClientRect().left + 1,
              mirror: (r.querySelector('.cmp-mirror') || {}).textContent || null, wantMirror: has(CMP.pairs, n) ? tf('cmp.mirror', stationLabel(ty, CMP.pairs[n])) : null }; }),
          cells: cells.map(c => { const n = c.querySelector('.n'), st = getComputedStyle(n), id = c.getAttribute('data-st');
            return { id, txt: n.textContent, want: stationLabel(ty, id), ok: n.scrollWidth <= n.clientWidth || (st.textOverflow === 'ellipsis' && st.overflow === 'hidden' && st.whiteSpace === 'nowrap'), inBox: c.getBoundingClientRect().width <= document.getElementById('cmp-wrap').getBoundingClientRect().width }; }) }); });
      return out; }""", [''])
    assert len(got) == len(SOURCE['labels']) == 28
    shown_cells = 0
    for g in got:
        ty = g['ty']
        assert g['ids'] == g['keys'] == sorted(SOURCE['types'][ty], key=int), ty                      # l'ordre et les clés sont ceux du numéro
        long_ = g['longest'] > 3
        assert (g['sn'] == str(g['longest'])) if long_ else (g['sn'] == ''), (ty, g['sn'], g['longest'])
        for r in g['rows']:
            assert r['txt'] == r['want'] == SOURCE['labels'][ty].get(r['n'], r['n']), (ty, r)
            assert r['aria'] == r['wantAria'] and r['selSt'] == r['n'], (ty, r)
            assert r['fit'] and r['rowFit'] and r['left'], (ty, r, w)
            assert r['mirror'] == r['wantMirror'], (ty, r)
        for c in g['cells']:
            shown_cells += 1
            assert c['txt'] == c['want'] and c['ok'] and c['id'] in SOURCE['types'][ty], (ty, c, w)
    assert shown_cells > 0
    assert pg.errs == []


@needs_pw
def test_a_type_without_labels_is_drawn_as_it_was_by_its_numbers(browser):
    pg, fr = fc_frame(browser)
    ty = next(t for t in SOURCE['types'] if t not in SOURCE['labels'] and t in ('A-10C', 'FA-18C_hornet', 'F-16C_50', 'AJS37', 'Su-25T') and len(SOURCE['types'][t]) > 3)
    fr.evaluate(SET_JS, [ty, None])
    rows = fr.evaluate(ROWS_JS)
    assert [r['sn'] for r in rows] == sorted(SOURCE['types'][ty], key=int) == [r['aria'].replace('Station ', '') for r in rows]
    assert fr.evaluate("() => document.getElementById('cmp-list').getAttribute('style')") is None
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang,rule,clash,mirror', [('fr', 'Incompatible avec la station {0} :', ' — incompatible avec {0}', '↔ station jumelle : {0}'),
                                                    ('en', 'Clashes with station {0}:', ' — clashes with {0}', '↔ twin station: {0}')])
@pytest.mark.parametrize('ty', ['Mi-24P', 'F-4E-45MC'])
def test_the_messages_of_the_rules_and_of_the_twin_station_carry_the_names(browser, lang, rule, clash, mirror, ty):
    pg, fr = fc_frame(browser, lang=lang)
    pair = fr.evaluate("""(ty) => { const gr = PAYLOAD_GAME_RULES[ty] || PAYLOAD_RULES[ty]; const c = AIRCRAFT_PYLONS.clsids;
      const rl = Object.keys(AIRCRAFT_PYLONS.types[ty]); let out = null;
      const x = (gr.x || []).filter(r => stationLabel(ty, r[0]) !== String(r[0]) || stationLabel(ty, r[2]) !== String(r[2]));
      if (x.length) out = { a: String(x[0][0]), ca: c[x[0][1][0]], b: String(x[0][2]), cb: c[x[0][3][0]] };
      return out; }""", ty)
    assert pair, 'aucune règle entre deux stations nommées'
    fr.evaluate(SET_JS, [ty, {pair['a']: {'CLSID': pair['ca']}, pair['b']: {'CLSID': pair['cb']}}])
    rows = {r['n']: r for r in fr.evaluate(ROWS_JS)}
    la, lb = (fr.evaluate('([ty, n]) => stationLabel(ty, n)', [ty, pair[k]]) for k in ('a', 'b'))
    assert pair['a'] != la or pair['b'] != lb
    assert rows[pair['a']]['rule'] and rows[pair['a']]['rule'].startswith(rule.format(lb)), (rows[pair['a']]['rule'], lb)
    assert rows[pair['b']]['rule'] and rows[pair['b']]['rule'].startswith(rule.format(la)), (rows[pair['b']]['rule'], la)
    # le grisé d'une option dit la station par son nom
    fr.evaluate(SET_JS, [ty, {pair['a']: {'CLSID': pair['ca']}}])
    dis = fr.evaluate("([b]) => { const sel = document.querySelector('#blk-cmp .cmp-row[data-st=\"' + b + '\"] select'); return [...sel.options].filter(o => o.disabled).map(o => o.textContent); }", [pair['b']])
    assert dis and all(d.endswith(clash.format(la)) for d in dis), (dis, la)
    # la phrase de la station jumelle : le nom de la jumelle
    fr.evaluate(SET_JS, [ty, None])
    tw = fr.evaluate("() => Object.keys(CMP.pairs).map(n => [n, CMP.pairs[n]])")
    assert tw
    rows = {r['n']: r for r in fr.evaluate(ROWS_JS)}
    for n, p in tw:
        want = mirror.format(fr.evaluate('([ty, n]) => stationLabel(ty, n)', [ty, p]))
        assert rows[n]['mirror'] == want and fr.evaluate("(n) => document.querySelector('#blk-cmp .cmp-row[data-st=\"' + n + '\"] .cmp-nomirror').textContent", n).endswith(fr.evaluate('([ty, n]) => stationLabel(ty, n)', [ty, p])), (n, rows[n])
    # l'exigence (cmp.need) et la porte unique (cmp.oneOf) nomment la station
    txt = fr.evaluate("([ty]) => { const k = Object.keys(AIRCRAFT_PYLONS.labels[ty])[0]; return [cmpNeedText({ st: k, need: [AIRCRAFT_PYLONS.clsids[0]] }), stationLabel(ty, k)]; }", [ty])
    assert txt[0].startswith(('Exige en station ' if lang == 'fr' else 'Needs at station ') + txt[1] + (' :' if lang == 'fr' else ':')), txt
    assert pg.errs == []


@needs_pw
def test_the_two_doors_of_the_mi24_say_their_names_and_the_one_door_rule_names_the_station_removed(browser):
    pg, fr = fc_frame(browser)
    fr.evaluate(SET_JS, ['Mi-24P', None])
    fr.evaluate("() => { const l = AIRCRAFT_PYLONS.clsids.indexOf('KORD_12_7_MI24_L'), r = AIRCRAFT_PYLONS.clsids.indexOf('KORD_12_7_MI24_R'); cmpChoose('7', 'KORD_12_7_MI24_L'); cmpChoose('8', 'KORD_12_7_MI24_R'); }")
    rows = {r['n']: r for r in fr.evaluate(ROWS_JS)}
    oo = fr.evaluate("() => document.querySelector('#blk-cmp .cmp-row[data-st=\"8\"] .cmp-oneof').textContent")
    assert oo == 'Une seule porte : retiré de la station ' + SOURCE['labels']['Mi-24P']['7'], oo
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_six_texts_of_the_mi24_name_the_stations_as_the_dcs_editor_does(browser, lang):
    pg, fr = fc_frame(browser, lang=lang)
    got = fr.evaluate("() => ['mi24-atgm', 'mi24-atgm-asym', 'mi24-bombs'].map(k => t('rule.' + k))")
    want = {'fr': ['seuls les missiles des stations 1 et 4 resteraient utilisables',
                   'emport asymétrique : seuls les missiles des stations 1 et 4 resteraient utilisables (Symétrique pose les deux côtés)',
                   'les bombes des stations 2 et 3 ne se largueraient pas'],
            'en': ['only the missiles on stations 1 and 4 would remain usable',
                   'asymmetric loadout: only the missiles on stations 1 and 4 would remain usable (Symmetric fits both sides)',
                   'the bombs on stations 2 and 3 would not release']}[lang]
    assert got == want
    assert pg.errs == []


# ----- le Datacard Generator -----

def dg_page(br, ty, pylons, lang='fr'):
    """Le shell avec un fichier de travail dont la première unité porte `pylons` (type `ty`) ; le Datacard Generator rouvert dessus."""
    import banc_stockage
    pg = shell(br, 1280, 900, lang)
    examples(pg)
    pg.evaluate("""([ty, py]) => { const fs = JSON.parse(localStorage.getItem('flight_set_v1')); const u = fs.flights[0].units[0]; u.type = ty; u.loadout.pylons = py; fs.flights[0].units.forEach(x => { x.type = ty; x.loadout = JSON.parse(JSON.stringify(u.loadout)); }); localStorage.setItem('flight_set_v1', JSON.stringify(fs)); }""", [ty, pylons])
    banc_stockage.reopen(pg, lambda p: p.wait_for_function("() => typeof window.MP_WORK_EXAMPLE === 'function' && !!document.getElementById('card-hq')", timeout=60000), outil='dg')
    return pg, open_tool(pg, 'dg')


DG_JS = """() => { const rows = sel => [...document.querySelectorAll(sel + ' tbody tr')].map(r => [r.querySelector('td.n').textContent, r.querySelector('td.w').textContent]);
  return { screen: rows('.lo-tab'), print: rows('.dc-lot') }; }"""


def pick_two(ty):
    """Deux stations de `ty` portant l'une l'autre arme ; et, parmi les stations de la table, des stations de même arme (même CLSID sur deux stations de noms voisins)."""
    sts = SOURCE['types'][ty]
    keys = sorted(sts, key=int)
    return keys, sts


@needs_pw
@pytest.mark.parametrize('ty', ['Mi-24P', 'F-4E-45MC', 'A-10C'])
def test_the_datacard_generator_names_the_stations_on_screen_and_in_print_in_the_order_of_the_numbers(browser, ty):
    keys, sts = pick_two(ty)
    # la même arme sur toutes les stations qui la permettent, sinon la première : de quoi regrouper à l'impression
    common = {}
    for n in keys:
        for i in sts[n]:
            common.setdefault(i, []).append(n)
    best = max(common, key=lambda i: len(common[i]))
    assert len(common[best]) >= 2
    on = common[best]
    clsid = SOURCE['clsids'][best]
    pg, d = dg_page(browser, ty, {n: {'CLSID': clsid} for n in on})
    got = d.evaluate(DG_JS)
    labs = [SOURCE['labels'].get(ty, {}).get(n, n) for n in on]
    assert [r[0] for r in got['screen']] == labs, got
    uniq = []
    for lab in labs:
        if lab not in uniq:
            uniq.append(lab)
    assert len(got['print']) == 1 and got['print'][0][0] == '/'.join(uniq), (got, uniq)
    assert pg.errs == []


@needs_pw
def test_a_frozen_copy_keeps_the_numbers_and_shows_the_names_at_reading(browser):
    pg, d = dg_page(browser, 'Mi-24P', {'1': {'CLSID': '{B919B0F4-7C25-455E-9A02-CEA51DB895E3}'}})
    got = d.evaluate("""() => { const kord = ['KORD_12_7_MI24_L', 'KORD_12_7_MI24_R'];
      const c = { gsId: '', frz: { loads: [{ names: ['x'], type: 'Mi-24P', lo: { key: '', label: '', from: '', modified: false }, rows: [['7', kord[0]], ['8', kord[1]]] }], radios: [], raw: [] } };
      const v = dgLoadView(c), g = v.groups[0]; return { rows: g.rows.map(r => [r.n, r.lab]), screen: dgLoadTable(g.rows, 'lo-tab'), print: dgLoadPrintTable(g.rows), frz: c.frz.loads[0].rows }; }""")
    assert got['frz'] == [['7', 'KORD_12_7_MI24_L'], ['8', 'KORD_12_7_MI24_R']]
    assert got['rows'] == [['7', SOURCE['labels']['Mi-24P']['7']], ['8', SOURCE['labels']['Mi-24P']['8']]]
    assert '<td class="n">L MG</td>' in got['screen'] and '<td class="n">R MG</td>' in got['screen']
    assert '<td class="n">L MG</td>' in got['print'] and '<td class="n">R MG</td>' in got['print']
    assert pg.errs == []


@needs_node
def test_a_type_without_labels_is_printed_by_its_numbers_in_the_datacard_generator():
    html = read('dist/dcs_datacard_generator.html')
    parts = []
    for name in ('dgStationText', 'dgLoadPrintRows'):
        i = html.index('function %s(' % name)
        parts.append(html[i:html.index('\n}\n', i) + 3])
    prog = '\n'.join(parts) + "\nconsole.log(JSON.stringify(dgLoadPrintRows([{ n: '4', lab: '4', name: 'A' }, { n: '2', lab: '2', name: 'A' }, { n: '3', lab: '3', name: 'B' }, { n: '10', lab: '10', name: 'A' }])));"
    r = subprocess.run(['node', '-'], input=prog, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [{'n': '2/4/10', 'name': 'A', 'min': 2}, {'n': '3', 'name': 'B', 'min': 3}]


# ----- l'écriture : au numéro -----

@needs_pw
@needs_node
def test_the_miz_payload_written_by_hq_from_a_flight_configurator_package_keeps_the_numbers(browser):
    pg, fr = fc_frame(browser)
    pack = fr.evaluate("""() => { const ty = 'Mi-24P', c = payloadPylons(ty); const py = {}; c.forEach(p => { if (p.allowed.length) py[p.n] = { CLSID: p.allowed[0] }; });
      return { py, payload: buildPayload(ty, py, {}) }; }""")
    hq = read('dist/dcs_hq.html')
    i = hq.index('function pkMergePayload(')
    j = hq.index('{', i)
    depth, k = 0, j
    while True:
        if hq[k] == '{':
            depth += 1
        elif hq[k] == '}':
            depth -= 1
            if depth == 0:
                break
        k += 1
    fn = hq[i:k + 1]
    keys = hq[hq.index('const PK_FC_KEYS = '):]
    keys = keys[:keys.index('\n')]
    prog = keys + '\n' + fn + '\nconsole.log(JSON.stringify(pkMergePayload({ chaff: 1, flare: 1, fuel: 1, gun: 1, pylons: {} }, %s)));' % json.dumps(pack['payload'])
    r = subprocess.run(['node', '-'], input=prog, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out['pylons'] == pack['py'] and all(k.isdigit() for k in out['pylons'])
    labels = set(SOURCE['labels']['Mi-24P'].values()) - set(SOURCE['types']['Mi-24P'])
    assert not any(lab in json.dumps(out['pylons']) for lab in labels)
    assert pg.errs == []
