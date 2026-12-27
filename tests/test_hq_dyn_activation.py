"""HQ active le Dynamic Spawn d'une base avec les appareils d'origine du jeu : quelles bases sont « à activer » et pourquoi, le texte écrit (activation d'un aérodrome ou d'un FARP,
type ajouté à une liste active, lien du template, fins de ligne \\n et \\r\\n), deux templates de types différents sur une même base, un type hors de la table, la relecture qui refuse un texte altéré ;
puis un test au navigateur : la fenêtre sur un .miz fabriqué (deux tailles, deux langues), Appliquer et le compte rendu.
Les fonctions sont lues dans dist/dcs_hq.html (avec le lecteur de texte Lua de la page) et jouées par node, comme tests/test_hq_parking.py ; le .miz et son warehouses sont fabriqués ici."""
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
HQ = (ROOT / 'dist' / 'dcs_hq.html').read_text(encoding='utf-8')
TABLE = json.loads((ROOT / 'data' / 'dyn_spawn_types.json').read_text(encoding='utf-8'))['types']
NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')

from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW or NODE is None, reason='playwright, chromium ou node absent')


# ---------- le texte de la page, joué par node ----------
def fn(name):
    """Le texte d'une fonction de premier niveau, de « function name( » à son accolade fermante (les accolades des chaînes et des commentaires ne comptent pas)."""
    i = HQ.index('function %s(' % name)
    j = HQ.index('{', i)
    depth, k = 0, j
    while True:
        c = HQ[k]
        if c in '\'"':                                    # une chaîne, jusqu'à sa fermeture
            k += 1
            while HQ[k] != c:
                k += 2 if HQ[k] == '\\' else 1
        elif c == '/' and HQ[k + 1] == '/':                # un commentaire de ligne
            k = HQ.index('\n', k)
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return HQ[i:k + 1]
        k += 1


def const_line(name):
    m = re.search(r'^const %s = .*$' % name, HQ, re.M)
    assert m, name
    return m.group(0)


ENGINE = HQ[HQ.index('const DCS_TOKENIZER = (() => {'):HQ.index('const DCS_EXTRACTOR')]
SPAWN_TABLE = re.search(r'/\* DYN_SPAWN_TYPES:BEGIN \*/.*?/\* DYN_SPAWN_TYPES:END \*/', HQ, re.S).group(0)
DSX_FNS = ['dsxEntry', 'dsxUnitNames', 'dsxHeliportIds', 'dsxActForm', 'dsxActKind', 'dsxScan', 'dsxGroupUnits', 'dsxFlightInfo', 'dsxTplName', 'dsxWhSort', 'dsxInsertFirst', 'dsxInsertLink',
           'dsxOwners', 'dsxClashes', 'dsxSideClashes', 'dsxNeutralAf', 'dsxOffside', 'dsxSideOk', 'dsxEntryLines', 'dsxAcLines', 'dsxEolAt', 'dsxAcReplace', 'dsxAcInsert', 'dsxPlan',
           'dsxEq', 'dsxEqWithout', 'dsxCheckEntry', 'dsxAcCheck', 'dsxEqExcept', 'dsxAcAddCheck', 'dsxVerify', 'dsxSafePlan', 'dsxBody', 'dsxBlocked', 'dsxTable', 'dsxInTable', 'dsxBases', 'dsxAsk']

PRELUDE = '\n'.join([
    ENGINE,
    "function t(k) { return k; }", "function escapeHtml(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;'); }",
    "function tf(k) { return [k].concat(Array.prototype.slice.call(arguments, 1)).join('|'); }",
    "function gameAircraftName(id) { return id; }", "function pkClientGroups() { return []; }",
    "function pkErrText(e) { return e.pkErrors.map(x => x.key).join(';'); }",
    "const DYN_AIRDROMES = { Syria: { '1': 'Alpha', '2': 'Bravo', '3': 'Charlie', '4': 'Delta' } };",
    "let _PK_BUSY = false, _mizLoading = false, HQ_SNAPSHOT = null, _HQ_MIZ_CONTEXT = null, _HQ_DYN = { templates: [], whs: [] }; const _PK_EXPORT_SEL = new Set();",
    "const FN = { bodyEl: null, titleKey: 'fn.dyn.title' }; let _ASK = null; function fnAsk(o) { _ASK = o; }",
    "const document = { getElementById: () => ({ addEventListener: () => {} }) };",
    const_line('DEL_FLIGHT_CATS'), const_line('DEL_ALL_CATS'),
    fn('applyPatches'), fn('retokenizeSafety'), fn('pkNorm'), fn('pkArgText'),
    fn('_astGetKey'), fn('dynNum'), fn('dynStr'), fn('dynCmp'), fn('dynWhName'), fn('dynTemplateIds'), fn('unitTypeOf'),
    fn('delErr'), fn('delRoot'), fn('delEachList'), fn('delSpan'), fn('delSortPatches'), fn('delWhParse'), fn('delWhLinks'),
    SPAWN_TABLE, "let _dsxTbl = null;", const_line('DSX'),
    '\n'.join(fn(n) for n in DSX_FNS),
    "let _dsxWarnKey = '';",
    # ce que fait dsxApply, sans la page : le plan, les deux textes écrits, la relecture
    """function writeAll() {
      const base = _HQ_MIZ_CONTEXT, plan = dsxPlan(base, DSX);
      if (plan.clash.length) throw delErr('dyn.w.e.clash');
      const missionText = applyPatches(base.missionText, plan.mp);
      const mAst = DCS_PARSER.parse(DCS_TOKENIZER.tokenize(missionText).tokens);
      let wText = DSX.wh.text, wRootNew = null;
      if (plan.wp.length) { wText = applyPatches(DSX.wh.text, plan.wp); wRootNew = delWhParse(wText); }
      return { plan: plan, missionText: missionText, mAst: mAst, wText: wText, wRootNew: wRootNew };
    }
    function verifyAll(w, wText) {
      const root = wText === undefined ? w.wRootNew : delWhParse(wText);
      dsxVerify(_HQ_MIZ_CONTEXT, DSX, w.plan, w.mAst, wText === undefined ? w.wText : wText, root, { missionText: w.missionText, ast: w.mAst });
    }
    function errKey(f) { try { f(); return null; } catch (e) { return e.pkErrors ? e.pkErrors[0].key : String(e); } }""",
    # l'état de la fenêtre pour un .miz : sel = { tmpl: [gid…], link: { gid: [clé…] }, hot: [clé…] }
    """function setup(missionText, wText, sel) {
      const enc = s => new TextEncoder().encode(s);
      const ast = DCS_PARSER.parse(DCS_TOKENIZER.tokenize(missionText).tokens);
      const gu = dsxGroupUnits(ast);
      HQ_SNAPSHOT = { flights: Object.keys(gu).map(g => ({ groupId: Number(g), groupName: GROUP_NAMES[g], category: 'helicopter', coalition: GROUP_SIDES[g], units: [] })) };
      _HQ_MIZ_CONTEXT = { ast: ast, missionText: missionText, otherFilesMap: { warehouses: enc(wText) }, theatre: 'Syria' };
      _HQ_DYN = { templates: (sel.marked || []).map(g => ({ groupId: g, name: GROUP_NAMES[g], coalition: GROUP_SIDES[g], category: 'helicopter', type: '' })), whs: [] };
      _PK_EXPORT_SEL.clear(); HQ_SNAPSHOT.flights.forEach(f => _PK_EXPORT_SEL.add(f.groupId));
      dsxAsk(null);
      for (const g of (sel.tmpl || [])) DSX.st.tmpl[g] = true;
      for (const g of Object.keys(sel.link || {})) for (const k of sel.link[g]) DSX.st.link[Number(g)][k] = true;
      for (const k of (sel.hot || [])) DSX.st.hot[k] = true;
    }""",
])


# ---------- un .miz fabriqué ----------
RED_MI24, RED_MI8, BLUE_UH, RED_MOD, RED_MI24B = 1, 2, 3, 4, 9
GROUPS = {RED_MI24: ('RED-HIND', 'Mi-24P', 'red'), RED_MI8: ('RED-MI8', 'Mi-8MT', 'red'), BLUE_UH: ('BLUE-UH', 'UH-1H', 'blue'), RED_MOD: ('RED-MOD', 'ModHeli', 'red'),
          RED_MI24B: ('RED-HIND2', 'Mi-24P', 'red')}
PRELUDE = PRELUDE + "\nconst GROUP_NAMES = %s, GROUP_SIDES = %s;" % (json.dumps({str(k): v[0] for k, v in GROUPS.items()}), json.dumps({str(k): v[2] for k, v in GROUPS.items()}))
# les unités d'entrepôt : FARP (statique « Heliports »), navire, statique « Warehouses »
FARP_RED, FARP_LINK, SHIP, FARP_BLUE, FARP_MODS, FARP_STOCK, DEPOT, FARP_ZERO = 7001, 7002, 7003, 7004, 7005, 7006, 7007, 7008
UNITS = {FARP_RED: ('FARP Red', 'static', 'Heliports', 'red'), FARP_LINK: ('FARP Linked', 'static', 'Heliports', 'red'), SHIP: ('Boat', 'ship', None, 'red'),
         FARP_BLUE: ('FARP Blue', 'static', 'Heliports', 'blue'), FARP_MODS: ('FARP Mods', 'static', 'Heliports', 'red'), FARP_STOCK: ('FARP Stock', 'static', 'Heliports', 'red'),
         DEPOT: ('Depot', 'static', 'Warehouses', 'red'), FARP_ZERO: ('FARP Zero', 'static', 'Heliports', 'red')}


def mission_text(eol='\n'):
    def group(gid, name, typ):
        return ('\t\t\t\t\t\t[%d] = \n\t\t\t\t\t\t{\n\t\t\t\t\t\t\t["groupId"] = %d,\n\t\t\t\t\t\t\t["name"] = "%s",\n\t\t\t\t\t\t\t["units"] = \n\t\t\t\t\t\t\t{\n'
                '\t\t\t\t\t\t\t\t[1] = \n\t\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\t\t["unitId"] = %d,\n\t\t\t\t\t\t\t\t\t["name"] = "%s-1",\n\t\t\t\t\t\t\t\t\t["type"] = "%s",\n\t\t\t\t\t\t\t\t\t["skill"] = "Client",\n'
                '\t\t\t\t\t\t\t\t}, -- end of [1]\n\t\t\t\t\t\t\t}, -- end of ["units"]\n\t\t\t\t\t\t}, -- end of [%d]\n') % (gid, gid, name, gid * 10, name, typ, gid)

    def unit_group(uid, name, cat, gid):
        c = '\t\t\t\t\t\t\t\t\t["category"] = "%s",\n' % cat if cat else ''
        return ('\t\t\t\t\t\t[%d] = \n\t\t\t\t\t\t{\n\t\t\t\t\t\t\t["groupId"] = %d,\n\t\t\t\t\t\t\t["name"] = "g%s",\n\t\t\t\t\t\t\t["units"] = \n\t\t\t\t\t\t\t{\n'
                '\t\t\t\t\t\t\t\t[1] = \n\t\t\t\t\t\t\t\t{\n\t\t\t\t\t\t\t\t\t["unitId"] = %d,\n\t\t\t\t\t\t\t\t\t["name"] = "%s",\n\t\t\t\t\t\t\t\t\t["type"] = "x",\n%s'
                '\t\t\t\t\t\t\t\t}, -- end of [1]\n\t\t\t\t\t\t\t}, -- end of ["units"]\n\t\t\t\t\t\t}, -- end of [%d]\n') % (gid, gid, uid, uid, name, c, gid)

    def side(sd, n):
        heli = ''.join(group(g, v[0], v[1]) for g, v in GROUPS.items() if v[2] == sd)
        stat = ''.join(unit_group(u, v[0], v[2], 100 + i) for i, (u, v) in enumerate(UNITS.items()) if v[1] == 'static' and v[3] == sd)
        ship = ''.join(unit_group(u, v[0], None, 200 + i) for i, (u, v) in enumerate(UNITS.items()) if v[1] == 'ship' and v[3] == sd)
        cat = lambda k, body: ('\t\t\t\t\t["%s"] = \n\t\t\t\t\t{\n\t\t\t\t\t\t["group"] = \n\t\t\t\t\t\t{\n%s\t\t\t\t\t\t}, -- end of ["group"]\n\t\t\t\t\t}, -- end of ["%s"]\n' % (k, body, k)) if body else ''
        return ('\t\t["%s"] = \n\t\t{\n\t\t\t["country"] = \n\t\t\t{\n\t\t\t\t[1] = \n\t\t\t\t{\n\t\t\t\t\t["id"] = %d,\n%s%s%s\t\t\t\t}, -- end of [1]\n\t\t\t}, -- end of ["country"]\n\t\t}, -- end of ["%s"]\n'
                % (sd, n, cat('helicopter', heli), cat('static', stat), cat('ship', ship), sd))
    text = ('mission = \n{\n\t["theatre"] = "Syria",\n\t["coalition"] = \n\t{\n' + side('blue', 2) + side('red', 0) + '\t\t["neutrals"] = {},\n\t}, -- end of ["coalition"]\n} -- end of mission\n')
    return text.replace('\n', eol)


def entry(ind, typ, ws, amount=100, link=None):
    t = '\t' * ind
    s = '%s["%s"] = \n%s{\n%s\t["initialAmount"] = %d,\n' % (t, typ, t, t, amount)
    if link is not None:
        s += '%s\t["linkDynTempl"] = %d,\n' % (t, link)
    s += '%s\t["wsType"] = \n%s\t{\n' % (t, t) + ''.join('%s\t\t[%d] = %d,\n' % (t, i + 1, v) for i, v in enumerate(ws)) + '%s\t}, -- end of ["wsType"]\n%s\t["unlimited"] = false,\n%s}, -- end of ["%s"]\n' % (t, t, t, typ)
    return s


def listing(ind, cats):
    """cats : [(catégorie, [(type, ws, montant, lien)…])…] -> le texte de ["aircrafts"] au format de l'éditeur, indentation ind (en tabulations)."""
    t = '\t' * ind
    s = '%s["aircrafts"] = \n%s{\n' % (t, t)
    for c, es in cats:
        s += '%s\t["%s"] = \n%s\t{\n' % (t, c, t) + ''.join(entry(ind + 2, *e) for e in es) + '%s\t}, -- end of ["%s"]\n' % (t, c)
    return s + '%s}, -- end of ["aircrafts"]\n' % t


def ws_of(typ):
    return next(x[2] for x in TABLE if x[1] == typ)


def stock(typ, amount=100, link=None):
    return (typ, ws_of(typ), amount, link)


def base(ident, coal, dyn, aircrafts, ind=2, hot=False):
    t = '\t' * ind
    f = lambda k, v: '%s\t["%s"] = %s,\n' % (t, k, v)
    return ('%s[%s] = \n%s{\n' % (t, ident, t) + f('allowHotStart', 'true' if hot else 'false') + f('dynamicSpawn', 'true' if dyn else 'false') + f('coalition', '"%s"' % coal)
            + f('dynamicCargo', 'false') + f('unlimitedAircrafts', 'true') + aircrafts + f('weapons', '{}') + f('size', '100') + '%s}, -- end of [%s]\n' % (t, ident))


EMPTY = '\t\t\t["aircrafts"] = {},\n'
ACTIVE_LIST = listing(3, [('helicopters', [stock('Mi-8MT')]), ('planes', [stock('F-5E')])])


def warehouses_text(eol='\n', airports_extra=''):
    air = (base(1, 'RED', True, ACTIVE_LIST, hot=True) + base(2, 'RED', False, EMPTY) + base(3, 'NEUTRAL', False, EMPTY) + base(4, 'BLUE', False, EMPTY) + airports_extra)
    mods = listing(3, [('helicopters', [('SomeModHeli', [1, 2, 6, 999], 100, None), stock('Mi-8MT', 0)]), ('planes', [('SomeModPlane', [1, 1, 1, 998], 100, 0)])])
    wh = (base(FARP_RED, 'red', False, listing(3, [('helicopters', [stock('Mi-24P', 0), stock('Mi-8MT', 0)])]), hot=True)      # un FARP inactif à initialAmount = 0
          + base(FARP_LINK, 'red', False, listing(3, [('helicopters', [stock('Mi-8MT', 100, 55)])]))                              # un FARP inactif avec un lien
          + base(SHIP, 'red', False, EMPTY) + base(FARP_BLUE, 'blue', False, EMPTY)
          + base(FARP_MODS, 'red', False, mods)                                                                                  # des mods à 100, un type d'origine à 0 : offert
          + base(FARP_STOCK, 'red', False, listing(3, [('helicopters', [stock('Mi-24P', 100)])]))                                # un type d'origine à 100 : jamais offert
          + base(DEPOT, 'red', False, EMPTY) + base(FARP_ZERO, 'red', False, EMPTY))
    text = ('warehouses = \n{\n\t["airports"] = \n\t{\n' + air + '\t}, -- end of ["airports"]\n\t["warehouses"] = \n\t{\n' + wh + '\t}, -- end of ["warehouses"]\n} -- end of warehouses\n')
    return text.replace('\n', eol)


def expected_aircrafts(ind, links, eol='\n'):
    """Le bloc écrit, composé ici, tout seul, depuis la table : links = {type: groupe} ; ind = l'indentation de la ligne ["aircrafts"] (en tabulations)."""
    cats = list(dict.fromkeys(x[0] for x in TABLE))
    return listing(ind, [(c, [(x[1], x[2], 100, links.get(x[1])) for x in TABLE if x[0] == c]) for c in cats]).replace('\n', eol)


def run(body):
    r = subprocess.run([NODE, '-e', PRELUDE + '\n' + body], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def go(sel, eol='\n', extra='', warehouses=None, mission=None):
    """Joue setup + les écritures ; rend ce que JS en dit, plus les textes (JSON)."""
    w = warehouses if warehouses is not None else warehouses_text(eol)
    m = mission if mission is not None else mission_text(eol)
    return run('setup(%s, %s, %s);\n%s' % (json.dumps(m), json.dumps(w), json.dumps(sel), extra))


LIST_ACT = """console.log(JSON.stringify({ act: Object.keys(DSX.act).reduce((o, g) => { o[g] = DSX.act[g].map(w => w.key + ':' + dsxActKind(DSX.flights.find(f => f.gid === Number(g)), w, dynTemplateIds())); return o; }, {}),
  off: Object.keys(DSX.off).reduce((o, g) => { o[g] = DSX.off[g].map(w => w.key); return o; }, {}) }));"""
WRITE = """const w = writeAll(); verifyAll(w);
console.log(JSON.stringify({ wText: w.wText, mText: w.missionText, A: w.plan.A, T: w.plan.T, M: w.plan.M, S: w.plan.S, H: w.plan.H, acts: w.plan.acts.map(a => [a.k, a.w.key, a.type || null]) }));"""


def lua_values(text, key):
    return re.findall(r'\["%s"\] = ([^,\n]+),' % key, text)


# ---------- quelles bases sont à activer ----------
@needs_node
def test_which_bases_are_offered_to_enable_and_why():
    out = go({'tmpl': []}, extra=LIST_ACT)
    mi24 = out['act'][str(RED_MI24)]
    assert sorted(mi24) == sorted(['airports|1:type',                          # active, du bon camp, sans le type, avec le bloc des hélicoptères : le type s'ajoute
                                   'airports|2:on', 'airports|3:on',            # rouge inactif {} ; neutre inactif {}
                                   'warehouses|%d:on' % FARP_RED,              # FARP inactif à initialAmount = 0
                                   'warehouses|%d:on' % FARP_MODS,             # FARP inactif : des mods à 100, un type d'origine à 0
                                   'warehouses|%d:on' % FARP_ZERO])
    gone = ['airports|4', 'warehouses|%d' % FARP_LINK, 'warehouses|%d' % SHIP, 'warehouses|%d' % FARP_BLUE, 'warehouses|%d' % FARP_STOCK, 'warehouses|%d' % DEPOT]
    assert not any(k.split(':')[0] in gone for k in mi24)                      # bleu, lien non nul, navire, FARP bleu, type d'origine à 100, statique Warehouses : jamais
    assert out['off'][str(RED_MI24)] == []                                     # aucune base n'est offerte d'aujourd'hui pour ce type
    # un template bleu : le FARP bleu et l'aérodrome bleu ; les neutres aussi
    blue = out['act'][str(BLUE_UH)]
    assert sorted(blue) == sorted(['airports|4:on', 'airports|3:on', 'warehouses|%d:on' % FARP_BLUE])
    assert 'airports|2:on' not in blue and 'warehouses|%d:on' % FARP_RED not in blue


@needs_node
def test_a_type_outside_the_table_has_no_base_to_enable():
    out = go({'tmpl': []}, extra=LIST_ACT)
    assert out['act'][str(RED_MOD)] == []
    html = go({'tmpl': [RED_MOD]}, extra="console.log(JSON.stringify({ h: dsxBody() }));")['h']
    card = html[html.index('data-dsx-gid="%d"' % RED_MOD):html.index('data-dsx-gid="%d"' % RED_MI24B)]
    assert 'data-dsx-act-list' not in card and 'data-dsx-notable="1"' in card and 'dyn.w.notable|ModHeli' in card


@needs_node
def test_the_window_section_order_notes_and_counts():
    sel = {'tmpl': [RED_MI24]}
    h = go(sel, extra="console.log(JSON.stringify({ h: dsxBody() }));")['h']
    card = h[h.index('data-dsx-gid="%d"' % RED_MI24):h.index('data-dsx-gid="%d"' % RED_MI8)]
    assert card.count('<details class="dsx-act" data-dsx-act-list="1"') == 1
    assert '<details class="dsx-act" data-dsx-act-list="1" data-dsx-gid-act="%d">' % RED_MI24 in card        # fermée : pas de case cochée
    assert '<summary>dyn.w.act|6</summary>' in card
    keys = re.findall(r'data-dsx-act="%d#([^"]+)"' % RED_MI24, card)
    # le camp du template (aérodromes, puis FARP, chacun par nom), puis les neutres
    assert keys == ['airports|1', 'airports|2', 'warehouses|%d' % FARP_MODS, 'warehouses|%d' % FARP_RED, 'warehouses|%d' % FARP_ZERO, 'airports|3']
    assert card.count('data-dsx-act-note="1"') == 6
    assert 'dyn.w.actType|Mi-24P' in card and card.count('dyn.w.actOn') == 5       # l'aérodrome actif : le type ajouté ; les autres : l'activation
    assert card.count('data-dsx-neutral="1"') == 1                                                             # « neutre : passera … » comme aujourd'hui
    assert 'dyn.w.none' not in card                                                                           # « À activer » existe : pas de « aucune base »
    assert 'dyn.w.s2|Mi-24P|0|6' in card                                                                       # le titre de l'étape 2 : cochées sur offertes + à activer
    why = card[card.index('class="dsx-why"'):]
    assert 'airports|' not in why                                                                              # les bases offertes à activer sortent de « Pourquoi… »
    # cocher une base : la section s'ouvre, le titre compte, l'étape 3 la montre ; décocher : plus rien
    h2 = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2', 'warehouses|%d' % FARP_RED]}}, extra="console.log(JSON.stringify({ h: dsxBody() }));")['h']
    card2 = h2[h2.index('data-dsx-gid="%d"' % RED_MI24):h2.index('data-dsx-gid="%d"' % RED_MI8)]
    assert 'data-dsx-gid-act="%d" open>' % RED_MI24 in card2 and 'dyn.w.s2|Mi-24P|2|6' in card2
    assert 'data-dsx-hot="warehouses|%d"' % FARP_RED in card2 and 'data-dsx-hot="airports|2"' in card2          # chacune entre à l'étape 3 : son réglage existe
    assert re.search(r'data-dsx-act="%d#airports\|2" checked' % RED_MI24, card2)


@needs_node
def test_none_message_only_without_offered_and_without_enable():
    # un seul template d'un type hors table, sans aucune base : « aucune base » ; avec une base à activer, il disparaît
    wh_none = warehouses_text().replace('["dynamicSpawn"] = false,', '["dynamicSpawn"] = true,')
    h = go({'tmpl': [RED_MOD]}, warehouses=wh_none, extra="console.log(JSON.stringify({ h: dsxBody() }));")['h']
    assert 'dyn.w.none' in h[h.index('data-dsx-gid="%d"' % RED_MOD):h.index('data-dsx-gid="%d"' % RED_MI24B)]
    h = go({'tmpl': [RED_MI24]}, extra="console.log(JSON.stringify({ h: dsxBody() }));")['h']
    assert 'dyn.w.none' not in h[h.index('data-dsx-gid="%d"' % RED_MI24):h.index('data-dsx-gid="%d"' % RED_MI8)]


@needs_node
def test_inactive_forms_mods_at_100_are_replaced_whole_and_a_stock_type_at_100_is_never_offered():
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['warehouses|%d' % FARP_MODS]}}, extra=WRITE)
    w, new = warehouses_text(), out['wText']
    i = new.index('[%d] = \n' % FARP_MODS)
    blk = new[i:new.index('}, -- end of [%d]' % FARP_MODS)]
    assert 'SomeModHeli' not in blk and 'SomeModPlane' not in blk                      # les mods disparaissent : l'éditeur les recrée au prochain enregistrement
    assert expected_aircrafts(3, {'Mi-24P': RED_MI24}) in blk                          # la liste entière de la table, avec le lien
    assert '["dynamicSpawn"] = true,' in blk
    # le FARP à un type d'origine à 100 : hors de la liste « à activer »
    li = go({'tmpl': [RED_MI24]}, extra=LIST_ACT)['act'][str(RED_MI24)]
    assert 'warehouses|%d:on' % FARP_STOCK not in li and w != new


# ---------- « Pourquoi… » et les bases qui ne se complètent pas ----------
def why_paragraphs(gid, **kw):
    """Les paragraphes de « Pourquoi… » qui nomment des bases (dyn.w.off, dyn.w.notype) pour le template gid."""
    sel = {'tmpl': [gid]}
    h = go(sel, extra="console.log(JSON.stringify({ h: dsxBody() }));", **kw)['h']
    card = h[h.index('data-dsx-gid="%d"' % gid):]
    why = card[card.index('class="dsx-why"'):]
    why = why[:why.index('</details>')]
    return re.findall(r'<p data-dsx-off="1">(.*?)</p>', why)


@needs_node
def test_why_names_only_the_bases_that_are_not_offered_to_enable():
    # Mi-24P rouge : les bases « à activer » (dont l'aérodrome actif « Alpha », type à ajouter) n'y sont plus nommées, par leurs noms
    paras = why_paragraphs(RED_MI24)
    assert len(paras) == 1 and paras[0].startswith('dyn.w.off|')
    assert 'FARP Stock' in paras[0]                                                  # la seule base inactive du type qui reste non offerte (type d'origine à 100)
    assert 'FARP Red' not in paras[0] and 'FARP Mods' not in paras[0] and 'FARP Zero' not in paras[0]       # à activer : plus dans dyn.w.off
    assert 'Alpha' not in ''.join(paras)                                             # à activer (type ajouté) : plus dans dyn.w.notype
    assert 'dyn.w.offMore|5' in paras[0]                                             # 11 inactives, 5 à activer, 1 nommée : 5 autres « sans le type »
    # un type hors de la table : rien à activer, « Alpha » reste nommée dans dyn.w.notype et toutes les inactives dans dyn.w.off
    paras = why_paragraphs(RED_MOD)
    assert paras == ['dyn.w.off|dyn.w.offOnly|11', 'dyn.w.notype|ModHeli|Alpha']


EMPTY_BLOCK_LISTS = {
    'une ligne': listing(3, [('helicopters', []), ('planes', [stock('F-5E')])]).replace('\t\t\t\t["helicopters"] = \n\t\t\t\t{\n\t\t\t\t}, -- end of ["helicopters"]\n', '\t\t\t\t["helicopters"] = {},\n'),
    'deux lignes': listing(3, [('helicopters', []), ('planes', [stock('F-5E')])]),
}


@needs_node
@pytest.mark.parametrize('form', sorted(EMPTY_BLOCK_LISTS))
def test_an_active_base_with_an_empty_category_block_is_not_offered_for_the_type(form):
    lst = EMPTY_BLOCK_LISTS[form]
    assert ('["helicopters"] = {},' in lst) == (form == 'une ligne')
    wh = warehouses_text()
    assert wh.count(ACTIVE_LIST) == 1
    wh = wh.replace(ACTIVE_LIST, lst)
    out = go({'tmpl': []}, warehouses=wh, extra=LIST_ACT)
    assert not any(k.startswith('airports|1:') for k in out['act'][str(RED_MI24)])          # ni « type ajouté » (Mi-24P : hélicoptères, vide), ni « activer » (elle est active)
    assert 'airports|2:on' in out['act'][str(RED_MI24)]                              # les autres bases restent offertes
    paras = why_paragraphs(RED_MI24, warehouses=wh)
    assert any(p.startswith('dyn.w.notype|Mi-24P|') and 'Alpha' in p for p in paras)        # elle reste dans « Pourquoi… » : « Alpha » sans le type
    # cocher n'importe quelle autre base ne se bloque pas sur elle
    ok = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2']}}, warehouses=wh, extra=WRITE)
    assert ok['A'] == 1 and ok['T'] == 0


@needs_node
def test_a_stock_type_with_unlimited_true_is_a_wanted_quantity_and_the_base_is_not_offered():
    def with_list(lst):
        wh = warehouses_text()
        old = base(FARP_ZERO, 'red', False, EMPTY)
        assert wh.count(old) == 1
        return wh.replace(old, base(FARP_ZERO, 'red', False, lst))
    key = 'warehouses|%d' % FARP_ZERO
    lim = lambda cats: listing(3, cats).replace('["unlimited"] = false', '["unlimited"] = true')
    # un type d'origine à 0, unlimited = true : une quantité voulue, jamais offerte ; unlimited = false : offerte (comme FARP Red)
    out = go({'tmpl': []}, warehouses=with_list(lim([('helicopters', [stock('Mi-8MT', 0)])])), extra=LIST_ACT)
    assert key + ':on' not in out['act'][str(RED_MI24)]
    out = go({'tmpl': []}, warehouses=with_list(listing(3, [('helicopters', [stock('Mi-8MT', 0)])])), extra=LIST_ACT)
    assert key + ':on' in out['act'][str(RED_MI24)]
    # un type hors de la table (un mod), unlimited = true : il est remplacé comme les mods à 100, la base reste offerte
    out = go({'tmpl': []}, warehouses=with_list(lim([('helicopters', [('SomeModHeli', [1, 2, 6, 999], 0, None)])])), extra=LIST_ACT)
    assert key + ':on' in out['act'][str(RED_MI24)]
    # le type de la table à unlimited = true dans la catégorie « planes » compte aussi
    out = go({'tmpl': []}, warehouses=with_list(lim([('planes', [stock('F-5E', 0)])])), extra=LIST_ACT)
    assert key + ':on' not in out['act'][str(RED_MI24)]


# ---------- le texte écrit ----------
def diff_regions(a, b):
    """Les morceaux qui diffèrent entre a et b (préfixe et suffixe communs retirés, ligne à ligne)."""
    al, bl = a.split('\n'), b.split('\n')
    i = 0
    while i < len(al) and i < len(bl) and al[i] == bl[i]:
        i += 1
    j = 0
    while j < len(al) - i and j < len(bl) - i and al[-1 - j] == bl[-1 - j]:
        j += 1
    return i, al[i:len(al) - j], bl[i:len(bl) - j]


@needs_node
@pytest.mark.parametrize('eol', ['\n', '\r\n'])
def test_activation_writes_the_table_with_the_link_and_nothing_else(eol):
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2']}}, eol=eol, extra=WRITE)
    old, new = warehouses_text(eol), out['wText']
    assert out['A'] == 1 and out['T'] == 0 and out['M'] == 1 and out['acts'] == [['act', 'airports|2', None]]
    # exactement deux régions changent : dynamicSpawn, et le texte de ["aircrafts"] de la base 2
    first = old.index('\t\t[2] = ' + eol)
    end2 = old.index('}, -- end of [2]', first)
    pre = old[:first]
    assert new.startswith(pre)
    seg_old, seg_new = old[first:end2], new[first:new.index('}, -- end of [2]', first)]
    assert '["dynamicSpawn"] = false,' in seg_old and '["dynamicSpawn"] = true,' in seg_new
    assert seg_new.replace('["dynamicSpawn"] = true,', '["dynamicSpawn"] = false,') .replace(expected_aircrafts(3, {'Mi-24P': RED_MI24}, eol), '\t\t\t["aircrafts"] = {},' + eol) == seg_old
    # le reste de warehouses à l'octet
    assert new[new.index('}, -- end of [2]', first):] == old[end2:]
    # fins de ligne : celles du fichier, partout
    assert new.count('\n') == new.count('\r\n') if eol == '\r\n' else '\r' not in new
    # la mission : la marque seule
    assert out['mText'].count('["dynSpawnTemplate"] = true,') == 1


@needs_node
@pytest.mark.parametrize('ind', [2, 4])
def test_the_block_follows_the_indentation_of_the_aircrafts_line(ind):
    # une base à 2 ou 4 tabulations (au lieu de 3) : chaque ligne du bloc prend l'indentation de la clé
    t = '\t' * ind
    b = ('\t\t[2] = \n\t\t{\n%s["dynamicSpawn"] = false,\n%s["allowHotStart"] = false,\n%s["coalition"] = "RED",\n%s["aircrafts"] = {},\n\t\t}, -- end of [2]\n' % (t, t, t, t))
    wh = 'warehouses = \n{\n\t["airports"] = \n\t{\n' + b + '\t}, -- end of ["airports"]\n}\n'
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2']}}, warehouses=wh, extra=WRITE)
    assert expected_aircrafts(ind, {'Mi-24P': RED_MI24}) in out['wText']


@needs_node
@pytest.mark.parametrize('eol', ['\n', '\r\n'])
def test_added_type_goes_before_the_end_of_its_category_with_its_link(eol):
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|1']}}, eol=eol, extra=WRITE)     # relu par dsxVerify (WRITE) : le texte écrit passe la relecture
    old, new = warehouses_text(eol), out['wText']
    assert out['A'] == 0 and out['T'] == 1 and out['acts'] == [['type', 'airports|1', 'Mi-24P']]
    ins = entry(5, 'Mi-24P', ws_of('Mi-24P'), 100, RED_MI24).replace('\n', eol)
    close = '\t\t\t\t}, -- end of ["helicopters"]' + eol
    at = old.index(close, old.index('[1] = ' + eol))
    assert new == old[:at] + ins + old[at:]                                           # une insertion, rien d'autre : le reste à l'octet (dynamicSpawn déjà vrai)
    assert 'Mi-24P' in ins and '["linkDynTempl"] = %d,%s' % (RED_MI24, eol) in ins
    # les fins de ligne du fichier, partout : en CRLF aucun \n nu, en LF aucun \r ; l'insertion ajoute exactement ses lignes
    assert (new.count('\n') == new.count('\r\n')) if eol == '\r\n' else ('\r' not in new)
    assert new.count('\n') - old.count('\n') == ins.count('\n')


@needs_node
def test_two_templates_of_different_types_enable_one_base_once_each_with_its_link():
    sel = {'tmpl': [RED_MI24, RED_MI8], 'link': {RED_MI24: ['airports|2', 'airports|1'], RED_MI8: ['airports|2']}}
    out = go(sel, extra=WRITE)
    new = out['wText']
    i = new.index('[2] = \n')
    blk = new[i:new.index('}, -- end of [2]', i)]
    assert blk.count('["dynamicSpawn"] = true,') == 1
    assert expected_aircrafts(3, {'Mi-24P': RED_MI24, 'Mi-8MT': RED_MI8}) in blk       # une seule activation, un lien par type
    assert out['A'] == 1 and out['M'] == 3 and out['T'] == 1                           # airports|1 : le Mi-24P ajouté, et le Mi-8MT y a déjà son entrée (pas de lien posé pour lui)
    c = go(sel, extra="console.log(JSON.stringify({ n: writeAll().plan.links.length }));")
    assert c['n'] == 3


@needs_node
def test_neutral_airfield_takes_the_side_of_the_template_and_hot_start_applies():
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|3']}, 'hot': ['airports|3']}, extra=WRITE)
    assert out['S'] == 1 and out['H'] == 1
    i = out['wText'].index('[3] = \n')
    blk = out['wText'][i:out['wText'].index('}, -- end of [3]', i)]
    assert '["coalition"] = "RED",' in blk and '["allowHotStart"] = true,' in blk and '["dynamicSpawn"] = true,' in blk


@needs_node
def test_unchecked_enable_bases_write_nothing_and_two_same_type_templates_clash():
    out = go({'marked': [RED_MI24]}, extra="const p = dsxPlan(_HQ_MIZ_CONTEXT, DSX); console.log(JSON.stringify({ empty: p.empty, wp: p.wp.length, blocked: dsxBlocked() }));")
    assert out['empty'] is True and out['wp'] == 0 and out['blocked'] is True       # rien n'est écrit pour une base décochée (et sans autre changement, Appliquer reste inactif)
    # un deuxième template du même type coché sur la même base : le conflit d'aujourd'hui, la fenêtre bloque
    sel = {'tmpl': [RED_MI24, RED_MI24B], 'link': {RED_MI24: ['airports|2'], RED_MI24B: ['airports|2']}}
    out = go(sel, extra="console.log(JSON.stringify({ clash: dsxPlan(_HQ_MIZ_CONTEXT, DSX).clash.length, blocked: dsxBlocked(), k: errKey(() => writeAll()) }));")
    assert out['clash'] == 1 and out['blocked'] is True and out['k'] == 'dyn.w.e.clash'


# ---------- la relecture ----------
@needs_node
def test_the_reread_refuses_an_altered_text_and_accepts_the_written_one():
    sel = {'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2', 'airports|1']}}
    out = go(sel, extra="""
      const w = writeAll(); const res = { ok: errKey(() => verifyAll(w)) };
      const t0 = w.wText, i = t0.indexOf('[2] = \\n');
      const alt = (from, to, at) => t0.slice(0, at) + t0.slice(at).replace(from, to);
      res.amount = errKey(() => verifyAll(w, alt('["initialAmount"] = 100,', '["initialAmount"] = 99,', i)));
      res.wsType = errKey(() => verifyAll(w, alt('[4] = 296,', '[4] = 297,', i)));
      res.link = errKey(() => verifyAll(w, alt('["linkDynTempl"] = 1,', '["linkDynTempl"] = 2,', i)));
      res.off = errKey(() => verifyAll(w, alt('["dynamicSpawn"] = true,', '["dynamicSpawn"] = false,', i)));
      res.dropped = errKey(() => verifyAll(w, alt('\\t\\t\\t\\t\\t["AH-64D"] = \\n', '', i)));
      res.added = errKey(() => verifyAll(w, t0.replace('["Mi-24P"] = \\n', '["Mi-24Q"] = \\n')));
      res.other = errKey(() => verifyAll(w, t0.replace('["size"] = 100,', '["size"] = 101,')));
      console.log(JSON.stringify(res));""")
    assert out['ok'] is None
    for k in ('amount', 'wsType', 'link', 'off', 'dropped', 'added', 'other'):
        assert out[k] in ('dyn.w.e.wh', 'dyn.w.e.links'), (k, out[k])


@needs_node
def test_a_list_of_unexpected_form_stops_with_its_own_message():
    # ["aircrafts"] sur une ligne avec autre chose derrière : le texte à remplacer ne se délimite pas
    wh = warehouses_text().replace('\t\t\t["aircrafts"] = {},\n', '\t\t\t["aircrafts"] = {}, ["x"] = 1,\n', 1)
    out = go({'tmpl': [RED_MI24], 'link': {RED_MI24: ['airports|2']}}, warehouses=wh, extra="console.log(JSON.stringify({ k: errKey(() => writeAll()) }));")
    assert out['k'] == 'dyn.w.e.aircrafts'


# ---------- les textes de la page ----------
def test_texts_in_both_languages_and_counters():
    for k in ('dyn.w.act', 'dyn.w.actOn', 'dyn.w.actType', 'dyn.w.notable', 'dyn.w.rep.act', 'dyn.w.rep.addType', 'dyn.w.rep.a.one', 'dyn.w.rep.a.many', 'dyn.w.rep.t.one', 'dyn.w.rep.t.many', 'dyn.w.e.aircrafts'):
        assert HQ.count("'%s':" % k) == 2, k                          # une fois en français, une fois en anglais
    assert 'HQ never enables Dynamic Spawn' not in HQ and 'HQ n’active jamais' not in HQ


# ---------- au navigateur : la fenêtre, Appliquer, le compte rendu ----------
def make_miz(path):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('mission', mission_text())
        z.writestr('warehouses', warehouses_text())
        z.writestr('theatre', 'Syria')
        z.writestr('options', 'options = {}\n')


def open_hq(p, tmp_path, w, h, lang):
    br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale='en-US' if lang == 'en' else 'fr-FR', accept_downloads=True)
    pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    from banc_attente import attendre, attendre_outil, attendre_shell
    pg.goto('file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html'), wait_until='commit')
    attendre_shell(pg)
    pg.evaluate('(l) => { try { localStorage.setItem("mp_lang", l); } catch (e) {} }', lang)
    pg.click('#card-hq')
    hq = attendre_outil(pg, 'hq')
    hq.evaluate("(l) => { if (typeof setLang === 'function') setLang(l); }", lang)
    miz = tmp_path / 'essai.miz'
    make_miz(miz)
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, "!!HQ_SNAPSHOT && HQ_SNAPSHOT.flights.length === 5 && !!_HQ_DYN", 'le .miz fabriqué lu', delai=30000)
    return br, pg, hq


@needs_pw
@pytest.mark.parametrize('size,lang', [((1280, 800), 'fr'), ((1280, 800), 'en'), ((345, 740), 'fr'), ((345, 740), 'en')])
def test_window_in_the_browser_then_apply_and_report(tmp_path, size, lang):
    from playwright.sync_api import sync_playwright
    from banc_attente import attendre, attendre_images
    with sync_playwright() as p:
        br, pg, hq = open_hq(p, tmp_path, size[0], size[1], lang)
        try:
            hq.evaluate("document.querySelector('[data-pk-export=\"%d\"]').click()" % RED_MI24)
            attendre(hq, "_PK_EXPORT_SEL.has(%d)" % RED_MI24, 'le groupe coché')
            hq.evaluate("document.getElementById('pk-dyn-btn').click()")
            attendre(hq, "!!document.querySelector('#fn-modal [data-dsx-gid=\"%d\"]')" % RED_MI24, 'la fenêtre Dynamic Spawn ouverte')
            hq.evaluate("document.querySelector('[data-pk-export=\"%d\"]').click()" % RED_MOD)       # un template d'un type hors de la table, dans la même fenêtre
            attendre(hq, "_PK_EXPORT_SEL.has(%d)" % RED_MOD, 'le groupe hors table coché')
            hq.evaluate("document.getElementById('pk-dyn-btn').click()")
            attendre(hq, "!!document.querySelector('#fn-modal [data-dsx-gid=\"%d\"]') && !!document.querySelector('#fn-modal [data-dsx-gid=\"%d\"]')" % (RED_MI24, RED_MOD), 'la fenêtre Dynamic Spawn avec deux cartes')
            hq.evaluate("document.querySelector('[data-dsx-make=\"%d\"]').click()" % RED_MI24)
            hq.evaluate("document.querySelector('[data-dsx-make=\"%d\"]').click()" % RED_MOD)
            attendre(hq, "!!document.querySelector('[data-dsx-act-list]') && !!document.querySelector('[data-dsx-notable]')", 'la section « À activer » et la ligne hors table posées')
            hq.evaluate("document.querySelectorAll('#fn-modal .dsx-why').forEach(d => { d.open = true; })")          # « Pourquoi… » ouvert : ses lignes se mesurent aussi
            info = hq.evaluate("""() => {
              const sec = document.querySelector('[data-dsx-act-list]'), sum = sec.querySelector('summary'), body = document.querySelector('#fn-modal .fn-body, #fn-body') || document.querySelector('#fn-modal');
              const rows = [...sec.querySelectorAll('[data-dsx-act]')].map(c => c.getAttribute('data-dsx-act').split('#')[1]);
              const over = [...document.querySelectorAll('#fn-modal .dsx-wh, #fn-modal .dsx-act, #fn-modal .dsx-act > summary, #fn-modal .dsx-why p')].filter(r => r.scrollWidth > r.clientWidth + 1).length;
              const boxes = [...sec.querySelectorAll('input[data-dsx-act]')].map(c => Math.round(c.closest('label').getBoundingClientRect().height));
              return { open: sec.open, sumH: Math.round(sum.getBoundingClientRect().height), sumText: sum.textContent, rows: rows, over: over, minBox: Math.min.apply(null, boxes),
                notes: sec.querySelectorAll('[data-dsx-act-note]').length, notable: document.querySelectorAll('[data-dsx-notable]').length, notableText: document.querySelector('[data-dsx-notable]').textContent,
                notableIn: !!document.querySelector('[data-dsx-gid="4"] [data-dsx-notable]'), actInNotable: !!document.querySelector('[data-dsx-gid="4"] [data-dsx-act-list]'),
                noteTexts: [...sec.querySelectorAll('[data-dsx-act-note]')].map(n => n.textContent),
                modalOver: (() => { const m = document.querySelector('#fn-modal .fn-card, #fn-modal > div') || document.querySelector('#fn-modal'); return m.scrollWidth > m.clientWidth + 1; })() }; }""")
            assert info['open'] is False and info['sumH'] >= 44 and info['minBox'] >= 44
            assert re.search(r'\(6\)', info['sumText']) and info['over'] == 0 and info['notes'] == 6
            assert info['notable'] == 1 and info['notableIn'] and not info['actInNotable']                 # le type hors table : la ligne dyn.w.notable, aucune section
            on, typ, nota = ('Dynamic Spawn activé à l’application', 'Mi-24P ajouté à sa liste à l’application', 'ModHeli n’est pas un appareil d’origine du jeu : HQ ne peut ni activer le Dynamic Spawn pour lui ni l’ajouter à une liste.') if lang == 'fr' else \
                ('Dynamic Spawn enabled on Apply', 'Mi-24P added to its list on Apply', 'ModHeli is not a stock aircraft of the game: HQ can neither enable Dynamic Spawn for it nor add it to a list.')
            assert info['notableText'] == nota and sorted(info['noteTexts']) == sorted([typ] + [on] * 5), info['noteTexts']
            assert info['sumText'] == ('À activer (6)' if lang == 'fr' else 'To enable (6)')
            assert info['rows'][0].startswith('airports|') and info['rows'][-1] == 'airports|3'
            assert not info['modalOver']
            # un clic sur le résumé ouvre la section ; cocher une base la garde ouverte, Appliquer écrit, le compte rendu le dit
            hq.evaluate("document.querySelector('[data-dsx-act-list] summary').click()")
            attendre(hq, "document.querySelector('[data-dsx-act-list]').open === true", 'la section ouverte')
            hq.evaluate("document.querySelector('[data-dsx-act=\"%d#airports|2\"]').click()" % RED_MI24)
            attendre(hq, "document.querySelector('[data-dsx-act=\"%d#airports|2\"]').checked && document.querySelector('[data-dsx-act-list]').open" % RED_MI24, 'la base cochée, la section ouverte')
            hq.evaluate("document.getElementById('fn-go').click()")
            attendre(hq, "!!_PK_REPORT && !_PK_BUSY", 'Appliquer fini', delai=30000)
            rep = hq.evaluate("_PK_REPORT.lines.map(l => l.text())")
            word = 'Dynamic Spawn activé' if lang == 'fr' else 'Dynamic Spawn enabled'
            assert any(word in r for r in rep), rep
            assert any('1 base' in r for r in rep[:1]), rep
            wh = hq.evaluate("new TextDecoder().decode(_HQ_MIZ_CONTEXT.otherFilesMap['warehouses'])")
            i = wh.index('[2] = \n')
            blk = wh[i:wh.index('}, -- end of [2]', i)]
            assert '["dynamicSpawn"] = true,' in blk and expected_aircrafts(3, {'Mi-24P': RED_MI24}) in blk
            # rouvert par HQ : le lien se lit (premier paquet)
            hq.evaluate("document.querySelector('[data-pk-export=\"%d\"]').click()" % RED_MI24)       # Appliquer a vidé la sélection
            attendre(hq, "_PK_EXPORT_SEL.has(%d) && !document.getElementById('pk-dyn-btn').disabled" % RED_MI24, 'le groupe coché de nouveau')
            hq.evaluate("document.getElementById('pk-dyn-btn').click()")
            attendre(hq, "!!document.querySelector('#fn-modal [data-dsx-gid]')", 'la fenêtre rouverte')
            card = hq.evaluate("document.querySelector('#fn-modal [data-dsx-gid=\"%d\"]').innerHTML" % RED_MI24)
            assert 'data-dsx-link="%d#airports|2"' % RED_MI24 in card and 'data-dsx-act="%d#airports|2"' % RED_MI24 not in card
        finally:
            br.close()


# ---------- la pastille de coalition ----------
@needs_pw
@pytest.mark.parametrize('lang,pill,option', [('fr', 'Bleu', 'Bleue (OTAN)'), ('en', 'Blue', 'Blue (NATO)')])
def test_the_coalition_tag_is_translated_and_the_side_stays_raw(tmp_path, lang, pill, option):
    from playwright.sync_api import sync_playwright
    from banc_attente import attendre
    with sync_playwright() as p:
        br, pg, hq = open_hq(p, tmp_path, 1280, 800, lang)
        try:
            card = '.snap-flight[data-gid="%d"]' % BLUE_UH
            tags = hq.evaluate("(s) => [...document.querySelectorAll(s + ' .snap-flight-header > .snap-flight-tag')].map(e => e.textContent)", card)
            assert pill in tags and 'blue' not in tags, tags
            assert hq.evaluate("(s) => document.querySelector(s).getAttribute('data-side')", card) == 'blue'
            assert hq.evaluate("document.querySelector('#pk-f-side option[value=blue]').textContent") == option
            hq.evaluate("() => { const s = document.getElementById('pk-f-side'); s.value = 'blue'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
            attendre(hq, """(g) => { const all = [...document.querySelectorAll('.snap-flight[data-gid]')], seen = all.filter(e => e.getClientRects().length);
              return all.length > 1 && seen.length === 1 && seen[0].getAttribute('data-gid') === g; }""", 'le filtre bleu ne garde que le groupe bleu', arg=str(BLUE_UH))
        finally:
            br.close()
