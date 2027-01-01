"""Partir d'un navire (Flight Configurator) : tools/gen_ships.py, data/ships.json, la liste « Base de départ », le groupe et les places prévues de ses unités, le plan du pont, le paquet et le travail.
Le générateur se joue sur des sources fabriquées ; le reste sur le Flight Configurator construit (dist/dcs_flight_configurator.html, chromium), sans réseau ; état seulement, jamais une durée."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import banc_outil  # noqa: E402
from banc_attente import attendre  # noqa: E402
from test_rp_menaces import browser, needs_pw  # noqa: E402,F401

RAW = (ROOT / 'data' / 'ships.json').read_text(encoding='utf-8')
SHIPS = json.loads(RAW)
FC = (ROOT / 'dist' / 'dcs_flight_configurator.html').read_text(encoding='utf-8')

# un type de navire par plan (les cinq Nimitz se partagent le leur) et l'avion qu'il prend (None : aucun)
PLANS = [('tarawa', 'LHA_Tarawa', 'AV8BNA'), ('invincible', 'hms_invincible', 'AV8BNA'), ('kuznetsov', 'KUZNECOW', 'Su-33'), ('kuznetsov_2017', 'CV_1143_5', 'Su-33'),
         ('nimitz', 'Stennis', 'FA-18C_hornet'), ('forrestal', 'Forrestal', 'F-14B'), ('essex', 'Essex', 'F4U-1D'), ('veinticinco_de_mayo', 'ara_vdm', 'FA-18C_hornet'),
         ('atlantic_conveyor', 'atconveyor', 'AV8BNA'), ('type_071', 'Type_071', 'AV8BNA')]


# ---------- La table livrée ----------
def inside(pt, poly, marge=3.0):
    """Le point est dans le contour (lancer de rayon), ou à `marge` mètres au plus d'un de ses côtés (une place au bord)."""
    x, y = pt
    dans = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dans = not dans
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ((dx * dx + dy * dy) or 1)))
        if ((x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2) ** 0.5 <= marge:
            return True
    return dans


def test_delivered_table_is_complete_consistent_and_embedded():
    assert RAW == json.dumps(SHIPS, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
    assert json.dumps(SHIPS, ensure_ascii=False, sort_keys=True, separators=(',', ':')) in FC
    assert re.search(r'non-commercial use.*dcs-airfield-charts [0-9a-f]{40} ; dcs-mission-generator [0-9a-f]{40}$', SHIPS['source'])
    assert len(SHIPS['types']) == 34 and len(SHIPS['plans']) == 10
    assert {d['plan'] for d in SHIPS['types'].values() if 'plan' in d} == set(SHIPS['plans'])
    assert {t for t, d in SHIPS['types'].items() if d.get('plan') == 'nimitz'} == {'Stennis', 'CVN_71', 'CVN_72', 'CVN_73', 'CVN_75'}
    for ty, d in SHIPS['types'].items():
        assert d['fr'] and d['en'] and d['kind'] in ('catapult', 'arrested', 'ramp', 'flat', 'pad') and d['places'] >= 1, ty
    for pid, ty, _ in PLANS:
        assert SHIPS['types'][ty]['plan'] == pid
    for pid, p in SHIPS['plans'].items():
        for kind, letter in (('heli', 'H'), ('plane', 'A')):
            names = [s[0] for s in p[kind]]
            nums = [s[3] for s in p[kind] if s[3] is not None]
            assert len(names) == len(set(names)) and len(nums) == len(set(nums)) and all(n[0] == letter for n in names), (pid, kind)
            for s in p[kind]:
                if s[3] is not None:
                    assert inside((s[1], s[2]), p['outline']), (pid, s)
    admitted = {t for v in SHIPS['planes'].values() for t in v}
    types = json.loads((ROOT / 'data' / 'aircraft_types.json').read_text(encoding='utf-8'))
    assert admitted <= set(types['planes']) | {t for t in admitted if t.startswith('F-14')}
    assert SHIPS['planes']['pad'] == [] and 'Essex' in SHIPS['mi24']['none'] and 'Type_071' in SHIPS['mi24']['none'] and SHIPS['mi24']['one'] == ['atconveyor']
    assert set(SHIPS['mi24']['none']) == {t for t, d in SHIPS['types'].items() if d['kind'] == 'pad'} | {'Essex'}


# ---------- tools/gen_ships.py, sur des sources fabriquées ----------
def sources(tmp_path, casse=None):
    tried = ['Essex', 'Type_071', 'atconveyor'] + [t for t, d in SHIPS['types'].items() if d['kind'] == 'pad' and t != 'Type_071']
    types = {t: {'name': {'fr': t + ' fr', 'en': t + ' en'}, 'deck': SHIPS['types'][t]['kind'], 'places': 1} for t in tried}
    types['SansPont'] = {'name': {'fr': 'x', 'en': 'x'}}
    gen = {'types': types, 'decks': {'catapult': ['F-14B'], 'arrested': ['F4U-1D'], 'ramp': [], 'flat': ['AV8BNA'], 'pad': []}}
    deck = {'id': 'un', 'dcs_types': ['Essex'], 'code': 'U', 'title': 'Un', 'deck_height': 20, 'length': 100, 'outline': [[0, 0], [10, 0], [10, 5]], 'island': [], 'lines': [{'kind': 'wire', 'points': [[0, 0], [0, 5]]}],
            'lifts': [], 'pads': [], 'labels': [], 'helicopter_spots': [{'spot': 'H1', 'ahead': 1.5, 'starboard': -2, 'mission_number': None}], 'aircraft': 'F4U-1D',
            'aircraft_spots': [{'spot': 'A1', 'ahead': 3, 'starboard': 4, 'mission_number': 1, 'heading': 0}], 'other_aircraft_spots': [[5, 6]]}
    if casse:
        casse(deck)
    d = tmp_path / 'ships'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'decks.json').write_text(json.dumps({'format': 'dcs-decks-v1', 'source': 'DCS essai', 'decks': [deck]}), encoding='utf-8')
    g = tmp_path / 'gen.json'
    g.write_text(json.dumps(gen), encoding='utf-8')
    return d, g


def run_gen(d, g, out):
    return subprocess.run([sys.executable, '-B', str(ROOT / 'tools' / 'gen_ships.py'), str(d), str(g), str(out), '--charts-commit', 'a' * 40, '--generator-commit', 'b' * 40], capture_output=True, text=True)


def test_generator_shape_and_stability(tmp_path):
    d, g = sources(tmp_path)
    for n in ('un.json', 'deux.json'):
        r = run_gen(d, g, tmp_path / n)
        assert r.returncode == 0, r.stderr
    raw = (tmp_path / 'un.json').read_bytes()
    assert raw == (tmp_path / 'deux.json').read_bytes()
    out = json.loads(raw)
    assert out['source'] == 'DCS essai ; dcs-airfield-charts %s ; dcs-mission-generator %s' % ('a' * 40, 'b' * 40)
    assert 'SansPont' not in out['types'] and out['types']['Essex']['plan'] == 'un' and 'plan' not in out['types']['Type_071']
    assert out['plans']['un']['heli'] == [['H1', 1.5, -2, None]] and out['plans']['un']['plane'] == [['A1', 3, 4, 1]] and out['plans']['un']['other'] == [[5, 6]]
    flyable = json.loads((ROOT / 'data' / 'aircraft_types.json').read_text(encoding='utf-8'))['planes']
    assert out['planes']['catapult'] == sorted(t for t in flyable if t.startswith('F-14')) and out['planes']['pad'] == []


@pytest.mark.parametrize('casse', [lambda d: d.update(nouveau=1), lambda d: d['lines'][0].update(kind='autre'), lambda d: d['helicopter_spots'][0].update(spot='P1'), lambda d: d.update(dcs_types=['Inconnu'])],
                         ids=['champ', 'ligne', 'place', 'type'])
def test_generator_refuses_what_it_cannot_read(tmp_path, casse):
    d, g = sources(tmp_path, casse)
    r = run_gen(d, g, tmp_path / 'non.json')
    assert r.returncode != 0 and not (tmp_path / 'non.json').exists()


# ---------- Le Flight Configurator construit ----------
# un groupe par description { name, types }, sans route ; rien d'autre dans l'état
SEED = """(groups) => { S.flights = groups.map(g => { const f = newFlight(); f.name = g.name; f.units = g.types.map(t => fcMadeUnit(t)); if (g.route) f.route = { points: g.route }; return f; });
  S.sel = { f: 0, u: 0 }; renderAll(); }"""
CHOOSE = """([fi, k, v]) => { const s = document.querySelector('.fc-flight[data-f="' + fi + '"] select[data-k="' + k + '"]'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }"""
STATE = """(fi) => { const f = S.flights[fi]; return { base: f.base, ship: f.ship === undefined ? null : f.ship, back: f.shipBack === undefined ? null : f.shipBack, start: f.start,
  stands: f.units.map(u => u.stand) }; }"""
VIEW = """(fi) => { const el = flightEl(fi), sum = el.querySelector('.fp-sum'), v = e => !!e && !e.hidden && e.getClientRects().length > 0;
  return { sum: v(sum) ? sum.textContent : null, plan: v(el.querySelector('.fp-places')) ? el.querySelector('.fp-places button').textContent : null,
    label: v(el.querySelector('.fp-places')) ? el.querySelector('.fp-places label').textContent : null, back: v(el.querySelector('.fp-back')),
    start: [...el.querySelector('select[data-k="fstart"]').options].map(o => o.textContent),
    units: S.flights[fi].units.map((u, ui) => v(unitEl(fi, ui).querySelector('.fp-unit'))),
    bar: document.getElementById('fc-status').textContent }; }"""
BASES = """(fi) => { const out = []; let g = null; document.querySelector('.fc-flight[data-f="' + fi + '"] select[data-k="fbase"]').querySelectorAll('option').forEach(o => {
  const l = o.parentNode.tagName === 'OPTGROUP' ? o.parentNode.label : ''; if (l !== g) { g = l; out.push([l, []]); } out[out.length - 1][1].push(o.value); }); return out; }"""


def open_fc(br, w=1280, h=900, lang='fr', touch=False):
    pg, fr = banc_outil.ouvert(br, 'fc', w, h, lang=lang, touch=touch)
    fr.wait_for_function("typeof S !== 'undefined' && !!S && typeof fpSetShip === 'function'")
    return pg, fr


def seed(fr, *groups):
    fr.evaluate(SEED, list(groups))


def G(name, *types, **kw):
    return dict(name=name, types=list(types), **kw)


WP = 'Le 1er point de la route devient ce navire quand HQ met le vol dans la mission.'
DCS = 'DCS choisit la place. ' + WP


def order(*said):
    """Le début de la note : la place prévue de chaque unité (un nom de place, ou None sans place connue)."""
    txt = ', '.join('unité %d %s' % (i + 1, 'en ' + n if n else 'sans place connue') for i, n in enumerate(said))
    return 'DCS place les appareils dans l’ordre : %s, si personne d’autre ne part de ce navire avant ce groupe. ' % txt


def camp(fr, *camps):
    fr.evaluate("(c) => { c.forEach((x, i) => { S.flights[i].coalition = x; }); renderAll(); }", list(camps))


def marks(fr):
    """Les marques du plan ouvert : {sorte: [noms des places]}."""
    got = fr.evaluate("""() => [...document.querySelectorAll('#fp-plan .fp-st')].reduce((o, g) => { (o[g.dataset.kind] = o[g.dataset.kind] || []).push(g.dataset.id); return o; }, {})""")
    return {k: sorted(v, key=lambda n: (n[0], int(n[1:]))) for k, v in got.items()}


def places(letter, a, b):
    return ['%s%d' % (letter, i) for i in range(a, b + 1)]


def names(ids, key):
    return sorted(ids, key=lambda i: SHIPS['types'][i[5:]][key].casefold())


@needs_pw
def test_the_list_has_four_groups_and_offers_the_ships_the_group_can_use(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('A', 'Mi-24P'), G('B', 'AV8BNA'), G('C', 'Su-33'), G('D', 'F-16C_50'), G('E'))
    heli = fr.evaluate(BASES, 0)
    assert [g[0] for g in heli] == ['', 'Aérodromes', 'Porte-hélicoptères', 'Porte-avions', 'Plateformes'] and heli[0][1] == ['']
    by = {'flat': 'Porte-hélicoptères', 'catapult': 'Porte-avions', 'arrested': 'Porte-avions', 'ramp': 'Porte-avions', 'pad': 'Plateformes'}
    for label in ('Porte-hélicoptères', 'Porte-avions', 'Plateformes'):
        got = dict((g[0], g[1]) for g in heli)[label]
        assert got == names(got, 'fr') and {v[5:] for v in got} == {t for t, d in SHIPS['types'].items() if by[d['kind']] == label}, label
    av8 = {g[0]: [v[5:] for v in g[1]] for g in fr.evaluate(BASES, 1) if g[0] in by.values()}
    assert 'Plateformes' not in av8 and 'LHA_Tarawa' in av8['Porte-hélicoptères'] and 'Essex' in av8['Porte-avions'] and 'KUZNECOW' in av8['Porte-avions']
    su = {g[0]: sorted(v[5:] for v in g[1]) for g in fr.evaluate(BASES, 2) if g[0] in by.values()}
    assert su == {'Porte-avions': ['CV_1143_5', 'KUZNECOW']}
    assert [g[0] for g in fr.evaluate(BASES, 3)] == ['', 'Aérodromes']                       # un avion qu'aucun pont ne prend : aucun navire
    assert [g[0] for g in fr.evaluate(BASES, 4)] == [g[0] for g in heli]                     # sans type : tout
    # un groupe de deux sortes : tous ses types doivent y aller
    seed(fr, G('A', 'Mi-24P', 'Su-33'))
    assert sorted(v for g in fr.evaluate(BASES, 0) if g[0] in by.values() for v in g[1]) == ['ship:CV_1143_5', 'ship:KUZNECOW']
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_ship_group_its_note_and_its_units(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    v = fr.evaluate(VIEW, 0)
    assert fr.evaluate(STATE, 0) == {'base': None, 'ship': 'LHA_Tarawa', 'back': None, 'start': 'parking', 'stands': [None, None]}
    assert v['start'] == ['Sur le pont, à froid', 'Sur le pont, moteurs en route'] and v['plan'] == 'Plan du pont ▸' and v['label'] == 'Pont' and v['back']
    assert v['units'] == [False, False]                                                        # plus de champ « Place » sur un navire
    assert v['sum'] == order('H1', 'H2') + WP
    assert 'sans place' not in v['bar'] and 'ALPHA : sans' not in v['bar']                      # un navire : rien sur les places ni sur la route
    # un hélicoptère et un avion : chaque sorte a ses places
    seed(fr, G('ALPHA', 'Mi-24P', 'AV8BNA'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    assert fr.evaluate(VIEW, 0)['sum'] == order('H1', 'A1') + WP
    assert fr.evaluate("() => buildPackage().flights[0].units.map(u => [u.stand, 'spot' in u])") == [[None, False], [None, False]]
    # en anglais
    pg2, en = open_fc(browser, lang='en')
    seed(en, G('ALPHA', 'Mi-24P'))
    en.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    v = en.evaluate(VIEW, 0)
    assert v['label'] == 'Deck' and v['plan'].startswith('Deck plan')
    assert v['sum'].startswith('DCS places the aircraft in order: unit 1 on H1, if nobody else starts from this ship before this group. '), v['sum']
    assert pg.errs == [] and pg2.errs == []
    pg.context.close()
    pg2.context.close()


@needs_pw
def test_the_groups_of_the_same_ship_and_camp_follow_each_other(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('ROUGE', 'Mi-24P', 'Mi-24P'), G('ALPHA', 'Mi-24P', 'Mi-24P'), G('AUTRE', 'Mi-24P'), G('BRAVO', 'Mi-24P', 'Mi-24P'))
    camp(fr, 'red', 'blue', 'blue', 'blue')
    for fi, ship in enumerate(('LHA_Tarawa', 'LHA_Tarawa', 'hms_invincible', 'LHA_Tarawa')):
        fr.evaluate(CHOOSE, [fi, 'fbase', 'ship:' + ship])
    sums = lambda: fr.evaluate("() => S.flights.map((f, fi) => flightEl(fi).querySelector('.fp-sum').textContent)")      # aussi les groupes repliés
    assert sums() == [order('H1', 'H2') + WP, order('H1', 'H2') + WP, order('H1') + WP, order('H3', 'H4') + WP]      # ni l'autre camp ni l'autre navire ne décalent
    camp(fr, 'blue')                                                                           # le même camp : il passe devant
    assert [x.split(',')[0].rsplit(' ', 1)[1] for x in sums()] == ['H1', 'H3', 'H1', 'H5'], sums()
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_note_says_what_is_worth_knowing_of_the_deck(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('A', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:Essex'])                                            # aucun Mi-24P : aucune place
    v = fr.evaluate(VIEW, 0)
    assert v['sum'] == DCS + ' Pendant nos essais, DCS n’y a posé aucun Mi-24P.'
    assert v['plan'] and v['units'] == [False]
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:PERRY'])                                            # un navire sans plan : DCS choisit, sans bouton
    v = fr.evaluate(VIEW, 0)
    assert v['plan'] is None and v['units'] == [False] and v['sum'].startswith(DCS) and 'aucun Mi-24P' in v['sum'] and v['back']
    seed(fr, G('A', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:atconveyor'])
    assert fr.evaluate(VIEW, 0)['sum'] == order('H1') + WP
    seed(fr, G('A', 'Mi-24P', 'Mi-24P'))                                                       # deux : un seul a une place
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:atconveyor'])
    assert fr.evaluate(VIEW, 0)['sum'] == order('H1', None) + WP + ' Pendant nos essais, DCS n’y a posé qu’un Mi-24P.'
    # un type que le pont ne prend pas : le navire reste listé et choisi
    fr.evaluate("() => { S.flights[0].units[1].type = 'F-16C_50'; renderAll(); }")
    v = fr.evaluate(VIEW, 0)
    assert v['sum'] == order('H1', None) + WP + ' Ce pont ne prend pas le %s.' % fr.evaluate("() => gameAircraftName('F-16C_50')"), v['sum']
    assert fr.evaluate("() => document.querySelector('select[data-k=fbase]').value") == 'ship:atconveyor'
    # plus d'appareils que de places : l'Invincible en a sept
    assert len(SHIPS['plans']['invincible']['heli']) == 7
    seed(fr, G('A', *['Mi-8MT'] * 8))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:hms_invincible'])
    assert fr.evaluate(VIEW, 0)['sum'] == order(*places('H', 1, 7), None) + WP
    assert pg.errs == []
    pg.context.close()


# ---------- Des suites de gestes ----------
@needs_pw
def test_gestures_ship_airfield_ship_none(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('A', 'Mi-24P'))
    vide = {'base': None, 'ship': None, 'back': None, 'start': 'air', 'stands': [None]}
    base = fr.evaluate("() => +document.querySelector('select[data-k=fbase] optgroup option').value")
    terrain = lambda: (lambda v: (v['label'], v['units'], v['back']))(fr.evaluate(VIEW, 0))
    fr.evaluate(CHOOSE, [0, 'fbase', str(base)])
    assert terrain() == ('Places', [True], False)
    fr.evaluate("() => { flightEl(0).querySelector('.fp-places').dataset.marque = '1'; }")
    marque = lambda: fr.evaluate("() => flightEl(0).querySelector('.fp-places').dataset.marque")
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    assert terrain() == ('Pont', [False], True) and marque() == '1'                             # l'étiquette suit, sans redessiner la fiche
    fr.evaluate(CHOOSE, [0, 'fstart', 'parkingHot'])
    fr.evaluate("() => { const c = document.querySelector('[data-k=fback]'); c.click(); }")
    assert fr.evaluate(STATE, 0) == {'base': None, 'ship': 'LHA_Tarawa', 'back': False, 'start': 'parkingHot', 'stands': [None]}
    fr.evaluate(CHOOSE, [0, 'fbase', str(base)])                                              # aérodrome : le navire et la case s'en vont, le champ « Place » revient
    assert fr.evaluate(STATE, 0) == {'base': base, 'ship': None, 'back': None, 'start': 'parkingHot', 'stands': [None]}
    assert terrain() == ('Places', [True], False) and marque() == '1'
    fr.evaluate("() => { const f = S.flights[0], s = fpBaseOf(f).st.find(s => fpFits(s, 'Mi-24P')); fpSetStand(f, f.units[0], String(s.n)); }")
    assert fr.evaluate(STATE, 0)['stands'] != [None]
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])                                      # navire : la base et la place d'aérodrome s'en vont ; le départ à chaud reste ; la case est cochée
    assert fr.evaluate(STATE, 0) == {'base': None, 'ship': 'LHA_Tarawa', 'back': None, 'start': 'parkingHot', 'stands': [None]}
    assert terrain() == ('Pont', [False], True) and fr.evaluate("() => document.querySelector('[data-k=fback]').checked")
    fr.evaluate(CHOOSE, [0, 'fbase', ''])                                                     # « Aucune »
    assert fr.evaluate(STATE, 0) == vide
    assert fr.evaluate("() => buildPackage().flights[0]")['departure'] == {'start': 'air', 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': []}
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:PERRY'])                                           # depuis l'air : à froid
    assert fr.evaluate(STATE, 0)['start'] == 'parking'
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_gestures_change_of_aircraft_type_and_back_and_of_theatre(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('A', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    changer = "async (t) => { const f = S.flights[0]; u = f.units[0]; const el = unitEl(0, 0).querySelector('select[data-k=utype]'); el.value = t; u.radios = fcRadioDefaults(u.type); await changeUnitType(f, 0, 0, el); }"
    sum_ = lambda: fr.evaluate(VIEW, 0)['sum']
    fr.evaluate(changer, 'Mi-8MT')
    assert sum_() == order('H1') + WP
    fr.evaluate(changer, 'AV8BNA')                                                            # un avion : la place d'avion
    assert sum_() == order('A1') + WP and fr.evaluate(STATE, 0)['ship'] == 'LHA_Tarawa'
    fr.evaluate(changer, 'F-16C_50')                                                          # que le pont ne prend pas : le navire reste
    assert fr.evaluate(STATE, 0)['ship'] == 'LHA_Tarawa' and 'ship:LHA_Tarawa' in sum((g[1] for g in fr.evaluate(BASES, 0)), [])
    assert sum_().startswith(DCS) and fr.evaluate(VIEW, 0)['units'] == [False]
    fr.evaluate(changer, 'Mi-24P')
    theatre = fr.evaluate("() => S.theatre")
    autre = 'Syria' if theatre != 'Syria' else 'Caucasus'
    fr.evaluate("(t) => { thSet(t); }", autre)                                                # les navires ne dépendent pas du théâtre
    assert fr.evaluate("() => S.theatre") == autre
    assert fr.evaluate(STATE, 0) == {'base': None, 'ship': 'LHA_Tarawa', 'back': None, 'start': 'parking', 'stands': [None]}
    assert sum_() == order('H1') + WP
    assert pg.errs == []
    pg.context.close()


# ---------- Le paquet, le travail, l'import ----------
def paquet(tmp_path, nom, flights, theatre='Syria'):
    f = tmp_path / nom
    f.write_text(json.dumps({'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-21T00:00:00Z', 'createdBy': 'essai', 'theatre': theatre, 'flights': flights}), encoding='utf-8')
    return str(f)


ROUTE = {'1': {'x': 1000, 'y': 2000, 'name': 'DEP', 'alt': 100, 'speed': 40, 'type': 'Turning Point', 'action': 'Turning Point'}, '2': {'x': 5000, 'y': 6000, 'name': 'WP2', 'alt': 100, 'speed': 40}}


def importer(fr, chemin):
    fr.evaluate("() => { document.getElementById('fc-imp').open = true; }")
    fr.click('#fc-imp-groups')
    attendre(fr, "!document.getElementById('imp-modal').hidden", 'la fenêtre d’import ouverte')
    fr.set_input_files('#imp-file-in', chemin)
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length >= 1 && !document.getElementById('imp-go').disabled", 'le fichier lu', delai=15000)
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée', delai=15000)


NOSPOT = "() => S.flights.every(f => f.units.every(u => !('spot' in u)))"


@needs_pw
def test_package_round_trip_work_file_and_junk(browser, tmp_path):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P', 'Mi-24P', route=ROUTE))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    fr.evaluate(CHOOSE, [0, 'fstart', 'parkingHot'])
    fr.evaluate("() => document.querySelector('[data-k=fback]').click()")
    pkg = fr.evaluate("() => buildPackage()")
    fl = pkg['flights'][0]
    assert fl['departure'] == {'start': 'parkingHot', 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': [], 'ship': {'type': 'LHA_Tarawa', 'name': 'LHA-1 Tarawa', 'back': False}}
    assert [(u['stand'], 'spot' in u) for u in fl['units']] == [(None, False), (None, False)]
    assert fl['route']['points']['1'] == ROUTE['1']                                             # le point 1 part tel que la route le porte
    voulu = {'base': None, 'ship': 'LHA_Tarawa', 'back': False, 'start': 'parkingHot', 'stands': [None, None]}
    # le travail : la fiche et l'état gardent ship et shipBack
    attendre(fr, "(() => { const g = gsRead(); return !!g && g.flights.length === 1 && g.flights[0].ship === 'LHA_Tarawa' && g.flights[0].shipBack === false; })()", 'la fiche écrite')
    travail = fr.evaluate("() => JSON.stringify(S.flights)")
    fr.evaluate("(t) => { restoreState({ flights: JSON.parse(t), sel: { f: 0, u: 0 } }); renderAll(); }", travail)
    assert fr.evaluate(STATE, 0) == voulu
    # le paquet repris par la fenêtre d'import, sur un fiche vidée
    chemin = tmp_path / 'p.json'
    chemin.write_text(json.dumps(pkg), encoding='utf-8')
    pg2, fr2 = open_fc(browser)
    fr2.evaluate("() => { localStorage.removeItem('flight_set_v1'); S.flights = []; renderAll(); }")
    importer(fr2, str(chemin))
    attendre(fr2, "S.flights.length === 1 && S.flights[0].ship === 'LHA_Tarawa'", 'le navire repris', lu='S.flights.map(f => [f.name, f.ship, f.base])')
    assert fr2.evaluate(STATE, 0) == voulu
    assert fr2.evaluate("() => buildPackage().flights[0].departure") == fl['departure']
    # un navire inconnu : le groupe garde son départ
    inconnu = json.loads(json.dumps(fl))
    inconnu['departure'] = dict(fl['departure'], ship={'type': 'NavireDeMod', 'name': 'x', 'back': True})
    importer(fr2, paquet(tmp_path, 'i.json', [inconnu], pkg['theatre']))
    assert fr2.evaluate(STATE, 0) == voulu
    # un aérodrome : le navire s'en va
    ad = json.loads(json.dumps(fl))
    base = json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres'][pkg['theatre']][0][0]
    ad['departure'] = {'start': 'parking', 'airdromeId': base, 'airdrome': 'x', 'x': 0, 'y': 0, 'stands': []}
    importer(fr2, paquet(tmp_path, 'a.json', [ad], pkg['theatre']))
    attendre(fr2, "S.flights[0].base === %d" % base, 'la base reprise', lu='S.flights.map(f => [f.base, f.ship])')
    s = fr2.evaluate(STATE, 0)
    assert s['ship'] is None and s['back'] is None
    # illisible, inconnu ou sans navire : comme absent
    junk = fr2.evaluate("""() => [ { ship: 'NavireDeMod', shipBack: false, units: [{ type: 'Mi-24P' }] }, { ship: 7, units: [{ type: 'Mi-24P' }] },
      { shipBack: false, units: [{ type: 'Mi-24P' }] }, { ship: 'LHA_Tarawa', shipBack: 'non', start: 'air', units: [{ type: 'Mi-24P' }, { type: 'Mi-24P' }] },
      { ship: 'LHA_Tarawa', base: 3, start: 'parking', units: [{ type: 'Mi-24P' }] } ].map(x => { const f = restoreFlight(x);
        return [f.ship === undefined ? null : f.ship, f.shipBack === undefined ? null : f.shipBack, f.start]; })""")
    assert junk == [[None, None, 'air'], [None, None, 'air'], [None, None, 'air'], ['LHA_Tarawa', None, 'parking'], [None, None, 'parking']]
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_a_work_file_brings_the_ship_to_an_existing_group(browser, tmp_path):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P', 'Mi-24P', route=ROUTE))
    fr.evaluate("() => { const f = S.flights[0]; f.coalition = 'red'; renderAll(); }")
    base = fr.evaluate("() => +document.querySelector('select[data-k=fbase] optgroup option').value")
    fr.evaluate(CHOOSE, [0, 'fbase', str(base)])
    r = fr.evaluate("""(route) => { const source = { name: 'ALPHA', coalition: 'red', ship: 'Stennis', shipBack: false, base: null, baseTh: '', start: 'parkingHot', route: { points: route }, units: [{ type: 'Mi-24P' }, { type: 'Mi-24P' }] };
      const t = JSON.parse(JSON.stringify(S.flights[0])); impCarryDeparture(t, { flight: source, units: source.units }); const apres = [t.ship, t.shipBack, t.base, t.start, t.units.map(u => 'spot' in u), t.units.map(u => u.stand === undefined ? null : u.stand)];
      const sol = JSON.parse(JSON.stringify(t)); impCarryDeparture(sol, { flight: { start: 'ground', base: null }, units: [] });
      const air = JSON.parse(JSON.stringify(t)); impCarryDeparture(air, { flight: { start: 'air', base: null }, units: [] });
      const inconnu = JSON.parse(JSON.stringify(t)); impCarryDeparture(inconnu, { flight: { ship: 'NavireDeMod', base: null, start: 'parking' }, units: [] });
      return { apres: apres, sol: [sol.ship === undefined, sol.shipBack === undefined, sol.start], air: [air.ship, air.start], inconnu: inconnu.ship }; }""", ROUTE)
    assert r['apres'] == ['Stennis', False, None, 'parkingHot', [False, False], [None, None]]
    assert r['sol'] == [True, True, 'ground'] and r['air'] == ['Stennis', 'parkingHot'] and r['inconnu'] == 'Stennis'
    assert pg.errs == []
    pg.context.close()


def travail(tmp_path, nom, fiche):
    f = tmp_path / nom
    f.write_text(json.dumps({'format': 'dcs-mission-plan-work-v1', 'createdAt': '2026-12-21T00:00:00Z', 'version': 1, 'theatre': 'Syria', 'keys': {'flight_set_v1': fiche}}), encoding='utf-8')
    return str(f)


def parti_du_navire(fr, route=None):
    """ALPHA, deux Mi-24P, sur le Tarawa, à chaud, case décochée. Rend le paquet et la fiche écrite."""
    seed(fr, G('ALPHA', 'Mi-24P', 'Mi-24P', route=route) if route else G('ALPHA', 'Mi-24P', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    fr.evaluate(CHOOSE, [0, 'fstart', 'parkingHot'])
    fr.evaluate("() => document.querySelector('[data-k=fback]').click()")
    attendre(fr, "(() => { const g = gsRead(); return !!g && g.flights.length === 1 && g.flights[0].ship === 'LHA_Tarawa' && g.flights[0].start === 'parkingHot' && g.flights[0].shipBack === false; })()", 'la fiche écrite')
    return fr.evaluate("() => buildPackage()"), fr.evaluate("() => localStorage.getItem('flight_set_v1')")


def vide(browser):
    pg, fr = open_fc(browser)
    fr.evaluate("() => { localStorage.removeItem('flight_set_v1'); S.flights = []; renderAll(); }")
    return pg, fr


PARTI = {'base': None, 'ship': 'LHA_Tarawa', 'back': False, 'start': 'parkingHot', 'stands': [None, None]}


@needs_pw
@pytest.mark.parametrize('sorte', ['paquet', 'travail'])
def test_a_ship_flight_without_a_route_comes_back_into_a_new_group_only(browser, tmp_path, sorte):
    pg, fr = open_fc(browser)
    pkg, fiche = parti_du_navire(fr)
    assert not pkg['flights'][0].get('route')
    chemin = paquet(tmp_path, 'p.json', pkg['flights'], pkg['theatre']) if sorte == 'paquet' else travail(tmp_path, 't.json', fiche)
    pg2, fr2 = vide(browser)
    importer(fr2, chemin)
    attendre(fr2, "S.flights.length === 1 && S.flights[0].ship === 'LHA_Tarawa'", 'le navire repris', lu='S.flights.map(f => [f.name, f.ship, f.base])')
    assert fr2.evaluate(STATE, 0) == PARTI
    attendre(fr2, "(() => { const g = gsRead(); return !!g && g.flights[0].ship === 'LHA_Tarawa'; })()", 'la fiche écrite avec le navire')
    # le même, sur ce groupe qui existe et qu'on a mis sur un aérodrome : sans route, il garde son départ
    base = fr2.evaluate("() => +document.querySelector('select[data-k=fbase] optgroup option[value]:not([value^=ship])').value")
    fr2.evaluate(CHOOSE, [0, 'fbase', str(base)])
    avant = fr2.evaluate(STATE, 0)
    assert avant['base'] == base and avant['ship'] is None
    importer(fr2, chemin)
    assert fr2.evaluate("() => S.flights.length") == 1 and fr2.evaluate(STATE, 0) == avant
    assert pg.errs == [] and pg2.errs == []
    pg.context.close()
    pg2.context.close()


@needs_pw
@pytest.mark.parametrize('sorte', ['paquet', 'travail'])
def test_an_airfield_flight_without_a_route_comes_back_as_before(browser, tmp_path, sorte):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P'))
    base = fr.evaluate("() => +document.querySelector('select[data-k=fbase] optgroup option').value")
    fr.evaluate(CHOOSE, [0, 'fbase', str(base)])
    fr.evaluate(CHOOSE, [0, 'fstart', 'parkingHot'])
    attendre(fr, "(() => { const g = gsRead(); return !!g && g.flights.length === 1 && g.flights[0].base === %d && g.flights[0].start === 'parkingHot'; })()" % base, 'la fiche écrite')
    pkg = fr.evaluate("() => buildPackage()")
    chemin = paquet(tmp_path, 'p.json', pkg['flights'], pkg['theatre']) if sorte == 'paquet' else travail(tmp_path, 't.json', fr.evaluate("() => localStorage.getItem('flight_set_v1')"))
    pg2, fr2 = vide(browser)
    importer(fr2, chemin)
    attendre(fr2, "S.flights.length === 1", 'le groupe créé')
    s = fr2.evaluate(STATE, 0)
    assert s['base'] is None and s['ship'] is None and s['start'] == 'air', s       # sans route, un aérodrome ne suit pas
    assert pg.errs == [] and pg2.errs == []
    pg.context.close()
    pg2.context.close()


@needs_pw
@pytest.mark.parametrize('sorte', ['paquet', 'travail'])
def test_a_package_or_work_with_spot_keys_opens_without_a_word_and_loses_them(browser, tmp_path, sorte):
    """Un paquet ou un travail d'avant porte une place par unité : ouvert comme un autre, la clé ne se garde pas."""
    pg, fr = open_fc(browser)
    pkg, fiche = parti_du_navire(fr, ROUTE)

    def ouvrir(nom, spots):
        flights, work = json.loads(json.dumps(pkg['flights'])), json.loads(fiche)
        if spots:
            for fl in (flights[0], work['flights'][0]):
                for u, sp in zip(fl['units'], spots):
                    u['spot'] = sp
        chemin = paquet(tmp_path, nom, flights, pkg['theatre']) if sorte == 'paquet' else travail(tmp_path, nom, json.dumps(work))
        pg2, fr2 = vide(browser)
        importer(fr2, chemin)
        attendre(fr2, "S.flights.length === 1 && S.flights[0].ship === 'LHA_Tarawa'", 'le navire repris', lu='S.flights.map(f => [f.name, f.ship, f.base])')
        attendre(fr2, "(() => { const g = gsRead(); return !!g && g.flights[0].ship === 'LHA_Tarawa' && g.flights[0].units.every(u => !('spot' in u)); })()", 'la fiche écrite sans place')
        assert fr2.evaluate(NOSPOT) and fr2.evaluate("() => buildPackage().flights[0].units.every(u => !('spot' in u))")
        got = (fr2.evaluate(STATE, 0), {k: re.sub(r'\d{8}-\d{6}', '', v) if k == 'bar' else v for k, v in fr2.evaluate(VIEW, 0).items()})      # la barre porte l'heure
        assert pg2.errs == []
        pg2.context.close()
        return got

    sans = ouvrir('sans.json', None)
    assert sans[0] == PARTI
    assert ouvrir('avec.json', [{'spot': 'H4', 'kind': 'helicopter', 'parking': 4}, None]) == sans
    assert ouvrir('junk.json', ['H1', {'spot': ['H1']}]) == sans
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_package_without_a_ship_has_no_new_key(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P', route=ROUTE), G('BRAVO', 'Mi-24P'))
    base = fr.evaluate("() => +document.querySelector('select[data-k=fbase] optgroup option').value")
    fr.evaluate(CHOOSE, [1, 'fbase', 'ship:LHA_Tarawa'])
    fr.evaluate(CHOOSE, [1, 'fbase', str(base)])
    for fl in fr.evaluate("() => buildPackage().flights"):
        assert set(fl['departure']) == {'start', 'airdromeId', 'airdrome', 'x', 'y', 'stands'}
        assert all('spot' not in u and 'stand' in u for u in fl['units'])
    assert all('ship' not in f and 'shipBack' not in f for f in fr.evaluate("() => S.flights"))
    assert all('spot' not in u for f in fr.evaluate("() => S.flights") for u in f['units'])
    assert pg.errs == []
    pg.context.close()


# ---------- La route ne bouge pas ; un départ déplacé au Route Planner ne change pas un navire ----------
@needs_pw
def test_the_route_does_not_move_and_a_moved_departure_does_not_change_a_ship(browser):
    pg, fr = open_fc(browser)
    seed(fr, G('ALPHA', 'Mi-24P', route=ROUTE))
    avant = fr.evaluate("() => JSON.stringify(S.flights[0].route.points)")
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    assert fr.evaluate("() => JSON.stringify(S.flights[0].route.points)") == avant
    assert fr.evaluate("() => fpGapOf(S.flights[0])") is None
    said = fr.evaluate("() => { const f = S.flights[0]; f.depFrom = { x: 0, y: 0 }; const said = fpFollowAll(); return [said, 'depFrom' in f, f.ship, f.base, f.start]; }")
    assert said == [[], False, 'LHA_Tarawa', None, 'parking']
    pg2, rp = banc_outil.ouvert(browser, 'rp', 1280, 900, lang='fr')
    n = rp.evaluate("""() => { DEP.on = true; window.gsDepMoved = () => ({ from: null, to: { name: 'X' } }); groupLabel = () => 'G';
      depNote({ fcId: 'nav', ship: 'LHA_Tarawa', base: null }, 0, []); const a = DEP.list.size; depNote({ fcId: 'ad', base: null }, 0, []); const b = DEP.list.size; clearTimeout(DEP.timer); DEP.list.clear(); return [a, b]; }""")
    assert n == [0, 1]
    assert pg.errs == [] and pg2.errs == []


# ---------- La case, au doigt ----------
@needs_pw
def test_the_return_box_by_finger_on_a_phone(browser):
    pg, fr = open_fc(browser, 390, 844, touch=True)
    seed(fr, G('ALPHA', 'Mi-24P'))
    fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
    lab = fr.query_selector('.fc-flight .fp-back')
    lab.scroll_into_view_if_needed()
    box = lab.bounding_box()
    check = fr.query_selector('.fc-flight [data-k=fback]').bounding_box()
    assert box['height'] >= 44 and 23.5 <= check['width'] <= 24.5 and 23.5 <= check['height'] <= 24.5
    lab.tap()
    attendre(fr, "S.flights[0].shipBack === false", 'la case décochée')
    fr.query_selector('.fc-flight .fp-back').tap()
    attendre(fr, "S.flights[0].shipBack === undefined", 'la case recochée')
    assert fr.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
    assert pg.errs == []
    pg.context.close()


# ---------- Le filtre de la liste ----------
PANEL = """() => { const p = document.querySelector('.tbm-panel'); if (!p) return null;
  const vis = e => e.getClientRects().length > 0;
  return { cats: [...p.querySelectorAll('.tbm-cat')].map(b => [b.textContent.replace(/\\s+/g, ' ').trim(), b.getAttribute('aria-pressed') === 'true']),
    opts: [...p.querySelectorAll('.tbm-opt')].filter(vis).map(l => l.querySelector('.tbm-txt').textContent),
    heads: [...p.querySelectorAll('.tbm-group')].filter(vis).map(l => l.textContent) }; }"""
OPEN = """() => { const b = document.querySelector('.fc-flight select[data-k="fbase"]').previousElementSibling; b.scrollIntoView({ block: 'center' }); b.click(); }"""
CAT = """(i) => document.querySelectorAll('.tbm-panel .tbm-cat')[i].click()"""


@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (1280, 900)])
def test_the_category_filter_of_the_list(browser, w, h):
    pg, fr = open_fc(browser, w, h, touch=w < 600)
    seed(fr, G('ALPHA', 'Mi-24P'))
    fr.evaluate(OPEN)
    attendre(fr, "!!document.querySelector('.tbm-panel .tbm-cat')", 'la rangée de catégories')
    p = fr.evaluate(PANEL)
    assert p['opts'][0] == 'Aucune (1er point)' and len(p['cats']) == 5 and p['cats'][0] == ['ALL', True]
    attendus = ['Aérodromes', 'Porte-hélicoptères', 'Porte-avions', 'Plateformes']
    assert [c[0].rsplit(' ', 1)[0] for c in p['cats'][1:]] == attendus
    assert [int(c[0].rsplit(' ', 1)[1]) for c in p['cats'][2:]] == [3, 11, 20]
    kinds = [('flat',), ('catapult', 'arrested', 'ramp'), ('pad',)]
    for i, label in enumerate(attendus, start=1):
        fr.evaluate(CAT, i)
        p = fr.evaluate(PANEL)
        assert p['heads'] == [label] and p['opts'][0] == 'Aucune (1er point)', (label, p['heads'], p['opts'][:3])
        if i > 1:
            assert sorted(p['opts'][1:]) == sorted(d['fr'] for d in SHIPS['types'].values() if d['kind'] in kinds[i - 2])
    # la recherche, avec le filtre
    fr.evaluate(CAT, 3)
    fr.evaluate("() => { const q = document.querySelector('.tbm-panel .tbm-q'); q.value = 'stennis'; q.dispatchEvent(new Event('input', { bubbles: true })); }")
    p = fr.evaluate(PANEL)
    assert p['opts'] == ['CVN-74 John C. Stennis'], p['opts']                                    # la recherche cherche dans la sorte montrée
    # le filtre n'est pas gardé d'une ouverture à l'autre
    fr.evaluate("() => document.querySelector('.tbm-panel .tbm-q').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
    attendre(fr, "!document.querySelector('.tbm-panel')", 'la liste fermée')
    fr.evaluate(OPEN)
    attendre(fr, "!!document.querySelector('.tbm-panel .tbm-cat')", 'la liste rouverte')
    assert fr.evaluate(PANEL)['cats'][0] == ['ALL', True]
    assert pg.errs == []
    pg.context.close()


# ---------- Le plan du pont ----------
# Un nom (et l'étrave, le titre) ne couvre ni une marque ni un autre nom
COVER = """() => { const svg = document.querySelector('#fp-plan .fp-svg'), W = svg.viewBox.baseVal.width, H = svg.viewBox.baseVal.height;
  const texts = [...svg.querySelectorAll('.fp-over > text')].map(t => { const b = t.getBBox(); return { t: t.textContent, x0: b.x, y0: b.y, x1: b.x + b.width, y1: b.y + b.height }; });
  const marks = [...svg.querySelectorAll('.fp-st > circle:not(.fp-hit), circle.fp-dot')].map(c => ({ x: +c.getAttribute('cx'), y: +c.getAttribute('cy'), r: +c.getAttribute('r'), id: c.parentNode.getAttribute('data-id') || 'point' }));
  const bad = [];
  texts.forEach((a, i) => {
    if (a.x0 < 0 || a.x1 > W || a.y0 < 0 || a.y1 > H) bad.push(a.t + ' sort du plan');
    texts.slice(i + 1).forEach(b => { if (a.x0 < b.x1 - .5 && a.x1 > b.x0 + .5 && a.y0 < b.y1 - .5 && a.y1 > b.y0 + .5) bad.push(a.t + ' sur ' + b.t); });
    marks.forEach(m => { const dx = Math.max(a.x0 - m.x, 0, m.x - a.x1), dy = Math.max(a.y0 - m.y, 0, m.y - a.y1); if (Math.hypot(dx, dy) < m.r) bad.push(a.t + ' sur la marque ' + m.id); });
  });
  // les traits qui tirent un nom au loin : ni à travers une marque (sauf la leur, d'où ils partent), ni à travers un nom (sauf le leur, où ils finissent)
  svg.querySelectorAll('.fp-over > line').forEach(l => { const x1 = +l.getAttribute('x1'), y1 = +l.getAttribute('y1'), x2 = +l.getAttribute('x2'), y2 = +l.getAttribute('y2'), own = l.nextElementSibling.textContent;
    const pts = Array.from({ length: 201 }, (_, i) => ({ x: x1 + (x2 - x1) * i / 200, y: y1 + (y2 - y1) * i / 200 }));
    marks.filter(m => m.id !== l.getAttribute('data-id')).forEach(m => { if (pts.some(p => Math.hypot(p.x - m.x, p.y - m.y) < m.r)) bad.push('trait de ' + own + ' à travers la marque ' + m.id); });
    texts.filter(a => a.t !== own).forEach(a => { if (pts.some(p => p.x > a.x0 + .5 && p.x < a.x1 - .5 && p.y > a.y0 + .5 && p.y < a.y1 - .5)) bad.push('trait de ' + own + ' à travers ' + a.t); }); });
  const named = texts.map(t => t.t), need = [...svg.querySelectorAll('.fp-st')].filter(g => /unit|free/.test(g.dataset.kind)).map(g => g.dataset.id);
  // une place n'a pas de nom que si aucun trait droit ne peut sortir de sa marque sans en traverser une autre (marques serrées d'un pont, vue d'ensemble)
  const near = (x1, y1, x2, y2, m) => { const dx = x2 - x1, dy = y2 - y1, u = Math.max(0, Math.min(1, ((m.x - x1) * dx + (m.y - y1) * dy) / (dx * dx + dy * dy))); return Math.hypot(x1 + u * dx - m.x, y1 + u * dy - m.y) < m.r + 1; };
  const shut = id => { const o = marks.find(m => m.id === id); return Array.from({ length: 360 }, (_, a) => a * Math.PI / 180).every(a => marks.some(m => m.id !== id && near(o.x + o.r * Math.cos(a), o.y + o.r * Math.sin(a), o.x + (o.r + 20) * Math.cos(a), o.y + (o.r + 20) * Math.sin(a), m))); };
  need.forEach(id => { if (!named.some(t => t === id) && (svg.querySelector('.fp-st[data-id="' + id + '"]').dataset.kind === 'unit' || !shut(id))) bad.push('sans nom : ' + id); });
  return bad.slice(0, 8); }"""
# la vue rapprochée sur la marque de la première unité
ZOOM = """() => { const c = document.querySelector('#fp-plan .fp-st[data-kind="unit"] circle'); if (!c) return false; fpPlanZoomAt(FP.plan, +c.getAttribute('cx'), +c.getAttribute('cy'), 2.2); fpPlanDraw(); return true; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(360, 740), (390, 844), (1280, 900)])
def test_no_name_covers_a_mark_or_another_name_on_the_ten_decks(browser, w, h):
    pg, fr = open_fc(browser, w, h, touch=w < 600)
    fails, zoomed = [], 0
    for pid, ship, plane in PLANS:
        # un groupe avant (des places prises), puis celui dont on ouvre le plan : des hélicoptères, des avions, les deux
        for tag, avant, ici in (('heli', ['Mi-8MT'], ['Mi-24P'] * 3), ('avion', [plane], [plane] * 3), ('deux', ['Mi-8MT', plane], ['Mi-8MT', 'Mi-8MT', plane, plane])):
            seed(fr, G('BRAVO', *['Mi-8MT'] * len(avant)), G('ALPHA', *['Mi-8MT'] * len(ici)))
            fr.evaluate("(s) => { S.flights.forEach(f => fpSetShip(f, s)); }", ship)
            fr.evaluate("(t) => { t.forEach((types, i) => types.forEach((ty, j) => { S.flights[i].units[j].type = ty; })); renderAll(); }", [avant, ici])      # un avion que le pont ne prend pas : le navire reste
            fr.evaluate("() => fpPlanOpen(1, 0)")
            fr.wait_for_selector('#fp-plan .fp-svg .fp-over text')
            assert fr.evaluate("() => FP.plan.mode") == 'all'
            for view in ('all', 'zoom'):
                if view == 'zoom':
                    if not fr.evaluate(ZOOM):
                        continue
                    zoomed += 1
                bad = fr.evaluate(COVER)
                if view == 'zoom':       # à la vue rapprochée, une marque au bord ou sous le titre, l'étrave ou l'échelle peut rester sans nom : seuls comptent les noms posés
                    bad = [b for b in bad if not b.startswith(('sans nom', 'ÉTRAVE'))]
                if bad:
                    fails.append((pid, tag, view, bad))
            fr.evaluate("() => fpPlanClose()")
    assert fails == [], fails
    assert zoomed >= 2 * len(PLANS)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_no_next_spot_where_dcs_puts_nobody_of_the_group(browser):
    pg, fr = open_fc(browser)

    def plan_de(*types):
        """Le plan de l'Essex pour un groupe de ces types (le navire choisi d'abord : il reste, même pour un type qu'il ne prend pas)."""
        fr.evaluate("() => { fpPlanClose(); }")
        seed(fr, G('ALPHA', *['Mi-24P'] * len(types)))
        fr.evaluate(CHOOSE, [0, 'fbase', 'ship:Essex'])
        fr.evaluate("(t) => { t.forEach((ty, j) => { S.flights[0].units[j].type = ty; }); renderAll(); fpPlanOpen(0, 0); }", list(types))
        attendre(fr, "!!document.querySelector('#fp-plan .fp-st')", 'le plan')
        d = fr.evaluate("""() => { const q = s => [...document.querySelectorAll('#fp-plan ' + s)];
          return { legend: q('.fp-legend span').map(s => s.lastChild.textContent), help: q('.fp-help')[0].textContent, credit: q('.fp-credit')[0].textContent, dots: q('.fp-dot').length }; }""")
        return d, marks(fr)

    plan = SHIPS['plans'][SHIPS['types']['Essex']['plan']]
    heli, plane = sorted((p[0] for p in plan['heli']), key=lambda n: int(n[1:])), sorted((p[0] for p in plan['plane']), key=lambda n: int(n[1:]))
    tr = lambda k: fr.evaluate("k => t(k)", k)
    none = 'Pendant nos essais, DCS n’y a posé aucun Mi-24P.'
    d, m = plan_de('Mi-24P', 'Mi-24P')                                                        # aucune sorte en plein
    assert m == {'no': plane + heli} and d['dots'] == 0, m
    assert d['legend'] == [tr('fp.lg.plane'), tr('fp.lg.heli')] and d['help'] == none, d
    assert d['credit'] == 'Plan et places : DCS Airfield Charts, relevés en jeu avec le Mi-24P. Un autre appareil peut être posé un peu ailleurs.'
    d, m = plan_de('Mi-24P', 'F-16C_50')                                                      # une raison par type
    assert m == {'no': plane + heli} and d['help'] == none + ' Ce pont ne prend pas le %s.' % fr.evaluate("() => gameAircraftName('F-16C_50')"), d
    assert heli == ['H1']
    d, m = plan_de('Mi-24P', 'Mi-8MT')                                                        # un Mi-8 : la sorte est en plein
    assert m == {'unit': ['H1'], 'no': plane} and d['help'] == tr('fp.deck.hint'), m
    d, m = plan_de('Mi-24P', 'F4U-1D')                                                        # une seule des deux sortes en plein
    assert m == {'unit': ['A1'], 'free': plane[1:], 'no': ['H1']} and d['help'] == tr('fp.deck.hint'), m
    assert d['legend'] == ['place suivante', 'unité de ce groupe', tr('fp.lg.heli')], d
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_deck_window_bow_legend_credit_tap_and_no_network(browser):
    pg, fr = open_fc(browser)
    asked = []
    pg.context.on('request', lambda r: asked.append(r.url) if r.url.startswith('http') else None)
    seed(fr, G('BRAVO', 'Mi-24P'), G('ALPHA', 'Mi-24P', 'Mi-24P'))
    for fi in (0, 1):
        fr.evaluate(CHOOSE, [fi, 'fbase', 'ship:LHA_Tarawa'])
    ouvrir = '.fc-flight[data-f="1"] .fp-planbtn'
    fr.click(ouvrir)
    attendre(fr, "!!document.querySelector('#fp-plan .fp-st')", 'le plan ouvert')
    lire = """() => { const q = s => [...document.querySelectorAll('#fp-plan ' + s)];
      return { title: q('#fp-plan-title')[0].textContent, svg: q('.fp-svg')[0].getAttribute('aria-label'), bow: q('.fp-bow')[0].textContent, head: q('.fp-over > text').map(t => t.textContent).filter(t => t === 'LHA-1 TARAWA').length,
        dots: q('.fp-dot').length, legend: q('.fp-legend span').map(s => s.lastChild.textContent), help: q('.fp-help')[0].textContent, credit: q('.fp-credit')[0].textContent,
        buttons: q('.ui-actions button').map(b => b.textContent), zoom: q('.fp-zoom button').map(b => b.getAttribute('data-z')), hand: q('.fp-st').filter(g => getComputedStyle(g).cursor === 'pointer').length,
        numbers: q('.fp-st[data-kind="unit"] text').map(t => t.textContent).sort() }; }"""
    d = fr.evaluate(lire)
    assert d['title'] == d['svg'] == 'Plan du pont : LHA-1 Tarawa' and d['bow'] == 'ÉTRAVE →' and d['head'] == 1
    assert marks(fr) == {'unit': ['H2', 'H3'], 'taken': ['H1'], 'free': places('H', 4, 8), 'no': places('A', 1, 4)} and d['dots'] == 0
    assert d['numbers'] == ['1', '2']
    assert d['legend'] == ['place suivante', 'unité de ce groupe', fr.evaluate("t('fp.lg.plane')"), fr.evaluate("t('fp.lg.taken')")]
    assert d['help'].startswith('Places prévues : DCS remplit le pont dans cet ordre.')
    assert d['credit'] == 'Plan et places : DCS Airfield Charts, relevés en jeu avec le Mi-24P. Un autre appareil peut être posé un peu ailleurs.'
    assert d['buttons'] == ['Fermer'] and d['zoom'] == ['out', 'in', 'all'] and d['hand'] == 0
    # le plan se consulte : toucher une place, libre ou tenue, ne change rien
    avant, drawn = fr.evaluate("() => JSON.stringify(S.flights)"), fr.evaluate("() => document.querySelector('#fp-plan .fp-over').innerHTML")
    for name in ('H4', 'H1', 'H2'):
        at = fr.evaluate("""n => { const c = document.querySelector('#fp-plan .fp-st[data-id="' + n + '"] circle'), s = FP.plan.svg.getBoundingClientRect(), r = c.getBoundingClientRect();
            return { x: r.x + r.width / 2 - s.x, y: r.y + r.height / 2 - s.y }; }""", name)
        fr.click('#fp-plan .fp-svg', position=at)
    assert fr.evaluate("() => JSON.stringify(S.flights)") == avant and fr.evaluate("() => document.querySelector('#fp-plan .fp-over').innerHTML") == drawn
    fr.click('#fp-plan .ui-actions .fp-cancel')
    attendre(fr, "!document.getElementById('fp-plan')", 'le plan fermé')
    # le plan s'ouvre toujours en entier ; à l'étroit, l'étrave est en haut
    pg.set_viewport_size({'width': 390, 'height': 844})
    fr.evaluate("() => fpPlanOpen(1, 0)")
    attendre(fr, "!!document.querySelector('#fp-plan .fp-bow')", 'le plan rouvert')
    assert fr.evaluate(lire)['bow'] == 'ÉTRAVE ↑' and fr.evaluate("() => FP.plan.mode") == 'all'

    def plan_de(*types):
        fr.evaluate("() => { fpPlanClose(); }")
        seed(fr, G('ALPHA', *types))
        fr.evaluate(CHOOSE, [0, 'fbase', 'ship:LHA_Tarawa'])
        fr.evaluate("() => fpPlanOpen(0, 0)")
        attendre(fr, "!!document.querySelector('#fp-plan .fp-st')", 'le plan')
        return fr.evaluate(lire), marks(fr)

    # un avion : sa sorte en places, les hélicoptères en ronds gris, relevé avec l'avion du plan
    d, m = plan_de('AV8BNA')
    assert m == {'unit': ['A1'], 'free': places('A', 2, 4), 'no': places('H', 1, 8)} and d['dots'] == 4
    assert 'avec le AV-8B.' in d['credit'] and d['credit'].endswith(' Petits points : là où DCS met les suivants.') and fr.evaluate("t('fp.lg.heli')") in d['legend']
    # les deux sortes en plein ; un groupe sans type aussi, relevé avec le Mi-24P
    d, m = plan_de('Mi-24P', 'AV8BNA')
    assert m == {'unit': ['A1', 'H1'], 'free': places('A', 2, 4) + places('H', 2, 8)} and 'avec le Mi-24P.' in d['credit']
    d, m = plan_de('')
    assert m == {'free': places('A', 1, 4) + places('H', 1, 8)} and d['legend'] == ['place suivante'] and 'avec le Mi-24P.' in d['credit']
    assert asked == []                                                                          # aucune demande au réseau pour un navire
    assert pg.errs == []
    pg.context.close()
