"""Lot import-travail : un « Importer » donné à une sauvegarde du travail n'y prend que ce que dit son bouton, au Route Planner (routes, calques), au Datacard Generator (datacards ; la fenêtre « Importer dans la datacard » :
briefing ou routes) et au Briefing Generator (le briefing) ; « Ouvrir » ouvre toujours tout. La liste à cocher est la fenêtre #pick-modal du bloc d'import commun (impPick).
Une partie node (workRoutes, workBriefing) et une partie navigateur (un seul lancement de chromium, deux fenêtres : 1 280 × 900 et 390 × 844 au doigt), sur le shell construit, sans réseau.
Des règles, pas des faits du lot : la sauvegarde est fabriquée ici ; seuls l'exemple du travail (samples/example_work_fr.json) et ses points fournissent des données réelles."""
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
DIST = {k: (ROOT / 'dist' / ('dcs_%s.html' % k)).read_text(encoding='utf-8') for k in ('route_planner', 'datacard_generator', 'flight_configurator', 'briefing_generator')}
DIST_SHELL = (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8')


# ---------------------------------------------------------------------------------------------------------------------------
# Des données fabriquées : une sauvegarde du travail
EX = json.loads((ROOT / 'samples' / 'example_work_fr.json').read_text(encoding='utf-8'))
EX_BRIEFING = json.loads(EX['keys']['briefing_state_v2'])
EX_CARD = json.loads(EX['keys']['datacard_state_v1'])['cards'][0]


def pts(n, lat0, lon0):
    return [{'name': 'WP%d' % i, 'lat': round(lat0 + 0.05 * i, 4), 'lon': round(lon0 + 0.07 * i, 4), 'alt': 30, 'altRef': 'AGL'} for i in range(n)]


R_A = {'rid': 'filea0000001', 'name': 'STEPPE WIND M3', 'points': pts(6, 34.59, 32.98), 'flight': None, 'theatre': 'Syria', 'missionDate': '1989-03-22'}
R_B = {'rid': 'fileb0000002', 'name': 'CAESAR – RETOUR NORD', 'points': pts(5, 34.9, 32.6), 'flight': None, 'theatre': 'Syria'}
R_C = {'rid': 'filec0000003', 'name': 'KUTAISI – FARP LONDON', 'points': pts(8, 42.2, 42.5), 'flight': None, 'theatre': 'Caucasus'}
R_VIDE = {'rid': 'filed0000004', 'name': 'VIDE', 'points': [], 'flight': None, 'theatre': 'Syria'}


def calque(id_, nom, n, kind='drawn'):
    return {'id': id_, 'name': nom, 'visible': True, 'source': {'kind': kind, 'file': 'x.cf' if kind == 'combatflite' else ''},
            'items': [{'id': '%s-%d' % (id_, i), 'type': 'point', 'name': 'P%d' % i, 'lat': 34.6 + 0.01 * i, 'lon': 33.0, 'kind': 'other', 'note': '', 'color': '#ff0000'} for i in range(n)]}


L_1 = calque('lay-front', 'LIGNE DE FRONT', 4)
L_2 = calque('lay-menaces', 'MENACES M3', 11)
L_3 = calque('lay-ato', 'ATO DAY 2', 27, 'combatflite')


def carte(nom, appareil, operation, mission, **kw):
    c = copy.deepcopy(EX_CARD)
    c.pop('gsId', None), c.pop('gsSide', None)
    c['flight'].update({'callsign': nom, 'aircraft': appareil})
    for r in c.get('crew', []):
        r['type'] = appareil        # l'appareil se déduit des lignes d'équipage : elles disent le même
    c['meta'].update({'operation': operation, 'mission': mission})
    c.update(kw)
    return c


C_HAMMER = carte('HAMMER', 'Mi-8MT', 'STEPPE WIND', 'M3', units={'mass': 'lb', 'distance': 'nm', 'altitude': 'ft'}, fuel={'amount': '2000', 'weight': '', 'joker': '600', 'bingo': '450'})
C_VIPER = carte('VIPER', 'F-4E-45MC', 'STEPPE WIND', 'M4')
C_LIEE = carte('CAESAR', 'Mi-24P', 'STEPPE WIND', 'M3')
C_LIEE.update({'gsId': 'fc-absent-du-fc', 'gsSide': 'red'})


def travail(routes=(R_A, R_B, R_C), calques=(L_1, L_2), cartes=(C_HAMMER, C_VIPER), briefing='x', actif=0, state=True):
    """Une sauvegarde : ses autres clés portent des valeurs repérables (sentinelle) ; la route active vient de route_state_v1 (qui fait foi pour elle)."""
    keys = {'mp_theatre_v1': json.dumps({'theatre': 'Caucasus'}), 'flight_set_v1': json.dumps({'format': 'dcs-flight-set-v1', 'theatre': 'Caucasus', 'flights': [{'fcId': 'fzulu', 'name': 'ZULU', 'coalition': 'blue', 'units': []}]})}
    if routes is not None:
        keys['route_set_v1'] = json.dumps({'format': 'dcs-route-set-v1', 'active': actif, 'routes': [copy.deepcopy(r) for r in routes]})
        if state:
            a = routes[actif]
            keys['route_state_v1'] = json.dumps({'format': 'dcs-route-v1', 'name': a['name'] + ' (état)', 'theatre': a['theatre'], 'units': {'distance': 'nm', 'altitude': 'ft'}, 'navDisplay': {'ref': 'mag', 'decl': '', 'mode': 'calc', 'year': '', 'force': False},
                                                 'groundSpeed': 333, 'speedMargin': 7, 'legBoxes': 'min', 'turnBank': 25, 'points': a['points'], 'refs': [{'name': 'REF-SAUVEGARDE', 'lat': 34.6, 'lon': 33.0, 'alt': 0, 'altRef': 'AGL'}], 'missionDate': '2000-01-02'})
    if calques is not None:
        keys['route_layers_v1'] = json.dumps({'format': 'dcs-layers-v1', 'layers': [copy.deepcopy(c) for c in calques]})
    if cartes is not None:
        keys['datacard_state_v1'] = json.dumps({'format': 'dcs-datacard-v1', 'mode': 'day', 'cards': [copy.deepcopy(c) for c in cartes]})
    if briefing == 'x':
        b = copy.deepcopy(EX_BRIEFING)
        b['meta']['operation'] = 'OP SAUVEGARDE'
        keys['briefing_state_v2'] = json.dumps(b)
    elif briefing is not None:
        keys['briefing_state_v2'] = json.dumps(briefing)
    return {'format': 'dcs-mission-plan-work-v1', 'createdAt': '2026-12-21T00:00:00Z', 'version': 1, 'theatre': 'Syria', 'keys': keys}


def ecrire(dossier, nom, o):
    f = Path(dossier) / nom
    f.write_text(json.dumps(o), encoding='utf-8')
    return str(f)


# ---------------------------------------------------------------------------------------------------------------------------
# 1. Node : workRoutes, workBriefing
def node(script):
    r = subprocess.run([NODE, '-e', work_part_block() + '\n' + script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_work_routes_and_work_briefing_read_a_work_file_and_write_nothing():
    w = travail(actif=1)
    vide = travail(routes=[R_VIDE], state=False, briefing={'meta': {}, 'phases': []})
    sans_jeu = {'format': 'dcs-mission-plan-work-v1', 'keys': {'route_state_v1': json.dumps({'format': 'dcs-route-v1', 'name': 'SEULE', 'theatre': 'Syria', 'points': pts(3, 35.0, 33.0)})}}
    out = node("""
      const w = %s, vide = %s, seule = %s;
      const r = {}, orig = JSON.stringify([w, vide, seule]);
      const a = workRoutes(w);
      r.fmt = [a.format, a.active, a.routes.length, a.theatre, a.units, a.groundSpeed, a.legBoxes, a.turnBank, 'refs' in a, 'ui' in a, a.routes.map(x => x.name), a.routes[1].missionDate, a.routes[0].missionDate, a.routes[2].theatre];
      r.vide = [workRoutes(vide), workRoutes(null), workRoutes({}), workRoutes({ format: 'dcs-mission-plan-work-v1', keys: {} })];
      const s = workRoutes(seule);
      r.seule = [s.routes.length, s.routes[0].name, s.routes[0].points.length, s.theatre, s.active];
      r.brief = [workBriefing(w).meta.operation, workBriefing(vide), workBriefing(seule), workBriefing(null)];
      r.same = JSON.stringify([w, vide, seule]) === orig;
      console.log(JSON.stringify(r));
    """ % (json.dumps(w), json.dumps(vide), json.dumps(sans_jeu)))
    # la route active du jeu (la 2e) prend le nom, les points et la date de route_state_v1 ; les unités et les réglages de cap sont ceux de route_state_v1 ; ni références, ni interface
    assert out['fmt'][:9] == ['dcs-route-set-v1', 1, 3, 'Syria', {'distance': 'nm', 'altitude': 'ft'}, 333, 'min', 25, False] and out['fmt'][9] is False, out['fmt']
    assert out['fmt'][10] == ['STEPPE WIND M3', 'CAESAR – RETOUR NORD (état)', 'KUTAISI – FARP LONDON'] and out['fmt'][11] == '2000-01-02' and out['fmt'][12] == '1989-03-22' and out['fmt'][13] == 'Caucasus', out['fmt']
    assert out['vide'] == [None, None, None, None]
    assert out['seule'] == [1, 'SEULE', 3, 'Syria', 0]       # sans jeu de routes, la route de route_state_v1 est la seule
    assert out['brief'] == ['OP SAUVEGARDE', None, None, None]
    assert out['same'] is True       # le fichier lu n'a pas été modifié


@needs_node
def test_work_part_block_with_the_new_readers_is_the_same_in_the_four_tools():
    blk = work_part_block()
    for k, html in DIST.items():
        assert blk in html, k
    assert 'localStorage' not in blk and 'document.' not in blk and 'JSON.stringify' not in blk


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


def ouvrir(br, outil, w=1280, h=900, touch=False, travail_ouvert=True):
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
    if travail_ouvert:
        exemple(pg, 'fl')
    pg.evaluate('(t) => openModule(t)', outil)
    fr = attendre_rp(pg) if outil == 'rp' else attendre_outil(pg, outil)
    pg.errs = errs
    return pg, fr


def donner(pg, fr, bouton, chemin):
    """Le fichier choisi par le sélecteur de ce bouton (le bouton dit ce qu'il prend) ; la boîte « Importer » qui le porte est dépliée d'abord."""
    fr.evaluate("(s) => { let e = document.querySelector(s); while (e) { if (e.tagName === 'DETAILS') e.open = true; e = e.parentElement; } }", bouton)
    with pg.expect_file_chooser() as fc:
        fr.click(bouton)
    fc.value.set_files(chemin)


def ouvre_calques(fr):
    fr.evaluate("() => { const d = document.getElementById('sec-layers'); if (d.getAttribute('data-open') !== 'true') d.querySelector('.ed-head').click(); }")


ATTENTE_PICK = "!document.getElementById('pick-modal').hidden"
FERME_PICK = "document.getElementById('pick-modal').hidden"


def pick(fr):
    return fr.evaluate("""() => ({
      titre: document.getElementById('pick-modal-title').textContent, fichier: document.querySelector('#pick-body .imp-pickfile').textContent, compte: document.getElementById('pick-count').textContent,
      note: document.querySelector('#pick-body .imp-picknote').textContent, boutons: [...document.querySelectorAll('#pick-body .imp-bulk .imp-filebtn')].map(b => b.textContent),
      annuler: document.getElementById('pick-cancel').textContent, go: document.getElementById('pick-go').textContent, goOff: document.getElementById('pick-go').disabled,
      lignes: [...document.querySelectorAll('#pick-list .imp-flight')].map(l => ({ nom: l.querySelector('.imp-nm').textContent, tag: (l.querySelector('.imp-tag') || {}).textContent || '', etat: (l.querySelector('.imp-n') || {}).textContent || '',
        coche: l.querySelector('input').checked })) })""")


def cocher(fr, *rangs):
    for i in rangs:
        fr.evaluate("(i) => document.querySelectorAll('#pick-list input[data-pick-i]')[i].click()", i)


def ls(fr, *cles):
    return {k: fr.evaluate("(k) => localStorage.getItem(k)", k) for k in cles}


AUTRES = ('datacard_state_v1', 'flight_set_v1', 'briefing_state_v2', 'mp_theatre_v1', 'mp_units_v1', 'mp_nav_v1')


def toast(fr):
    return fr.evaluate("() => { const t = document.querySelector('.toast.show, #mp-toast.show'); return t ? t.textContent : ''; }")


# ---------------------------------------------------------------------------------------------------------------------------
# 2. Route Planner, « Importer une route… » : la liste, deux routes cochées dont une d'un autre théâtre
@needs_pw
def test_rp_routes_button_lists_the_routes_and_adds_only_the_checked_ones(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    avant_autres = ls(fr, *AUTRES)
    avant = fr.evaluate("() => ({ n: RSET.routes.length, hid: RSET.hidden.length, name: S.name, pts: JSON.stringify(S.points), units: JSON.stringify(S.units), gs: S.groundSpeed, nav: JSON.stringify(S.navDisplay), refs: JSON.stringify(S.refs), th: S.theatre, rids: RSET.routes.concat(RSET.hidden).map(r => r.rid) })")
    assert avant['n'] == 1 and avant['th'] == 'Syria'
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'syria_21dec.json', travail()))
    attendre(fr, ATTENTE_PICK, 'la liste à cocher ouverte', delai=15000)
    p = pick(fr)
    assert p['titre'] == 'Importer des routes' and p['fichier'] == 'Sauvegarde du travail : syria_21dec.json' and p['compte'] == '3 routes', p
    assert p['note'] == 'Les routes cochées s’ajoutent à celles du Route Planner.' and p['boutons'] == ['Tout cocher', 'Tout décocher'] and p['annuler'] == 'Annuler' and p['go'] == 'Importer', p
    assert [(l['nom'], l['tag'], l['etat'], l['coche']) for l in p['lignes']] == [
        ('STEPPE WIND M3 (état)', 'Syria', '6 points', False), ('CAESAR – RETOUR NORD', 'Syria', '5 points', False), ('KUTAISI – FARP LONDON', 'Caucasus', '8 points · visible sur ce théâtre', False)], p['lignes']
    assert p['goOff'] is True        # rien de coché : « Importer » est inactif
    # tout cocher, tout décocher, puis deux routes : la deuxième de Syrie et celle du Caucase
    fr.click('#pick-body [data-pick-act="all"]')
    assert all(l['coche'] for l in pick(fr)['lignes']) and pick(fr)['goOff'] is False
    fr.click('#pick-body [data-pick-act="none"]')
    assert not any(l['coche'] for l in pick(fr)['lignes']) and pick(fr)['goOff'] is True
    cocher(fr, 1, 2)
    assert [l['coche'] for l in pick(fr)['lignes']] == [False, True, True] and pick(fr)['goOff'] is False
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && RSET.routes.length === 2", 'les routes ajoutées, la liste fermée', lu='[RSET.routes.length, RSET.hidden.length]', delai=15000)
    apres = fr.evaluate("""() => ({ vis: RSET.routes.map(r => ({ name: r.name, n: r.points.length, flight: r.flight, rid: r.rid, theatre: r.theatre })), hid: RSET.hidden.map(r => ({ name: r.name, n: r.points.length, flight: r.flight, rid: r.rid, theatre: r.theatre })),
      active: RSET.active, name: S.name, pts: JSON.stringify(S.points), units: JSON.stringify(S.units), gs: S.groundSpeed, nav: JSON.stringify(S.navDisplay), refs: JSON.stringify(S.refs), th: S.theatre })""")
    assert [v['name'] for v in apres['vis']] == ['STEPPE WIND M3', 'CAESAR – RETOUR NORD'] and [h['name'] for h in apres['hid']] == ['KUTAISI – FARP LONDON'] and apres['hid'][0]['theatre'] == 'Caucasus' and apres['hid'][0]['n'] == 8, apres
    assert apres['vis'][1]['n'] == 5 and all(x['flight'] is None for x in apres['vis'][1:] + apres['hid']), apres
    assert apres['active'] == 1 and apres['name'] == 'CAESAR – RETOUR NORD', apres        # la première ajoutée du théâtre courant devient active
    assert apres['th'] == 'Syria' and avant['th'] == 'Syria'
    neufs = [apres['vis'][1]['rid'], apres['hid'][0]['rid']]
    assert not set(neufs) & set(avant['rids']) and not set(neufs) & {'fileb0000002', 'filec0000003'} and apres['vis'][0]['rid'] == avant['rids'][0], (neufs, avant['rids'])      # rid neufs ; la route d'avant garde le sien
    # les routes d'avant sont intactes, et ni les références, ni les unités, ni les réglages de la sauvegarde n'entrent
    cur = fr.evaluate("() => JSON.stringify(RSET.routes[0].points)")
    assert cur == avant['pts']
    assert apres['units'] == avant['units'] and apres['gs'] == avant['gs'] and apres['nav'] == avant['nav'] and apres['refs'] == avant['refs'], apres
    assert 'REF-SAUVEGARDE' not in apres['refs'] and '"nm"' not in apres['units']
    # datacards, groupes et briefing inchangés à l'octet ; la sauvegarde n'a rien posé d'autre
    assert ls(fr, *AUTRES) == avant_autres
    attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '2 routes importées ✓'", 'le toast de réussite', lu="(document.querySelector('.toast.show') || {}).textContent")
    assert pg.errs == []


# 3. une sauvegarde d'une seule route : pas de liste ; une route vide ne compte pas ; la route active vide et sans nom est remplacée
@needs_pw
def test_rp_a_work_file_with_one_route_is_imported_without_a_list(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp', travail_ouvert=False)
    assert fr.evaluate("() => RSET.routes.length === 1 && S.points.length === 0 && S.name === '' && S.theatre")
    th = fr.evaluate("() => S.theatre")
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'une.json', travail(routes=[dict(R_B, theatre=th), R_VIDE], state=False)))
    attendre(fr, "S.points.length === 5", 'la route entrée sans liste', lu='[S.points.length, RSET.routes.length]', delai=15000)
    assert fr.evaluate("() => document.getElementById('pick-modal').hidden")
    r = fr.evaluate("() => ({ n: RSET.routes.length, name: S.name, flight: RSET.routes[0].flight, rid: RSET.routes[0].rid })")
    assert r['n'] == 1 and r['name'] == 'CAESAR – RETOUR NORD' and r['flight'] is None and r['rid'] != 'fileb0000002', r        # la route active vide a été remplacée : il n'y en a toujours qu'une
    assert pg.errs == []


# 4. douze routes : refus, rien n'entre
@needs_pw
def test_rp_twelve_routes_refuse_the_import_and_nothing_enters(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    fr.evaluate("() => { while (RSET.routes.length < 12) addRoute(); activateRoute(0); }")       # douze routes, la première (celle de l'exemple, avec ses points) est la route active
    avant = fr.evaluate("() => JSON.stringify([RSET.routes.map(r => [r.rid, r.name, r.points.length]), RSET.hidden.map(r => r.rid), RSET.active])")
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'douze.json', travail()))
    attendre(fr, ATTENTE_PICK, 'la liste ouverte', delai=15000)
    cocher(fr, 1)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && (document.querySelector('.toast.show') || {}).textContent === '⚠ 12 routes au plus.'", 'le refus dit', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    assert fr.evaluate("() => JSON.stringify([RSET.routes.map(r => [r.rid, r.name, r.points.length]), RSET.hidden.map(r => r.rid), RSET.active])") == avant
    # une route d'un autre théâtre seule passe : le plafond est par théâtre
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'douze.json', travail()))
    attendre(fr, ATTENTE_PICK, 'la liste rouverte', delai=15000)
    cocher(fr, 2)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && RSET.hidden.length === 1", 'la route du Caucase entrée', lu='RSET.hidden.length', delai=15000)
    assert fr.evaluate("() => RSET.routes.length") == 12 and pg.errs == []


# 5. « Importer des calques… » : un seul calque choisi entre, aucune route n'entre ; le même deux fois, pas de doublon
@needs_pw
def test_rp_layers_button_adds_the_checked_layer_and_updates_a_layer_already_there(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    ouvre_calques(fr)
    avant_autres = ls(fr, *AUTRES)
    route_avant = fr.evaluate("() => JSON.stringify([RSET, S.points, S.name])")
    f = ecrire(tmp_path, 'calques.json', travail(calques=(L_1, L_2, L_3)))
    donner(pg, fr, '#imp-layers-file', f)
    attendre(fr, ATTENTE_PICK, 'la liste des calques', delai=15000)
    p = pick(fr)
    assert p['titre'] == 'Importer des calques' and p['compte'] == '3 calques' and p['note'] == 'Les calques cochés s’ajoutent à ceux de la carte ; un calque déjà présent est mis à jour.', p
    assert [(l['nom'], l['tag'], l['etat'], l['coche']) for l in p['lignes']] == [
        ('LIGNE DE FRONT', 'Dessin', '4 objets', False), ('MENACES M3', 'Dessin', '11 objets', False), ('ATO DAY 2', 'CombatFlite', '27 objets', False)], p['lignes']
    cocher(fr, 1)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && CF_LAYERS.length === 1", 'un calque ajouté', lu='CF_LAYERS.map(l => l.id)', delai=15000)
    assert fr.evaluate("() => [CF_LAYERS[0].id, CF_LAYERS[0].items.length]") == ['lay-menaces', 11]
    assert fr.evaluate("() => JSON.stringify([RSET, S.points, S.name])") == route_avant and ls(fr, *AUTRES) == avant_autres        # aucune route n'entre, rien d'autre ne bouge
    # le même calque une seconde fois : « déjà présent », mis à jour, sans doublon
    donner(pg, fr, '#imp-layers-file', f)
    attendre(fr, ATTENTE_PICK, 'la liste rouverte', delai=15000)
    assert [l['etat'] for l in pick(fr)['lignes']] == ['4 objets', '11 objets · déjà présent', '27 objets']
    cocher(fr, 1)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK, 'la liste fermée')
    assert fr.evaluate("() => CF_LAYERS.map(l => l.id)") == ['lay-menaces']
    assert pg.errs == []


# 6. un ancien jeu de routes donné au bouton des routes : la même liste (« Fichier : … ») ; une route seule et un fichier de calques gardent leur effet d'avant
@needs_pw
def test_rp_an_old_route_set_gets_the_list_and_a_single_route_keeps_its_effect(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    jeu = {'format': 'dcs-route-set-v1', 'active': 0, 'theatre': 'Syria', 'routes': [copy.deepcopy(R_A), copy.deepcopy(R_B), copy.deepcopy(R_C), copy.deepcopy(R_VIDE)]}
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'jeu.json', jeu))
    attendre(fr, ATTENTE_PICK, 'la liste du jeu de routes', delai=15000)
    p = pick(fr)
    assert p['fichier'] == 'Fichier : jeu.json' and p['compte'] == '3 routes' and [l['nom'] for l in p['lignes']] == ['STEPPE WIND M3', 'CAESAR – RETOUR NORD', 'KUTAISI – FARP LONDON'], p       # la route vide n'est pas listée
    fr.evaluate("() => document.getElementById('pick-body').focus()")
    pg.keyboard.press('Escape')
    attendre(fr, FERME_PICK, 'Échap ferme la liste')
    assert fr.evaluate("() => RSET.routes.length") == 1
    # une route seule (dcs-route-v1) : elle remplace la route active vide ou s'ajoute, comme avant
    route = {'format': 'dcs-route-v1', 'name': 'SEULE', 'theatre': 'Syria', 'groundSpeed': 220, 'points': pts(3, 35.0, 33.0)}
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'route.json', route))
    attendre(fr, "RSET.routes.length === 2 && S.name === 'SEULE'", 'la route seule ajoutée', lu='[RSET.routes.length, S.name]', delai=15000)
    assert fr.evaluate("() => document.getElementById('pick-modal').hidden") and pg.errs == []


# 7. Datacard Generator, « Importer des datacards… » : une choisie s'ajoute, sans groupe, ses masses converties ; les autres intactes
@needs_pw
def test_dg_cards_button_adds_the_checked_card_free_of_any_group(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    avant = fr.evaluate("() => JSON.stringify(doc.cards)")
    n0 = fr.evaluate("() => doc.cards.length")
    avant_autres = ls(fr, 'flight_set_v1', 'briefing_state_v2', 'route_set_v1', 'route_state_v1', 'mp_units_v1', 'mp_theatre_v1')
    unites = fr.evaluate("() => JSON.stringify(dgU)")
    vide = {'meta': {'classification': 'confidential', 'docRef': '', 'operation': '', 'mission': '', 'date': '', 'time': ''}}
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'dg.json', travail(cartes=(C_HAMMER, C_VIPER, C_LIEE, vide))))
    attendre(fr, ATTENTE_PICK, 'la liste des datacards', delai=15000)
    p = pick(fr)
    assert p['titre'] == 'Importer des datacards' and p['fichier'] == 'Sauvegarde du travail : dg.json' and p['compte'] == '3 datacards', p       # la carte vide n'est pas listée
    assert p['note'] == 'Les datacards cochées s’ajoutent, sans lien avec un groupe.' and p['goOff'] is True, p
    assert [(l['nom'], l['tag'], l['etat'], l['coche']) for l in p['lignes']] == [
        ('HAMMER', 'Mi-8MT', 'STEPPE WIND M3', False), ('VIPER', 'F-4E-45MC', 'STEPPE WIND M4', False), ('CAESAR', 'Mi-24P', 'STEPPE WIND M3', False)], p['lignes']
    cocher(fr, 0)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && doc.cards.length === %d" % (n0 + 1), 'la carte ajoutée', lu='doc.cards.length', delai=15000)
    c = fr.evaluate("() => JSON.parse(JSON.stringify(doc.cards[doc.cards.length - 1]))")
    assert c['flight']['callsign'] == 'HAMMER' and 'gsId' not in c and 'gsSide' not in c, c
    # les unités communes ne changent pas ; les masses de la carte (en livres) passent à celles de la clé (kg) par le chemin de tout changement d'unité
    assert fr.evaluate("() => JSON.stringify(dgU)") == unites and c['units'] == json.loads(unites)
    assert c['fuel']['amount'] == '907.2' and c['fuel']['joker'] == '272.2' and c['fuel']['bingo'] == '204.1', c['fuel']
    assert json.dumps(json.loads(avant), sort_keys=True) == json.dumps(fr.evaluate("() => JSON.parse(JSON.stringify(doc.cards.slice(0, %d)))" % n0), sort_keys=True)       # les cartes d'avant sont intactes
    assert ls(fr, 'flight_set_v1', 'briefing_state_v2', 'route_set_v1', 'route_state_v1', 'mp_units_v1', 'mp_theatre_v1') == avant_autres
    stock = json.loads(fr.evaluate("() => localStorage.getItem('datacard_state_v1')"))
    assert [x['flight']['callsign'] for x in stock['cards']][-1] == 'HAMMER' and 'gsId' not in stock['cards'][-1]
    # une carte liée à un groupe qui n'existe pas ici entre libre
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'dg2.json', travail(cartes=(C_VIPER, C_LIEE))))
    attendre(fr, ATTENTE_PICK, 'la liste rouverte', delai=15000)
    assert [l['nom'] for l in pick(fr)['lignes']] == ['VIPER', 'CAESAR']
    cocher(fr, 1)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK + " && doc.cards.length === %d" % (n0 + 2), 'la seconde carte ajoutée', lu='doc.cards.length', delai=15000)
    assert fr.evaluate("() => { const c = doc.cards[doc.cards.length - 1]; return [c.flight.callsign, 'gsId' in c, 'gsSide' in c]; }") == ['CAESAR', False, False]
    # une seule carte dans la sauvegarde : pas de liste
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'dg3.json', travail(cartes=(C_VIPER, vide))))
    attendre(fr, "doc.cards.length === %d" % (n0 + 3), 'une carte ajoutée sans liste', lu='doc.cards.length', delai=15000)
    assert fr.evaluate("() => document.getElementById('pick-modal').hidden") and pg.errs == []


# 8. Datacard Generator, la fenêtre « Importer dans la datacard » : le briefing ou les routes d'une sauvegarde
@needs_pw
def test_dg_window_takes_the_briefing_or_the_routes_of_a_work_file(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
    fr.click('#pk-imp-window')
    attendre(fr, "!document.getElementById('import-modal').hidden", 'la fenêtre ouverte')

    def fichier(nom, o):
        with pg.expect_file_chooser() as fc:
            fr.click('#bi-file-btn')
        fc.value.set_files(ecrire(tmp_path, nom, o))

    th = fr.evaluate("() => dgCommonTheatre()")
    routes = [dict(R_A, theatre=th), dict(R_B, theatre=th)]
    fichier('les_deux.json', travail(routes=routes))
    attendre(fr, "!document.getElementById('bi-part').hidden", 'le segmenté posé', delai=15000)
    seg = lambda: fr.evaluate("() => [...document.querySelectorAll('#bi-part [data-bi-part]')].map(b => [b.textContent.trim(), b.getAttribute('aria-pressed'), b.className, b.getBoundingClientRect().height])")
    assert [(x[0], x[1], x[2]) for x in seg()] == [('Briefing', 'true', 'ui-seg-btn'), ('Routes', 'false', 'ui-seg-btn')], seg()
    assert fr.evaluate("() => [document.getElementById('bi-part').classList.contains('ui-seg'), document.getElementById('bi-part').getAttribute('role'), document.getElementById('bi-file-name').textContent]") == [True, 'group', 'les_deux.json']
    assert fr.evaluate("() => [document.getElementById('bi-flights-block').hidden, document.getElementById('bi-route-block').hidden, document.querySelectorAll('#bi-list .bi-cb').length]")[:2] == [False, True]
    assert fr.evaluate("() => document.querySelectorAll('#bi-list .bi-cb').length") >= 2
    fr.click('#bi-part [data-bi-part="routes"]')
    attendre(fr, "document.getElementById('bi-flights-block').hidden && !document.getElementById('bi-route-block').hidden", 'les routes montrées', delai=15000)
    assert [x[1] for x in seg()] == ['false', 'true']
    assert fr.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-bi-part')") == 'routes'
    assert 'STEPPE WIND M3 (état)' in fr.evaluate("() => document.getElementById('bi-route-line').textContent") and fr.evaluate("() => !document.getElementById('bi-route-all-row').hidden")       # deux routes : « Toutes les routes »
    fr.click('#bi-part [data-bi-part="brief"]')
    attendre(fr, "!document.getElementById('bi-flights-block').hidden && document.getElementById('bi-route-block').hidden", 'le briefing de nouveau', delai=15000)
    # un seul des deux : pas de segmenté
    fichier('brief.json', travail(routes=None))
    attendre(fr, "document.getElementById('bi-file-name').textContent === 'brief.json'", 'le briefing seul lu', delai=15000)
    assert fr.evaluate("() => [document.getElementById('bi-part').hidden, document.getElementById('bi-route-block').hidden]") == [True, True]
    fichier('routes.json', travail(routes=routes, briefing=None))
    attendre(fr, "document.getElementById('bi-file-name').textContent === 'routes.json'", 'les routes seules lues', delai=15000)
    assert fr.evaluate("() => [document.getElementById('bi-part').hidden, document.getElementById('bi-route-block').hidden]") == [True, False]
    # un fichier qui n'est pas une sauvegarde n'a pas de segmenté non plus
    fichier('jeu.json', {'format': 'dcs-route-set-v1', 'active': 0, 'theatre': th, 'routes': routes})
    attendre(fr, "document.getElementById('bi-file-name').textContent === 'jeu.json'", 'un jeu de routes lu comme avant', delai=15000)
    assert fr.evaluate("() => document.getElementById('bi-part').hidden") is True
    assert pg.errs == []


# 9. Briefing Generator : le briefing seul est remplacé, « Restaurer » le rend, le reste du travail est intact
@needs_pw
def test_bg_import_replaces_only_the_briefing_and_restore_gives_it_back(browser, tmp_path):
    pg, fr = ouvrir(browser, 'bg')
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open = true; }")
    avant_op = fr.evaluate("() => state.meta.operation")
    avant = ls(fr, 'datacard_state_v1', 'flight_set_v1', 'route_set_v1', 'route_state_v1', 'mp_theatre_v1', 'recon_state_v1', 'fc_state_v1')
    assert avant_op != 'OP SAUVEGARDE'
    donner(pg, fr, '#bg-imp-brief', ecrire(tmp_path, 'travail.json', travail()))
    attendre(fr, "state.meta.operation === 'OP SAUVEGARDE'", 'le briefing de la sauvegarde', lu='state.meta.operation', delai=15000)
    assert ls(fr, *avant) == avant
    attendre(fr, "!!document.querySelector('.toast.show .toast-action')", 'le toast « Restaurer »', delai=15000)
    fr.click('.toast.show .toast-action')
    attendre(fr, "state.meta.operation === %s" % json.dumps(avant_op), 'le briefing d\'avant rendu', lu='state.meta.operation', delai=15000)
    assert ls(fr, *avant) == avant and pg.errs == []


# 10. chaque refus « Aucun… » : le message dit, rien n'a changé
@needs_pw
def test_each_refusal_is_said_and_nothing_changes(browser, tmp_path):
    vide_travail = travail(routes=None, calques=None, cartes=None, briefing=None)
    sans_phase = travail(routes=None, calques=None, cartes=None, briefing={'meta': {'operation': '', 'mission': '', 'date': ''}, 'phases': [], 'mission': {'objectives': []}})
    # Route Planner : routes, calques
    pg, fr = ouvrir(browser, 'rp')
    ouvre_calques(fr)
    tout = lambda: fr.evaluate("() => Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)])")
    avant = tout()
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'v1.json', vide_travail))
    attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '⚠ Aucune route dans cette sauvegarde.'", 'le refus des routes', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    donner(pg, fr, '#imp-layers-file', ecrire(tmp_path, 'v2.json', vide_travail))
    attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '⚠ Aucun calque dans cette sauvegarde.'", 'le refus des calques', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    assert fr.evaluate("() => document.getElementById('pick-modal').hidden") and tout() == avant and pg.errs == []
    # Datacard Generator : datacards, puis la fenêtre
    pg, fr = ouvrir(browser, 'dg')
    avant = tout()
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'v3.json', vide_travail))
    attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '⚠ Aucune datacard dans cette sauvegarde.'", 'le refus des datacards', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
    fr.click('#pk-imp-window')
    attendre(fr, "!document.getElementById('import-modal').hidden", 'la fenêtre ouverte')
    with pg.expect_file_chooser() as fc:
        fr.click('#bi-file-btn')
    fc.value.set_files(ecrire(tmp_path, 'v4.json', sans_phase))
    attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '⚠ Aucun briefing ni route dans cette sauvegarde.'", 'le refus de la fenêtre', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    assert tout() == avant and pg.errs == []
    # Briefing Generator : sans briefing, et avec un briefing vide
    pg, fr = ouvrir(browser, 'bg')
    avant = tout()
    for nom, o in (('v5.json', vide_travail), ('v6.json', sans_phase)):
        fr.evaluate("() => { const t = document.querySelector('.toast.show'); if (t) t.classList.remove('show'); }")
        donner(pg, fr, '#bg-imp-brief', ecrire(tmp_path, nom, o))
        attendre(fr, "(document.querySelector('.toast.show') || {}).textContent === '⚠ Aucun briefing dans cette sauvegarde.'", 'le refus du briefing', lu="(document.querySelector('.toast.show') || {}).textContent", delai=15000)
    assert tout() == avant and pg.errs == []


# 11. « Ouvrir » ouvre toujours tout ; aucun « Importer » du RP, du DG ou du BG n'atteint plus le shell
@needs_pw
def test_open_still_opens_everything_and_no_import_reaches_the_shell_any_more(browser, tmp_path):
    f = ecrire(tmp_path, 'travail.json', travail())
    pg, fr = ouvrir(browser, 'rp')
    pg.evaluate("() => { window.__ouvert = []; const o = window.MP_WORK_OPEN_TEXT; window.MP_WORK_OPEN_TEXT = function (t, n) { window.__ouvert.push(n); return o.apply(this, arguments); }; }")
    # « Importer » : jamais le shell, quel que soit le bouton
    donner(pg, fr, '#imp-route-file', f)
    attendre(fr, ATTENTE_PICK, 'la liste', delai=15000)
    pg.keyboard.press('Escape')
    ouvre_calques(fr)
    donner(pg, fr, '#imp-layers-file', f)
    attendre(fr, ATTENTE_PICK, 'la liste des calques', delai=15000)
    pg.keyboard.press('Escape')
    assert pg.evaluate("() => window.__ouvert") == []
    # le code des trois outils n'appelle plus MP_WORK_OPEN_TEXT que par « Ouvrir » du profil Mission Map (le Route Planner)
    assert 'MP_WORK_OPEN_TEXT' in DIST['route_planner'] and 'MP_WORK_OPEN_TEXT' not in DIST['datacard_generator'] and 'MP_WORK_OPEN_TEXT' not in DIST['briefing_generator']
    assert 'workHand' in DIST['route_planner'] and 'workHand' not in DIST['datacard_generator'] and 'workHand' not in DIST['briefing_generator'] and 'WORK_FORMAT' not in DIST['datacard_generator'] and 'WORK_FORMAT' not in DIST['briefing_generator']
    # « Ouvrir… » de la barre : le travail entier, par le shell ; le travail en place n'est pas sauvegardé, la question paraît, « Remplacer mon travail » ouvre
    with pg.expect_file_chooser() as fc:
        fr.click('#btn-open')
    fc.value.set_files(f)
    attendre(pg, "!document.getElementById('mp-ask-modal').hidden", "la question avant l'ouverture", delai=30000)
    pg.click('#mp-ask-replace')
    attendre(pg, "localStorage.getItem('briefing_state_v2') && localStorage.getItem('briefing_state_v2').indexOf('OP SAUVEGARDE') >= 0 && localStorage.getItem('flight_set_v1').indexOf('ZULU') >= 0", 'le travail ouvert tout entier', delai=30000)
    assert 'filea0000001' in pg.evaluate("() => localStorage.getItem('route_set_v1')") or 'KUTAISI' in pg.evaluate("() => localStorage.getItem('route_set_v1')")
    assert 'HAMMER' in pg.evaluate("() => localStorage.getItem('datacard_state_v1')") and pg.errs == []


# 12. le téléphone : la liste ne déborde pas, des lignes de 44 px au moins, les boutons aussi
@needs_pw
def test_the_pick_window_fits_a_phone(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp', w=390, h=844, touch=True)
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"route\"]').click()")      # au téléphone, l'outil s'ouvre sur Carte : l'import est dans l'onglet Route
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'tel.json', travail()))
    attendre(fr, ATTENTE_PICK, 'la liste ouverte', delai=15000)
    m = fr.evaluate("""() => {
      const panel = document.querySelector('#pick-modal .ui-panel'), pr = panel.getBoundingClientRect(), vw = document.documentElement.clientWidth;
      const hors = [...panel.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > pr.right + 1 || r.left < pr.left - 1); }).map(e => e.className || e.tagName);
      return { panel: [pr.left, pr.right, vw], hors: hors, scroll: [panel.scrollWidth, panel.clientWidth], lignes: [...document.querySelectorAll('#pick-list .imp-fh')].map(l => l.getBoundingClientRect().height),
        boutons: [...panel.querySelectorAll('.imp-filebtn, .ui-btn, .ui-close')].map(b => b.getBoundingClientRect().height), liste: document.getElementById('pick-list').getBoundingClientRect().height, bas: pr.bottom };
    }""")
    assert m['panel'][0] >= 0 and m['panel'][1] <= m['panel'][2] and m['hors'] == [] and m['scroll'][0] <= m['scroll'][1], m
    assert len(m['lignes']) == 3 and all(h >= 44 for h in m['lignes']) and all(h >= 44 for h in m['boutons']) and m['liste'] >= 90 and m['bas'] <= 844, m
    # les trois cases se touchent au doigt
    fr.evaluate("() => document.querySelectorAll('#pick-list input[data-pick-i]')[0].click()")
    assert pick(fr)['goOff'] is False
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
# Addendum 1. Une datacard importée montre ce qu'elle montrait dans sa sauvegarde : ni groupe, ni route, ni références d'ici
VUE = """(c) => { const txt = h => { const d = document.createElement('div'); d.innerHTML = h; return d.textContent.replace(/\\s+/g, ' ').trim(); }; return [blkTimes(c), blkNav(c), blkRefs(c)].map(txt); }"""
CLES_TRAVAIL = ('route_set_v1', 'route_state_v1', 'datacard_state_v1', 'flight_set_v1', 'mp_theatre_v1', 'mp_units_v1', 'mp_nav_v1', 'briefing_state_v2')


def prepare_origine(fr):
    """L'exemple du travail, avec des heures : la route porte un Décollage à 09:45:00 (donc des heures calculées à chaque point), une ligne d'Horaires suit le 4e point, une référence est masquée.
    Rend (la sauvegarde telle que le stockage la porte, ce que la première carte montre : [horaires, navigation, références], le rid de sa route)."""
    fr.evaluate("""() => {
      const st = JSON.parse(localStorage.getItem('route_state_v1'));
      st.points[0].t = '09:45:00';
      localStorage.setItem('route_state_v1', JSON.stringify(st));
      const rs = JSON.parse(localStorage.getItem('route_set_v1'));
      rs.routes[rs.active].points = st.points;
      localStorage.setItem('route_set_v1', JSON.stringify(rs));
      dgSyncRoutes();
      const c = doc.cards[0];
      c.times[2].pid = st.points[3].pid;
      c.refsOff = [st.refs[2].pid];
      dgSyncRoutes(); persistState();
    }""")
    cles = fr.evaluate("(ks) => Object.fromEntries(ks.filter(k => localStorage.getItem(k) !== null).map(k => [k, localStorage.getItem(k)]))", list(CLES_TRAVAIL))
    vue = fr.evaluate("(v) => (0, eval)('(' + v + ')')(doc.cards[0])", VUE)
    rid = fr.evaluate("() => doc.cards[0].rid")
    sauvegarde = {'format': 'dcs-mission-plan-work-v1', 'createdAt': '2026-12-21T00:00:00Z', 'version': 1, 'theatre': 'Syria', 'keys': cles}
    return sauvegarde, vue, rid


def importer_une_carte(pg, fr, tmp_path, sauvegarde, nom='carte.json'):
    """Le sauvegarde du travail, une carte de plus : comme elle est seule dans le fichier, elle entre sans liste ; on rend la carte ajoutée."""
    sav = copy.deepcopy(sauvegarde)
    d = json.loads(sav['keys']['datacard_state_v1'])
    d['cards'] = d['cards'][:1]
    sav['keys']['datacard_state_v1'] = json.dumps(d)
    n0 = fr.evaluate("() => doc.cards.length")
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, nom, sav))
    attendre(fr, "doc.cards.length === %d" % (n0 + 1), 'la carte ajoutée', lu='doc.cards.length', delai=15000)
    return fr.evaluate("() => JSON.parse(JSON.stringify(doc.cards[doc.cards.length - 1]))")


def sans_lien(c):
    """Rien de la route ni des références d'ailleurs : ni rid, ni pid, ni ancre, ni référence masquée."""
    assert 'rid' not in c and 'gsId' not in c and 'gsSide' not in c and 'refsOff' not in c, [k for k in c if k in ('rid', 'gsId', 'refsOff')]
    assert not any(l.get('pid') or 'after' in l for l in c['nav']) and not any(x.get('pid') for x in c['times']) and not any(r.get('pid') for r in c['refs']), c['nav'][:2]


@needs_pw
@pytest.mark.parametrize('rid_ici', [True, False], ids=['le_rid_existe_ici', 'le_rid_n_existe_pas_ici'])
def test_dg_imported_card_shows_what_it_showed_and_follows_no_route(browser, tmp_path, rid_ici):
    pg, fr = ouvrir(browser, 'dg')
    sauvegarde, vue0, rid = prepare_origine(fr)
    # ce que la carte montrait : des heures calculées (09:45:00 au premier point), une ligne d'Horaires sur un point, des références sans la masquée
    horaires, nav, refs = vue0
    assert '09:45:00' in horaires and 'ÎLE PETRA' in refs and 'PONT KARAVOSTASI' in refs and 'HAMMER' not in refs and '09:45' in nav and '10:27' in nav, vue0
    # le travail d'ici : une autre route (même rid, ou un autre rid), d'autres heures, d'autres vitesses, sans référence
    fr.evaluate("""([rid, meme]) => {
      const st = JSON.parse(localStorage.getItem('route_state_v1'));
      st.points[0].t = '13:00:00'; st.groundSpeed = 90; st.refs = [];
      st.points = st.points.slice(0, 4);
      localStorage.setItem('route_state_v1', JSON.stringify(st));
      const rs = JSON.parse(localStorage.getItem('route_set_v1'));
      rs.routes[rs.active].points = st.points;
      if (!meme) rs.routes[rs.active].rid = 'autrerid0001';
      localStorage.setItem('route_set_v1', JSON.stringify(rs));
    }""", [rid, rid_ici])
    ici = ls(fr, 'route_set_v1', 'route_state_v1', 'flight_set_v1')
    c = importer_une_carte(pg, fr, tmp_path, sauvegarde)
    sans_lien(c)
    vue = fr.evaluate("(v) => (0, eval)('(' + v + ')')(doc.cards[doc.cards.length - 1])", VUE)
    assert vue == vue0, (vue, vue0)
    assert [l['name'] for l in c['nav']][:2] == ['AKROTIRI', 'WP1'] and all(l['coord'] for l in c['nav'])       # les lignes de navigation restent, avec leur coordonnée
    assert [r['name'] for r in c['refs']] == ['ÎLE PETRA', 'PONT KARAVOSTASI']       # la référence masquée n'est pas venue ; celles d'ici : aucune
    assert ls(fr, 'route_set_v1', 'route_state_v1', 'flight_set_v1') == ici       # la route d'ici n'a pas bougé
    # rien ne revient à la relecture des routes : la carte reste ce qu'elle est
    fr.evaluate("() => { dgSyncRoutes(); }")
    assert fr.evaluate("(v) => (0, eval)('(' + v + ')')(doc.cards[doc.cards.length - 1])", VUE) == vue0
    assert pg.errs == []


@needs_pw
def test_dg_imported_card_keeps_its_own_references_and_takes_the_ones_here_by_the_usual_rule(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    sauvegarde, vue0, rid = prepare_origine(fr)
    # références d'ici présentes : elles s'ajoutent (règle de toujours), celles de la carte restent, la masquée n'entre pas
    fr.evaluate("""() => {
      const st = JSON.parse(localStorage.getItem('route_state_v1'));
      st.refs = [{ name: 'REF-ICI', lat: 34.7, lon: 33.1, alt: 10, altRef: 'MSL', pid: 'refici000001' }];
      localStorage.setItem('route_state_v1', JSON.stringify(st));
    }""")
    c = importer_une_carte(pg, fr, tmp_path, sauvegarde)
    noms = [r['name'] for r in c['refs']]
    assert noms[0] == 'REF-ICI' and 'ÎLE PETRA' in noms and 'PONT KARAVOSTASI' in noms and len(noms) == 3, noms
    assert [r.get('pid') for r in c['refs']][0] == 'refici000001' and not any(r.get('pid') for r in c['refs'][1:])       # celle d'ici suit le Route Planner d'ici ; celles de la carte sont à elle
    assert 'refsOff' not in c
    # références d'ici absentes : celles de la carte restent, sans pid
    fr.evaluate("""() => { const st = JSON.parse(localStorage.getItem('route_state_v1')); st.refs = []; localStorage.setItem('route_state_v1', JSON.stringify(st)); }""")
    c2 = importer_une_carte(pg, fr, tmp_path, sauvegarde, 'carte2.json')
    assert [r['name'] for r in c2['refs']] == ['ÎLE PETRA', 'PONT KARAVOSTASI'] and not any(r.get('pid') for r in c2['refs'])
    assert pg.errs == []


@needs_pw
def test_dg_imported_card_does_not_list_twice_the_references_the_route_planner_has(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    sauvegarde, _vue0, _rid = prepare_origine(fr)
    mg = lambda lat, lon: fr.evaluate("([a, b]) => toMGRS(a, b)", [lat, lon])
    A, B, C = (34.70, 33.10), (34.80, 33.20), (34.90, 33.30)
    # le Route Planner d'ici : trois références (A est AGL)
    fr.evaluate("""() => {
      const st = JSON.parse(localStorage.getItem('route_state_v1'));
      st.refs = [{ name: 'ALPHA', lat: 34.70, lon: 33.10, alt: 150, altRef: 'AGL', pid: 'refalpha0001' },
                 { name: 'BRAVO', lat: 34.80, lon: 33.20, alt: 20, altRef: 'MSL', pid: 'refbravo0001' },
                 { name: 'CHARLIE', lat: 34.90, lon: 33.30, alt: 30, altRef: 'MSL', pid: 'refcharl0001' }];
      localStorage.setItem('route_state_v1', JSON.stringify(st));
    }""")
    ici = fr.evaluate("() => localStorage.getItem('route_state_v1')")
    # la carte importée : deux des trois références d'ici (A avec une note, B avec des espaces au bord), un nom d'ici à une autre coordonnée, une coordonnée d'ici sous un autre nom, une seconde ligne identique, une coordonnée illisible
    ref = lambda name, coord, alt='', note='': {'name': name, 'coord': coord, 'altitude': alt, 'note': note}
    sav = copy.deepcopy(sauvegarde)
    d = json.loads(sav['keys']['datacard_state_v1'])
    d['cards'] = d['cards'][:1]
    d['cards'][0]['refs'] = [ref('ALPHA', mg(*A), '150 AGL', 'ma note'), ref(' BRAVO ', mg(*B), '20', 'note B'), ref('CHARLIE', mg(*A), '5', 'autre coordonnée'),
                             ref('DELTA', mg(*C), '6', 'autre nom'), ref('ALPHA', mg(*A), '150 AGL', 'seconde ligne'), ref('BRAVO', 'illisible', '', 'sans coordonnée'), ref('BRAVO', '', '', 'vide')]
    d['cards'][0].pop('refsOff', None)
    sav['keys']['datacard_state_v1'] = json.dumps(d)
    n0 = fr.evaluate("() => doc.cards.length")
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'refs.json', sav))
    attendre(fr, "doc.cards.length === %d" % (n0 + 1), 'la carte ajoutée', lu='doc.cards.length', delai=15000)
    refs = fr.evaluate("() => JSON.parse(JSON.stringify(doc.cards[doc.cards.length - 1].refs))")
    simple = [(r['name'], r.get('pid'), r['note']) for r in refs]
    # les trois d'ici d'abord (une ligne chacune), puis les références propres de la carte, dans leur ordre
    assert simple[:3] == [('ALPHA', 'refalpha0001', 'ma note'), ('BRAVO', 'refbravo0001', 'note B'), ('CHARLIE', 'refcharl0001', '')], simple
    assert simple[3:] == [('CHARLIE', None, 'autre coordonnée'), ('DELTA', None, 'autre nom'), ('ALPHA', None, 'seconde ligne'), ('BRAVO', None, 'sans coordonnée'), ('BRAVO', None, 'vide')], simple
    assert sum(1 for r in refs if r['name'] == 'ALPHA' and r.get('pid')) == 1
    # « AGL » une seule fois, à l'altitude de la référence AGL
    cell = fr.evaluate("() => altCell(doc.cards[doc.cards.length - 1].refs[0], doc.cards[doc.cards.length - 1], true)")
    assert cell.count('AGL') == 1 and refs[0]['altitude'] == '150', (cell, refs[0])
    assert fr.evaluate("() => localStorage.getItem('route_state_v1')") == ici       # les références du Route Planner n'ont pas bougé
    assert pg.errs == []


@needs_pw
def test_dg_imported_card_is_converted_to_the_common_units_and_a_card_without_units_is_not(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    assert fr.evaluate("() => JSON.stringify(dgU)") == '{"mass":"kg","distance":"km","altitude":"m"}'
    c1 = copy.deepcopy(C_HAMMER)       # lb, nm, ft
    c1['units'] = {'mass': 'lb', 'distance': 'nm', 'altitude': 'ft'}
    c1['nav'] = [
        {'name': 'A', 'course': '', 'distance': '10', 'altitude': '1500', 'tos': '', 'note': '', 'coord': ''},
        {'name': 'B', 'course': '', 'distance': '20', 'altitude': '1,5', 'tos': '', 'note': '', 'coord': ''},
        {'name': 'C', 'course': '', 'distance': '12 nm', 'altitude': 'FL120', 'tos': '', 'note': '', 'coord': ''},
        {'name': 'D', 'course': '', 'distance': '', 'altitude': '1500 AGL', 'tos': '', 'note': '', 'coord': ''},
        {'name': 'E', 'course': '', 'distance': '0.5', 'altitude': ' 3000 ', 'tos': '', 'note': '', 'coord': ''}]
    c1['refs'] = [{'name': 'R1', 'coord': '', 'altitude': '300', 'note': ''}, {'name': 'R2', 'coord': '', 'altitude': 'FL050', 'note': ''}]
    sans = copy.deepcopy(c1)
    del sans['units']       # le fichier ne disait pas ses unités : rien ne se convertit, masses comprises
    sans['flight']['callsign'] = 'SANSUNITE'
    sav = travail(cartes=(c1,))
    ds = json.loads(sav['keys']['datacard_state_v1'])
    ds['cards'].append(sans)
    sav['keys']['datacard_state_v1'] = json.dumps(ds)
    donner(pg, fr, '#pk-imp-file', ecrire(tmp_path, 'unites.json', sav))
    attendre(fr, ATTENTE_PICK, 'la liste', delai=15000)
    cocher(fr, 0, 1)
    fr.click('#pick-go')
    attendre(fr, FERME_PICK, 'la liste fermée')
    cartes = fr.evaluate("() => JSON.parse(JSON.stringify(doc.cards.slice(-2)))")
    c, s = cartes
    assert [l['altitude'] for l in c['nav']] == ['457', '0', 'FL120', '1500 AGL', '914'], [l['altitude'] for l in c['nav']]       # ft → m, à l'unité ; un texte reste
    assert [l['distance'] for l in c['nav']] == ['18.5', '37', '12 nm', '', '0.9'], [l['distance'] for l in c['nav']]       # nm → km, au dixième
    assert [r['altitude'] for r in c['refs'] if r['name'] in ('R1', 'R2')] == ['91', 'FL050']       # (celles du Route Planner d'ici s'ajoutent en tête, par leur règle)
    assert c['fuel']['amount'] == '907.2' and c['units'] == {'mass': 'kg', 'distance': 'km', 'altitude': 'm'}
    assert s['flight']['callsign'] == 'SANSUNITE' and s['fuel']['amount'] == '2000' and [l['altitude'] for l in s['nav']] == ['1500', '1,5', 'FL120', '1500 AGL', ' 3000 '] and [l['distance'] for l in s['nav']][0] == '10', s['nav']
    assert [r['altitude'] for r in s['refs'] if r['name'] in ('R1', 'R2')] == ['300', 'FL050'] and s['units'] == {'mass': 'kg', 'distance': 'km', 'altitude': 'm'}
    # l'autre sens : une carte en m / km, des unités communes en ft / NM
    r = fr.evaluate("""() => {
      const old = JSON.stringify(dgU);
      Object.assign(dgU, { mass: 'lb', distance: 'nm', altitude: 'ft' });
      const k = newCard(); k.units = { mass: 'kg', distance: 'km', altitude: 'm' };
      k.nav = [{ name: 'A', course: '', distance: '18.52', altitude: '457', tos: '', note: '', coord: '' }, { name: 'B', course: '', distance: '', altitude: 'FL120', tos: '', note: '', coord: '' }];
      k.refs = [{ name: 'R', coord: '', altitude: '91', note: '' }];
      k.fuel.amount = '907.2';
      dgCardUnits(k);
      Object.assign(dgU, JSON.parse(old));
      return [k.nav.map(l => l.distance + '|' + l.altitude), k.refs[0].altitude, k.fuel.amount, k.units];
    }""")
    assert r == [['10|1499', '|FL120'], '299', '2000', {'mass': 'lb', 'distance': 'nm', 'altitude': 'ft'}], r
    assert pg.errs == []


@needs_pw
def test_dg_pick_list_and_a_work_file_with_an_unreadable_route_set(browser, tmp_path):
    # un nom de route qui porte du HTML s'affiche en texte, au Route Planner
    pg, fr = ouvrir(browser, 'rp')
    piege = dict(R_B, name='<img src=x onerror="window.__piege=1">GRAS')
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'html.json', travail(routes=(R_A, piege))))
    attendre(fr, ATTENTE_PICK, 'la liste', delai=15000)
    assert [l['nom'] for l in pick(fr)['lignes']][1] == '<img src=x onerror="window.__piege=1">GRAS'
    assert fr.evaluate("() => [document.querySelectorAll('#pick-list img').length, window.__piege === undefined]") == [0, True]
    pg.keyboard.press('Escape')
    # une clé route_set_v1 illisible, sans route_state_v1 : « Aucune route… », rien ne change
    avant = ls(fr, *AUTRES, 'route_set_v1', 'route_state_v1')
    brisee = travail(routes=None)
    brisee['keys']['route_set_v1'] = '{pas du json'
    donner(pg, fr, '#imp-route-file', ecrire(tmp_path, 'brisee.json', brisee))
    attendre(fr, "document.querySelector('.toast.show, #mp-toast.show') !== null", 'le refus', delai=15000)
    assert toast(fr) == '⚠ Aucune route dans cette sauvegarde.', toast(fr)
    assert ls(fr, *AUTRES, 'route_set_v1', 'route_state_v1') == avant and fr.evaluate("() => document.getElementById('pick-modal').hidden")
    assert pg.errs == []


@needs_pw
def test_dg_window_says_when_the_routes_of_a_work_file_are_on_another_theatre(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
    fr.click('#pk-imp-window')
    attendre(fr, "!document.getElementById('import-modal').hidden", 'la fenêtre ouverte')
    th = fr.evaluate("() => dgCommonTheatre()")
    autre = 'Caucasus' if th != 'Caucasus' else 'Syria'
    avant = ls(fr, 'route_set_v1', 'route_state_v1', 'datacard_state_v1')
    with pg.expect_file_chooser() as fc:
        fr.click('#bi-file-btn')
    fc.value.set_files(ecrire(tmp_path, 'ailleurs.json', travail(routes=[dict(R_A, theatre=autre), dict(R_B, theatre=autre)], briefing=None, state=False)))
    attendre(fr, "document.querySelector('.toast.show, #mp-toast.show') !== null", 'le refus', delai=15000)
    assert toast(fr) == '⚠ Les routes de cette sauvegarde sont sur un autre théâtre.', toast(fr)
    assert fr.evaluate("() => document.getElementById('bi-file-name').textContent") != 'ailleurs.json' and ls(fr, 'route_set_v1', 'route_state_v1', 'datacard_state_v1') == avant
    # ni briefing ni route : le refus d'avant
    with pg.expect_file_chooser() as fc:
        fr.click('#bi-file-btn')
    fc.value.set_files(ecrire(tmp_path, 'rien.json', travail(routes=None, briefing=None)))
    attendre(fr, "(document.querySelector('.toast.show, #mp-toast.show') || {}).textContent === '⚠ Aucun briefing ni route dans cette sauvegarde.'", 'le refus d\'avant', lu="(document.querySelector('.toast.show, #mp-toast.show') || {}).textContent", delai=15000)
    assert pg.errs == []
