"""Route Planner : la « Carte DCS » quand le serveur de tuiles d'Olympus ne répond plus, jouée sur le shell construit (chromium, 1 280 x 800, Caucase).
Aucun réseau : le shell est servi sous une adresse inventée (pour que le miroir relatif de la page hôte soit intercepté), notre copie, le miroir et Olympus
sont des routes du banc ; une demande à Olympus « muette » est une route gardée sans réponse. Les contrôles passent par le DOM, les requêtes et l'état de la page."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tests' / 'fixtures' / 'rp_papier'))
from banc_attente import attendre, attendre_lu, attendre_outil, attendre_rp, attendre_shell, viser  # noqa: E402
import fabriquer as FAB  # noqa: E402
import test_rp_papier as TP  # noqa: E402
from test_rp_papier import PT, needs_pw  # noqa: E402

browser = TP.browser
HOTE = 'https://hote.test/'
SHELL = HOTE + 'dcs_mission_plan.html'
NOTRE = PT + 'alt-caucasus/'
MIROIR = HOTE + 'dcs/alt-caucasus/'
OLYMPUS = 'https://maps.dcsolympus.com/'
MIRROR_CFG = '{"configSchemaVersion":1,"dcs":{"url":"/dcs/{key}/{z}/{x}/{y}.png"}}'
TILE = FAB.png(256, 256, (40, 120, 200))
CORS = {'Access-Control-Allow-Origin': '*'}

CHARGEES = "__RP.baseLayers.length > 0 && __RP.baseLayers.every(l => !l.isLoading())"
ETAT = "({ n: __RP.baseLayers.length, charge: __RP.baseLayers.map(l => l.isLoading()), abandons: olympusFail, pause: olympusUntil, coupe: mirrorCut })"
EN_ATTENTE = "(() => { const a = [...document.querySelectorAll('.leaflet-tile-pane img.leaflet-tile')]; return a.length > 0 && a.every(i => i.src.indexOf('dcsolympus') !== -1); })()"
VUES = "document.querySelectorAll('.leaflet-tile-pane img.leaflet-tile-loaded').length"


class Bench:
    """notre, miroir, olympus : le statut rendu (200 : une tuile) ; olympus = None : la demande est gardée sans réponse."""

    def __init__(self, notre=404, miroir=404, olympus=None):
        self.notre, self.miroir, self.olympus = notre, miroir, olympus
        self.log, self.gardees = [], []

    def handler(self, route):
        url = route.request.url
        if url.startswith(('data:', 'blob:')):
            return route.continue_()
        if url.split('#')[0] == SHELL:
            return route.fulfill(status=200, content_type='text/html; charset=utf-8', path=str(ROOT / 'dist' / 'dcs_mission_plan.html'))
        self.log.append(url)
        statut = 404
        if url.startswith(OLYMPUS):
            if self.olympus is None:
                self.gardees.append(route)
                return None
            statut = self.olympus
        elif url.startswith(NOTRE):
            statut = self.notre
        elif url.startswith(MIROIR):
            statut = self.miroir
        if statut == 200:
            return route.fulfill(status=200, headers=CORS, content_type='image/png', body=TILE)
        return route.fulfill(status=statut, headers=CORS, body='')

    def vers(self, prefixe, depuis=0):
        return [u for u in self.log[depuis:] if u.startswith(prefixe)]


@pytest.fixture
def ouvrir(browser):
    ouverts = []

    def f(hote=False, init='', **kw):
        ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, locale='fr-FR')
        if hote:
            ctx.add_init_script("try { localStorage.setItem('map_layers_v1', '%s'); } catch (e) {}" % MIRROR_CFG)
        if init:
            ctx.add_init_script(init)
        pg = ctx.new_page()
        pg.errs = []
        pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
        bench = Bench(**kw)
        pg.route('**/*', bench.handler)
        ouverts.append((ctx, bench))
        pg.goto(SHELL, wait_until='commit')
        attendre_shell(pg, 60000)
        pg.evaluate("openModule('rp')")
        return pg, bench

    yield f
    for ctx, bench in ouverts:
        for route in bench.gardees:
            try:
                route.abort()
            except Exception:       # la page a déjà arrêté la demande
                pass
        ctx.close()


def carte(pg):
    fr = attendre_rp(pg)
    assert fr.evaluate("[S.theatre, S.ui.layer]") == ['Caucasus', 'dcs']
    return fr


def chargees(fr):
    attendre(fr, CHARGEES, 'plus aucune tuile du fond en cours de chargement', lu=ETAT, delai=30000)


@needs_pw
def test_the_tool_opens_while_olympus_does_not_answer(ouvrir):
    pg, b = ouvrir(init="if (window.parent !== window) window.addEventListener('load', () => { window.__auLoad = document.querySelectorAll('img.leaflet-tile').length; });")
    fr = attendre_outil(pg, 'rp')             # « Chargement… » parti, la barre et son bouton de retour posés
    assert fr.evaluate("window.__auLoad") == 0        # aucune tuile demandée avant le « load » : il ne les attend pas
    attendre_lu(pg, lambda: len(b.gardees), lambda n: n > 0, 'des demandes à Olympus, sans réponse')
    assert fr.evaluate("olympusGot") == -1
    assert pg.errs == []


@needs_pw
def test_silent_tiles_are_given_up_then_olympus_is_left_alone_for_a_while(ouvrir):
    pg, b = ouvrir()
    fr = carte(pg)
    fr.evaluate("""() => { window.__erreurs = []; __RP.baseLayers.forEach((l, i) => l.on('tileerror', e => __erreurs.push(i + ':' + e.coords.z + '/' + e.coords.x + '/' + e.coords.y))); }""")
    chargees(fr)
    assert fr.evaluate("olympusUntil > performance.now()")
    erreurs = fr.evaluate("__erreurs")
    assert len(erreurs) >= 8 and len(erreurs) == len(set(erreurs)), erreurs        # done une seule fois par tuile
    assert fr.evaluate("[...document.querySelectorAll('.leaflet-tile-pane img')].filter(i => i.src.indexOf('dcsolympus') !== -1).length") == 0
    n = len(b.log)
    viser(fr, 42.0, 43.0, 9)
    chargees(fr)
    attendre_lu(pg, lambda: b.vers(NOTRE, n), bool, 'notre copie demandée pendant la pause')
    assert b.vers(OLYMPUS, n) == []
    n = len(b.log)
    fr.evaluate("olympusUntil = 0")          # la pause est finie
    viser(fr, 43.5, 40.0, 10)
    attendre_lu(pg, lambda: b.vers(OLYMPUS, n), bool, 'Olympus redemandé après la pause')
    assert pg.errs == []


@needs_pw
def test_the_deadline_decision(ouvrir):
    pg, b = ouvrir(olympus=404)
    fr = carte(pg)
    chargees(fr)
    r = fr.evaluate("""() => {
      const raz = () => { olympusFail = 0; olympusUntil = 0; olympusGot = -1; }, r = {};
      raz();
      const t = performance.now() - 10;
      olympusReceived();
      r.recue = [olympusDeadline(t), olympusFail];
      raz();
      r.aucune = [olympusDeadline(performance.now()), olympusFail, olympusPaused()];
      raz();
      r.huit = [1, 2, 3, 4, 5, 6, 7, 8].map(() => olympusDeadline(performance.now()));
      r.coupe = [olympusPaused(), olympusFail, Math.round((olympusUntil - performance.now()) / 1000)];
      r.pendant = [olympusDeadline(performance.now()), olympusFail];
      raz();
      for (let i = 0; i < 7; i++) olympusDeadline(performance.now());
      olympusReceived();
      r.zero = olympusFail;
      r.apres = [olympusDeadline(performance.now() + 1), olympusFail, olympusPaused()];
      r.chiffres = [OLYMPUS_WAIT_MS, OLYMPUS_FAIL_MAX, OLYMPUS_PAUSE_MS];
      raz();
      return r;
    }""")
    assert r == {'recue': ['again', 0], 'aucune': ['drop', 1, False], 'huit': ['drop'] * 7 + ['cut'], 'coupe': [True, 0, 300],
                 'pendant': ['drop', 0], 'zero': 0, 'apres': ['drop', 1, False], 'chiffres': [5000, 8, 300000]}, r
    assert pg.errs == []


@needs_pw
def test_a_tile_sent_again_is_given_up_when_nothing_else_arrives(ouvrir):
    pg, b = ouvrir()
    fr = carte(pg)
    attendre(fr, EN_ATTENTE, 'toutes les tuiles en attente chez Olympus', lu=ETAT)
    n = fr.evaluate("""() => { window.__issues = [];
      const f = olympusDeadline; olympusDeadline = a => { const r = f(a); __issues.push(r); return r; };
      olympusReceived();       // une réception, après toutes les demandes
      return document.querySelectorAll('.leaflet-tile-pane img.leaflet-tile').length; }""")
    chargees(fr)
    issues = fr.evaluate("__issues")
    assert issues.count('again') == n and len(issues) == 2 * n and 'cut' in issues, (n, issues)
    assert fr.evaluate("olympusPaused()") is True
    assert pg.errs == []


@needs_pw
def test_a_quick_error_from_olympus_never_stops_it(ouvrir):
    pg, b = ouvrir(olympus=404)
    fr = carte(pg)
    chargees(fr)
    attendre_lu(pg, lambda: len(b.vers(OLYMPUS)), lambda n: n > 8, 'plus de 8 tuiles demandées à Olympus')
    assert fr.evaluate("[olympusFail, olympusUntil]") == [0, 0]
    n = len(b.log)
    viser(fr, 42.0, 43.0, 9)
    attendre_lu(pg, lambda: b.vers(OLYMPUS, n), bool, 'Olympus encore demandé')
    assert pg.errs == []


@needs_pw
def test_a_cut_mirror_is_asked_again_during_the_pause(ouvrir):
    pg, b = ouvrir(olympus=404)
    fr = carte(pg)
    chargees(fr)
    assert fr.evaluate("mirrorCut") is True          # notre copie en 404 à tout : coupée
    b.notre = 200
    n = len(b.log)
    fr.evaluate("() => { olympusUntil = performance.now() + 3600000; setBase(); }")
    attendre(fr, VUES + ' > 0 && ' + CHARGEES, 'les tuiles de notre copie affichées', lu=ETAT)
    assert b.vers(NOTRE, n) and b.vers(OLYMPUS, n) == [], b.log[n:]
    assert pg.errs == []


@needs_pw
def test_with_the_host_mirror_olympus_is_never_asked_and_the_mirror_never_cut(ouvrir):
    pg, b = ouvrir(hote=True, miroir=502, olympus=404)
    fr = carte(pg)
    chargees(fr)
    attendre_lu(pg, lambda: len(b.vers(MIROIR)), lambda n: n > 8, 'plus de 8 tuiles demandées au miroir')
    n = len(b.log)
    viser(fr, 42.0, 43.0, 9)
    chargees(fr)
    attendre_lu(pg, lambda: b.vers(MIROIR, n), bool, 'le miroir encore demandé')
    assert b.vers(OLYMPUS) == [] and b.vers(NOTRE) == [], b.log
    assert fr.evaluate("[mirrorCut, mirrorFail]") == [False, 0]
    b.miroir = 200
    viser(fr, 43.5, 40.0, 10)
    attendre(fr, VUES + ' > 0 && ' + CHARGEES, 'les tuiles du miroir affichées', lu=ETAT)
    assert b.vers(OLYMPUS) == []
    assert pg.errs == []


@needs_pw
def test_tiles_dropped_by_leaflet_count_nowhere(ouvrir):
    pg, b = ouvrir()
    fr = carte(pg)
    attendre(fr, EN_ATTENTE, 'toutes les tuiles en attente chez Olympus', lu=ETAT)
    fr.evaluate("""() => { window.__echeances = 0; window.__abandons = 0; window.__laissees = 0;
      const f = olympusDeadline; olympusDeadline = a => { __echeances++; return f(a); };
      __RP.baseLayers.forEach(l => { l.on('tileabort tileunload', () => __laissees++); l.on('tileerror', e => { if (e.error.message === 'olympus timeout') __abandons++; }); });
      __RP.map.setZoom(__RP.map.getZoom() + 3, { animate: false }); }""")
    chargees(fr)        # les délais des tuiles laissées, armés avant ceux des nouvelles, sont passés eux aussi
    laissees, echeances, abandons = fr.evaluate("[__laissees, __echeances, __abandons]")
    assert laissees > 0 and abandons > 0 and echeances == abandons, (laissees, echeances, abandons)
    assert pg.errs == []


@needs_pw
def test_calls_before_the_load_lay_the_layers_once(ouvrir):
    init = """if (window.parent !== window) window.addEventListener('DOMContentLoaded', () => {       /* après init(), avant le « load » */
      if (typeof S === 'undefined') return;
      S.ui.places = true; setBase(); setBase(); syncPlaces(); setBase();
      window.__avant = [document.readyState, __RP.baseLayers.length, !!__RP.placesLayer];
      window.__poses = []; __RP.map.on('layeradd', e => { if (e.layer instanceof L.TileLayer) __poses.push(e.layer === __RP.placesLayer ? 'noms' : 'fond'); });
    });"""
    pg, b = ouvrir(init=init, olympus=200)
    fr = carte(pg)
    assert fr.evaluate("window.__avant") == ['interactive', 0, False]
    n = fr.evaluate("__RP.baseLayers.length")
    poses = fr.evaluate("window.__poses")
    assert n > 0 and poses.count('fond') == n and poses.count('noms') == 1, (n, poses)
    assert pg.errs == []
