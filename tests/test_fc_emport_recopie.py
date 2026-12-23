"""Flight Configurator, deux sujets de la boîte de l'emport : un preset garde tout l'emport (stations, carburant, leurres, paillettes, canon, options d'équipement) et « Recopier sur les autres unités du groupe ».
Une partie node (presetsMerge, la fonction du bloc de fusion, sans navigateur), les fichiers (une seule fonction, les textes, le CHANGELOG, le numéro), puis un seul lancement de navigateur :
1 280 × 900 (le shell construit, dist/dcs_mission_plan.html, pour le rechargement ; le Flight Configurator seul pour la recopie) et 390 × 844 au toucher. Les contrôles passent par le DOM et le stockage, jamais par une capture ;
chaque geste attend un état (tests/banc_attente.py) ; un rechargement du shell passe par tests/banc_stockage.py."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _navigateur import CHROMIUM  # noqa: E402
import banc_outil  # noqa: E402
import suite_file_block  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_lu, attendre_outil, attendre_shell, exemple  # noqa: E402
from banc_stockage import reopen  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
KEEPS_FR = 'Le preset garde l’emport, le carburant, les leurres, les paillettes, le canon et les options d’équipement.'
KEEPS_EN = 'The preset keeps the loadout, fuel, flares, chaff, gun and equipment options.'
FM_FR = 'Un preset garde aussi le carburant, les leurres, les paillettes, le canon et les options d’équipement. « Recopier sur les autres unités du groupe » donne le même emport aux unités du même type.'
FM_EN = 'A preset also keeps fuel, flares, chaff, gun and equipment options. “Copy to the other units of the group” gives the same loadout to the units of the same type.'
TYPE = 'Mi-24P'


def read(*chemin):
    return ROOT.joinpath(*chemin).read_text(encoding='utf-8')


# ----- node : presetsMerge, la fonction du bloc de fusion -----

NODE = """
%s
const types = ['Mi-24P', 'Ka-50'];
const ids = (() => { let n = 0; return () => 'n' + (++n); })();
const out = {};
const P = (name, extra) => Object.assign({ id: 'a-' + name, name: name, pylons: { '1': { CLSID: 'X' } } }, extra || {});
// 1. set et props gardés, réduits ; un preset d'avant reste tel quel
let d = {};
presetsMerge(d, { 'Mi-24P': [
  P('plein', { set: { fuel: '850.5', flare: 96, chaff: '0', gun: '50', zzz: '1', pylons: 'x' }, props: { ExhaustScreen: false, Armor: 'B', N: 3, Z: [1], O: { a: 1 }, nul: null, __proto__x: true } }),
  P('avant'),
  P('vide', { set: {}, props: {} })
] }, types, ids);
out.kept = d['Mi-24P'];
// 2. mal formé : set tableau, texte, nombre, null ; props tableau ; valeurs d'un mauvais type dans set
d = {};
const bad = JSON.parse('{"Mi-24P":[' + [
  '{"id":"b1","name":"tab","pylons":{"1":{}},"set":["a"],"props":[1]}',
  '{"id":"b2","name":"txt","pylons":{"1":{}},"set":"x","props":"y"}',
  '{"id":"b3","name":"num","pylons":{"1":{}},"set":3,"props":4}',
  '{"id":"b4","name":"nul","pylons":{"1":{}},"set":null,"props":null}',
  '{"id":"b5","name":"types","pylons":{"1":{}},"set":{"fuel":true,"flare":null,"chaff":[1],"gun":{"a":1}},"props":{"ok":true}}',
  '{"id":"b6","name":"proto","pylons":{"1":{}},"set":{"__proto__":{"fuel":"1"},"fuel":"7"},"props":{"__proto__":{"polluted":true},"constructor":1,"prototype":2,"ExhaustScreen":true}}'
].join(',') + ']}');
presetsMerge(d, bad, types, ids);
out.bad = d['Mi-24P'].map(p => ({ name: p.name, set: p.set, props: p.props, keys: Object.keys(p) }));
out.polluted = ({}).polluted === undefined && ({}).fuel === undefined;
out.protoOwn = d['Mi-24P'].map(p => p.props ? Object.getOwnPropertyNames(p.props) : null);
// 3. un nom déjà pris garde celui de dst, même sans set
d = { 'Mi-24P': [{ id: 'm1', name: 'plein', pylons: { '2': { CLSID: 'Y' } } }] };
presetsMerge(d, { 'Mi-24P': [P('plein', { set: { fuel: '1' }, props: { A: true } })] }, types, ids);
out.taken = d['Mi-24P'];
// 4. un second passage de la même bibliothèque ne change rien (la forme d'un preset est stable)
const once = {}; presetsMerge(once, { 'Mi-24P': [P('plein', { set: { fuel: '850.5', flare: '1', chaff: '0', gun: '5' }, props: { ExhaustScreen: false } })] }, types, ids);
const twice = {}; presetsMerge(twice, once, types, ids);
out.stable = JSON.stringify(once) === JSON.stringify(twice);
console.log(JSON.stringify(out));
"""


def node_merge():
    r = subprocess.run(['node', '-e', NODE % suite_file_block.build_presets_merge()], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_presets_merge_keeps_set_and_props_and_leaves_an_older_preset_as_it_was():
    o = node_merge()
    plein, avant, vide = o['kept']
    assert plein['set'] == {'fuel': '850.5', 'flare': 96, 'chaff': '0', 'gun': '50'}                               # les quatre clés, texte ou nombre ; la clé de trop et la valeur d'un autre type, non
    assert plein['props'] == {'ExhaustScreen': False, 'Armor': 'B', 'N': 3, '__proto__x': True}                    # booléen, texte, nombre ; ni tableau, ni objet, ni null
    assert avant == {'id': 'a-avant', 'name': 'avant', 'pylons': {'1': {'CLSID': 'X'}}}                           # un preset d'avant : ni set ni props, le même objet à la clé près
    assert vide['set'] == {} and vide['props'] == {}                                                                # des objets simples vides restent vides ({} pour une unité sans option changée)


def test_presets_merge_drops_a_malformed_set_or_props_and_the_dangerous_keys():
    o = node_merge()
    tab, txt, num, nul, types, proto = o['bad']
    for p in (tab, txt, num, nul):
        assert p['keys'] == ['id', 'name', 'pylons'], p                                                            # tableau, texte, nombre, null : écartés, le preset reste
    assert types['set'] == {} and types['props'] == {'ok': True}                                                   # des valeurs de mauvais type, écartées une à une
    assert proto['set'] == {'fuel': '7'} and proto['props'] == {'ExhaustScreen': True}                             # __proto__, constructor, prototype : jamais gardés
    assert o['polluted'] is True and o['protoOwn'][-1] == ['ExhaustScreen']


def test_presets_merge_keeps_the_name_rule_and_is_stable():
    o = node_merge()
    assert o['taken'] == [{'id': 'm1', 'name': 'plein', 'pylons': {'2': {'CLSID': 'Y'}}}]                         # un nom déjà pris : celui de dst, tel quel
    assert o['stable'] is True                                                                                      # relire ce qu'on vient d'écrire ne change rien


# ----- les fichiers : une seule fonction, les textes, le CHANGELOG, le numéro -----

def test_presets_merge_is_one_function_at_the_byte_in_the_shell_and_the_flight_configurator():
    fn = suite_file_block.build_presets_merge()
    assert read('dist', 'dcs_mission_plan.html').count(fn) == 1
    assert read('dist', 'dcs_flight_configurator.html').count(fn) == 1
    assert read('dist', 'dcs_mission_plan.html').count('function presetsMerge(') == 1 and read('dist', 'dcs_flight_configurator.html').count('function presetsMerge(') == 1
    assert 'set?, props?' in fn and 'p.set' in fn and 'p.props' in fn


def test_the_texts_the_field_manual_the_changelog_and_the_number():
    fc = read('dist', 'dcs_flight_configurator.html')
    for k, fr, en in (('cmp.copy', 'Recopier sur les autres unités du groupe', 'Copy to the other units of the group'),
                      ('cmp.copy.tip', 'Emport, carburant, leurres, paillettes, canon et options, sur les unités du même type', 'Loadout, fuel, flares, chaff, gun and options, to the units of the same type'),
                      ('cmp.copy.done.one', 'Emport recopié sur {0} unité', 'Loadout copied to {0} unit'),
                      ('cmp.copy.done.many', 'Emport recopié sur {0} unités', 'Loadout copied to {0} units'),
                      ('cmp.save.keeps', KEEPS_FR, KEEPS_EN)):
        assert fc.count(' "%s": %s,\n' % (k, json.dumps(fr, ensure_ascii=False))) == 1, k          # le dictionnaire est écrit en JSON dans le fichier construit
        assert fc.count(' "%s": %s,\n' % (k, json.dumps(en, ensure_ascii=False))) == 1, k
    fm = re.sub(r'\s+', ' ', read('dist', 'dcs_field_manual.html'))
    assert fm.count(FM_FR) == 1 and fm.count(FM_EN) == 1
    log = read('CHANGELOG.md')
    pack = ('**Loadout**\n- *Copy to the other units of the group* gives the loadout, its settings and the equipment options to the units of the same type; *Restore* brings the previous ones back.\n'
            '- A preset also keeps fuel, flares, chaff, gun and equipment options; older presets still change the stations only.\n')
    unreleased = log.split('\n## Unreleased\n', 1)[1].split('\n## ', 1)[0]
    fcl = unreleased.split('\n### Flight Configurator\n', 1)[1].split('\n### ', 1)[0]
    assert fcl.rstrip('\n').endswith(pack.rstrip('\n'))                                                             # à la fin de « Flight Configurator », « Unreleased »
    assert re.search(r'^DEV_BUILD = 39$', read('version_block.py'), re.M)
    assert 'MP-V2.4.0+39` for this one' in log and 'MP-V2.4.0+39</span>' in read('dist', 'dcs_mission_plan.html')


# ----- le navigateur : un seul lancement -----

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


def open_shell_fc(br, lang='fr'):
    """Le shell 1 280 × 900, l'exemple du Flight Leader (CAESAR, deux Mi-24P), le Flight Configurator ouvert. Rend (page, cadre)."""
    ctx = br.new_context(viewport={'width': 1280, 'height': 900}, locale=lang + '-' + lang.upper())
    ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '%s'); } catch (e) {} })();" % lang)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'fl')
    pg.click('#card-fc')
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre_images(fc, 2)
    return pg, fc


def reopen_fc(pg):
    """Le shell rechargé (tests/banc_stockage.py), le Flight Configurator rouvert par l'adresse."""
    reopen(pg, lambda p: p.wait_for_function("() => { const f = document.getElementById('iframe-fc'); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('#blk-cmp'); }", timeout=90000), gone=(), outil='fc')
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre(fc, "typeof selUnit === 'function' && !!selUnit() && !!document.querySelector('#blk-cmp [data-act=cmp-save]')", "l'emport rouvert")
    return fc


def open_fc_alone(br, w=1280, h=900, touch=False, lang='fr'):
    pg, fc = banc_outil.ouvert(br, 'fc', w, h, groupe='fl', lang=lang, touch=touch, contextes=CONTEXTS)
    attendre_images(fc, 2)
    return pg, fc


def set_station(fc, n, clsid):
    fc.evaluate("([n, c]) => { const s = document.querySelector('.cmp-row[data-st=\"' + n + '\"] select'); s.value = c; s.dispatchEvent(new Event('change', { bubbles: true })); }", [n, clsid])


def set_field(fc, k, v):
    fc.evaluate("([k, v]) => { const i = document.querySelector('#blk-cmp input[data-k=\"' + k + '\"]'); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }", [k, v])


def choose_from(fc, key):
    fc.evaluate("(k) => { const s = document.getElementById('cmp-from'); s.value = k; s.dispatchEvent(new Event('change', { bubbles: true })); }", key)


def stable(fc, fi, ui):
    return fc.evaluate("([fi, ui]) => stableJson(S.flights[fi].units[ui])", [fi, ui])


def unit_state(fc, ui, fi=0):
    return fc.evaluate("""([fi, ui]) => { const u = S.flights[fi].units[ui], lo = u.loadout;
      return { type: u.type, props: u.props, lo: lo && { key: lo.key, label: loLabel(lo), mod: lo.modified, pylons: cleanPylons(lo.pylons), fuel: lo.fuel, flare: lo.flare, chaff: lo.chaff, gun: lo.gun,
        baseSame: !!lo.base && stableJson(loSnap(lo)) === stableJson(lo.base) } }; }""", [fi, ui])


def lib_text(fc):
    return fc.evaluate("() => localStorage.getItem('fc_presets_v1')")


def compose(fc):
    """L'unité choisie : une arme à la station 1 (et sa jumelle), du carburant à 50 %, des leurres, le canon, l'option d'équipement décochée."""
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    set_field(fc, 'fuel', '850.5')
    set_field(fc, 'flare', '96')
    set_field(fc, 'gun', '50')
    fc.evaluate("document.querySelector('.fc-eq input[data-eq=ExhaustScreen]').click()")
    attendre(fc, "selUnit().u.props.ExhaustScreen === false && selUnit().u.loadout.fuel === '850.5' && selUnit().u.loadout.gun === '50'", "l'emport composé : carburant 850,5, canon 50, option décochée",
             lu="JSON.stringify([selUnit().u.props, selUnit().u.loadout])")


# ----- 1 280 × 900 : le preset -----

@needs_pw
def test_a_preset_keeps_the_whole_loadout_also_after_a_reload_and_an_older_preset_changes_the_stations_only(browser):
    pg, fc = open_shell_fc(browser)
    compose(fc)
    src = unit_state(fc, 0)
    assert src['lo']['pylons']['1'] == {'CLSID': '{2x9M120_Ataka_V}'}
    # la phrase, sous le nom, à l'enregistrement : mot pour mot
    fc.click('#blk-cmp [data-act="cmp-save"]')
    attendre(fc, "!!document.querySelector('#blk-cmp input[data-k=\"cmp-name\"]')", 'le nom du preset demandé')
    assert fc.evaluate("document.querySelector('#blk-cmp .cmp-keeps').textContent") == KEEPS_FR
    assert fc.evaluate("document.querySelector('#blk-cmp input[data-k=\"cmp-name\"]').closest('.ed-field').nextElementSibling.classList.contains('cmp-keeps')")       # sous le nom, comme la maquette
    fc.fill('#blk-cmp input[data-k="cmp-name"]', 'Patrouille AT')
    fc.click('#blk-cmp [data-act="cmp-save-go"]')
    attendre(fc, "JSON.parse(localStorage.getItem('fc_presets_v1') || '{\"mine\":{}}').mine['Mi-24P'] && JSON.parse(localStorage.getItem('fc_presets_v1')).mine['Mi-24P'].length === 1", 'le preset écrit au stockage')
    lib = json.loads(lib_text(fc))['mine'][TYPE]
    assert len(lib) == 1 and lib[0]['name'] == 'Patrouille AT'
    assert lib[0]['set'] == {'fuel': '850.5', 'flare': '96', 'chaff': '0', 'gun': '50'} and lib[0]['props'] == {'ExhaustScreen': False}
    assert lib[0]['pylons'] == src['lo']['pylons']
    key = 'm:' + lib[0]['id']
    # posé sur l'autre unité : mêmes stations, réglages, option, pas de « modifié »
    fc.evaluate("selectUnit(0, 1)")
    attendre(fc, "S.sel.u === 1 && !!document.getElementById('cmp-from')", "l'unité 2 choisie")
    assert unit_state(fc, 1)['props'] == {} and unit_state(fc, 1)['lo']['fuel'] == '1701'
    choose_from(fc, key)
    attendre(fc, "selUnit().u.loadout && selUnit().u.loadout.key === arg", 'le preset posé sur l\'unité 2', arg=key, lu="JSON.stringify(selUnit().u.loadout)")
    got = unit_state(fc, 1)
    assert got['lo']['pylons'] == src['lo']['pylons']
    assert [got['lo'][k] for k in ('fuel', 'flare', 'chaff', 'gun')] == ['850.5', '96', '0', '50']
    assert got['props'] == {'ExhaustScreen': False}
    assert got['lo']['mod'] is False and got['lo']['baseSame'] is True and got['lo']['label'] == 'Patrouille AT'
    assert fc.evaluate("document.querySelector('.fc-eq input[data-eq=ExhaustScreen]').checked") is False
    assert 'modifié' not in fc.evaluate("document.getElementById('cmp-lo-line').textContent")
    assert unit_state(fc, 0)['lo']['fuel'] == '850.5'                                                              # l'unité 1 n'a pas bougé
    # un preset d'avant (stations seules) et un preset aux réglages hors règle, joints à la bibliothèque avant le rechargement
    old_pylons = {'1': {'CLSID': '{2x9M120F_Ataka_V}'}, '6': {'CLSID': '{2x9M120F_Ataka_V}'}}
    pg.evaluate("""(op) => { const o = JSON.parse(localStorage.getItem('fc_presets_v1')); o.mine['Mi-24P'].push({ id: 'pold', name: 'Ancien', pylons: op },
        { id: 'phors', name: 'Hors règle', pylons: op, set: { fuel: '99999', flare: '0', chaff: '0', gun: '100' }, props: {} }); localStorage.setItem('fc_presets_v1', JSON.stringify(o)); }""", old_pylons)
    before = lib_text(fc)
    fc = reopen_fc(pg)
    after = lib_text(fc)
    assert json.loads(after)['mine'][TYPE][0] == json.loads(before)['mine'][TYPE][0]                               # le shell et le module relisent la bibliothèque sans perdre set ni props
    assert json.loads(after)['mine'][TYPE][1] == {'id': 'pold', 'name': 'Ancien', 'pylons': old_pylons}           # un preset d'avant reste sans eux
    assert json.dumps(json.loads(after)['mine'][TYPE]) == json.dumps(json.loads(before)['mine'][TYPE])             # les trois presets du type, à l'octet (la clé gagne seulement une liste vide par type, comme avant le lot)
    # le même geste après le rechargement : on vide l'unité 2, on recoche l'option, on repose le preset
    fc.evaluate("selectUnit(0, 1)")
    attendre(fc, "S.sel.u === 1 && !!document.getElementById('cmp-from')", "l'unité 2 choisie après le rechargement")
    fc.click('#blk-cmp [data-act="cmp-clear"]')
    attendre(fc, "selUnit().u.loadout === null", "l'emport de l'unité 2 vidé")
    fc.evaluate("document.querySelector('.fc-eq input[data-eq=ExhaustScreen]').click()")
    attendre(fc, "selUnit().u.props.ExhaustScreen === true", "l'option recochée")
    choose_from(fc, key)
    attendre(fc, "selUnit().u.loadout && selUnit().u.loadout.key === arg", 'le preset posé après le rechargement', arg=key, lu="JSON.stringify(selUnit().u.loadout)")
    got2 = unit_state(fc, 1)
    assert got2['lo']['pylons'] == src['lo']['pylons'] and [got2['lo'][k] for k in ('fuel', 'flare', 'chaff', 'gun')] == ['850.5', '96', '0', '50']
    assert got2['props'] == {'ExhaustScreen': False} and got2['lo']['mod'] is False and got2['lo']['baseSame'] is True
    # un preset d'avant ne change que les stations : les réglages et les options en place restent
    set_field(fc, 'fuel', '1000')
    fc.evaluate("document.querySelector('.fc-eq input[data-eq=ExhaustScreen]').click()")
    attendre(fc, "selUnit().u.props.ExhaustScreen === true && selUnit().u.loadout.fuel === '1000'", "le carburant à 1 000 et l'option recochée")
    choose_from(fc, 'm:pold')
    attendre(fc, "selUnit().u.loadout.key === 'm:pold'", 'le preset d\'avant posé')
    old = unit_state(fc, 1)
    assert old['lo']['pylons'] == old_pylons and old['lo']['fuel'] == '1000' and old['lo']['gun'] == '50' and old['lo']['flare'] == '96'
    assert old['props'] == {'ExhaustScreen': True}
    # des réglages hors règle sont ramenés dans la règle, et c'est cette photo qui est la source (pas de « modifié »)
    choose_from(fc, 'm:phors')
    attendre(fc, "selUnit().u.loadout.key === 'm:phors'", 'le preset hors règle posé')
    hors = unit_state(fc, 1)
    assert hors['lo']['fuel'] == '1701' and hors['lo']['mod'] is False and hors['lo']['baseSame'] is True and hors['props'] == {}
    assert pg.errs == []


# ----- 1 280 × 900 : la recopie -----

def add_units_and_types(fc):
    """Le groupe CAESAR à quatre unités : deux autres Mi-24P et un Mi-8MT en dernier ; un second groupe, que la recopie ne doit pas toucher."""
    for _ in range(2):
        fc.click('#col-left [data-act="add-unit"]')
    attendre(fc, "S.flights[0].units.length === 4", 'le groupe à quatre unités')
    fc.evaluate("() => { const s = document.querySelectorAll('select[data-k=utype]')[3]; s.value = 'Mi-8MT'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    attendre(fc, "S.flights[0].units[3].type === 'Mi-8MT' || !document.getElementById('ui-confirm').hidden", 'le type Mi-8MT posé, ou sa confirmation demandée', lu="[S.flights[0].units[3].type, document.getElementById('ui-confirm') && document.getElementById('ui-confirm').hidden]")
    if fc.evaluate("S.flights[0].units[3].type") != 'Mi-8MT':
        fc.evaluate("document.getElementById('ui-confirm-ok').click()")
        attendre(fc, "S.flights[0].units[3].type === 'Mi-8MT'", 'le type Mi-8MT posé après confirmation')
    fc.click('#col-left [data-act="add-flight"]')
    attendre(fc, "S.flights.length === 2", 'un second groupe')


GROUP_REST = """(fi) => S.flights[fi].units.map(u => JSON.stringify({ radios: u.radios, livery: u.livery, stand: u.stand, name: u.name, callsign: u.callsign, onboard: u.onboard, type: u.type }))"""


@needs_pw
def test_copy_to_the_other_units_of_the_group_changes_two_units_and_restore_gives_the_sheet_back_at_the_byte(browser):
    pg, fc = open_fc_alone(browser)
    add_units_and_types(fc)
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe 1 choisie")
    # la recopie sans emport : le bouton existe (le groupe a plusieurs unités) mais reste inactif tant que l'unité n'a pas d'emport (vidée) ; avec l'emport composé, il s'active
    btn = "#blk-cmp [data-act=\"cmp-copy\"]"
    assert fc.evaluate("(s) => { const b = document.querySelector(s); return [b.textContent, b.getAttribute('title'), b.classList.contains('miz-btn'), b.parentElement.classList.contains('cmp-acts'), b.previousElementSibling.getAttribute('data-act')]; }", btn) \
        == ['Recopier sur les autres unités du groupe', 'Emport, carburant, leurres, paillettes, canon et options, sur les unités du même type', True, True, 'cmp-clear']
    fc.click('#blk-cmp [data-act="cmp-clear"]')
    attendre(fc, "selUnit().u.loadout === null", "l'emport de l'unité 1 vidé")
    assert fc.evaluate("(s) => document.querySelector(s).disabled", btn) is True
    compose(fc)
    attendre(fc, "document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled === false", 'le bouton actif avec un emport et des unités du même type')
    # l'unité 2 : des radios, une livrée, un nom ; l'unité 3 un emport à elle ; l'unité 4 (Mi-8MT) un emport à elle aussi
    fc.evaluate("""() => { const f = S.flights[0]; f.units[1].livery = 'Zorro'; f.units[1].name = 'Deux'; f.units[1].radios = { r: 1 };
      f.units[2].loadout = makeLoadout('Mi-24P', { key: '~empty', label: 'x', src: '' }, { '1': { CLSID: '{B919B0F4-7C25-455E-9A02-CEA51DB895E3}' } }, null); f.units[2].props = { ExhaustScreen: true, AdditionalArmor: true };
      f.units[3].loadout = makeLoadout('Mi-8MT', { key: '~empty', label: 'x', src: '' }, {}, null); f.units[3].props = { AdditionalArmor: false }; renderAll(); commitNow(); }""")
    attendre(fc, "!_saveTimer", "l'écriture du groupe faite")
    before_file = fc.evaluate("localStorage.getItem('flight_set_v1')")
    keep = {'rest': fc.evaluate(GROUP_REST, 0), 'g2': fc.evaluate("stableJson(S.flights[1])"), 'src': stable(fc, 0, 0), 'u4': stable(fc, 0, 3), 'tx': fc.evaluate("stableJson(S.flights.map(f => f.units.map(u => [u.loadout, u.props])))")}
    # le geste
    fc.click(btn)
    attendre(fc, "!!document.querySelector('#toast.show button.toast-action')", 'le toast « Restaurer » affiché', lu="document.getElementById('toast').className")
    assert fc.evaluate("document.querySelector('#toast span').textContent").strip() == 'Emport recopié sur 2 unités ·'
    s = unit_state(fc, 0)
    for ui in (1, 2):
        u = unit_state(fc, ui)
        assert u['lo']['key'] == 'copy' and u['lo']['label'] == 'copié de CAESAR-1' and u['lo']['pylons'] == s['lo']['pylons']
        assert [u['lo'][k] for k in ('fuel', 'flare', 'chaff', 'gun')] == ['850.5', '96', '0', '50'] and u['props'] == {'ExhaustScreen': False}
        assert u['lo']['mod'] is False and u['lo']['baseSame'] is True
    assert stable(fc, 0, 3) == keep['u4'] and stable(fc, 0, 0) == keep['src']                                              # le Mi-8MT et la source : intacts
    assert fc.evaluate(GROUP_REST, 0) == keep['rest'] and fc.evaluate("stableJson(S.flights[1])") == keep['g2']    # radios, livrée, place, nom, et l'autre groupe : intacts
    assert fc.evaluate("localStorage.getItem('flight_set_v1')") != before_file
    attendre(fc, "!_saveTimer", "l'écriture faite")
    after_file = fc.evaluate("localStorage.getItem('flight_set_v1')")
    assert json.loads(after_file)['flights'][0]['units'][1]['loadout']['key'] == 'copy'                           # la fiche partagée porte la recopie
    # « Restaurer » : la fiche à l'octet, la mémoire et l'écran comme avant
    fc.click('#toast.show button.toast-action')
    attendre(fc, "stableJson(S.flights.map(f => f.units.map(u => [u.loadout, u.props]))) === arg", "l'emport et les options d'avant en mémoire", arg=keep['tx'])
    attendre(fc, "!_saveTimer", "l'écriture faite après la restauration")
    assert fc.evaluate("localStorage.getItem('flight_set_v1')") == before_file
    assert fc.evaluate(GROUP_REST, 0) == keep['rest'] and fc.evaluate("stableJson(S.flights[1])") == keep['g2']
    assert unit_state(fc, 1)['lo'] is None or unit_state(fc, 1)['lo']['key'] != 'copy'
    assert pg.errs == []


@needs_pw
def test_the_copy_button_follows_the_unit_and_the_group_and_a_pending_typing_is_written_before_the_copy(browser):
    pg, fc = open_fc_alone(browser)
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "!!document.querySelector('#blk-cmp [data-act=cmp-copy]')", 'le bouton dans un groupe de deux unités')
    # un groupe d'une seule unité : pas de bouton
    fc.click('#col-left [data-act="add-flight"]')
    attendre(fc, "S.flights.length === 2", 'un second groupe')
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && !!document.getElementById('cmp-from')", 'le groupe 2 choisi')
    assert fc.evaluate("!document.querySelector('#blk-cmp [data-act=cmp-copy]')") is True
    # deux unités de types différents : inactif même avec un emport
    fc.click('#col-left [data-act="add-unit"] >> nth=1')
    attendre(fc, "S.flights[1].units.length === 2", 'le groupe 2 à deux unités')
    fc.evaluate("() => { const s = document.querySelectorAll('select[data-k=utype]')[3]; s.value = 'Mi-8MT'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    attendre(fc, "S.flights[1].units[1].type === 'Mi-8MT' || !document.getElementById('ui-confirm').hidden", 'le type Mi-8MT posé', lu="S.flights[1].units[1].type")
    if fc.evaluate("S.flights[1].units[1].type") != 'Mi-8MT':
        fc.evaluate("document.getElementById('ui-confirm-ok').click()")
        attendre(fc, "S.flights[1].units[1].type === 'Mi-8MT'", 'le type Mi-8MT posé après confirmation')
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe 2 choisie")
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    attendre(fc, "!!selUnit().u.loadout", "un emport composé")
    assert fc.evaluate("document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled") is True                  # pas d'autre unité du même type
    # la frappe en attente part avant la copie : « Restaurer » ne l'efface pas
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe 1 choisie")
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    attendre(fc, "document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled === false", 'le bouton actif')
    attendre(fc, "!_saveTimer", "l'écriture faite")
    fc.evaluate("""() => { const i = document.querySelectorAll('#col-left input[data-k=uname]')[1]; i.value = 'Frappe'; i.dispatchEvent(new Event('input', { bubbles: true })); }""")
    assert fc.evaluate("!!_saveTimer") is True                                                                      # la frappe est en attente (400 ms)
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "!!document.querySelector('#toast.show button.toast-action')", 'le toast « Restaurer »')
    assert fc.evaluate("JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].units[1].name") == 'Frappe'
    assert fc.evaluate("document.querySelector('#toast span').textContent").strip() == 'Emport recopié sur 1 unité ·'
    fc.click('#toast.show button.toast-action')
    attendre(fc, "S.flights[0].units[1].loadout === null || S.flights[0].units[1].loadout.key !== 'copy'", "l'emport d'avant rendu")
    attendre(fc, "!_saveTimer", "l'écriture faite après la restauration")
    assert fc.evaluate("S.flights[0].units[1].name") == 'Frappe' and fc.evaluate("JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].units[1].name") == 'Frappe'
    assert pg.errs == []


@needs_pw
def test_restore_after_two_copies_on_two_groups_gives_both_back_and_a_forced_write_brings_neither_copy_back(browser):
    pg, fc = open_fc_alone(browser)
    # le groupe B : deux unités, l'unité 1 composée à part ; le groupe A : l'unité 1 composée
    fc.click('#col-left [data-act="add-flight"]')
    attendre(fc, "S.flights.length === 2", 'un second groupe')
    fc.click('#col-left [data-act="add-unit"] >> nth=1')
    attendre(fc, "S.flights[1].units.length === 2", 'le groupe B à deux unités')
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe B choisie")
    set_station(fc, '1', '{2x9M120F_Ataka_V}')
    set_field(fc, 'fuel', '600')
    attendre(fc, "!!selUnit().u.loadout && selUnit().u.loadout.fuel === '600'", "l'emport du groupe B composé")
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe A choisie")
    compose(fc)
    fc.evaluate("commitNow()")
    attendre(fc, "!_saveTimer", "l'écriture faite")
    before_file = fc.evaluate("localStorage.getItem('flight_set_v1')")
    mem = "stableJson(S.flights.map(f => f.units.map(u => [u.loadout, u.props])))"
    before_mem = fc.evaluate(mem)
    file_side = "() => stableJson(gsRead().flights.map(f => f.units.map(u => [u.loadout || null, u.props])))"
    # la première recopie, sur le groupe A ; la seconde, sur le groupe B, le toast de la première encore à l'écran
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "!!document.querySelector('#toast.show button.toast-action') && S.flights[0].units[1].loadout.key === 'copy'", 'la recopie du groupe A faite, son toast affiché')
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 0 && document.querySelector('#blk-cmp [data-act=cmp-copy]') && !document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled", "l'unité 1 du groupe B choisie, le bouton actif")
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "S.flights[1].units[1].loadout && S.flights[1].units[1].loadout.key === 'copy' && !!document.querySelector('#toast.show button.toast-action')", 'la recopie du groupe B faite, son toast affiché')
    attendre(fc, "!_saveTimer", "l'écriture faite")
    assert fc.evaluate("localStorage.getItem('flight_set_v1')") != before_file
    # « Restaurer » : la fiche à l'octet d'avant les deux, la mémoire des deux groupes égale à la fiche
    fc.click('#toast.show button.toast-action')
    attendre(fc, "%s === arg" % mem, "l'emport et les options d'avant les deux recopies, en mémoire", arg=before_mem)
    attendre(fc, "!_saveTimer", "l'écriture faite après la restauration")
    assert fc.evaluate("localStorage.getItem('flight_set_v1')") == before_file
    assert fc.evaluate(file_side) == before_mem == fc.evaluate(mem)
    # une écriture forcée ensuite ne ramène aucune des deux copies
    fc.evaluate("commitNow()")
    assert fc.evaluate("localStorage.getItem('flight_set_v1')") == before_file
    assert fc.evaluate(mem) == before_mem and fc.evaluate(file_side) == before_mem
    assert fc.evaluate("S.flights.every(f => f.units.every(u => !u.loadout || u.loadout.key !== 'copy'))") is True
    assert pg.errs == []


def new_group_with_units(fc, n):
    """Un second groupe (une unité) puis jusqu'à n unités, le groupe choisi."""
    fc.click('#col-left [data-act="add-flight"]')
    attendre(fc, "S.flights.length === 2", 'un second groupe')
    for k in range(1, n):
        fc.click('#col-left [data-act="add-unit"] >> nth=1')
        attendre(fc, "S.flights[1].units.length === arg", 'le groupe B à %d unités' % (k + 1), arg=k + 1)
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe B choisie")


COPY_STATE = "() => { const b = document.querySelector('#blk-cmp [data-act=cmp-copy]'); return b ? (b.disabled ? 'inactif' : 'actif') : 'absent'; }"


@needs_pw
def test_the_copy_button_follows_the_adding_of_a_unit_to_the_chosen_group_at_once(browser):
    pg, fc = open_fc_alone(browser)
    new_group_with_units(fc, 1)
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    attendre(fc, "!!selUnit().u.loadout", "un emport composé dans le groupe d'une seule unité")
    assert fc.evaluate(COPY_STATE) == 'absent'
    # une saisie en cours dans la boîte du nom : l'ajout d'une unité ne la perd pas (même champ, même texte, même foyer)
    fc.evaluate("selectUnit(1, 0)")
    fc.click('#blk-cmp [data-act="cmp-save"]')
    attendre(fc, "!!document.querySelector('#blk-cmp input[data-k=\"cmp-name\"]')", 'le nom du preset demandé')
    fc.evaluate("() => { const i = document.querySelector('#blk-cmp input[data-k=\"cmp-name\"]'); i.focus(); i.value = 'Frappe en cours'; i.dispatchEvent(new Event('input', { bubbles: true })); i.__marque = 1; }")
    # juste après « Ajouter une unité », sans autre geste : le bouton est là et actif (la nouvelle unité a le même type)
    state = fc.evaluate("() => { document.querySelectorAll('#col-left [data-act=\"add-unit\"]')[1].click(); return (%s)(); }" % COPY_STATE)
    assert state == 'actif', state
    assert fc.evaluate("() => { const i = document.querySelector('#blk-cmp input[data-k=\"cmp-name\"]'); return [!!i && i.__marque === 1, i && i.value, document.activeElement === i]; }") == [True, 'Frappe en cours', True]
    # groupe [Mi-24P, Mi-8MT], le Mi-8MT choisi avec un emport : inactif ; une unité de plus (un Mi-8MT) : actif aussitôt
    fc.evaluate("() => { const s = document.querySelectorAll('select[data-k=utype]')[3]; s.value = 'Mi-8MT'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    attendre(fc, "S.flights[1].units[1].type === 'Mi-8MT' || !document.getElementById('ui-confirm').hidden", 'le type Mi-8MT posé, ou sa confirmation', lu="S.flights[1].units[1].type")
    if fc.evaluate("S.flights[1].units[1].type") != 'Mi-8MT':
        fc.evaluate("document.getElementById('ui-confirm-ok').click()")
        attendre(fc, "S.flights[1].units[1].type === 'Mi-8MT'", 'le type Mi-8MT posé après confirmation')
    fc.evaluate("selectUnit(1, 1)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 1 && !!document.getElementById('cmp-from')", "le Mi-8MT du groupe B choisi")
    fc.evaluate("() => { const s = document.querySelector('.cmp-row select'); const o = Array.from(s.options).filter(o => o.value)[0]; s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    attendre(fc, "!!selUnit().u.loadout && selUnit().u.type === 'Mi-8MT'", "un emport composé sur le Mi-8MT")
    assert fc.evaluate(COPY_STATE) == 'inactif'
    state = fc.evaluate("() => { document.querySelectorAll('#col-left [data-act=\"add-unit\"]')[1].click(); return (%s)(); }" % COPY_STATE)
    assert state == 'actif', state
    assert fc.evaluate("S.flights[1].units.map(u => u.type)") == ['Mi-24P', 'Mi-8MT', 'Mi-8MT']
    assert pg.errs == []


@needs_pw
def test_a_rename_between_two_copies_is_kept_and_restore_undoes_the_second_copy_only(browser):
    pg, fc = open_fc_alone(browser)
    new_group_with_units(fc, 2)
    set_station(fc, '1', '{2x9M120F_Ataka_V}')
    set_field(fc, 'fuel', '600')
    attendre(fc, "!!selUnit().u.loadout && selUnit().u.loadout.fuel === '600'", "l'emport du groupe B composé")
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe A choisie")
    compose(fc)
    fc.evaluate("commitNow()")
    attendre(fc, "!_saveTimer", "l'écriture faite")
    mem = "stableJson(S.flights.map(f => f.units.map(u => [u.loadout, u.props])))"
    file_side = "() => stableJson(gsRead().flights.map(f => f.units.map(u => [u.loadout || null, u.props])))"
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "!!document.querySelector('#toast.show button.toast-action') && S.flights[0].units[1].loadout.key === 'copy'", 'la recopie du groupe A faite')
    attendre(fc, "!_saveTimer", "l'écriture de la recopie A faite")
    # un renommage entre les deux recopies, attendu jusqu'à son écriture
    fc.evaluate("""() => { const i = document.querySelectorAll('#col-left input[data-k=uname]')[1]; i.value = 'Renomme'; i.dispatchEvent(new Event('input', { bubbles: true })); }""")
    attendre(fc, "JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].units[1].name === 'Renomme'", 'le nom neuf écrit dans la fiche')
    fc.evaluate("selectUnit(1, 0)")
    attendre(fc, "S.sel.f === 1 && S.sel.u === 0 && !!document.querySelector('#blk-cmp [data-act=cmp-copy]') && !document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled", "l'unité 1 du groupe B choisie")
    before_b = fc.evaluate(mem)       # ce que la seconde recopie trouve : le groupe A recopié, le groupe B non
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "S.flights[1].units[1].loadout && S.flights[1].units[1].loadout.key === 'copy' && !!document.querySelector('#toast.show button.toast-action')", 'la recopie du groupe B faite')
    attendre(fc, "!_saveTimer", "l'écriture faite")
    fc.click('#toast.show button.toast-action')
    attendre(fc, "%s === arg" % mem, "la seule recopie du groupe B défaite, en mémoire", arg=before_b)
    # après l'écriture : la fiche porte le nom neuf et la recopie du groupe A, plus celle du groupe B ; la mémoire dit la même chose
    attendre(fc, "!_saveTimer", "l'écriture faite après la restauration")
    fc.evaluate("flushWork()")
    f = json.loads(fc.evaluate("localStorage.getItem('flight_set_v1')"))['flights']
    assert f[0]['units'][1]['name'] == 'Renomme', f[0]['units'][1]['name']
    assert f[0]['units'][1]['loadout']['key'] == 'copy' and (f[1]['units'][1].get('loadout') or {}).get('key') != 'copy'
    assert fc.evaluate("S.flights[0].units[1].name") == 'Renomme' and fc.evaluate(mem) == before_b == fc.evaluate(file_side)
    # une frappe suivie de « Restaurer » dans les 400 ms s'écrit aussi
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.querySelector('#blk-cmp [data-act=cmp-copy]') && !document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled", "l'unité 1 du groupe A choisie")
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, "!!document.querySelector('#toast.show button.toast-action') && S.flights[0].units[1].loadout.key === 'copy'", 'la recopie faite')
    attendre(fc, "!_saveTimer", "l'écriture faite")
    fc.evaluate("""() => { const i = document.querySelectorAll('#col-left input[data-k=uname]')[1]; i.value = 'Tape'; i.dispatchEvent(new Event('input', { bubbles: true })); document.querySelector('#toast.show button.toast-action').click(); }""")
    attendre(fc, "!_saveTimer", "l'écriture faite après la frappe et la restauration")
    assert json.loads(fc.evaluate("localStorage.getItem('flight_set_v1')"))['flights'][0]['units'][1]['name'] == 'Tape'
    assert fc.evaluate("S.flights[0].units[1].name") == 'Tape'
    assert pg.errs == []


MEM = "stableJson(S.flights.map(f => f.units.map(u => [u.loadout, u.props])))"
FILE_SIDE = "() => stableJson(gsRead().flights.map(f => f.units.map(u => [u.loadout || null, u.props])))"
TOAST_UP = "!!document.querySelector('#toast.show button.toast-action')"


def copy_from(fc, fi, ui=0):
    """« Recopier » depuis l'unité (fi, ui), l'écriture faite."""
    fc.evaluate("([fi, ui]) => selectUnit(fi, ui)", [fi, ui])
    attendre(fc, "S.sel.f === arg[0] && S.sel.u === arg[1] && !!document.querySelector('#blk-cmp [data-act=cmp-copy]') && !document.querySelector('#blk-cmp [data-act=cmp-copy]').disabled", "le bouton actif", arg=[fi, ui])
    fc.click('#blk-cmp [data-act="cmp-copy"]')
    attendre(fc, TOAST_UP, 'le toast « Restaurer »')
    attendre(fc, "!_saveTimer", "l'écriture faite")


def restore_click(fc):
    fc.click('#toast.show button.toast-action')
    attendre(fc, "!document.querySelector('#toast.show')", 'le toast parti')
    attendre(fc, "!_saveTimer", "l'écriture faite après la restauration")


def compose_group_a(fc):
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "S.sel.f === 0 && S.sel.u === 0 && !!document.getElementById('cmp-from')", "l'unité 1 du groupe A choisie")
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    attendre(fc, "!!selUnit().u.loadout && !_saveTimer", "l'emport composé et écrit")


@needs_pw
def test_a_group_added_between_two_copies_is_still_there_after_restore(browser):
    pg, fc = open_fc_alone(browser)
    compose_group_a(fc)
    copy_from(fc, 0)
    fc.click('#col-left [data-act="add-flight"]')
    attendre(fc, "S.flights.length === 2 && !_saveTimer", 'un groupe ajouté et écrit')
    before = fc.evaluate(MEM)
    copy_from(fc, 0)
    restore_click(fc)
    assert fc.evaluate("[S.flights.length, gsRead().flights.length]") == [2, 2]
    assert fc.evaluate(MEM) == before == fc.evaluate(FILE_SIDE)
    assert pg.errs == []


@needs_pw
def test_a_group_removed_between_two_copies_does_not_come_back_with_restore(browser):
    pg, fc = open_fc_alone(browser)
    new_group_with_units(fc, 1)
    compose_group_a(fc)
    copy_from(fc, 0)
    fc.evaluate("removeFlight(1)")
    attendre(fc, "S.flights.length === 1 && !_saveTimer", 'le groupe B retiré')
    before = fc.evaluate(MEM)
    copy_from(fc, 0)
    restore_click(fc)
    assert fc.evaluate("[S.flights.length, gsRead().flights.length]") == [1, 1]
    assert fc.evaluate(MEM) == before == fc.evaluate(FILE_SIDE)
    assert pg.errs == []


@needs_pw
def test_a_unit_removed_between_two_copies_leaves_every_remaining_unit_its_own_loadout(browser):
    pg, fc = open_fc_alone(browser)
    fc.click('#col-left [data-act="add-unit"]')
    attendre(fc, "S.flights[0].units.length === 3", 'le groupe A à trois unités')
    for ui, fuel in ((0, '500'), (1, '600'), (2, '700')):
        fc.evaluate("(ui) => selectUnit(0, ui)", ui)
        attendre(fc, "S.sel.u === arg && !!document.getElementById('cmp-from')", "l'unité choisie", arg=ui)
        set_station(fc, '1', '{2x9M120_Ataka_V}')
        set_field(fc, 'fuel', fuel)
        attendre(fc, "!!selUnit().u.loadout && selUnit().u.loadout.fuel === arg", 'son carburant', arg=fuel)
    new_group_with_units(fc, 2)
    set_station(fc, '1', '{2x9M120F_Ataka_V}')
    attendre(fc, "!!selUnit().u.loadout && !_saveTimer", "l'emport du groupe B écrit")
    copy_from(fc, 1)
    fc.evaluate("document.querySelectorAll('#col-left [data-act=\"rm-unit\"]')[0].click()")
    attendre(fc, "S.flights[0].units.length === 2 && !_saveTimer", "la première unité du groupe A retirée")
    before = fc.evaluate(MEM)
    copy_from(fc, 1)
    restore_click(fc)
    assert fc.evaluate("S.flights[0].units.map(u => u.loadout.fuel)") == ['600', '700']
    assert fc.evaluate("gsRead().flights[0].units.map(u => u.loadout.fuel)") == ['600', '700']
    assert fc.evaluate(MEM) == before == fc.evaluate(FILE_SIDE)
    assert pg.errs == []


# ----- 390 × 844 : le téléphone -----

@needs_pw
def test_on_a_phone_the_buttons_are_44px_full_width_and_nothing_overflows(browser):
    pg, fc = open_fc_alone(browser, 390, 844, touch=True)
    fc.evaluate("selectUnit(0, 0)")
    attendre(fc, "!!document.querySelector('#blk-cmp [data-act=cmp-copy]')", 'le bouton de la recopie')
    fc.evaluate("document.querySelector('#blk-cmp [data-act=cmp-copy]').scrollIntoView({ block: 'center' })")
    attendre_images(fc, 2)

    def mesure():
        return fc.evaluate("""() => { const r = s => { const e = document.querySelector('#blk-cmp ' + s); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.width * 10) / 10, Math.round(b.height * 10) / 10]; };
          const d = document.documentElement;
          return { save: r('[data-act=cmp-save]'), clear: r('[data-act=cmp-clear]'), copy: r('[data-act=cmp-copy]'), go: r('[data-act=cmp-save-go]'), cancel: r('[data-act=cmp-save-cancel]'),
            over: d.scrollWidth - d.clientWidth, bodyOver: document.body.scrollWidth - document.body.clientWidth, keeps: r('.cmp-keeps'),
            box: (() => { const b = document.querySelector('#blk-cmp'); return b.scrollWidth - b.clientWidth; })() }; }""")
    m = mesure()
    assert m['copy'][1] >= 44 and m['clear'][1] >= 44 and m['save'][1] >= 44
    assert abs(m['copy'][0] - m['clear'][0]) <= 1 and abs(m['copy'][0] - m['save'][0]) <= 1                       # pleine largeur comme ses voisins
    assert m['over'] <= 0 and m['bodyOver'] <= 0 and m['box'] <= 0
    # la boîte d'enregistrement ouverte : la phrase, les deux boutons de 44 px, rien ne déborde
    fc.evaluate("document.querySelector('#blk-cmp [data-act=cmp-save]').disabled = false")
    set_station(fc, '1', '{2x9M120_Ataka_V}')
    attendre(fc, "!!selUnit().u.loadout && !document.querySelector('#blk-cmp [data-act=cmp-save]').disabled", "l'emport composé, « Garder » actif")
    fc.evaluate("document.querySelector('#blk-cmp [data-act=cmp-save]').click()")
    attendre(fc, "!!document.querySelector('#blk-cmp .cmp-keeps')", 'la boîte du nom ouverte')
    assert fc.evaluate("document.querySelector('#blk-cmp .cmp-keeps').textContent") == KEEPS_FR
    fc.evaluate("document.querySelector('#blk-cmp .cmp-keeps').scrollIntoView({ block: 'center' })")
    attendre_images(fc, 2)
    m = mesure()
    assert m['go'][1] >= 44 and m['cancel'][1] >= 44 and m['keeps'][0] > 100
    assert m['over'] <= 0 and m['bodyOver'] <= 0 and m['box'] <= 0
    assert pg.errs == []
