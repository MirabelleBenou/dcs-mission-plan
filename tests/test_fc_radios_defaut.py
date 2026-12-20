"""Le Flight Configurator pré-remplit les canaux que l'éditeur de mission met par défaut à un type : à la création d'un groupe (sa première unité), à l'ajout d'une unité et au changement de type ;
les unités lues (groupe lu d'un paquet, d'une mission ou de la fiche) gardent les leurs. Joué sur le fichier de l'outil construit (dist/dcs_flight_configurator.html, chromium), sans réseau ;
un seul lancement du navigateur, des états lus dans la page et la boîte de confirmation lue dans le DOM, jamais une durée."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import banc_outil  # noqa: E402
from test_rp_menaces import browser, needs_pw  # noqa: E402,F401

TEMPLATES = json.loads((ROOT / 'data' / 'aircraft_templates.json').read_text(encoding='utf-8'))['types']
PANEL = {k: v['panel_radio'] for k, v in TEMPLATES.items() if v.get('panel_radio')}

# la boîte de confirmation de l'outil : visible ou non, lue dans le DOM
CONFIRM_OUVERTE = "() => { const m = document.getElementById('ui-confirm'); return !!m && !m.hidden; }"
# le changement de type d'une unité : la fonction de l'outil, sur un faux élément de liste ; rend si la boîte s'est ouverte (la fonction y attend la réponse)
CHANGE = """([fi, ui, nt]) => { const f = S.flights[fi], el = { value: nt }; window.__chg = changeUnitType(f, fi, ui, el); window.__el = el;
  const m = document.getElementById('ui-confirm'); return { open: !!m && !m.hidden, type: f.units[ui].type, radios: JSON.parse(JSON.stringify(f.units[ui].radios)), el: el.value }; }"""
ETAT = "([fi, ui]) => { const u = S.flights[fi].units[ui]; return { type: u.type, radios: JSON.parse(JSON.stringify(u.radios)) }; }"


def tous_les_canaux(radios):
    return {p: len(c) for p, c in radios.items()}


@needs_pw
def test_default_radio_channels_in_the_flight_configurator(browser):
    pg, fr = banc_outil.ouvert(browser, 'fc', 1280, 900, groupe='fl', lang='fr')
    assert fr.evaluate("typeof fcRadioDefaults !== 'undefined' && typeof fcRadiosAreDefault !== 'undefined' && typeof RADIO_DEFAULTS !== 'undefined' && typeof restoreFlight !== 'undefined'")
    sans_table = fr.evaluate("() => PAYLOAD_TYPES.filter(x => !Object.prototype.hasOwnProperty.call(RADIO_DEFAULTS, x))")
    assert sans_table, 'un type sans panel_radio existe'
    assert 'Mi-8MT' in PANEL and 'Mi-8MT' not in sans_table
    ts = sans_table[0]

    # 1. un groupe neuf : sa première unité (Mi-24P) porte les défauts du type
    n = fr.evaluate("() => S.flights.length")
    fr.evaluate("() => addFlight()")
    fi = n
    assert fr.evaluate("() => S.flights.length") == n + 1
    e = fr.evaluate(ETAT, [fi, 0])
    d24 = fr.evaluate("() => JSON.parse(JSON.stringify(fcRadioDefaults('Mi-24P')))")
    assert e['type'] == 'Mi-24P' and e['radios'] == d24
    assert e['radios']['1']['1'] == 127.5 and e['radios']['2']['1'] == 21.5
    assert tous_les_canaux(e['radios']) == {'1': 20, '2': 10}
    assert fr.evaluate("() => radioPostsOf('Mi-24P').filter(r => radioIsFree('Mi-24P', r)).length") >= 1       # le poste libre (HF) existe pour ce type : rien n'y est écrit
    assert not [r for r in e['radios'] if fr.evaluate("([r]) => radioIsFree('Mi-24P', r)", [r])]
    assert d24 == {p: {c: v for c, v in cs.items()} for p, cs in PANEL['Mi-24P'].items()}
    # la copie est une copie : en changer une valeur ne touche pas la table
    fr.evaluate("([fi]) => { S.flights[fi].units[0].radios['1']['1'] = '999'; }", [fi])
    assert fr.evaluate("() => RADIO_DEFAULTS['Mi-24P']['1']['1']") == 127.5 and fr.evaluate("() => fcRadioDefaults('Mi-24P')['1']['1']") == 127.5
    fr.evaluate("([fi]) => { S.flights[fi].units[0].radios['1']['1'] = 127.5; }", [fi])

    # 2. une unité ajoutée (le bouton d'ajout d'unité) : les défauts de son type, ici celui de la dernière unité
    fr.evaluate("([fi]) => { S.flights[fi].units[0].type = 'Mi-8MT'; S.flights[fi].units[0].radios = fcRadioDefaults('Mi-8MT'); }", [fi])
    assert fr.evaluate("""([fi]) => { const b = document.querySelector('.fc-flight[data-f="' + fi + '"] [data-act="add-unit"]'); if (!b) return 'bouton absent'; b.click(); return S.flights[fi].units.length; }""", [fi]) == 2
    e = fr.evaluate(ETAT, [fi, 1])
    assert e['type'] == 'Mi-8MT' and e['radios'] == fr.evaluate("() => JSON.parse(JSON.stringify(fcRadioDefaults('Mi-8MT')))") and e['radios']
    assert tous_les_canaux(e['radios']) == {p: len(c) for p, c in PANEL['Mi-8MT'].items()}

    # 3. changement de type, radios encore par défaut : aucune boîte, radios = défauts du nouveau type
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-24P'])
    assert r['open'] is False and r['type'] == 'Mi-24P' and r['radios'] == d24
    # ... vers un type sans table : {}
    r = fr.evaluate(CHANGE, [fi, 1, ts])
    assert r['open'] is False and r['type'] == ts and r['radios'] == {}
    # ... et de ce type sans table (rien de saisi) vers un type à table
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-8MT'])
    assert r['open'] is False and r['type'] == 'Mi-8MT' and r['radios'] == fr.evaluate("() => JSON.parse(JSON.stringify(fcRadioDefaults('Mi-8MT')))")
    # une valeur saisie « 127,5 » (texte, virgule) vaut encore le défaut 127.5 du Mi-24P : pas de boîte
    fr.evaluate(CHANGE, [fi, 1, 'Mi-24P'])
    fr.evaluate("([fi]) => { S.flights[fi].units[1].radios['1']['1'] = '127,5'; S.flights[fi].units[1].radios['2']['10'] = String(RADIO_DEFAULTS['Mi-24P']['2']['10']); }", [fi])
    assert fr.evaluate("([fi]) => fcRadiosAreDefault(S.flights[fi].units[1])", [fi]) is True
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-8MT'])
    assert r['open'] is False and r['type'] == 'Mi-8MT'

    # 4. un canal modifié, puis changement de type : la confirmation est demandée ; Annuler garde tout, le verbe change
    fr.evaluate("([fi]) => { S.flights[fi].units[1].radios['1']['1'] = '130'; }", [fi])
    assert fr.evaluate("([fi]) => fcRadiosAreDefault(S.flights[fi].units[1])", [fi]) is False
    avant = fr.evaluate(ETAT, [fi, 1])
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-24P'])
    assert r['open'] is True and r['type'] == 'Mi-8MT' and r['radios'] == avant['radios']
    fr.locator('#ui-confirm-cancel').click()
    fr.wait_for_function("() => document.getElementById('ui-confirm').hidden && window.__el.value === S.flights[%d].units[1].type" % fi, timeout=15000)
    assert fr.evaluate(ETAT, [fi, 1]) == avant
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-24P'])
    assert r['open'] is True
    fr.locator('#ui-confirm-ok').click()
    fr.wait_for_function("([fi]) => document.getElementById('ui-confirm').hidden && S.flights[fi].units[1].type === 'Mi-24P'", arg=[fi], timeout=15000)
    assert fr.evaluate(ETAT, [fi, 1])['radios'] == d24
    # un canal vidé ne vaut pas le défaut : la boîte s'ouvre aussi
    fr.evaluate("([fi]) => { S.flights[fi].units[1].radios['1']['3'] = ''; }", [fi])
    assert fr.evaluate("([fi]) => fcRadiosAreDefault(S.flights[fi].units[1])", [fi]) is False
    r = fr.evaluate(CHANGE, [fi, 1, ts])
    assert r['open'] is True
    fr.locator('#ui-confirm-cancel').click()
    fr.wait_for_function("() => document.getElementById('ui-confirm').hidden", timeout=15000)
    # un type sans table avec une valeur saisie : la boîte s'ouvre ; l'emport garde sa règle (un emport demande confirmation même avec les radios par défaut)
    fr.evaluate("([fi]) => { const u = S.flights[fi].units[1]; u.radios = fcRadioDefaults(u.type); u.loadout = { pylons: {} }; }", [fi])
    assert fr.evaluate("([fi]) => fcRadiosAreDefault(S.flights[fi].units[1])", [fi]) is True
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-8MT'])
    assert r['open'] is True
    fr.locator('#ui-confirm-cancel').click()
    fr.wait_for_function("() => document.getElementById('ui-confirm').hidden", timeout=15000)

    # radios vides ({}), sans emport ni option : rien à perdre, aucune boîte (un type à table comme un type sans table)
    fr.evaluate("([fi]) => { const u = S.flights[fi].units[1]; u.radios = {}; u.loadout = null; u.props = {}; }", [fi])
    assert fr.evaluate("([fi]) => radioCount(S.flights[fi], S.flights[fi].units[1])", [fi]) == 0
    r = fr.evaluate(CHANGE, [fi, 1, ts])
    assert r['open'] is False and r['type'] == ts and r['radios'] == {}
    fr.evaluate("([fi]) => { S.flights[fi].units[1].radios = {}; }", [fi])
    r = fr.evaluate(CHANGE, [fi, 1, 'Mi-24P'])
    assert r['open'] is False and r['type'] == 'Mi-24P' and r['radios'] == d24

    # 5. un groupe lu (restoreFlight, la fonction de lecture des groupes) : ses radios restent celles lues ; sans radios, {}
    lues = {'1': {'1': '250.5', '2': ''}, '2': {'4': 33.25}}
    r = fr.evaluate("""([lues]) => {
      const a = restoreFlight({ name: 'LU', units: [{ type: 'Mi-24P', radios: lues }, { type: 'Mi-8MT' }, { type: 'Mi-24P', radios: {} }] });
      const b = restoreFlight({ name: 'V1', type: 'Mi-24P' });
      const c = restoreFlight({ name: 'V1R', type: 'Mi-24P', units: [{}] });
      return { a: a.units.map(u => JSON.parse(JSON.stringify(u.radios))), b: b.units.map(u => JSON.parse(JSON.stringify(u.radios))), c: c.units.map(u => ({ t: u.type, r: JSON.parse(JSON.stringify(u.radios)) })) };
    }""", [lues])
    assert r['a'] == [lues, {}, {}] and r['b'] == [{}] and r['c'] == [{'t': 'Mi-24P', 'r': {}}]
    # la même lecture par l'état de l'outil (restoreState) : les radios d'un groupe enregistré sont celles qu'il avait
    r = fr.evaluate("""([lues]) => { restoreState({ flights: [{ name: 'LU', units: [{ type: 'Mi-24P', radios: lues }, { type: 'Mi-24P' }] }], sel: { f: 0, u: 0 } });
      return S.flights.map(f => f.units.map(u => JSON.parse(JSON.stringify(u.radios)))); }""", [lues])
    assert r == [[lues, {}]]

    # 6. la table : des types de PAYLOAD_TYPES seulement, des canaux dans ceux que radioSlotsOf connaît, les mêmes que panel_radio
    t = fr.evaluate("""() => { const bad = [], pt = PAYLOAD_TYPES;
      Object.keys(RADIO_DEFAULTS).forEach(ty => {
        if (pt.indexOf(ty) < 0) bad.push('type ' + ty);
        Object.keys(RADIO_DEFAULTS[ty]).forEach(r => { Object.keys(RADIO_DEFAULTS[ty][r]).forEach(c => { if (!(Number(c) >= 1 && Number(c) <= radioSlotsOf(ty, r))) bad.push(ty + ' ' + r + ' ' + c); }); });
      });
      return { bad: bad, table: JSON.parse(JSON.stringify(RADIO_DEFAULTS)), n: Object.keys(RADIO_DEFAULTS).length }; }""")
    assert t['bad'] == [] and t['n'] > 0 and t['table'] == PANEL
    assert pg.errs == []
