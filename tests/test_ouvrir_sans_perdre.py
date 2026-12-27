"""« Ouvrir » ne fait plus perdre le travail : ouvrir le fichier (ou le lien) d'un autre sur un travail en cours demande d'abord d'ajouter ses vols ou de remplacer, et le dernier travail remplacé ou effacé se reprend.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, le stockage et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py).
R2 quand la question paraît, R3 la question, R4 quand on ne peut pas ajouter, R5 annuler, R6 le calcul de l'ajout puis l'ajout, R7 remplacer et le travail d'avant, R8 revenir ; C4 la tenue à 1 280 et 360 px et les contrastes."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_fichier_presets_kneeboard import IDB_B64, IDB_PUT, restore, save_work  # noqa: E402
from test_kneeboard import IDB_KEYS  # noqa: E402
from test_partage_mission import FauxRR, UUID, rr_shell  # noqa: E402
from test_partage_mission import CTX as CTX_PARTAGE  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
FORMAT = 'dcs-mission-plan-work-v1'
EX = json.loads((ROOT / 'samples' / 'example_work_fr.json').read_text(encoding='utf-8'))['keys']
F0 = json.loads(EX['flight_set_v1'])['flights'][0]
R0 = json.loads(EX['route_set_v1'])['routes'][0]
S0 = json.loads(EX['route_state_v1'])
C0 = json.loads(EX['datacard_state_v1'])['cards'][0]
TOAST = "() => document.getElementById('toast').textContent"
# tout le stockage du navigateur, sauf ce que l'application tient hors du travail et qui bouge seul
STOCK = "() => { const o = {}; Object.keys(localStorage).forEach(k => { o[k] = localStorage.getItem(k); }); return o; }"
CLES = "() => { const o = {}; SUITE_KEYS.forEach(k => { const v = localStorage.getItem(k); if (v !== null) o[k] = v; }); return o; }"
ASK = "!document.getElementById('mp-ask-modal').hidden"
PREV = "!document.getElementById('mp-prev-modal').hidden"
# la base du travail d'avant : la seule entrée, ou null (la base n'est pas créée par la lecture du test)
ENTREE = """async () => { const dbs = await indexedDB.databases(); if (!dbs.some(d => d.name === 'mp_work_prev_v1')) return null;
  return new Promise(res => { const rq = indexedDB.open('mp_work_prev_v1'); rq.onsuccess = () => { const db = rq.result, g = db.transaction('work').objectStore('work').getAll();
    g.onsuccess = () => { db.close(); res(g.result.length === 0 ? null : g.result.length === 1 ? g.result[0] : 'plusieurs'); }; }; rq.onerror = () => res('illisible'); }); }"""
LIGNES = """() => Array.from(document.querySelectorAll('#mp-ask-list li')).map(li => ({ nom: li.querySelector('b').textContent, ligne: li.querySelector('small').textContent,
  coche: li.querySelector('input').checked, pris: li.querySelector('small').classList.contains('mp-ask-w') }))"""


def j(o):
    return json.dumps(o, ensure_ascii=False, separators=(',', ':'))


def route(rid, name, dlat=0.0, theatre='Syria'):
    r = copy.deepcopy(R0)
    r.update(rid=rid, name=name, theatre=theatre)
    for i, p in enumerate(r['points']):
        p['lat'] = round(p['lat'] + dlat, 4)
        p['pid'] = (rid + 'p%02d' % i)[-12:]
    return r


def flight(fcid, name, r=None, **plus):
    f = copy.deepcopy(F0)
    f.update(fcId=fcid, name=name)
    f.pop('routeLink', None)
    if r:
        f['routeLink'] = {'rid': r['rid'], 'name': r['name']}
    f.update(plus)
    return f


def card(f):
    c = copy.deepcopy(C0)
    c['gsId'] = f['fcId']
    c['flight']['callsign'] = f['name']
    c.pop('rid', None)
    if f.get('routeLink'):
        c['rid'] = f['routeLink']['rid']
    return c


def work(flights, routes, cards=None, op=None, theatre='Syria', active=0, **plus):
    """Les clés d'un travail : des vols, des routes, leurs datacards, le théâtre et (op) un briefing."""
    k = {'flight_set_v1': j({'format': 'dcs-flight-set-v1', 'theatre': theatre, 'flights': flights}),
         'mp_theatre_v1': j({'theatre': theatre})}
    if routes:
        k['route_set_v1'] = j({'format': 'dcs-route-set-v1', 'active': active, 'routes': routes})
        st = copy.deepcopy(S0)
        st.update(name=routes[active]['name'], points=routes[active]['points'], theatre=theatre)
        k['route_state_v1'] = j(st)
    k['datacard_state_v1'] = j({'format': 'dcs-datacard-v1', 'mode': 'day', 'cards': [card(f) for f in flights] if cards is None else cards})
    if op:
        b = json.loads(EX['briefing_state_v2'])
        b['meta']['operation'] = op
        k['briefing_state_v2'] = j(b)
    k.update(plus)
    return k


def doc(keys, kb=None):
    d = {'format': FORMAT, 'createdAt': '2026-12-20T10:00:00.000Z', 'version': 'x', 'theatre': None, 'keys': keys}
    if kb:
        d['kneeboard'] = kb
    return json.dumps(d, ensure_ascii=False)


RA, RB = route('routealpha01', 'ALPHA RTE'), route('routebravo01', 'BRAVO RTE', .1)
RC, RD = route('routecharl01', 'CHARLIE RTE', .2), route('routedelta01', 'DELTA RTE', .3)
ALFA, BRAVO = flight('faaa', 'ALFA', RA), flight('fbbb', 'BRAVO', RB)
CHARLIE, DELTA, ECHO = flight('fccc', 'CHARLIE', RC), flight('fddd', 'DELTA', RD), flight('feee', 'ECHO', RD)


def mien():
    """Le travail en place : deux vols et tout ce que « Ajouter » ne doit pas toucher."""
    return work([ALFA, BRAVO], [RA, RB], op='MINE', recon_state_v1=EX['recon_state_v1'], fc_state_v1='{"v":2,"sel":{"f":0,"u":0}}',
                route_layers_v1=j({'format': 'dcs-route-layers-v1', 'layers': [{'id': 'l1', 'name': 'calque', 'shapes': []}]}),
                trame_mc_v1=j({'v': 1, 'marks': {'x': 1}}), trame_fl_v1=j({'v': 1, 'marks': {'y': 1}}), mp_units_v1='{"distance":"km"}')


def leur(**kw):
    return work([CHARLIE, DELTA, ECHO], [RC, RD], op='THEIRS', **kw)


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
    for liste in (CONTEXTS, CTX_PARTAGE):
        while liste:
            try:
                liste.pop().close()
            except Exception:
                pass


def shell(br, w=1280, h=800, lang='fr', seed=None, touch=False):
    """Le shell ouvert seul, en file: ; seed : { clé: texte } posées avant le premier chargement."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True, **kw)
    d = dict(seed or {}, lang_v1=lang)
    ctx.add_init_script("(() => { try { if (window === window.top && !sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } } catch (e) {} })()" % json.dumps(d))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    return pg


def ouvrir(pg, bouton=None):
    """« Ouvrir… » : s'il y a un travail d'avant à proposer, rend 'avant' (la fenêtre est ouverte) ; sinon le sélecteur de fichier s'ouvre."""
    avant = pg.evaluate('() => { const i = suitePrevInfo(); return !!i && i.sig !== suiteContentSig(suiteRead(SUITE_PREV_KEYS)); }')
    if avant:
        (bouton or pg.locator('#btn-work-open')).click()
        attendre(pg, PREV, 'la fenêtre « Ouvrir un travail »')
    return 'avant' if avant else None


def choisir(pg, texte, name='frappe.json', bouton=None):
    """L'entrée « fichier choisi » : « Ouvrir… », puis le sélecteur (par « Choisir un fichier… » quand la fenêtre du travail d'avant paraît d'abord)."""
    deux = ouvrir(pg, bouton)
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); window.__n = showToast._n || 0; }")
    with pg.expect_file_chooser() as fc:
        if deux:
            pg.click('#mp-prev-file')
        else:
            (bouton or pg.locator('#btn-work-open')).click()
    fc.value.set_files({'name': name, 'mimeType': 'application/json', 'buffer': texte.encode('utf-8')})


def question(pg):
    attendre(pg, ASK, "la question « vous avez déjà un travail en cours »", delai=30000)


def apres_toast(pg):
    """Un nouveau toast depuis le dernier geste (choisir, cliquer) ; rend son texte."""
    attendre(pg, "(showToast._n || 0) > window.__n && document.getElementById('toast').classList.contains('show')", 'un nouveau toast', lu=TOAST[6:], delai=30000)
    return pg.evaluate(TOAST)


def clic(pg, sel):
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); window.__n = showToast._n || 0; }")
    pg.click(sel)


def sans_toast_restaurer(pg):
    """Le toast « Restaurer » est parti (on ne veut pas des deux gestes d'une même restauration)."""
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); SUITE.restore = null; }")


def garde_ecrite(pg):
    """La file des mises de côté est vide, celles qu'une écriture finie a fait ajouter comprises."""
    pg.evaluate('async () => { let p; do { p = SUITE.prevQ; await p; } while (p !== SUITE.prevQ); return true; }')


def ferme(pg):
    attendre(pg, "document.getElementById('mp-ask-modal').hidden && document.getElementById('mp-prev-modal').hidden", 'les deux fenêtres fermées')


def vols(keys):
    return json.loads(keys['flight_set_v1'])['flights']


def routes(keys):
    return json.loads(keys['route_set_v1'])['routes']


def cartes(keys):
    return json.loads(keys['datacard_state_v1'])['cards']


def calc(pg, cur, theirs, picked):
    """suiteAddPlan, sans écran."""
    return pg.evaluate('([c, f, p]) => suiteAddPlan(c, f, p)', [cur, theirs, picked])


def etat(pg, cur, theirs):
    return pg.evaluate('([c, f]) => { const s = suiteAddState(c, f); return { can: s.can, other: s.other, taken: s.taken, n: s.flights.length, myTh: s.myTh, fileTh: s.fileTh }; }', [cur, theirs])


# ---------------------------------------------------------------- R6 : le calcul, sans écran

def test_r6_le_calcul_de_l_ajout(browser):
    """R6, points 1, 2, 5 : les vols et les cartes à la fin, les routes à la fin, les identifiants déjà pris, deux vols d'une même route, un nom déjà pris ; seules les clés qui changent sont rendues."""
    pg = shell(browser)
    mine = work([ALFA, BRAVO], [RA, RB])
    p = calc(pg, mine, work([CHARLIE, DELTA, ECHO], [RC, RD]), [0, 1, 2])
    assert sorted(p['next']) == ['datacard_state_v1', 'flight_set_v1', 'route_set_v1'] and p['names'] == ['CHARLIE', 'DELTA', 'ECHO'] and p['replaced'] == 0 and p['leftOut'] == 0
    assert vols(p['next']) == [ALFA, BRAVO, CHARLIE, DELTA, ECHO] and routes(p['next']) == [RA, RB, RC, RD]       # DELTA et ECHO : une seule route
    assert json.loads(p['next']['route_set_v1'])['active'] == 0 and cartes(p['next']) == [card(f) for f in (ALFA, BRAVO, CHARLIE, DELTA, ECHO)]
    # fcId et rid déjà pris par un des vôtres qui reste : contenu égal, le vol suit votre route, rien n'est ajouté
    twin = flight('faaa', 'ZOULOU', RA)
    p = calc(pg, mine, work([twin], [RA]), [0])
    f = vols(p['next'])[2]
    assert sorted(p['next']) == ['datacard_state_v1', 'flight_set_v1'] and f['fcId'] not in ('faaa', 'fbbb') and re.fullmatch(r'f[a-z0-9]{12}', f['fcId'])
    assert f['routeLink'] == {'rid': 'routealpha01', 'name': 'ALPHA RTE'} and dict(f, fcId='faaa') == twin
    c = cartes(p['next'])
    assert c[:2] == [card(ALFA), card(BRAVO)] and c[2]['gsId'] == f['fcId'] and c[2]['rid'] == 'routealpha01'
    # contenu différent : la route ajoutée prend un rid neuf, porté au lien et à la datacard ; la vôtre ne change pas
    autre = route('routealpha01', 'ALPHA AUTRE', 1.0)
    p = calc(pg, mine, work([flight('faaa', 'ZOULOU', autre)], [autre]), [0])
    r = routes(p['next'])
    assert r[:2] == [RA, RB] and len(r) == 3 and r[2]['rid'] not in ('routealpha01', 'routebravo01') and dict(r[2], rid='routealpha01') == autre
    f = vols(p['next'])[2]
    assert f['routeLink']['rid'] == r[2]['rid'] == cartes(p['next'])[2]['rid'] and cartes(p['next'])[2]['gsId'] == f['fcId']
    # un nom pris (casse et espaces de bord ignorés) : le premier des vôtres de ce nom est remplacé à sa place, sa datacard part, sa route reste
    nouveau = flight('fzzz', ' alfa ', RC)
    assert etat(pg, mine, work([nouveau, CHARLIE], [RC]))['taken'] == [True, False]
    p = calc(pg, mine, work([nouveau], [RC]), [0])
    assert p['replaced'] == 1 and vols(p['next']) == [nouveau, BRAVO] and routes(p['next']) == [RA, RB, RC] and cartes(p['next']) == [card(BRAVO), card(nouveau)]
    # un vol sans nom ne heurte jamais
    anon = flight('fyyy', '', RC)
    assert etat(pg, work([flight('fqqq', '', RA)], [RA]), work([anon], [RC]))['taken'] == [False]
    assert not pg.errs, pg.errs


def test_r6_la_route_active_les_douze_routes_et_la_datacard(browser):
    """R6, points 3, 4, 5 : la route active ne bouge pas ; route active vide prise ; sans jeu de routes ; la 13e route ; route introuvable ; datacard absente ou illisible chez vous."""
    pg = shell(browser)
    theirs = work([CHARLIE], [RC])
    # la route active vide que ne suit aucun vol : la première route ajoutée prend sa place, dans le jeu et dans route_state_v1
    vide = dict(RA, rid='routevide001', name='', points=[])
    p = calc(pg, work([flight('faaa', 'ALFA')], [vide, RB]), theirs, [0])
    assert routes(p['next']) == [RC, RB]
    st = json.loads(p['next']['route_state_v1'])
    assert st['name'] == 'CHARLIE RTE' and st['points'] == RC['points']
    # suivie par un de vos vols : elle reste
    p = calc(pg, work([flight('faaa', 'ALFA', vide)], [vide]), theirs, [0])
    assert routes(p['next']) == [vide, RC] and 'route_state_v1' not in p['next']
    # pas de jeu, route_state_v1 porte une route : elle devient la route 1 du jeu
    seul = work([flight('faaa', 'ALFA')], [RA])
    del seul['route_set_v1']
    p = calc(pg, seul, theirs, [0])
    r = routes(p['next'])
    assert len(r) == 2 and r[0]['name'] == 'ALPHA RTE' and r[0]['points'] == RA['points'] and r[1] == RC and 'route_state_v1' not in p['next']
    # douze routes par théâtre : au-delà, le vol arrive avec sa copie de route, sans routeLink ; une route d'un autre théâtre ne compte pas
    onze = [route('routeplein%02d' % i, 'R%02d' % i, i / 100) for i in range(11)] + [route('routeautre01', 'CAUC', 0, 'Caucasus')]
    mine = work([flight('faaa', 'ALFA', onze[0])], onze)
    p = calc(pg, mine, work([CHARLIE, DELTA, ECHO], [RC, RD]), [0, 1, 2])
    f = vols(p['next'])
    assert len(routes(p['next'])) == 13 and routes(p['next'])[-1] == RC and p['leftOut'] == 1
    assert f[1]['routeLink']['rid'] == 'routecharl01' and all('routeLink' not in x and x['route'] == F0['route'] for x in f[2:])
    assert [c.get('rid') for c in cartes(p['next'])[1:]] == ['routecharl01', None, None]
    # la route liée introuvable au fichier : pas de routeLink, rien n'est compté
    p = calc(pg, work([ALFA], [RA]), work([CHARLIE], [RD]), [0])
    assert 'routeLink' not in vols(p['next'])[1] and p['leftOut'] == 0 and 'route_set_v1' not in p['next']
    # aucune datacard chez vous : le document naît de celui du fichier avec les seules cartes ajoutées ; la vôtre illisible : intacte
    nu = work([ALFA], [RA])
    del nu['datacard_state_v1']
    d = json.loads(calc(pg, nu, work([CHARLIE, DELTA], [RC, RD]), [1])['next']['datacard_state_v1'])
    assert d == {'format': 'dcs-datacard-v1', 'mode': 'day', 'cards': [card(DELTA)]}
    casse = dict(work([ALFA], [RA]), datacard_state_v1='{cassé')
    assert 'datacard_state_v1' not in calc(pg, casse, theirs, [0])['next']
    assert not pg.errs, pg.errs


def test_r4_quand_on_ne_peut_pas_ajouter(browser):
    """R4 : aucun vol lisible, feuille des vols illisible, groupes restés dans un ancien fc_state_v1, autre théâtre ; votre théâtre est celui de la feuille, sinon mp_theatre_v1, sinon celui du fichier est pris."""
    pg = shell(browser)
    theirs = work([CHARLIE], [RC])
    mine = work([ALFA], [RA])
    assert etat(pg, mine, theirs)['can'] is True
    assert etat(pg, mine, work([], []))['can'] is False
    assert etat(pg, mine, {'briefing_state_v2': EX['briefing_state_v2']})['can'] is False
    assert etat(pg, dict(mine, flight_set_v1='{cassé'), theirs)['can'] is False
    assert etat(pg, {'fc_state_v1': j({'v': 1, 'state': {'flights': [{'name': 'VIEUX'}]}})}, theirs)['can'] is False
    cauc = work([ALFA], [], theatre='Caucasus')
    assert etat(pg, cauc, theirs) == {'can': False, 'other': True, 'taken': [False], 'n': 1, 'myTh': 'Caucasus', 'fileTh': 'Syria'}
    assert calc(pg, cauc, theirs, [0]) is None
    assert etat(pg, {'mp_theatre_v1': j({'theatre': 'Caucasus'})}, theirs)['can'] is False
    seul = {'briefing_state_v2': EX['briefing_state_v2']}
    assert etat(pg, seul, theirs)['can'] is True
    p = calc(pg, seul, theirs, [0])
    assert json.loads(p['next']['mp_theatre_v1']) == {'theatre': 'Syria'} and json.loads(p['next']['flight_set_v1'])['theatre'] == 'Syria' and routes(p['next']) == [RC]


# ---------------------------------------------------------------- R2 : quand la question paraît

def test_r2_quand_la_question_parait_par_un_fichier(browser):
    """R2, C5 : un travail non sauvegardé, la question ; rien à perdre, travail sauvegardé, fichier au même contenu, fichier refusé ou de bibliothèques seules : le parcours d'aujourd'hui."""
    autre = doc(leur())

    def sans_question(pg, texte, debut='Travail ouvert : frappe.json'):
        choisir(pg, texte)
        assert apres_toast(pg).startswith(debut), pg.evaluate(TOAST)
        assert not pg.evaluate('() => ' + ASK)
        sans_toast_restaurer(pg)

    # rien
    pg = shell(browser)
    sans_question(pg, autre)
    # un travail non sauvegardé : la question, et rien n'est écrit tant qu'on n'a pas répondu
    pg = shell(browser, seed=mien())
    avant = pg.evaluate(CLES)
    choisir(pg, autre)
    question(pg)
    assert pg.evaluate(CLES) == avant and pg.evaluate(ENTREE) is None
    clic(pg, '#mp-ask-cancel')
    ferme(pg)
    # un fichier refusé, des bibliothèques seules : comme aujourd'hui
    choisir(pg, 'pas du json')
    assert apres_toast(pg) and not pg.evaluate('() => ' + ASK) and pg.evaluate(CLES) == avant
    choisir(pg, doc({'fc_presets_v1': '{"v":1,"mine":{}}'}))
    apres_toast(pg)
    assert not pg.evaluate('() => ' + ASK) and pg.evaluate(CLES)['flight_set_v1'] == avant['flight_set_v1']
    # le même contenu que le vôtre (réglages à part)
    memes = {k: v for k, v in pg.evaluate(CLES).items() if k not in ('mp_units_v1', 'fc_presets_v1')}
    sans_question(pg, doc(memes))
    # sauvegardé
    pg = shell(browser, seed=mien())
    save_work(pg)
    attendre(pg, "suiteSaveState() === 's'", 'le travail sauvegardé')
    sans_question(pg, autre)
    assert pg.evaluate(CLES)['flight_set_v1'] == leur()['flight_set_v1']
    # après « Tout effacer » : plus de travail
    pg = shell(browser, seed=mien())
    clic(pg, '#btn-work-clear')
    pg.click('#ui-confirm-ok')
    apres_toast(pg)
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    sans_question(pg, autre)
    assert not pg.errs, pg.errs


@pytest.mark.parametrize('cas', ['rien', 'non_sauvegarde', 'sauvegarde', 'efface', 'identique'])
def test_r2_quand_la_question_parait_par_le_lien(browser, cas):
    """R2 : par le lien d'un partage, la question paraît dès qu'il y a un travail, sauvegardé ou non."""
    rr = FauxRR()
    rr.depot = (200, doc(leur()))
    pg = rr_shell(browser, rr, seed=None if cas == 'rien' else (leur() if cas == 'identique' else mien()))
    if cas == 'sauvegarde':
        save_work(pg)
        attendre(pg, "suiteSaveState() === 's'", 'le travail sauvegardé')
    if cas == 'efface':
        pg.click('#btn-work-clear')
        pg.click('#ui-confirm-ok')
        attendre(pg, "!!SUITE.restore && !suiteGet('flight_set_v1')", 'le travail effacé')
        sans_toast_restaurer(pg)
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); window.__n = showToast._n || 0; }")
    pg.evaluate('(id) => suiteShareOpenLink(id)', UUID)
    if cas in ('non_sauvegarde', 'sauvegarde'):
        question(pg)
        assert pg.inner_text('#mp-ask-has').startswith('« travail partagé » contient 3 vols et un briefing, sur Syrie.')
    else:
        assert apres_toast(pg).startswith('Travail ouvert : travail partagé') and not pg.evaluate('() => ' + ASK)
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- R3, R6 : ajouter

def test_r3_r6_ajouter_deux_vols_sur_trois_puis_restaurer(browser):
    """R3, R6, C3 : la fenêtre, deux vols cochés sur trois ; après « Ajouter », chaque clé hors portée est à l'octet et chacun de vos vols, routes et cartes est identique ; « Restaurer » rend tout."""
    mine = mien()
    pg = shell(browser, seed=mine)
    avant = pg.evaluate(STOCK)
    choisir(pg, doc(leur(recon_state_v1='{"autre":"recon"}', mp_units_v1='{"distance":"nm"}')))
    question(pg)
    assert pg.inner_text('#mp-ask-title').lower() == 'vous avez déjà un travail en cours'
    assert pg.inner_text('#mp-ask-has') == '« frappe.json » contient 3 vols et un briefing, sur Syrie.'
    detail = '2 × Mi-24P · route, radios, emport, datacard'
    assert pg.evaluate(LIGNES) == [{'nom': n, 'ligne': detail, 'coche': True, 'pris': False} for n in ('CHARLIE', 'DELTA', 'ECHO')]
    assert pg.inner_text('#mp-ask-note') == 'Ajouter ne touche ni à votre briefing, ni à vos calques. Si vous remplacez, votre travail actuel reste sous « Ouvrir… ».'
    assert pg.evaluate('() => document.activeElement.id') == 'mp-ask-cancel' and pg.text_content('#mp-ask-add') == 'Ajouter 3 vols'
    boxes = pg.locator('#mp-ask-list input')
    for i in range(3):
        boxes.nth(i).uncheck()
    assert pg.text_content('#mp-ask-add') == 'Ajouter' and pg.is_disabled('#mp-ask-add')
    boxes.nth(0).check()
    assert pg.text_content('#mp-ask-add') == 'Ajouter 1 vol'
    boxes.nth(1).check()
    assert pg.text_content('#mp-ask-add') == 'Ajouter 2 vols'
    # la fenêtre suit la langue, les cases gardent leur état
    pg.evaluate("() => setLang('en')")
    assert pg.inner_text('#mp-ask-has') == '“frappe.json” holds 3 flights and a briefing, on Syria.' and pg.text_content('#mp-ask-add') == 'Add 2 flights'
    assert [x['coche'] for x in pg.evaluate(LIGNES)] == [True, True, False]
    pg.evaluate("() => setLang('fr')")
    clic(pg, '#mp-ask-add')
    assert apres_toast(pg).startswith('2 vols ajoutés : CHARLIE, DELTA') and pg.evaluate("() => document.querySelector('#toast button').textContent") == 'Restaurer'
    apres = pg.evaluate(STOCK)
    changees = sorted(k for k in set(avant) | set(apres) if avant.get(k) != apres.get(k) and k != 'mp_work_saved_v1')
    assert changees == ['datacard_state_v1', 'flight_set_v1', 'route_set_v1'], changees
    assert vols(apres) == [ALFA, BRAVO, CHARLIE, DELTA] and routes(apres) == [RA, RB, RC, RD] and cartes(apres) == [card(f) for f in (ALFA, BRAVO, CHARLIE, DELTA)]
    assert pg.evaluate(ENTREE) is None and pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')") is None       # rien n'est remplacé : rien n'est gardé
    restore(pg)
    rendu = pg.evaluate(STOCK)
    assert {k: rendu.get(k) for k in mine} == mine
    assert not pg.errs, pg.errs


def test_r3_un_nom_pris_coche_remplace_le_votre_et_garde_le_travail_d_avant(browser):
    """R3, R7 : la ligne d'un nom pris est décochée et le dit ; cochée, elle remplace le vôtre, et le travail d'avant est gardé."""
    pg = shell(browser, seed=mien())
    nouveau = flight('fzzz', 'Alfa ', RC)
    choisir(pg, doc(work([nouveau, CHARLIE], [RC])))
    question(pg)
    l = pg.evaluate(LIGNES)
    assert l[0] == {'nom': 'Alfa', 'ligne': 'Vous avez déjà un vol de ce nom : le cocher remplace le vôtre', 'coche': False, 'pris': True} and l[1]['coche'] is True
    assert pg.text_content('#mp-ask-add') == 'Ajouter 1 vol'
    pg.locator('#mp-ask-list input').nth(0).check()
    clic(pg, '#mp-ask-add')
    assert apres_toast(pg).startswith('2 vols ajoutés : Alfa, CHARLIE')
    k = pg.evaluate(CLES)
    assert vols(k) == [nouveau, BRAVO, CHARLIE] and routes(k) == [RA, RB, RC] and cartes(k) == [card(BRAVO), card(nouveau), card(CHARLIE)]
    garde_ecrite(pg)
    e = pg.evaluate(ENTREE)
    assert e['cause'] == 'replaced' and e['keys']['flight_set_v1'] == mien()['flight_set_v1'] and e['keys']['mp_theatre_v1'] == mien()['mp_theatre_v1']
    assert not pg.errs, pg.errs


def test_r4_un_autre_theatre_la_fenetre_sans_liste(browser):
    pg = shell(browser, seed=work([ALFA], [route('routecauc001', 'CAUC', 0, 'Caucasus')], theatre='Caucasus'))
    choisir(pg, doc(leur()))
    question(pg)
    assert pg.evaluate("() => ['mp-ask-list', 'mp-ask-add'].map(i => document.getElementById(i).getClientRects().length)") == [0, 0]
    assert pg.inner_text('#mp-ask-note') == ('Votre travail est sur Caucase : les vols de celui-ci ne peuvent pas s’y ajouter. Si vous remplacez, votre travail actuel reste sous « Ouvrir… ».')
    clic(pg, '#mp-ask-replace')
    assert apres_toast(pg).startswith('Travail ouvert : frappe.json')
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- R5 : annuler

def test_r5_annuler_n_ecrit_rien(browser):
    """R5, des deux fenêtres : Annuler, la croix, Échap, le fond (sourd pendant 400 ms), le retour du téléphone ; rien n'est écrit et le focus revient."""
    pg = shell(browser, seed=mien())
    avant = pg.evaluate(STOCK)
    texte = doc(leur(), kb={'kbleur': {'title': 't', 'jpeg': 'QUJD'}})

    def rien():
        ferme(pg)
        assert pg.evaluate(STOCK) == avant and pg.evaluate(ENTREE) is None and not pg.evaluate("async () => (await indexedDB.databases()).some(d => d.name === 'mp_kneeboard_v1')")

    for geste in ('cancel', 'croix', 'echap', 'fond', 'retour'):
        choisir(pg, texte)
        question(pg)
        if geste == 'cancel':
            pg.click('#mp-ask-cancel')
        elif geste == 'croix':
            pg.click('#mp-ask-close')
        elif geste == 'echap':
            pg.keyboard.press('Escape')
        elif geste == 'fond':
            assert pg.evaluate("() => { SUITE.winAt = performance.now(); document.getElementById('mp-ask-backdrop').click(); return " + ASK + "; }")
            attendre(pg, 'performance.now() - SUITE.winAt > 400', 'les 400 ms passées')
            pg.mouse.click(5, 5)
        else:
            attendre(pg, "NAV.h === 1 && !NAV.pending && !!history.state && history.state.mp === 1", "l'entrée d'historique de la fenêtre posée")
            pg.evaluate('() => history.back()')
        rien()
        assert pg.evaluate('() => document.activeElement.id') == 'btn-work-open', geste
    # le piège de Tab : le focus reste dans la fenêtre
    choisir(pg, texte)
    question(pg)
    vus = set()
    for _ in range(9):
        pg.keyboard.press('Tab')
        vus.add(pg.evaluate("() => document.getElementById('mp-ask-modal').contains(document.activeElement) && (document.activeElement.id || document.activeElement.type)"))
    assert False not in vus and {'mp-ask-close', 'checkbox', 'mp-ask-cancel', 'mp-ask-replace', 'mp-ask-add'} <= vus, vus
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- R7, R8 : remplacer, revenir

def test_r7_r8_remplacer_recharger_revenir_images_comprises(browser):
    """R7, R8 : « Remplacer », un rechargement, puis « Revenir » : les clés à l'octet, les images du kneeboard gardées par le ménage du démarrage, l'indicateur de sauvegarde, et « Restaurer » après chacun des deux gestes."""
    mine = work([flight('faaa', 'ALFA', RA, kneeboard=[{'id': 'kbmine', 'src': 'img'}])], [RA], op='MINE')
    pg = shell(browser, seed=mine)
    pg.evaluate(IDB_PUT, ['kbmine', 'QUJDRA==', 'page'])
    theirs = leur()
    choisir(pg, doc(theirs))
    question(pg)
    clic(pg, '#mp-ask-replace')
    assert apres_toast(pg).startswith('Travail ouvert : frappe.json')
    assert pg.evaluate(CLES)['flight_set_v1'] == theirs['flight_set_v1']
    garde_ecrite(pg)
    info = json.loads(pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')"))
    assert info['op'] == 'MINE' and info['n'] == 1 and info['kb'] == ['kbmine'] and info['cause'] == 'replaced'
    # « Restaurer » après « Remplacer »
    restore(pg)
    garde_ecrite(pg)
    assert {k: pg.evaluate(CLES).get(k) for k in mine} == mine
    choisir(pg, doc(theirs))
    question(pg)
    clic(pg, '#mp-ask-replace')
    apres_toast(pg)
    garde_ecrite(pg)
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='shell')
    pg.evaluate('() => SUITE.kbClean.then(() => true)')
    assert pg.evaluate(IDB_KEYS) == ['kbmine']
    pg.evaluate('() => { window.__n = 0; }')
    pg.click('#btn-work-open')
    attendre(pg, PREV, 'la fenêtre « Ouvrir un travail »')
    assert pg.inner_text('#mp-prev-title').lower() == 'ouvrir un travail' and pg.evaluate('() => document.activeElement.id') == 'mp-prev-cancel'
    assert re.fullmatch(r'MINE · 1 vol · remplacé aujourd’hui à \d\d? h \d\d', pg.text_content('#mp-prev-what')), pg.text_content('#mp-prev-what')
    pg.evaluate("() => setLang('en')")
    assert re.fullmatch(r'MINE · 1 flight · replaced today at .+', pg.text_content('#mp-prev-what'))
    pg.evaluate("() => setLang('fr')")
    clic(pg, '#mp-prev-back')
    assert apres_toast(pg).startswith('Travail d’avant repris') and pg.evaluate("() => document.querySelector('#toast button').textContent") == 'Restaurer'
    k = pg.evaluate(CLES)
    assert {n: k.get(n) for n in mine} == mine
    assert pg.evaluate(IDB_B64, 'kbmine')['b64'] == 'QUJDRA=='
    assert pg.evaluate('() => suiteSaveState()') != 's'       # un travail jamais sauvegardé ne se dit pas sauvegardé
    # un échange : ce qui était en place est devenu le travail d'avant
    garde_ecrite(pg)
    e = pg.evaluate(ENTREE)
    assert e['keys']['flight_set_v1'] == theirs['flight_set_v1'] and e['ref']
    # « Restaurer » après « Revenir » : la mise de côté est défaite aussi, le travail d'avant est de nouveau celui d'avant le geste
    restore(pg)
    assert pg.evaluate(CLES)['flight_set_v1'] == theirs['flight_set_v1']
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE)['keys']['flight_set_v1'] == mine['flight_set_v1']
    info = json.loads(pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')"))
    assert info['op'] == 'MINE' and info['sig'] == pg.evaluate('(k) => suiteContentSig(k)', pg.evaluate(ENTREE)['keys']) and pg.evaluate(IDB_KEYS) == ['kbmine']
    # « Choisir un fichier… » ferme la fenêtre et ouvre le sélecteur
    assert pg.evaluate('() => !suiteWinTop()')
    assert not pg.errs, pg.errs


def test_r8_l_indicateur_de_sauvegarde_revient_avec_le_travail(browser):
    """R8 : un travail sauvegardé, remplacé sans question par un fichier, puis repris : il se dit de nouveau sauvegardé ; la fenêtre ne paraît que si le travail d'avant diffère de celui en place."""
    pg = shell(browser, seed=mien())
    save_work(pg)
    attendre(pg, "suiteSaveState() === 's'", 'le travail sauvegardé')
    ref = json.loads(pg.evaluate("() => localStorage.getItem('mp_work_saved_v1')"))
    theirs = leur()
    choisir(pg, doc(theirs))
    apres_toast(pg)
    assert not pg.evaluate('() => ' + ASK)
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    assert ouvrir(pg) == 'avant'
    clic(pg, '#mp-prev-back')
    apres_toast(pg)
    assert pg.evaluate('() => suiteSaveState()') == 's' and json.loads(pg.evaluate("() => localStorage.getItem('mp_work_saved_v1')"))['sig'] == ref['sig']
    sans_toast_restaurer(pg)
    # le travail d'avant égal au travail en place : le sélecteur tout de suite
    garde_ecrite(pg)
    pg.evaluate('(keys) => Object.keys(keys).forEach(k => localStorage.setItem(k, keys[k]))', {k: v for k, v in theirs.items()})
    pg.evaluate("() => ['recon_state_v1', 'fc_state_v1', 'route_layers_v1', 'trame_mc_v1', 'trame_fl_v1'].forEach(k => localStorage.removeItem(k))")
    with pg.expect_file_chooser():
        pg.click('#btn-work-open')
    assert pg.evaluate('() => !suiteWinTop()')
    # un travail jamais sauvegardé : la référence du fichier ouvert entre-temps est retirée, il se dit jamais sauvegardé
    pg = shell(browser, seed=mien())
    choisir(pg, doc(theirs))
    question(pg)
    clic(pg, '#mp-ask-replace')
    apres_toast(pg)
    attendre(pg, "suiteSaveState() === 's'", 'le fichier ouvert dit sauvegardé', delai=30000)
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    assert ouvrir(pg) == 'avant'
    clic(pg, '#mp-prev-back')
    apres_toast(pg)
    assert pg.evaluate('() => suiteSaveState()') == 'n' and pg.evaluate("() => localStorage.getItem('mp_work_saved_v1')") is None
    assert not pg.errs, pg.errs


def test_r7_tout_effacer_puis_revenir_et_deux_remplacements_de_suite(browser):
    """R7 : « Tout effacer » garde le travail ; une ouverture pendant son toast « Restaurer » ne l'écrase pas ; un exemple ne garde rien (les remplacements de suite : les tests de S1)."""
    pg = shell(browser, seed=mien())
    clic(pg, '#btn-work-clear')
    pg.click('#ui-confirm-ok')
    apres_toast(pg)
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE)['cause'] == 'cleared'
    pg.click('#btn-work-open')
    attendre(pg, PREV, 'la fenêtre « Ouvrir un travail »')
    assert re.fullmatch(r'MINE · 2 vols · effacé aujourd’hui à \d\d? h \d\d', pg.text_content('#mp-prev-what'))
    pg.click('#mp-prev-cancel')
    # pendant le toast : une ouverture ; le travail effacé reste celui d'avant
    assert pg.evaluate('(t) => MP_WORK_OPEN_TEXT(t, "x")', doc(work([flight('fnnn', 'N1')], [], op='N1'))) is True
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE)['keys']['flight_set_v1'] == mien()['flight_set_v1']
    sans_toast_restaurer(pg)
    assert ouvrir(pg) == 'avant'
    clic(pg, '#mp-prev-back')
    apres_toast(pg)
    assert {k: pg.evaluate(CLES).get(k) for k in mien()} == mien()
    # un ajout qui ne remplace rien, puis « Tout effacer » pendant son toast : le travail gardé porte les vols ajoutés
    sans_toast_restaurer(pg)
    choisir(pg, doc(leur()))
    question(pg)
    clic(pg, '#mp-ask-add')
    apres_toast(pg)
    ajoute = pg.evaluate(CLES)['flight_set_v1']
    pg.click('#btn-work-clear')
    pg.click('#ui-confirm-ok')
    attendre(pg, "!suiteGet('flight_set_v1')", 'le travail effacé')
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE)['keys']['flight_set_v1'] == ajoute
    sans_toast_restaurer(pg)
    assert pg.evaluate('(t) => MP_WORK_OPEN_TEXT(t, "x")', doc(mien())) is True
    # un exemple ne garde rien
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    e = pg.evaluate(ENTREE)
    assert pg.evaluate("() => MP_WORK_EXAMPLE('fl')") is True
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE) == e
    assert not pg.errs, pg.errs


def test_r7_la_mise_de_cote_refusee_ne_remplace_rien(browser):
    """R7 : la base refuse : « Remplacer » ne change rien et le dit ; R8 : une entrée qui ne se lit plus : rien ne change, la petite clé est retirée."""
    pg = shell(browser, seed=mien())
    avant = pg.evaluate(STOCK)
    choisir(pg, doc(leur()))
    question(pg)
    pg.evaluate("() => { window.__open = indexedDB.open.bind(indexedDB); indexedDB.open = (n, v) => { if (n === 'mp_work_prev_v1') throw new Error('refusé'); return window.__open(n, v); }; }")
    clic(pg, '#mp-ask-replace')
    assert apres_toast(pg) == '⚠ Votre travail n’a pas pu être mis de côté : rien n’a changé. Sauvegardez-le d’abord.'
    ferme(pg)
    assert pg.evaluate(STOCK) == avant
    pg.evaluate('() => { indexedDB.open = window.__open; }')
    choisir(pg, doc(leur()))
    question(pg)
    clic(pg, '#mp-ask-replace')
    apres_toast(pg)
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    pg.evaluate("() => suitePrevTx('readwrite', st => { st.put({ keys: { pirate: 'x' } }, 'prev'); })")
    ouvert = pg.evaluate(STOCK)
    assert ouvrir(pg) == 'avant'
    clic(pg, '#mp-prev-back')
    assert apres_toast(pg) == '⚠ Le travail d’avant ne se lit plus : rien n’a changé.'
    ferme(pg)
    attendu = {k: v for k, v in ouvert.items() if k != 'mp_work_prev_v1'}
    assert pg.evaluate(STOCK) == attendu
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- R6 : les outils ouverts relisent ce qui a été ajouté

def ajouter_depuis(pg, fr, texte):
    choisir(pg, texte, bouton=fr.locator('.toolbar button', has_text='Ouvrir').first)
    question(pg)
    clic(pg, '#mp-ask-add')
    return apres_toast(pg)


def routes_du_rp(pg):
    fr = attendre_rp(pg, 60000)
    return fr.evaluate('() => { const s = __RP.routes; return [s.active, s.routes.map(r => [r.rid, r.name, r.points.length])]; }')


def test_r6_relu_dans_le_route_planner_et_le_datacard_generator_ouverts(browser):
    """R6 : ajouter depuis un outil ouvert : la route active reste la vôtre ; la datacard ajoutée se relit, liée à son vol et à sa route."""
    pg = shell(browser, seed=work([ALFA], [RA], op='MINE'))
    pg.evaluate("() => openModule('rp')")
    fr = attendre_rp(pg, 60000)
    assert ajouter_depuis(pg, fr, doc(work([CHARLIE], [RC]))).startswith('1 vol ajouté : CHARLIE')
    n = len(R0['points'])
    assert routes_du_rp(pg) == [0, [['routealpha01', 'ALPHA RTE', n], ['routecharl01', 'CHARLIE RTE', n]]]
    pg.evaluate("() => openModule('dg')")
    dg = attendre_outil(pg, 'dg', 60000)
    dg.locator('.pk-pick').first.click()
    dg.locator('.mn-opt', has_text='CHARLIE').click()
    attendre(pg, "iframes.dg.contentDocument.querySelector('.pk-pick').textContent.includes('CHARLIE')", 'la datacard de CHARLIE choisie')
    assert 'CHARLIE RTE' in dg.locator('.nav-route').first.inner_text()
    k = pg.evaluate(CLES)
    assert [(c['gsId'], c['rid']) for c in cartes(k)] == [('faaa', 'routealpha01'), ('fccc', 'routecharl01')]
    assert [(f['fcId'], f['routeLink']['rid']) for f in vols(k)] == [('faaa', 'routealpha01'), ('fccc', 'routecharl01')]
    assert not pg.errs, pg.errs


def test_r6_la_route_active_vide_est_prise_dans_le_route_planner_ouvert(browser):
    vide = dict(RA, rid='routevide001', name='', points=[])
    pg = shell(browser, seed=work([flight('faaa', 'ALFA', route=None)], [vide]))
    pg.evaluate("() => openModule('rp')")
    fr = attendre_rp(pg, 60000)
    ajouter_depuis(pg, fr, doc(work([CHARLIE], [RC])))
    actif, liste = routes_du_rp(pg)
    assert actif == 0 and liste == [['routecharl01', 'CHARLIE RTE', len(R0['points'])]]
    k = pg.evaluate(CLES)
    assert vols(k)[1]['routeLink']['rid'] == 'routecharl01' and json.loads(k['route_state_v1'])['name'] == 'CHARLIE RTE'
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- C4 : la tenue et les contrastes

# les éléments de la fenêtre ouverte : débordements, cibles, tailles de texte
TENUE = """(id) => { const m = document.getElementById(id), p = m.querySelector('.ui-panel'), pr = p.getBoundingClientRect(), vis = e => e.getClientRects().length > 0;
  const tous = Array.from(p.querySelectorAll('*')).filter(vis), list = p.querySelector('.mp-ask-l');
  return { page: document.documentElement.scrollWidth <= innerWidth, panneau: pr.left >= 0 && pr.right <= innerWidth && pr.top >= 0 && pr.bottom <= innerHeight,
    cote: p.scrollWidth <= p.clientWidth && (!list || list.scrollWidth <= list.clientWidth),
    dehors: tous.filter(e => { const r = e.getBoundingClientRect(); return r.left < pr.left - .5 || r.right > pr.right + .5 || (e.matches('button') && e.scrollWidth > e.clientWidth + 1); }).map(e => e.id || e.tagName),
    petites: Array.from(p.querySelectorAll('button, label')).filter(vis).filter(e => { const r = e.getBoundingClientRect(); return r.height < 44 || r.width < 44; }).map(e => e.id || e.textContent.slice(0, 20)),
    min: Math.min(...tous.filter(e => Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())).map(e => parseFloat(getComputedStyle(e).fontSize))) }; }"""
BUTEE = """() => { const l = document.getElementById('mp-ask-list'), b = id => document.getElementById(id).getBoundingClientRect().bottom <= innerHeight;
  return { defile: l.scrollHeight > l.clientHeight, boutons: b('mp-ask-add') && b('mp-ask-cancel') && b('mp-ask-replace') }; }"""
# le contraste des textes d'une fenêtre que désigne un sélecteur : la couleur, l'opacité des ancêtres, sur les fonds empilés
CONTRASTE = """([id, sel]) => { const rgba = s => { const m = s.match(/-?[\\d.]+/g).map(Number); return s.startsWith('color(') ? [m[0] * 255, m[1] * 255, m[2] * 255, m.length > 3 ? m[3] : 1] : [m[0], m[1], m[2], m.length > 3 ? m[3] : 1]; };
  const sur = (h, b) => [0, 1, 2].map(i => h[i] * h[3] + b[i] * (1 - h[3])).concat([1]);
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const p = document.querySelector('#' + id + ' .ui-panel'), out = [];
  Array.from(p.querySelectorAll(sel)).filter(e => e.getClientRects().length > 0 && Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())).forEach(e => {
    const chaine = []; for (let x = e; x; x = x.parentElement) chaine.unshift(x);
    let fond = [255, 255, 255, 1], op = 1;
    chaine.forEach(x => { const c = rgba(getComputedStyle(x).backgroundColor); if (c[3] > 0) fond = sur([c[0], c[1], c[2], c[3] * op], fond); op *= parseFloat(getComputedStyle(x).opacity); });
    const c = rgba(getComputedStyle(e).color), enc = sur([c[0], c[1], c[2], c[3] * op], fond), a = lum(enc), b = lum(fond);
    out.push({ quoi: (e.id || e.tagName + '.' + e.className) + ' « ' + e.textContent.trim().slice(0, 30) + ' »', r: Math.round((Math.max(a, b) + .05) / (Math.min(a, b) + .05) * 100) / 100 });
  });
  return out; }"""
DOUZE = [flight('fx%02d' % i, 'VOL %02d' % i, RC) for i in range(11)] + [flight('fzzz', 'ALFA', RC)]


# les textes propres au lot, par fenêtre : le sélecteur et leur nombre (la phrase et la note ; douze vols, un nom et une ligne chacun ; la deuxième ligne de « Revenir »)
PROPRES = {'mp-ask-modal': ('#mp-ask-has, #mp-ask-note, .mp-ask-l b, .mp-ask-l small', 26), 'mp-prev-modal': ('#mp-prev-what', 1)}
# les deuxièmes lignes des deux grands boutons : leur opacité, et la couleur de leur texte à côté de celle de leur bouton
SECONDES = """() => Array.from(document.querySelectorAll('#mp-prev-modal .mp-prev-b small')).map(s => [getComputedStyle(s).opacity, getComputedStyle(s).color === getComputedStyle(s.parentElement).color])"""


def les_deux_fenetres(pg):
    """La question, avec une longue liste dont un nom pris, puis « Ouvrir un travail » ; rend un générateur d'identifiants, chaque fenêtre à l'écran."""
    choisir(pg, doc(work(DOUZE, [RC])), name='un nom de fichier vraiment très long pour la frappe du soir.json')
    question(pg)
    yield 'mp-ask-modal'
    pg.locator('#mp-ask-cancel').click()
    ferme(pg)
    assert pg.evaluate('(t) => MP_WORK_OPEN_TEXT(t, "x")', doc(leur())) is True
    sans_toast_restaurer(pg)
    garde_ecrite(pg)
    pg.evaluate("() => MP_WORK_OPEN()")
    attendre(pg, PREV, 'la fenêtre « Ouvrir un travail »')
    yield 'mp-prev-modal'


@pytest.mark.parametrize('w,h', [(1280, 800), (360, 640)])
def test_c4_la_tenue_des_deux_fenetres(browser, w, h):
    """C4 : sans débordement ni défilement de côté, cibles de 44 px, rien sous 12 px ; la liste défile et les boutons restent visibles ; FR et EN, cw-nato et cartes-nuit."""
    for lang in ('fr', 'en'):
        pg = shell(browser, w=w, h=h, lang=lang, seed=work([ALFA], [RA], op='UNE OPÉRATION AU NOM FORT LONG POUR UNE FENÊTRE'), touch=w < 500)
        for wid in les_deux_fenetres(pg):
            for th in ('cw-nato', 'cartes-nuit'):
                pg.evaluate('(t) => setTheme(t)', th)
                r = pg.evaluate(TENUE, wid)
                assert r['page'] and r['panneau'] and r['cote'] and r['dehors'] == [] and r['petites'] == [] and r['min'] >= 12, (lang, th, wid, r)
                if wid == 'mp-ask-modal':
                    assert pg.evaluate(BUTEE) == {'defile': True, 'boutons': True}, (lang, th)
        assert not pg.errs, pg.errs
        pg.context.close()


def test_c4_les_contrastes_sous_les_huit_themes(browser):
    """C4 (addenda) : les textes propres au lot à 4,5 : 1 au moins sous les huit thèmes : vol coché, décoché, nom pris. Ne sont pas mesurés le titre (.ui-title), le texte des boutons (.ui-btn) ni la deuxième ligne du bouton
    primaire : ce sont des styles communs de la suite, les mêmes dans la fenêtre « Sauvegarder », qu'une règle d'interface écrit une fois pour tous (charte, C1) ; cette deuxième ligne prend la couleur de son bouton,
    à pleine opacité."""
    pg = shell(browser, seed=work([ALFA], [RA], op='MINE'))
    themes = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit']
    bas = []
    for wid in les_deux_fenetres(pg):
        if wid == 'mp-ask-modal':
            pg.locator('#mp-ask-list input').nth(0).uncheck()
        for th in themes:
            pg.evaluate('(t) => setTheme(t)', th)
            attendre(pg, "document.getAnimations().every(a => a.playState !== 'running')", 'les transitions du thème finies')
            sel, nombre = PROPRES[wid]
            r = pg.evaluate(CONTRASTE, [wid, sel])
            assert len(r) == nombre, (wid, th, r)
            if wid == 'mp-prev-modal':
                assert pg.evaluate(SECONDES) == [['1', True], ['1', True]], th
            bas += [(wid, th, x['quoi'], x['r']) for x in r if x['r'] < 4.5]
    assert bas == [], json.dumps(sorted(set((x[1], x[2], x[3]) for x in bas)), ensure_ascii=False)
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- addendum 3 : où est chaque travail, pendant et après le toast « Restaurer » (S1 à S5)
# Chaque travail porte son nom au briefing : W0 (le travail d'avant déjà gardé), puis A, B, C. `ou` dit : le travail en place, le travail gardé, ce que la petite clé en dit.

def tw(nom):
    return work([flight('f' + nom.lower().ljust(3, 'x'), nom)], [], op=nom)


def nom_de(keys):
    return json.loads(keys['briefing_state_v2'])['meta']['operation'] if 'briefing_state_v2' in keys else None


def ou(pg):
    garde_ecrite(pg)
    e, n = pg.evaluate(ENTREE), pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')")
    n = json.loads(n) if n else None
    if e and n:
        assert n['sig'] == pg.evaluate('(k) => suiteContentSig(k)', e['keys'])
    return nom_de(pg.evaluate(CLES)), nom_de(e['keys']) if e else None, n['op'] if n else None


def ouvre(pg, nom):
    assert pg.evaluate('(t) => MP_WORK_OPEN_TEXT(t, "x")', doc(tw(nom))) is True


def avec_w0(br):
    """A en place, W0 gardé, plus de toast."""
    pg = shell(br, seed=tw('W0'))
    ouvre(pg, 'A')
    garde_ecrite(pg)
    sans_toast_restaurer(pg)
    assert ou(pg) == ('A', 'W0', 'W0')
    return pg


def prise_faite(pg):
    attendre(pg, '!!SUITE.restore && !SUITE.restore.pending && !!SUITE.restore.ref', 'la référence de « Restaurer » prise', delai=30000)


def saisit(pg, nom):
    """Une saisie dans le travail en place, la référence de « Restaurer » prise."""
    prise_faite(pg)
    pg.evaluate("(n) => { const b = JSON.parse(localStorage.getItem('briefing_state_v2')); b.meta.operation = n; localStorage.setItem('briefing_state_v2', JSON.stringify(b)); }", nom)


def revenir(pg):
    assert ouvrir(pg) == 'avant'
    clic(pg, '#mp-prev-back')
    assert apres_toast(pg).startswith('Travail d’avant repris')


def efface(pg):
    pg.click('#btn-work-clear')
    pg.click('#ui-confirm-ok')
    attendre(pg, "!suiteGet('briefing_state_v2')", 'le travail effacé')


def test_s1_rien_puis_b_puis_c_garde_b(browser):
    pg = shell(browser)
    ouvre(pg, 'B')
    assert ou(pg) == ('B', None, None)
    ouvre(pg, 'C')
    assert ou(pg) == ('C', 'B', 'B')


def test_s1_b_sur_a_saisie_puis_c_garde_b_modifie(browser):
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    saisit(pg, 'B2')
    ouvre(pg, 'C')
    assert ou(pg) == ('C', 'B2', 'B2')


@pytest.mark.parametrize('prise', ['en_cours', 'faite'])
def test_s1_b_sur_a_puis_c_aussitot_garde_a(browser, prise):
    pg = avec_w0(browser)
    if prise == 'en_cours':
        pg.evaluate('async (d) => { await MP_WORK_OPEN_TEXT(d[0], "x"); window.__enCours = !!SUITE.restore.pending; await MP_WORK_OPEN_TEXT(d[1], "x"); }', [doc(tw('B')), doc(tw('C'))])
        assert pg.evaluate('() => window.__enCours') is True
    else:
        ouvre(pg, 'B')
        prise_faite(pg)
        ouvre(pg, 'C')
    assert ou(pg) == ('C', 'A', 'A')


@pytest.mark.parametrize('cas', ['inchange', 'saisie'])
def test_s1_par_remplacer_mon_travail(browser, cas):
    """La même règle par la fenêtre (ici celle du lien) : B inchangé, A reste ; B saisi, B est gardé."""
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    if cas == 'saisie':
        saisit(pg, 'B2')
    else:
        prise_faite(pg)
    pg.evaluate('(t) => suiteOpenUser(t, "x", true)', doc(tw('C')))
    question(pg)
    pg.evaluate('() => { window.__n = showToast._n; }')
    pg.click('#mp-ask-replace')
    apres_toast(pg)
    assert ou(pg) == (('C', 'B2', 'B2') if cas == 'saisie' else ('C', 'A', 'A'))
    assert not pg.errs, pg.errs


@pytest.mark.parametrize('geste', ['effacer', 'ouvrir'])
def test_s1_revenir_puis_un_remplacement_garde_w0(browser, geste):
    pg = avec_w0(browser)
    revenir(pg)
    assert ou(pg) == ('W0', 'A', 'A')
    prise_faite(pg)
    if geste == 'effacer':
        efface(pg)
        assert ou(pg) == (None, 'W0', 'W0')
    else:
        ouvre(pg, 'C')
        assert ou(pg) == ('C', 'W0', 'W0')


@pytest.mark.parametrize('avant', ['w0', 'rien'])
def test_s2_restaurer_defait_la_mise_de_cote(browser, avant):
    """Le travail rendu est celui qui est gardé : l'entrée redevient celle d'avant le geste, ou disparaît."""
    if avant == 'w0':
        pg = avec_w0(browser)
    else:
        pg = shell(browser, seed=tw('A'))
    ouvre(pg, 'B')
    assert ou(pg)[:2] == ('B', 'A')
    restore(pg)
    assert ou(pg) == (('A', 'W0', 'W0') if avant == 'w0' else ('A', None, None))
    if avant == 'rien':
        assert pg.evaluate(ENTREE) is None and pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')") is None
    assert not pg.errs, pg.errs


def test_s2_restaurer_apres_deux_remplacements_de_suite(browser):
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    ouvre(pg, 'C')
    assert ou(pg) == ('C', 'A', 'A')
    restore(pg)
    assert ou(pg) == ('A', 'W0', 'W0')


def test_s2_un_autre_travail_garde_reste(browser):
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    saisit(pg, 'B2')
    ouvre(pg, 'C')
    assert ou(pg) == ('C', 'B2', 'B2')
    restore(pg)
    assert ou(pg) == ('A', 'B2', 'B2')


def test_s2_revenir_puis_restaurer_propose_de_nouveau_w0(browser):
    pg = avec_w0(browser)
    revenir(pg)
    assert ou(pg) == ('W0', 'A', 'A')
    restore(pg)
    assert ou(pg) == ('A', 'W0', 'W0')
    assert ouvrir(pg) == 'avant' and pg.text_content('#mp-prev-what').startswith('W0 · 1 vol · ')


def test_s2_un_restaurer_refuse_ne_defait_rien(browser):
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    saisit(pg, 'B2')
    pg.click('#toast button')
    attendre(pg, "!SUITE.restore && document.getElementById('toast').textContent.startsWith('Restauration impossible')", 'le refus', lu=TOAST[6:], delai=30000)
    assert ou(pg) == ('B2', 'A', 'A')


# la petite clé refuse de s'écrire ; la base retient ses écritures jusqu'à __lache() ; le travail suivant ne s'écrit pas (la valeur neuve de la feuille des vols seule : l'ancienne se remet)
CLE_REFUSE = """() => { const o = Storage.prototype.setItem; window.__rendre = () => { Storage.prototype.setItem = o; };
  Storage.prototype.setItem = function (k, v) { if (k === 'mp_work_prev_v1') throw new DOMException('plein', 'QuotaExceededError'); return o.call(this, k, v); }; }"""
BASE_RETENUE = """() => { const o = suitePrevTx; const attente = new Promise(res => { window.__lache = res; }); window.__retenue = 0;
  suitePrevTx = (mode, run) => { if (mode !== 'readwrite') return o(mode, run); window.__retenue++; return attente.then(() => o(mode, run)); }; }"""
PLEIN = """(neuf) => { const o = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'flight_set_v1' && v === neuf) throw new DOMException('plein', 'QuotaExceededError'); return o.call(this, k, v); }; }"""


def jusqu_au_geste(pg, geste):
    """La fenêtre ouverte sur le geste : « Remplacer mon travail » (vers C) ou « Revenir » ; rend le sélecteur de son bouton."""
    if geste == 'remplacer':
        choisir(pg, doc(tw('C')))
        question(pg)
        return '#mp-ask-replace'
    assert ouvrir(pg) == 'avant'
    return '#mp-prev-back'


def a_non_sauvegarde(br):
    """avec_w0, puis une saisie : A2 n'est pas sauvegardé, un fichier pose la question."""
    pg = avec_w0(br)
    pg.evaluate("() => { const b = JSON.parse(localStorage.getItem('briefing_state_v2')); b.meta.operation = 'A2'; localStorage.setItem('briefing_state_v2', JSON.stringify(b)); }")
    return pg


def stock_du_travail(pg):
    """Le stockage sans la référence de l'indicateur de sauvegarde, qui date seule la première modification."""
    return {k: v for k, v in pg.evaluate(STOCK).items() if k != 'mp_work_saved_v1'}


def entree_et_cle(pg):
    garde_ecrite(pg)
    return pg.evaluate(ENTREE), pg.evaluate("() => localStorage.getItem('mp_work_prev_v1')")


@pytest.mark.parametrize('geste', ['remplacer', 'revenir'])
def test_s3_la_petite_cle_refuse_de_s_ecrire(browser, geste):
    pg = a_non_sauvegarde(browser)
    avant, stock = entree_et_cle(pg), stock_du_travail(pg)
    bouton = jusqu_au_geste(pg, geste)
    pg.evaluate(CLE_REFUSE)
    clic(pg, bouton)
    assert apres_toast(pg) == '⚠ Votre travail n’a pas pu être mis de côté : rien n’a changé. Sauvegardez-le d’abord.'
    ferme(pg)
    assert entree_et_cle(pg) == avant and stock_du_travail(pg) == stock and ou(pg) == ('A2', 'W0', 'W0')
    assert not pg.errs, pg.errs


def test_s3_la_petite_cle_refuse_sur_une_ouverture_sans_question(browser):
    """Sans fenêtre, le geste se fait (sans bruit) et le travail d'avant reste celui d'avant, entrée et clé."""
    pg = avec_w0(browser)
    avant = entree_et_cle(pg)
    pg.evaluate(CLE_REFUSE)
    ouvre(pg, 'B')
    assert entree_et_cle(pg) == avant and ou(pg) == ('B', 'W0', 'W0')


@pytest.mark.parametrize('geste', ['remplacer', 'revenir'])
def test_s3_la_fenetre_fermee_pendant_l_attente(browser, geste):
    pg = a_non_sauvegarde(browser)
    avant, stock = entree_et_cle(pg), stock_du_travail(pg)
    bouton = jusqu_au_geste(pg, geste)
    pg.evaluate(BASE_RETENUE)
    pg.evaluate('() => { window.__n = showToast._n || 0; }')
    pg.click(bouton)
    attendre(pg, 'window.__retenue > 0', "l'écriture de la base retenue")
    assert pg.is_disabled(bouton)
    pg.keyboard.press('Escape')
    ferme(pg)
    pg.evaluate('() => window.__lache()')
    assert entree_et_cle(pg) == avant and stock_du_travail(pg) == stock and ou(pg) == ('A2', 'W0', 'W0')
    assert pg.evaluate('() => (showToast._n || 0) === window.__n') and not pg.errs, pg.errs


@pytest.mark.parametrize('geste', ['remplacer', 'revenir'])
def test_s3_le_travail_suivant_ne_s_ecrit_pas(browser, geste):
    pg = a_non_sauvegarde(browser)
    avant, stock = entree_et_cle(pg), stock_du_travail(pg)
    bouton = jusqu_au_geste(pg, geste)
    pg.evaluate(PLEIN, tw('C')['flight_set_v1'] if geste == 'remplacer' else avant[0]['keys']['flight_set_v1'])
    clic(pg, bouton)
    assert apres_toast(pg).startswith('⚠') and pg.evaluate("() => !document.querySelector('#toast button')")
    assert entree_et_cle(pg) == avant and stock_du_travail(pg) == stock and ou(pg) == ('A2', 'W0', 'W0')
    assert not pg.errs, pg.errs


def test_s4_les_cases_desactivees_pendant_l_ajout(browser):
    pg = shell(browser, seed=work([ALFA], [RA], op='MINE'))
    avec_image = flight('fccc', 'CHARLIE', RC, kneeboard=[{'id': 'kbleur', 'src': 'img'}])
    choisir(pg, doc(work([avec_image, DELTA], [RC, RD]), kb={'kbleur': {'title': 't', 'jpeg': 'QUJD'}}))
    question(pg)
    etats = "() => Array.from(document.querySelectorAll('#mp-ask-modal input, #mp-ask-replace, #mp-ask-add')).map(e => e.disabled)"
    assert pg.evaluate(etats) == [False] * 4
    pg.evaluate("() => { const o = suiteKbWrite; const attente = new Promise(res => { window.__lache = res; }); window.__retenue = 0; suiteKbWrite = items => { window.__retenue++; return attente.then(() => o(items)); }; window.__n = showToast._n || 0; }")
    pg.click('#mp-ask-add')
    attendre(pg, 'window.__retenue > 0', "l'écriture des images retenue")
    assert pg.evaluate(etats) == [True] * 4
    pg.evaluate("() => setLang('en')")       # la fenêtre se repeint pendant l'attente : les cases restent désactivées
    assert pg.evaluate(etats) == [True] * 4
    pg.evaluate('() => window.__lache()')
    assert apres_toast(pg).startswith('2 flights added: CHARLIE, DELTA') and not pg.errs, pg.errs


def test_s5_la_description_suit_l_entree(browser):
    """La page fermée entre les deux écritures : au clic sur « Revenir », la petite clé est réécrite d'après l'entrée, la fenêtre reste ouverte et se repeint, rien d'autre ne bouge."""
    pg = avec_w0(browser)
    entree = pg.evaluate(ENTREE)
    pg.evaluate("() => { const n = JSON.parse(localStorage.getItem('mp_work_prev_v1')); n.op = 'VIEUX'; n.n = 9; n.sig = 'autre'; localStorage.setItem('mp_work_prev_v1', JSON.stringify(n)); }")
    stock = stock_du_travail(pg)
    assert ouvrir(pg) == 'avant' and pg.text_content('#mp-prev-what').startswith('VIEUX · 9 vols · ')
    pg.evaluate('() => { window.__n = showToast._n || 0; }')
    pg.click('#mp-prev-back')
    attendre(pg, "document.getElementById('mp-prev-what').textContent.startsWith('W0 · 1 vol · ') && !document.getElementById('mp-prev-back').disabled", 'la fenêtre repeinte')
    assert pg.evaluate('() => ' + PREV) and pg.evaluate('() => (showToast._n || 0) === window.__n')
    apres = stock_du_travail(pg)
    assert [k for k in set(stock) | set(apres) if stock.get(k) != apres.get(k)] == ['mp_work_prev_v1']
    assert pg.evaluate(ENTREE) == entree and ou(pg) == ('A', 'W0', 'W0')
    pg.click('#mp-prev-back')
    assert apres_toast(pg).startswith('Travail d’avant repris') and ou(pg) == ('W0', 'A', 'A')
    assert not pg.errs, pg.errs


# ---------------------------------------------------------------- addendum 4 : l'exception tient sur toute la suite de gestes sous le même toast

def test_s1_trois_ouvertures_coup_sur_coup_gardent_a(browser):
    """A, puis B, C et D sans rien saisir ; le troisième par « Remplacer mon travail », où rien n'est gardé non plus : A reste."""
    pg = avec_w0(browser)
    ouvre(pg, 'B')
    pg.evaluate('(t) => suiteOpenUser(t, "x", true)', doc(tw('C')))
    question(pg)
    pg.evaluate('() => { window.__n = showToast._n; }')
    pg.click('#mp-ask-replace')
    apres_toast(pg)
    assert ou(pg) == ('C', 'A', 'A')
    ouvre(pg, 'D')
    assert ou(pg) == ('D', 'A', 'A')
    restore(pg)
    assert ou(pg) == ('A', 'W0', 'W0')
    assert not pg.errs, pg.errs


@pytest.mark.parametrize('cas', ['inchange', 'saisie'])
def test_s1_tout_effacer_puis_deux_ouvertures(browser, cas):
    """« Tout effacer » (W gardé), puis N1 et N2 : W reste ; avec une saisie dans N1, c'est N1 modifié qui est gardé."""
    pg = shell(browser, seed=tw('W'))
    efface(pg)
    assert ou(pg) == (None, 'W', 'W')
    ouvre(pg, 'N1')
    if cas == 'saisie':
        saisit(pg, 'N1b')
    ouvre(pg, 'N2')
    assert ou(pg) == (('N2', 'N1b', 'N1b') if cas == 'saisie' else ('N2', 'W', 'W'))
    assert not pg.errs, pg.errs
