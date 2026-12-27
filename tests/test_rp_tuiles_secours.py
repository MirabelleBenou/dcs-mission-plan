"""Route Planner : notre serveur de tuiles muet sur Syria et GermanyCW, « Carte DCS » prend les couches d'Olympus (ou le miroir de la page hôte), puis revient aux nôtres. Sans réseau : chaque côté (« nous », « olympus ») est
servi, coupé (abort) ou muet (demande gardée sans réponse) par le banc. Les contrôles passent par la page et les requêtes."""
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import test_rp_tuiles_syria as TS
from test_rp_tuiles_syria import PT, OLYMPUS, MIRROR_HOST, ESRI, CORS, JSON_CORS, TILE, SERVED, tuiles_json, open_rp, tiles_seen
from test_rp_papier import needs_pw, close, set_theatre, choose, attribution
from banc_attente import attendre, attendre_rp, attendre_shell, viser
browser = TS.browser
CARTES = {'Syria': ('alt-syria', 34.8, 36.5), 'GermanyCW': ('alt-germanycoldwar', 51.2, 10.4)}

def serveur(pg, etat):
    base = pg.bench.handler
    pg.gardees = []
    def h(route):
        u = route.request.url
        if u.startswith((PT, OLYMPUS, MIRROR_HOST)) and '/fonds/' not in u and '/relief/' not in u:
            pg.bench.log.append(u)
            cote = 'olympus' if u.startswith(OLYMPUS) else 'nous'
            e = etat[cote]
            if e == 'coupe': return route.abort()
            if e == 'muet': pg.gardees.append(route); return None
            if u.endswith('/tuiles.json') and etat.get('json', 200) != 200:
                return route.fulfill(status=etat['json'], headers=JSON_CORS, body='')
            if u.endswith('/tuiles.json'):
                return route.fulfill(status=200, headers=JSON_CORS, body=tuiles_json(u[len(PT):].split('/')[0]))
            return route.fulfill(status=200, headers=CORS, body=TILE)
        return base(route)
    pg.unroute('**/*'); pg.route('**/*', h)

def vers(pg, p, n=0): return [u for u in pg.bench.log[n:] if u.startswith(p) and not u.endswith('.json')]
LU = "({down: OWN.down, cut: mirrorCut, grille: __RP.inFallback, n: __RP.baseLayers.length, u: __RP.baseLayers.map(l => l._url)})"

@needs_pw
@pytest.mark.parametrize('panne', ['coupe', 'muet'])
@pytest.mark.parametrize('theatre', list(CARTES))
def test_olympus_takes_over(browser, theatre, panne):
    pg, fr = open_rp(browser)
    etat = {'nous': panne, 'olympus': 'ok'}
    serveur(pg, etat)
    if theatre != 'Syria': set_theatre(fr, theatre)
    d, la, lo = CARTES[theatre]
    viser(fr, la, lo, 9)
    choose(fr, 'dcs')
    attendre(fr, "OWN.down && !__RP.inFallback && __RP.baseLayers.some(l => l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 3)", 'Olympus', lu=LU, delai=20000)
    assert vers(pg, OLYMPUS) and 'Olympus' in attribution(fr)
    etat['nous'] = 'ok'; n = len(pg.bench.log)
    fr.evaluate("setBase(); 0")
    attendre(fr, "!OWN.down && !mirrorCut && __RP.baseLayers.every(l => l._url.indexOf('/%s/') > 0) && __RP.baseLayers.some(l => l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 3)" % d, 'retour', lu=LU, delai=20000)
    assert 'Eagle' in attribution(fr)
    assert pg.errs == []
    close(pg)

@needs_pw
@pytest.mark.parametrize('panne', ['coupe', 'muet'])
def test_mid_session(browser, panne):
    pg, fr = open_rp(browser)
    etat = {'nous': 'ok', 'olympus': 'ok'}
    serveur(pg, etat); viser(fr, 34.8, 36.5, 9); choose(fr, 'dcs')
    attendre(fr, "OT.got.size === 1 && __RP.baseLayers[0].getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 3", 'nous', lu=LU)
    assert not vers(pg, OLYMPUS)
    etat['nous'] = panne
    viser(fr, 33.5, 38.5, 10)
    attendre(fr, "OWN.down && __RP.baseLayers.some(l => l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 3)", 'Olympus', lu=LU, delai=25000)
    close(pg)

@needs_pw
def test_both_down(browser):
    pg, fr = open_rp(browser)
    serveur(pg, {'nous': 'coupe', 'olympus': 'coupe'}); viser(fr, 34.8, 36.5, 9); choose(fr, 'dcs')
    attendre(fr, "__RP.inFallback", 'grille', lu=LU, delai=20000)
    close(pg)

def demandes(pg, n=0): return [u for u in pg.bench.log[n:] if u.endswith('/tuiles.json')]
CHARGEES = "__RP.baseLayers.some(l => l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 3)"
COURT = "(() => { const si = window.setInterval; window.setInterval = (f, ms, ...a) => si(f, ms === 300000 ? 2000 : ms, ...a); })();"      # les cinq minutes en deux secondes

@needs_pw
@pytest.mark.parametrize('statut', [404, 500])
@pytest.mark.parametrize('theatre', list(CARTES))
def test_tuiles_json_fails_while_tiles_are_served(browser, theatre, statut):
    """Nos tuiles arrivent : un tuiles.json en 404 (ou 500) ne fait rien basculer."""
    pg, fr = open_rp(browser)
    serveur(pg, {'nous': 'ok', 'olympus': 'ok', 'json': statut})
    if theatre != 'Syria': set_theatre(fr, theatre)
    d, la, lo = CARTES[theatre]
    viser(fr, la, lo, 9); choose(fr, 'dcs')
    attendre(fr, CHARGEES, 'nos tuiles', lu=LU)
    pg.wait_for_timeout(4800)       # délai voulu : plus que OWN_WAIT_MS (4000)
    assert fr.evaluate("OWN.down") is False and not vers(pg, OLYMPUS)
    assert all('/%s/' % d in u for u in fr.evaluate(LU)['u'])
    close(pg)

@needs_pw
def test_one_request_while_silent_and_again_after_five_minutes(browser):
    """Muet : ni la carte déplacée ni l'attente ne redemandent ; le fond choisi redemande une fois ; les cinq minutes (raccourcies) rendent nos tuiles sans geste."""
    pg, fr = open_rp(browser)
    etat = {'nous': 'muet', 'olympus': 'ok'}
    serveur(pg, etat); fr.evaluate(COURT); viser(fr, 34.8, 36.5, 9)
    fr.evaluate("window.__si = window.setInterval; window.setInterval = () => 0; 0")          # d'abord sans la redemande périodique
    choose(fr, 'dcs')
    attendre(fr, "OWN.down && " + CHARGEES, 'Olympus', lu=LU, delai=20000)
    n = len(pg.bench.log)
    viser(fr, 33.5, 38.5, 10); pg.wait_for_timeout(4800)       # délai voulu : plus que OWN_WAIT_MS
    assert demandes(pg, n) == []
    fr.evaluate("setBase(); 0")
    attendre(fr, CHARGEES, 'Olympus', lu=LU)
    assert len(demandes(pg, n)) == 1
    fr.evaluate("window.setInterval = window.__si; OWN.retry = setInterval(() => ownTilesAsk(OWN.spec), OWN_RETRY_MS); 0")
    etat['nous'] = 'ok'
    attendre(fr, "!OWN.down && " + CHARGEES + " && __RP.baseLayers.every(l => l._url.indexOf('/alt-syria/') > 0)", 'retour', lu=LU, delai=20000)
    assert 'Eagle' in attribution(fr) and pg.errs == []
    close(pg)

@needs_pw
def test_other_theatres_do_not_move(browser):
    """Muet sur Syria : le Caucase garde sa copie publique d'abord, et son disjoncteur."""
    pg, fr = open_rp(browser)
    serveur(pg, {'nous': 'coupe', 'olympus': 'ok'}); viser(fr, 34.8, 36.5, 9); choose(fr, 'dcs')
    attendre(fr, "OWN.down && " + CHARGEES, 'Olympus', lu=LU, delai=20000)
    n = len(pg.bench.log)
    set_theatre(fr, 'Caucasus')
    attendre(fr, "dcsKey() === 'alt-caucasus' && " + CHARGEES, 'le Caucase', lu=LU, delai=20000)
    assert [u for u in pg.bench.log[n:] if u.startswith(PT + 'alt-caucasus/')]
    assert fr.evaluate("__RP.baseLayers.some(l => l.options.noMirror)") is False
    close(pg)

HOTE = 'https://hote.test/'
MIROIR_CFG = '{"configSchemaVersion":1,"dcs":{"url":"/dcs/{key}/{z}/{x}/{y}.png"}}'

@needs_pw
@pytest.mark.parametrize('theatre', list(CARTES))
def test_host_mirror_never_olympus(browser, theatre):
    """Le shell servi sous une adresse inventée, avec le miroir de la page hôte : notre serveur coupé, les tuiles viennent du miroir, jamais d'Olympus en direct."""
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, locale='fr-FR')
    ctx.add_init_script("try { localStorage.setItem('map_layers_v1', '%s'); } catch (e) {}" % MIROIR_CFG)
    pg = ctx.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
    log, etat = [], {'nous': 'coupe'}
    d, la, lo = CARTES[theatre]
    def h(route):
        u = route.request.url
        if u.startswith(('data:', 'blob:')): return route.continue_()
        if u.split('#')[0] == HOTE + 'dcs_mission_plan.html':
            return route.fulfill(status=200, content_type='text/html; charset=utf-8', path=str(ROOT / 'dist' / 'dcs_mission_plan.html'))
        log.append(u)
        if u.startswith(HOTE + 'dcs/'): return route.fulfill(status=200, headers=CORS, body=TILE)
        if u.startswith(PT) and '/fonds/' not in u and '/relief/' not in u:
            if etat['nous'] == 'coupe': return route.abort()
            if u.endswith('/tuiles.json'): return route.fulfill(status=200, headers=JSON_CORS, body=tuiles_json(u[len(PT):].split('/')[0]))
            return route.fulfill(status=200, headers=CORS, body=TILE)
        if u.startswith(OLYMPUS): return route.fulfill(status=200, headers=CORS, body=TILE)
        return route.fulfill(status=404, headers=CORS, body='')
    pg.route('**/*', h)
    pg.goto(HOTE + 'dcs_mission_plan.html', wait_until='commit')
    attendre_shell(pg, 60000)
    pg.evaluate("openModule('rp')")
    fr = attendre_rp(pg)
    set_theatre(fr, theatre)
    viser(fr, la, lo, 9)
    if fr.evaluate("S.ui.layer") != 'dcs': choose(fr, 'dcs')
    key = 'alt-syria' if theatre == 'Syria' else 'alt-GermanyCW'
    attendre(fr, "OWN.down && " + CHARGEES + " && __RP.baseLayers.every(l => l._url.indexOf('/dcs/%s/') === 0)" % key, 'le miroir', lu=LU, delai=20000)
    assert [u for u in log if u.startswith(HOTE + 'dcs/%s/' % key)] and not [u for u in log if u.startswith(OLYMPUS)]
    assert 'Olympus' in attribution(fr)
    etat['nous'] = 'ok'
    fr.evaluate("setBase(); 0")
    attendre(fr, "!OWN.down && __RP.baseLayers.every(l => l._url.indexOf('/%s/') > 0) && " % d + CHARGEES, 'retour', lu=LU, delai=20000)
    assert not [u for u in log if u.startswith(OLYMPUS)] and pg.errs == []
    ctx.close()
