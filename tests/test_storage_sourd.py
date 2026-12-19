"""Un outil réaffiché relit ce que les autres ont changé, même quand le navigateur n'a livré aucun évènement « storage » à son cadre.
Le cadre sourd : un écouteur « storage » posé par un script d'amorçage, avant ceux de l'outil, qui arrête l'évènement quand le drapeau de la fenêtre est levé.
Les contrôles passent par l'état des pages (DOM et variables de l'outil), jamais par une capture."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_route_heures import CHROMIUM, SEED, SHELL, attendre_shell, exemple, needs_pw, open_dg, open_rp  # noqa: E402
from banc_attente import attendre  # noqa: E402

AMORCE = "window.addEventListener('storage', e => { if (window.__mpSourd) e.stopImmediatePropagation(); });"
SOURD = "() => { window.__mpSourd = true; }"


def shell(br, w, h, lang='fr'):
    """Comme shell() du banc, avec le script d'amorçage posé avant le chargement : il s'exécute dans chaque document neuf, cadres srcdoc compris"""
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.add_init_script(AMORCE)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in ('mc', 'fl'):
        exemple(pg, g)
    pg.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    return pg
NAV_AUTRE = {'ref': 'mag', 'mode': 'manual', 'decl': '7', 'year': '1984', 'force': False}


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def rp_changes(fr):
    """Le Route Planner change le théâtre, les unités et les réglages de cap, par ses propres fonctions"""
    fr.evaluate("""(nav) => { setTheatre('Syria'); S.units.distance = 'nm'; S.units.altitude = 'ft'; mpUnitsWrite(); S.navDisplay = nav; persistState(); mpNavWrite(); }""", NAV_AUTRE)
    assert fr.evaluate("() => [mpTheatreRead(), mpUnitsRead().distance, mpNavRead().decl]") == ['Syria', 'nm', '7']


def dg_state(dg):
    return dg.evaluate("() => ({ th: doc.theatre, u: [dgU.distance, dgU.altitude], n: [dgN.ref, dgN.mode, dgN.decl] })")


def rp_state(fr):
    return fr.evaluate("() => ({ th: S.theatre, u: [S.units.distance, S.units.altitude], n: [S.navDisplay.ref, S.navDisplay.mode, S.navDisplay.decl] })")


SUIVI = {'th': 'Syria', 'u': ['nm', 'ft'], 'n': ['mag', 'manual', '7']}


@needs_pw
def test_a_deaf_datacard_generator_reads_back_theatre_units_and_heading_settings_when_it_is_shown_again(browser):
    pg = shell(browser, 1280, 860)
    dg = open_dg(pg)
    dg.evaluate(SOURD)
    avant = dg_state(dg)
    assert avant != SUIVI
    fr = open_rp(pg)
    rp_changes(fr)
    pg.wait_for_timeout(400)                                                                         # délai voulu : T0, le temps qu'un évènement aurait mis ; le cadre sourd n'a rien suivi
    assert dg_state(dg) == avant
    dg = open_dg(pg)
    attendre(dg, "doc.theatre === 'Syria' && dgU.distance === 'nm' && dgN.decl === '7'", 'le Datacard Generator a relu le stockage', lu='[doc.theatre, dgU.distance, dgN.decl]')
    assert dg_state(dg) == SUIVI
    assert pg.errs == []


@needs_pw
def test_a_deaf_datacard_generator_reads_back_a_changed_route_point_when_it_is_shown_again(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    dg = open_dg(pg)
    attendre(dg, "!!dgRTcalc(curCard())", 'la carte suit la route du Route Planner')
    ligne = "() => curCard().nav.map(l => l.name)"
    avant = dg.evaluate(ligne)
    dg.evaluate(SOURD)
    fr = open_rp(pg)
    fr.evaluate("() => { S.points[0].name = 'CHANGE-RP'; persistState(); }")
    pg.wait_for_timeout(400)       # délai voulu : T0, le temps qu'un évènement aurait mis ; le cadre sourd n'a rien suivi
    assert dg.evaluate(ligne) == avant and 'CHANGE-RP' not in avant                                  # T0
    dg = open_dg(pg)
    attendre(dg, "curCard().nav.some(l => l.name === 'CHANGE-RP')", 'la ligne de route porte le changement', lu=ligne.replace('() =>', '(() =>') + ')()')
    assert pg.errs == []


@needs_pw
def test_a_deaf_datacard_generator_reads_back_by_the_focus_event_alone(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    dg = open_dg(pg)                                                                                 # le cadre du DG est visible
    dg.evaluate(SOURD)
    dg.evaluate("() => { window.__show = 0; window.mpOnShow = () => { window.__show++; }; }")        # le retour ne passe pas par mpOnShow
    avant = dg_state(dg)
    fr.evaluate("() => { S.units.distance = 'nm'; S.units.altitude = 'ft'; mpUnitsWrite(); }")       # le RP, caché, écrit les unités
    pg.wait_for_timeout(400)       # délai voulu : T0, le temps qu'un évènement aurait mis ; le cadre sourd n'a rien suivi
    assert dg_state(dg) == avant and avant['u'] == ['km', 'm']                                       # T0
    dg.evaluate("() => window.dispatchEvent(new Event('focus'))")
    attendre(dg, "dgU.distance === 'nm' && dgU.altitude === 'ft'", 'le focus a fait relire les unités', lu='[dgU.distance, dgU.altitude, window.__show]')
    assert dg.evaluate("() => window.__show") == 0
    assert pg.errs == []


@needs_pw
def test_a_deaf_route_planner_reads_back_theatre_units_and_heading_settings_when_it_is_shown_again(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    fr.evaluate(SOURD)
    avant = rp_state(fr)
    assert avant != SUIVI
    dg = open_dg(pg)
    dg.evaluate("""(nav) => { dgSetTheatre('Syria', false); dgUnitsSet({ mass: 'kg', distance: 'nm', altitude: 'ft' }, false); dgNavSet(nav, false); }""", NAV_AUTRE)
    pg.wait_for_timeout(400)       # délai voulu : T0, le temps qu'un évènement aurait mis ; le cadre sourd n'a rien suivi
    assert rp_state(fr) == avant                                                                     # T0
    fr = open_rp(pg)
    attendre(fr, "S.theatre === 'Syria' && S.units.distance === 'nm' && S.navDisplay.decl === '7'", 'le Route Planner a relu le stockage', lu='[S.theatre, S.units.distance, S.navDisplay.decl]')
    assert rp_state(fr) == SUIVI
    assert pg.errs == []


@needs_pw
def test_a_deaf_route_planner_does_not_overwrite_a_change_the_datacard_made_to_a_route_that_is_not_active(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    fr.evaluate("() => { addRoute(); }")                                                             # deux routes ; la seconde est active
    assert fr.evaluate("() => [__RP.routes.routes.length, __RP.routes.active]") == [2, 1]
    fr.evaluate(SOURD)
    dg = open_dg(pg)
    ok = dg.evaluate("""() => { const set = rwReadSet(); const r = rwUpdateRoute(set.routes[0].rid, route => { route.name = 'CHANGE-DG'; }); return r.ok; }""")
    assert ok is True
    pg.wait_for_timeout(400)       # délai voulu : T0, le temps qu'un évènement aurait mis ; le cadre sourd n'a rien suivi
    assert fr.evaluate("() => __RP.routes.routes[0].name") != 'CHANGE-DG'                            # T0
    fr.evaluate("() => { S.name = 'AUTRE'; persistState(); }")
    noms = dg.evaluate("() => { const o = JSON.parse(localStorage.getItem('route_set_v1')); return [o.routes[0].name, o.routes[o.active].name, o.active]; }")
    assert noms == ['CHANGE-DG', 'AUTRE', 1]
    assert pg.errs == []


COMPTE = """() => { window.__ecr = 0; const s = Storage.prototype.setItem, r = Storage.prototype.removeItem;
  Storage.prototype.setItem = function () { window.__ecr++; return s.apply(this, arguments); };
  Storage.prototype.removeItem = function () { window.__ecr++; return r.apply(this, arguments); }; }"""


@needs_pw
def test_coming_back_with_nothing_changed_elsewhere_writes_nothing(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    dg = open_dg(pg)
    fr = open_rp(pg)
    dg = open_dg(pg)
    pg.wait_for_timeout(600)       # attente gardée : rien dans le DOM ni dans l'état ne dit que les écritures différées des ouvertures sont finies (le test compte ensuite les écritures)
    for nom, cadre in (('dg', dg), ('rp', fr)):
        cadre.evaluate(COMPTE)
        cadre.evaluate("() => { mpOnShow(); window.dispatchEvent(new Event('focus')); }")
    pg.wait_for_timeout(800)       # délai voulu : le test vérifie qu'aucune écriture ne vient dans les 800 ms qui suivent le retour
    assert [dg.evaluate("() => window.__ecr"), fr.evaluate("() => window.__ecr")] == [0, 0]
    assert pg.errs == []
