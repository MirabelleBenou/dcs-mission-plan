"""Lot import-source : la fenêtre d'import commune montre toujours ses trois sources (un segmenté, une ligne d'état), lit les groupes d'une sauvegarde du travail, et le Flight Configurator n'a plus
« Importer une configuration… » (la base de départ et les places d'un paquet passent par la fenêtre commune).
Une partie node (workPart, le bloc de lecture d'une sauvegarde) et une partie navigateur (un seul lancement de chromium, deux fenêtres : 1 280 × 900 et 390 × 844 au doigt), sur le shell construit, sans réseau.
Des règles, pas des faits du lot : toutes les données sont fabriquées ici ; seul le travail d'exemple (samples/example_work_fr.json) fournit une route et un emport réels."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from work_part_block import build_block as work_part_block  # noqa: E402

NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
DIST = {k: (ROOT / 'dist' / ('dcs_%s.html' % k)).read_text(encoding='utf-8') for k in ('route_planner', 'datacard_generator', 'flight_configurator')}


# ---------------------------------------------------------------------------------------------------------------------------
# 1. Node : workPart (le bloc de lecture d'une sauvegarde), identique dans les trois outils qui le portent
def node(script):
    r = subprocess.run([NODE, '-e', work_part_block() + '\n' + script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_work_part_reads_a_key_and_never_throws():
    out = node("""
      const w = (keys) => ({ format: 'dcs-mission-plan-work-v1', keys: keys });
      const r = {};
      r.read = workPart(w({ flight_set_v1: JSON.stringify({ flights: [1] }) }), 'flight_set_v1');
      r.absent = workPart(w({ other: '{}' }), 'flight_set_v1');
      r.unreadable = workPart(w({ flight_set_v1: '{pas du json' }), 'flight_set_v1');
      r.notText = workPart(w({ flight_set_v1: { flights: [] } }), 'flight_set_v1');
      r.oldName = workPart(w({ khr26_briefing_state_v2: JSON.stringify({ phases: ['ancien'] }) }), 'briefing_state_v2');
      r.newWins = workPart(w({ briefing_state_v2: JSON.stringify({ phases: ['neuf'] }), khr26_briefing_state_v2: JSON.stringify({ phases: ['ancien'] }) }), 'briefing_state_v2');
      r.oldOnlyForBriefing = workPart(w({ khr26_briefing_state_v2: '{}' }), 'flight_set_v1');
      r.notWork = [workPart(null, 'k'), workPart([], 'k'), workPart({ format: 'autre', keys: {} }, 'k'), workPart({ format: 'dcs-mission-plan-work-v1' }, 'k'), workPart({ format: 'dcs-mission-plan-work-v1', keys: [] }, 'k')];
      r.proto = workPart(w({}), '__proto__') === null && workPart(w({}), 'constructor') === null;
      r.is = [workIs(w({})), workIs(null), workIs({ format: 'dcs-mission-plan-work-v1', keys: null })];
      console.log(JSON.stringify(r));
    """)
    assert out['read'] == {'flights': [1]}
    assert out['absent'] is None and out['unreadable'] is None and out['notText'] is None
    assert out['oldName'] == {'phases': ['ancien']} and out['newWins'] == {'phases': ['neuf']}
    assert out['oldOnlyForBriefing'] is None
    assert out['notWork'] == [None] * 5 and out['proto'] is True and out['is'] == [True, False, False]


@needs_node
def test_work_part_block_is_the_same_in_the_three_tools_and_writes_nothing():
    blk = work_part_block()
    for k, html in DIST.items():
        assert blk in html, k
    assert 'localStorage' not in blk and 'document.' not in blk and 'gsLs' not in blk and 'JSON.stringify' not in blk


# ---------------------------------------------------------------------------------------------------------------------------
# Des données fabriquées : une sauvegarde du travail dont la fiche porte quelques groupes
EX = json.loads((ROOT / 'samples' / 'example_work_fr.json').read_text(encoding='utf-8'))
CAESAR = json.loads(EX['keys']['flight_set_v1'])['flights'][0]
PTS = CAESAR['route']['points']
PEMPORT = copy.deepcopy(CAESAR['units'][0]['loadout'])


def points(n):
    return {k: copy.deepcopy(PTS[k]) for k in list(PTS)[:n]}


def emport(cle='m:preset-absent'):
    lo = copy.deepcopy(PEMPORT)
    lo.update({'key': cle, 'label': 'Mon emport', 'fuel': '1500'})
    return lo


def unite(n, **kw):
    u = {'type': 'Mi-24P', 'name': '', 'callsign': 'HAMMER 1-%d' % n, 'onboard': '1%d' % n, 'livery': 'Vert', 'radios': {}, 'loadout': emport(), 'folded': False}
    u.update(kw)
    return u


HAMMER = {
    'fcId': 'fhammer', 'name': 'HAMMER', 'coalition': 'red', 'routeLink': {'rid': 'r1', 'name': 'HAMMER'},
    'route': {'points': points(3), 'missionDate': '2026-12-01'},
    'base': 1, 'baseTh': 'Syria', 'start': 'parking',
    'radioPrint': {'Mi-24P|1|1': {'on': True, 'label': 'FLIGHT', 'mod': 'AM'}},
    'kneeboard': ['page'],
    'units': [
        unite(1, radios={'1': {'1': '130.000', '3': '131.500', '99': '1.0'}, '2': {'1': '30.500', '2': '30,250', '3': 'abc', '4': '', '5': '12.3.4', '6': '1e3'}, '9': {'1': '1.0'}, 'x': {'1': '2.0'}}, stand=2, props={'ZZ': 1}),
        unite(2, radios={'1': {'1': '130.000', '2': 'abc'}}, stand=3)],
}
ANVIL = {'fcId': 'fanvil', 'name': 'ANVIL', 'coalition': 'blue', 'route': {'points': points(2)}, 'units': [unite(1, type='TypeInconnuDeMod')]}
VIDE = {'fcId': 'fvide', 'name': 'VIDE', 'coalition': 'red', 'route': {'points': points(2)}, 'units': []}
CAESAR_AUTRE = copy.deepcopy(CAESAR)
CAESAR_AUTRE['units'][0]['radios'] = {'1': {'1': '999.000'}}


def travail(groupes, theatre='Syria'):
    """Une sauvegarde du travail ; ses autres clés portent des valeurs repérables : un import de groupes n'en prend aucune."""
    keys = {'route_set_v1': json.dumps({'sentinelle': 'travail'}), 'datacard_state_v1': json.dumps({'cards': [{'sentinelle': 'travail'}]}),
            'briefing_state_v2': json.dumps({'meta': {}, 'phases': [{'title': 'sentinelle'}]}), 'mp_theatre_v1': json.dumps('Caucasus')}
    if groupes is not None:
        keys['flight_set_v1'] = json.dumps({'format': 'dcs-flight-set-v1', 'theatre': theatre, 'flights': groupes})
    return {'format': 'dcs-mission-plan-work-v1', 'createdAt': '2026-12-21T00:00:00Z', 'version': 1, 'theatre': theatre, 'keys': keys}


def ecrire(dossier, nom, o):
    f = Path(dossier) / nom
    f.write_text(json.dumps(o), encoding='utf-8')
    return str(f)


def paquet_avec_base(dossier):
    """Un paquet de vol (v2) : un groupe, sa route, une base de départ de Syrie (airdromeId 1) et deux places."""
    pts = points(3)
    pk = {'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-21T00:00:00Z', 'createdBy': 'essai', 'theatre': 'Syria', 'flights': [{
        'groupName': 'PAQ', 'coalition': 'red', 'groupFrequency': None, 'route': {'points': pts},
        'departure': {'start': 'parking', 'airdromeId': 1, 'airdrome': 'Abu al-Duhur', 'x': 0, 'y': 0, 'stands': []},
        'units': [{'name': 'PAQ-1', 'type': 'Mi-24P', 'callsign': 'PAQ 1-1', 'liveryId': None, 'radios': [], 'payload': {}, 'stand': {'parking': 2}},
                  {'name': 'PAQ-2', 'type': 'Mi-24P', 'callsign': 'PAQ 1-2', 'liveryId': None, 'radios': [], 'payload': {}, 'stand': {'parking': 3}}]}]}
    return ecrire(dossier, 'paquet.json', pk)


HQ = {'schema': 'dcs-mission-snapshot-v2', 'sourceMission': {'theatre': 'Syria', 'filename': 'ESSAI_HQ.miz'},
      'flights': [{'groupName': 'HQ%d' % i, 'coalition': 'red', 'route': {'points': points(2)}, 'units': [{'type': 'Mi-24P', 'name': 'HQ%d-1' % i}]} for i in range(1, 5)]}


# ---------------------------------------------------------------------------------------------------------------------------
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


def ouvrir(br, outil, w=1280, h=900, travail=False, hq=False, touch=False, avant=None):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    c = br.new_context(viewport={'width': w, 'height': h}, locale='fr-FR', **kw)
    CONTEXTS.append(c)
    c.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();")
    c.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(SHELL)
    attendre_shell(pg, 60000)
    if travail:
        exemple(pg, 'fl')
    if hq:
        pg.evaluate("(o) => localStorage.setItem('mission_snapshot_v1', JSON.stringify(o))", HQ)
    if avant:
        avant(pg)       # ce que le stockage porte quand l'outil s'ouvre
    pg.evaluate('(t) => openModule(t)', outil)
    fr = attendre_rp(pg) if outil == 'rp' else attendre_outil(pg, outil)
    pg.errs = errs
    return pg, fr


def ouvrir_fenetre(fr):
    """La fenêtre d'import du Flight Configurator, ouverte par son bouton (la boîte « Importer » dépliée d'abord)."""
    fr.evaluate("() => { document.getElementById('fc-imp').open = true; }")
    fr.click('#fc-imp-groups')
    attendre(fr, "!document.getElementById('imp-modal').hidden", 'la fenêtre d\'import ouverte')


def donner(fr, chemin):
    fr.set_input_files('#imp-file-in', chemin)


def stable(o):
    return json.dumps(o, sort_keys=True)


LOCAL = "(k) => localStorage.getItem(k)"
FICHE = "() => JSON.parse(localStorage.getItem('flight_set_v1'))"


def sources(fr):
    return fr.evaluate("""() => [...document.querySelectorAll('#imp-body .ui-seg button.ui-seg-btn[data-imp-src]')].map(b => ({
      src: b.dataset.impSrc, texte: b.textContent.trim(), presse: b.getAttribute('aria-pressed'), off: b.disabled, titre: b.title, h: b.getBoundingClientRect().height, vu: b.getClientRects().length > 0 }))""")


# ---------------------------------------------------------------------------------------------------------------------------
# 2. Les trois sources toujours visibles
@needs_pw
def test_the_three_sources_are_always_shown(browser, tmp_path):
    pg, fr = ouvrir(browser, 'fc', hq=True)
    ouvrir_fenetre(fr)
    s = sources(fr)
    assert [x['src'] for x in s] == ['hq', 'bg', 'file'] and [x['texte'] for x in s] == ['Mission de HQ', 'Briefing en cours', 'Fichier'], s
    assert [x['presse'] for x in s] == ['true', 'false', 'false'] and all(x['vu'] for x in s), s
    assert s[1]['off'] is True and 'Aucun briefing en cours' in s[1]['titre'] and s[0]['off'] is False and s[2]['off'] is False, s
    grp = fr.evaluate("() => { const g = document.querySelector('#imp-body .ui-seg'); return [g.getAttribute('role'), g.getAttribute('aria-label'), document.querySelector('#imp-body .imp-srcs h3').textContent]; }")
    assert grp == ['group', 'Source', 'Source'], grp
    assert fr.evaluate("() => document.querySelector('#imp-body .imp-sline').textContent.trim()") == 'ESSAI_HQ.miz · théâtre Syria'
    assert fr.evaluate("() => document.querySelector('#imp-body .imp-sline').getBoundingClientRect().height") >= 44
    assert fr.evaluate("() => !document.querySelector('input[name=imp-src], .imp-srcline, .imp-link, [data-act=imp-change-src]')")
    # un clic sur « Fichier » : pressé, le focus reste sur le bouton, la liste dit de choisir un fichier
    fr.click('[data-imp-src="file"]')
    attendre(fr, "document.querySelector('[data-imp-src=\"file\"]').getAttribute('aria-pressed') === 'true'", '« Fichier » pressé')
    assert fr.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-imp-src')") == 'file'
    assert [x['presse'] for x in sources(fr)] == ['false', 'false', 'true']
    assert fr.evaluate("() => document.querySelector('#imp-body .imp-fls').textContent.trim()").endswith('Choisissez un fichier.')
    ligne = fr.evaluate("() => [document.querySelector('#imp-body .imp-sline .imp-filebtn').textContent.trim(), document.querySelector('#imp-body .imp-sline .imp-filename').textContent.trim()]")
    assert ligne == ['Choisir un fichier…', 'Paquet de vol (.json, .zip) ou sauvegarde du travail (.json).'], ligne
    # un fichier lu : le bouton devient « Choisir un autre fichier… », la ligne dit le nom et le théâtre
    donner(fr, ecrire(tmp_path, 'travail.json', travail([copy.deepcopy(HAMMER)])))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'le fichier lu, une ligne')
    ligne = fr.evaluate("() => [document.querySelector('#imp-body .imp-sline .imp-filebtn').textContent.trim(), document.querySelector('#imp-body .imp-sline .imp-filename').textContent.trim()]")
    assert ligne == ['Choisir un autre fichier…', 'travail.json · théâtre Syria'], ligne
    # on revient à HQ puis au fichier : les deux sources gardent ce qu'elles ont lu
    fr.click('[data-imp-src="hq"]')
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 4", 'les quatre groupes de HQ')
    assert fr.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-imp-src')") == 'hq'
    fr.click('[data-imp-src="file"]')
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'le fichier de nouveau')
    # sans rien dans HQ : sa source est grisée, avec son info-bulle, et la fenêtre s'ouvre sans source
    pg2, fr2 = ouvrir(browser, 'fc')
    ouvrir_fenetre(fr2)
    s2 = sources(fr2)
    assert [x['presse'] for x in s2] == ['false', 'false', 'false'] and s2[0]['off'] and s2[1]['off'] and 'Aucune mission dans HQ' in s2[0]['titre'], s2
    assert fr2.evaluate("() => document.querySelector('#imp-body .imp-fls').textContent.trim()").endswith('Choisissez une source.')
    assert pg.errs == [] and pg2.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# 3. Une sauvegarde donnée à un FC qui a déjà un groupe : ses groupes sont listés, un seul coché entre, rien d'autre n'est pris
@needs_pw
def test_a_work_file_brings_only_the_checked_group_and_nothing_else(browser, tmp_path):
    pg, fr = ouvrir(browser, 'fc', travail=True)
    avant_fiche = fr.evaluate(FICHE)
    assert [f['name'] for f in avant_fiche['flights']] == ['CAESAR']
    avant = {k: fr.evaluate(LOCAL, k) for k in ('route_set_v1', 'datacard_state_v1', 'briefing_state_v2', 'mp_theatre_v1', 'route_state_v1', 'route_layers_v1')}
    ouvrir_fenetre(fr)
    donner(fr, ecrire(tmp_path, 'travail.json', travail([copy.deepcopy(CAESAR_AUTRE), copy.deepcopy(HAMMER), copy.deepcopy(ANVIL), copy.deepcopy(VIDE)])))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 4", 'les quatre groupes de la sauvegarde')
    lignes = fr.evaluate("""() => [...document.querySelectorAll('#imp-list .imp-flight')].map(l => ({ nom: l.querySelector('.imp-nm').textContent, etat: l.querySelector('.imp-n').textContent,
      coche: l.querySelector('[data-imp-flight]').checked, parts: [...l.querySelectorAll('[data-imp-part]')].map(p => [p.dataset.impPart, p.checked, p.disabled]) }))""")
    assert [l['nom'] for l in lignes] == ['CAESAR', 'HAMMER', 'ANVIL', 'VIDE'] and all(l['coche'] for l in lignes), lignes
    assert lignes[0]['etat'].startswith('complète le groupe du module') and lignes[1]['etat'] == 'nouveau groupe · 2 unité(s)', lignes
    assert all(p[1] and not p[2] for p in lignes[1]['parts']) and len(lignes[1]['parts']) == 4, lignes[1]      # les quatre cases offertes, cochées
    assert [(p[0], p[1]) for p in lignes[2]['parts'] if not p[2]] == [('route', True)] and 'appareil non géré' in lignes[2]['etat'], lignes[2]       # un type que la suite ne gère pas : sa route seule
    assert [(p[0], p[1]) for p in lignes[3]['parts'] if not p[2]] == [('route', True)], lignes[3]       # un groupe sans unité : sa route seule
    assert fr.evaluate("() => document.getElementById('imp-count').textContent") == '4 / 4 groupes affichés'
    # un seul coché : HAMMER
    fr.click('[data-act="imp-uncheck-all"]')
    fr.evaluate("() => { const l = [...document.querySelectorAll('#imp-list .imp-flight')][1]; l.querySelector('[data-imp-flight]').click(); }")
    attendre(fr, "!document.getElementById('imp-go').disabled && document.querySelectorAll('#imp-list [data-imp-flight]:checked').length === 1", 'HAMMER seul coché')
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden && S.flights.some(f => f.name === 'HAMMER')", 'HAMMER ajouté, la fenêtre fermée', lu='S.flights.map(f => f.name)', delai=15000)
    attendre(fr, "localStorage.getItem('flight_set_v1').indexOf('HAMMER') >= 0", 'HAMMER dans la fiche')
    h = fr.evaluate("""() => { const f = S.flights.find(x => x.name === 'HAMMER'); return { f: JSON.parse(JSON.stringify(f)), n: S.flights.length, th: S.theatre }; }""")['f']
    fiche = fr.evaluate(FICHE)
    assert [f['name'] for f in fiche['flights']] == ['CAESAR', 'HAMMER'], fiche
    # radios : les postes et les canaux que le type connaît, des fréquences seulement (la virgule décimale s'écrit en point), rien d'autre
    assert h['units'][0]['radios'] == {'1': {'1': '130.000', '3': '131.500'}, '2': {'1': '30.500', '2': '30.250'}} and h['units'][1]['radios'] == {'1': {'1': '130.000'}}, h['units']
    # emport : relu à l'identique au FC (le preset 'm:preset-absent' n'existe pas : l'emport garde son contenu), livrée, options d'équipement, identité de l'unité neuve
    lo, src = h['units'][0]['loadout'], emport()
    assert lo['pylons'] == src['pylons'] and lo['fuel'] == '1500' and lo['key'] == 'm:preset-absent' and lo['label'] == 'Mon emport', lo
    assert all(u['livery'] == 'Vert' for u in h['units']) and h['units'][0]['props'].get('ZZ') == 1
    assert [u['callsign'] for u in h['units']] == ['HAMMER 1-1', 'HAMMER 1-2'] and [u['onboard'] for u in h['units']] == ['11', '12']
    # route sans son lien, avec sa date ; la base, le départ et les places de la fiche ; les canaux à imprimer ; jamais le kneeboard
    assert len(h['route']['points']) == 3 and h['route']['missionDate'] == '2026-12-01' and 'routeLink' not in h, h['route']
    assert (h['base'], h['baseTh'], h['start']) == (1, 'Syria', 'parking') and [u['stand'] for u in h['units']] == [2, 3], h
    assert h['radioPrint'] == {'Mi-24P|1|1': {'on': True, 'label': 'FLIGHT', 'mod': 'AM'}} and 'kneeboard' not in h
    f1 = [f for f in fiche['flights'] if f['name'] == 'HAMMER'][0]
    assert 'routeLink' not in f1 and f1['route']['missionDate'] == '2026-12-01'
    # le groupe d'avant est intact (CAESAR de la sauvegarde, coché pas, n'a rien changé), les autres clés n'ont rien pris
    assert stable(fiche['flights'][0]) == stable(avant_fiche['flights'][0])
    assert not any(f['name'] in ('ANVIL', 'VIDE') for f in fiche['flights'])
    apres = {k: fr.evaluate(LOCAL, k) for k in avant}
    assert apres == avant, {k: (avant[k], apres[k]) for k in avant if avant[k] != apres[k]}
    assert 'sentinelle' not in json.dumps(apres)
    assert pg.errs == []
    # un groupe de même nom et de même camp est complété : ses radios sont remplacées poste par poste, ses autres données restent
    ouvrir_fenetre(fr)
    donner(fr, ecrire(tmp_path, 'travail2.json', travail([copy.deepcopy(CAESAR_AUTRE)])))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'la sauvegarde relue')
    fr.evaluate("() => { document.querySelector('#imp-list [data-imp-part=\"loadout\"]').click(); document.querySelector('#imp-list [data-imp-part=\"route\"]').click(); }")
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden && S.flights[0].units[0].radios['1']['1'] === '999.000'", 'CAESAR complété', lu='S.flights[0].units[0].radios', delai=15000)
    c = fr.evaluate("() => JSON.parse(JSON.stringify(S.flights[0]))")
    assert c['units'][0]['radios']['1'] == {'1': '999.000'} and c['units'][0]['radios']['2'] == {'1': '21.500'}, c['units'][0]['radios']      # le poste 1 est remplacé, le poste 2 reste
    assert c['units'][0]['loadout']['pylons'] == avant_fiche['flights'][0]['units'][0]['loadout']['pylons'] and len(c['units']) == 2
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# 4. Une sauvegarde sans groupe, un autre format, un ancien briefing
@needs_pw
def test_a_work_file_without_a_group_is_refused_and_nothing_changes(browser, tmp_path):
    pg, fr = ouvrir(browser, 'fc', travail=True)
    avant = fr.evaluate("() => Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)])")
    ouvrir_fenetre(fr)
    for nom, o in (('vide.json', travail([])), ('sans_cle.json', travail(None))):
        donner(fr, ecrire(tmp_path, nom, o))
        attendre(fr, "!!document.querySelector('#imp-body .imp-warn')", 'le refus dit sous la ligne d\'état')
        assert fr.evaluate("() => document.querySelector('#imp-body .imp-warn').textContent") == '⚠ Aucun groupe dans cette sauvegarde.'
        assert fr.evaluate("() => document.getElementById('imp-go').disabled") is True and fr.evaluate("() => !document.getElementById('imp-modal').hidden")
        fr.evaluate("() => { document.querySelector('#imp-body .imp-warn').remove(); }")       # le refus suivant se reconnaît à son apparition
    donner(fr, ecrire(tmp_path, 'autre.json', {'format': 'dcs-autre-v9', 'keys': {}}))
    attendre(fr, "!!document.querySelector('#imp-body .imp-warn')", 'le refus d\'un autre format')
    msg = fr.evaluate("() => document.querySelector('#imp-body .imp-warn').textContent")
    assert 'dcs-autre-v9' in msg and 'paquet de vol, sauvegarde du travail' in msg and 'briefing' not in msg, msg
    fr.click('#imp-cancel')
    assert fr.evaluate("() => Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)])") == avant
    # un ancien fichier de briefing est encore lu, sans qu'aucun texte n'en parle : la coalition des groupes se choisit sous la ligne d'état
    ouvrir_fenetre(fr)
    brief = {'meta': {'format': 'simple'}, 'phases': [{'title': 'M1', 'subgroup': 'OLD', 'aircraft': 'Mi-24P', 'count': 2}]}
    donner(fr, ecrire(tmp_path, 'ancien.json', brief))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'l\'ancien briefing lu')
    assert fr.evaluate("() => !!document.querySelector('#imp-body .imp-sline #imp-bg-side')")
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# 5. Un paquet : sa base de départ, son départ et ses places suivent sa route, par la fenêtre commune
@needs_pw
def test_a_package_brings_its_base_and_parking_spots_with_its_route(browser, tmp_path):
    chemin = paquet_avec_base(tmp_path)
    pg, fr = ouvrir(browser, 'fc')
    ouvrir_fenetre(fr)
    donner(fr, chemin)
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'le paquet lu')
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden && S.flights.some(f => f.name === 'PAQ')", 'PAQ importé', lu='S.flights.map(f => f.name)', delai=15000)
    attendre(fr, "S.flights[0].base === 1", 'la base reprise', lu='S.flights.map(f => [f.base, f.start])')
    g = fr.evaluate("() => JSON.parse(JSON.stringify(S.flights.find(f => f.name === 'PAQ')))")
    assert (g['base'], g['baseTh'], g['start']) == (1, 'Syria', 'parking') and [u['stand'] for u in g['units']] == [2, 3], g
    attendre(fr, "(JSON.parse(localStorage.getItem('flight_set_v1')).flights.find(f => f.name === 'PAQ') || {}).base === 1", 'la base dans la fiche')
    # sans la case Route : ni route, ni base, ni places
    pg2, fr2 = ouvrir(browser, 'fc')
    ouvrir_fenetre(fr2)
    donner(fr2, chemin)
    attendre(fr2, "document.querySelectorAll('#imp-list .imp-flight').length === 1", 'le paquet lu')
    fr2.evaluate("() => document.querySelector('#imp-list [data-imp-part=\"route\"]').click()")
    fr2.click('#imp-go')
    attendre(fr2, "document.getElementById('imp-modal').hidden && S.flights.some(f => f.name === 'PAQ')", 'PAQ importé sans route', lu='S.flights.map(f => f.name)', delai=15000)
    g2 = fr2.evaluate("() => JSON.parse(JSON.stringify(S.flights.find(f => f.name === 'PAQ')))")
    assert g2['route'] is None and g2['base'] is None and g2['start'] == 'air' and [u['stand'] for u in g2['units']] == [None, None], g2
    assert pg.errs == [] and pg2.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# 6. La même sauvegarde par la fenêtre du Route Planner : le groupe entre, sa route aussi
@needs_pw
def test_the_same_work_file_by_the_route_planner_window(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    fr.click('#imp-route-multi')
    attendre(fr, "!document.getElementById('imp-modal').hidden", 'la fenêtre d\'import ouverte')
    assert [x['src'] for x in sources(fr)] == ['hq', 'bg', 'file']
    fr.click('[data-imp-src="file"]')
    donner(fr, ecrire(tmp_path, 'travail.json', travail([copy.deepcopy(HAMMER)])))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1 && !document.getElementById('imp-go').disabled", 'la sauvegarde lue, « Importer » actif', delai=15000)
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée')
    attendre(fr, "(() => { try { const f = JSON.parse(localStorage.getItem('flight_set_v1')).flights; return f.length === 1 && f[0].name === 'HAMMER'; } catch (e) { return false; } })()", 'HAMMER dans la fiche', delai=15000)
    f = fr.evaluate(FICHE)
    h = f['flights'][0]
    assert f['theatre'] == 'Syria' and len(h['route']['points']) == 3 and h['route']['missionDate'] == '2026-12-01', h
    assert h.get('routeLink', {}).get('rid') != 'r1', h.get('routeLink')       # le lien de la sauvegarde ne suit pas ; le Route Planner reprend la route et lui pose le sien
    assert h['units'][0]['radios'] == {'1': {'1': '130.000', '3': '131.500'}, '2': {'1': '30.500', '2': '30.250'}} and h['units'][0]['livery'] == 'Vert' and h['units'][0]['loadout']['pylons'] == emport()['pylons'], h['units'][0]
    assert fr.evaluate(LOCAL, 'route_set_v1') is None or 'sentinelle' not in fr.evaluate(LOCAL, 'route_set_v1')
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# 7. Au doigt, 390 × 844 : aucun débordement, des boutons de 44 px, une liste d'au moins 90 px ; puis les paliers de la suite
DEBORD = """() => {
  const p = document.querySelector('#imp-modal .imp-panel'), b = document.getElementById('imp-body'), q = p.getBoundingClientRect(), out = [];
  if (q.left < -1 || q.right > innerWidth + 1) out.push('panneau hors écran ' + Math.round(q.left) + '..' + Math.round(q.right) + ' / ' + innerWidth);
  if (b.scrollWidth > b.clientWidth + 1) out.push('corps : ' + b.scrollWidth + ' > ' + b.clientWidth);
  [...b.querySelectorAll('*')].forEach(e => { const r = e.getBoundingClientRect(); if (r.width && (r.right > q.right + 1 || r.left < q.left - 1)) out.push((e.className || e.tagName) + ' ' + Math.round(r.left) + '..' + Math.round(r.right)); });
  return out.slice(0, 5);
}"""


@needs_pw
def test_phone_window_has_no_overflow_and_keeps_its_list(browser):
    pg, fr = ouvrir(browser, 'fc', w=390, h=844, hq=True, touch=True)
    ouvrir_fenetre(fr)
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 4", 'les groupes de HQ')
    s = sources(fr)
    assert all(x['h'] >= 44 for x in s), s
    assert fr.evaluate("() => document.querySelector('#imp-body .imp-sline').getBoundingClientRect().height") >= 44
    assert fr.evaluate("() => document.getElementById('imp-list').getBoundingClientRect().height") >= 90
    assert fr.evaluate(DEBORD) == []
    # chaque source, au même format : le fichier sans fichier, le fichier lu
    for src in ('file', 'hq'):
        fr.evaluate("(s) => document.querySelector('[data-imp-src=\"' + s + '\"]').click()", src)
        attendre(fr, "document.querySelector('[data-imp-src=\"" + src + "\"]').getAttribute('aria-pressed') === 'true'", 'source pressée')
        assert fr.evaluate(DEBORD) == [] and all(x['h'] >= 44 for x in sources(fr)), src
    # les paliers de la suite : la fenêtre ne déborde à aucun
    for w in (1280, 1100, 1000, 999, 820, 761, 760, 390, 360):
        pg.set_viewport_size({'width': w, 'height': 844})
        attendre(fr, "innerWidth === " + str(w), 'la fenêtre à ' + str(w), lu='innerWidth')
        assert fr.evaluate(DEBORD) == [], (w, fr.evaluate(DEBORD))
        assert fr.evaluate("() => document.getElementById('imp-list').getBoundingClientRect().height") >= 90, w
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# Addendum 1 : le départ sur un groupe qui existe déjà, un groupe sans nom, des canaux qui ne sont pas des fréquences
def paquet_depart(dossier, nom, groupe, coalition, depart, stands):
    """Un paquet (v2) d'un groupe de deux unités de Syrie ; depart : le dict de son départ (ou None) ; stands : la place de chaque unité (ou None)."""
    vol = {'groupName': groupe, 'coalition': coalition, 'groupFrequency': None, 'route': {'points': points(3)},
           'units': [{'name': '%s-%d' % (groupe, i + 1), 'type': 'Mi-24P', 'callsign': '%s 1-%d' % (groupe, i + 1), 'liveryId': None, 'radios': [], 'payload': {},
                      'stand': None if st is None else {'parking': st}} for i, st in enumerate(stands)]}
    if depart is not None:
        vol['departure'] = depart
    pk = {'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-21T00:00:00Z', 'createdBy': 'essai', 'theatre': 'Syria', 'flights': [vol]}
    return ecrire(dossier, nom, pk)


def importer(fr, chemin):
    ouvrir_fenetre(fr)
    donner(fr, chemin)
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length >= 1 && !document.getElementById('imp-go').disabled", 'le fichier lu, « Importer » actif', delai=15000)
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée', delai=15000)


CAMP = "(c) => S.flights.filter(f => f.name === 'CAESAR' && f.coalition === c).map(g => [g.base, g.baseTh, g.start, g.units.map(u => u.stand)])"
NOMS = "() => S.flights.map(f => [f.name, f.coalition, f.base, f.start])"


@needs_pw
def test_a_package_departure_on_an_existing_group(browser, tmp_path):
    # CAESAR (rouge) part de la base 1, places 4 et 5 : écrit dans la fiche avant que le Flight Configurator s'ouvre dessus
    pg, fr = ouvrir(browser, 'fc', travail=True, avant=lambda p: p.evaluate("""() => { const o = JSON.parse(localStorage.getItem('flight_set_v1')), f = o.flights[0];
      f.base = 1; f.baseTh = 'Syria'; f.start = 'parking'; f.units[0].stand = 4; f.units[1].stand = 5; localStorage.setItem('flight_set_v1', JSON.stringify(o)); }"""))
    assert fr.evaluate(CAMP, 'red') == [[1, 'Syria', 'parking', [4, 5]]]
    # une autre base : toutes les places d'avant partent, celles du paquet se posent (la seconde unité n'en a pas)
    importer(fr, paquet_depart(tmp_path, 'a.json', 'CAESAR', 'red', {'start': 'parking', 'airdromeId': 2}, [6, None]))
    attendre(fr, "S.flights.find(f => f.name === 'CAESAR').base === 2", 'la base du paquet', lu=NOMS)
    assert fr.evaluate(CAMP, 'red') == [[2, 'Syria', 'parking', [6, None]]]
    # la même base : le départ du paquet se pose, la place non donnée garde celle du groupe
    importer(fr, paquet_depart(tmp_path, 'a2.json', 'CAESAR', 'red', {'start': 'parkingHot', 'airdromeId': 2}, [None, 7]))
    attendre(fr, "S.flights.find(f => f.name === 'CAESAR').start === 'parkingHot'", 'le départ à chaud', lu=NOMS)
    assert fr.evaluate(CAMP, 'red') == [[2, 'Syria', 'parkingHot', [6, 7]]]
    # « en vol » ou sans départ : le groupe garde le sien
    importer(fr, paquet_depart(tmp_path, 'air.json', 'CAESAR', 'red', {'start': 'air', 'airdromeId': None}, [None, None]))
    importer(fr, paquet_depart(tmp_path, 'sans.json', 'CAESAR', 'red', None, [None, None]))
    assert fr.evaluate(CAMP, 'red') == [[2, 'Syria', 'parkingHot', [6, 7]]]
    # le même nom, l'autre camp : un groupe neuf qui prend le départ du paquet ; le groupe rouge ne bouge pas
    importer(fr, paquet_depart(tmp_path, 'bleu.json', 'CAESAR', 'blue', {'start': 'parking', 'airdromeId': 1}, [2, 3]))
    attendre(fr, "S.flights.filter(f => f.name === 'CAESAR').length === 2", 'le groupe bleu créé', lu=NOMS)
    attendre(fr, "S.flights.find(f => f.name === 'CAESAR' && f.coalition === 'blue').base === 1", 'le départ du groupe bleu', lu=NOMS)
    assert fr.evaluate(CAMP, 'blue') == [[1, 'Syria', 'parking', [2, 3]]] and fr.evaluate(CAMP, 'red') == [[2, 'Syria', 'parkingHot', [6, 7]]]
    # au sol : sans base ni places, et toujours au sol quand la fiche est relue
    importer(fr, paquet_depart(tmp_path, 'sol.json', 'CAESAR', 'red', {'start': 'ground', 'airdromeId': None}, [None, None]))
    attendre(fr, "S.flights.find(f => f.name === 'CAESAR' && f.coalition === 'red').start === 'ground'", 'le groupe au sol', lu=NOMS)
    sol = [[None, '', 'ground', [None, None]]]
    assert fr.evaluate(CAMP, 'red') == sol
    attendre(fr, "(() => { const f = JSON.parse(localStorage.getItem('flight_set_v1')).flights.find(x => x.name === 'CAESAR' && x.coalition === 'red'); return f.start === 'ground' && f.base === null; })()", 'la fiche au sol')
    # la fiche relue par le module (ce que fait gsPull) : le groupe reste au sol
    fr.evaluate("() => { const g = gsRead(); restoreState({ theatre: g.theatre, flights: g.flights, sel: { f: 0, u: 0 } }); }")
    assert fr.evaluate(CAMP, 'red') == sol and fr.evaluate(CAMP, 'blue') == [[1, 'Syria', 'parking', [2, 3]]]
    assert pg.errs == []


@needs_pw
def test_a_work_file_departure_on_an_existing_group(browser, tmp_path):
    g0 = copy.deepcopy(CAESAR)
    g0.update(base=1, baseTh='Syria', start='parking')
    g0['units'][0]['stand'], g0['units'][1]['stand'] = 4, 5
    # le Route Planner : la fiche seule parle, le Flight Configurator n'est pas ouvert
    pg, fr = ouvrir(browser, 'rp', avant=lambda p: p.evaluate("(g) => localStorage.setItem('flight_set_v1', JSON.stringify({ format: 'dcs-flight-set-v1', theatre: 'Syria', flights: [g] }))", g0))
    n = [0]

    def lire():
        return fr.evaluate("""() => { const g = JSON.parse(localStorage.getItem('flight_set_v1')).flights.find(f => f.name === 'CAESAR'), v = x => (x === undefined ? null : x);
          return [v(g.base), v(g.baseTh), v(g.start), g.units.map(u => v(u.stand))]; }""")

    def importer_travail(source, attendu_start):
        fr.evaluate("() => { document.getElementById('imp-route').open = true; }")       # la boîte « Importer » se replie quand la section n'est plus vide
        fr.click('#imp-route-multi')
        attendre(fr, "!document.getElementById('imp-modal').hidden", 'la fenêtre ouverte')
        fr.click('[data-imp-src="file"]')
        n[0] += 1
        donner(fr, ecrire(tmp_path, 'w%d.json' % n[0], travail([source])))
        attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 1 && !document.getElementById('imp-go').disabled", 'la sauvegarde lue', delai=15000)
        fr.click('#imp-go')
        attendre(fr, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée', delai=15000)
        attendre(fr, "(() => { try { return JSON.parse(localStorage.getItem('flight_set_v1')).flights.find(f => f.name === 'CAESAR').start === " + json.dumps(attendu_start) + "; } catch (e) { return false; } })()",
                 'le départ écrit : ' + attendu_start, delai=15000)

    def source(**kw):
        g = {'name': 'CAESAR', 'coalition': 'red', 'route': {'points': points(3)}, 'units': [copy.deepcopy(CAESAR['units'][0]), copy.deepcopy(CAESAR['units'][1])]}
        stands = kw.pop('stands', None)
        g.update(kw)
        for u, st in zip(g['units'], stands or [None, None]):
            if st is not None:
                u['stand'] = st
        return g

    # 1. la source a une base : tout vient d'elle ; la base change, les places d'avant partent
    importer_travail(source(base=2, baseTh='Syria', start='parkingHot', stands=[6, None]), 'parkingHot')
    assert lire() == [2, 'Syria', 'parkingHot', [6, None]], lire()
    # une base sans théâtre lisible : baseTh vaut '' ; ce n'est pas la même base (le théâtre change) : les places d'avant partent aussi
    importer_travail(source(base=2, start='parking', stands=[7, None]), 'parking')
    assert lire() == [2, '', 'parking', [7, None]], lire()
    # 2. sans base, en vol : une cible qui a une base garde son départ
    importer_travail(source(start='air'), 'parking')
    assert lire() == [2, '', 'parking', [7, None]], lire()
    # 3. sans base, au sol : la cible perd sa base et ses places
    importer_travail(source(start='ground'), 'ground')
    assert lire() == [None, '', 'ground', [None, None]], lire()
    # une cible sans base prend le départ de la source (en vol)
    importer_travail(source(start='air'), 'air')
    assert lire() == [None, '', 'air', [None, None]], lire()
    assert pg.errs == []


@needs_pw
def test_unnamed_groups_of_a_work_file_are_always_created(browser, tmp_path):
    pg, fr = ouvrir(browser, 'fc', travail=True, avant=lambda p: p.evaluate("""() => { const o = JSON.parse(localStorage.getItem('flight_set_v1'));
      o.flights.push({ fcId: 'fsansnom', name: '', coalition: 'red', route: null, units: [{ type: 'Mi-24P', name: '', callsign: '', onboard: '', livery: '', radios: { '1': { '1': '111.000' } }, loadout: null, folded: false }] });
      localStorage.setItem('flight_set_v1', JSON.stringify(o)); }"""))
    assert fr.evaluate("() => S.flights.filter(f => f.name === '').length") == 1

    def sans(nom):
        return {'fcId': nom, 'name': '', 'coalition': 'red', 'route': {'points': points(2)}, 'units': [unite(1, callsign=nom, radios={'1': {'1': '140.000'}})]}
    ouvrir_fenetre(fr)
    donner(fr, ecrire(tmp_path, 'sans_nom.json', travail([sans('A'), sans('B')])))
    attendre(fr, "document.querySelectorAll('#imp-list .imp-flight').length === 2", 'les deux groupes sans nom listés')
    assert fr.evaluate("() => [...document.querySelectorAll('#imp-list .imp-nm')].map(e => e.textContent)") == ['—', '—']
    assert fr.evaluate("() => [...document.querySelectorAll('#imp-list .imp-n')].map(e => e.textContent)") == ['nouveau groupe · 1 unité(s)'] * 2
    fr.click('#imp-go')
    attendre(fr, "document.getElementById('imp-modal').hidden && S.flights.filter(f => f.name === '').length === 3", 'trois groupes sans nom : deux créés', lu="() => S.flights.map(f => f.name)", delai=15000)
    sn = fr.evaluate("() => S.flights.filter(f => f.name === '').map(f => [f.fcId, f.units[0].callsign, f.units[0].radios['1']['1'], !!f.route])")
    assert ['fsansnom', '', '111.000', False] in sn, sn                       # celui d'avant est intact
    assert sorted(x[1] for x in sn if x[0] != 'fsansnom') == ['A', 'B'], sn
    assert len(fr.evaluate(FICHE)['flights']) == 4
    assert pg.errs == []
