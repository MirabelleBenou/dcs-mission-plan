"""La check-list claire, jouée sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : « À faire maintenant » / « To do now » remplace « Suivante » / « Next » comme état de l'étape sur laquelle travailler
(liste ▾ des outils, menu Check-list, fiches et bande de l'accueil, planches et textes du Field Manual) avec un point plein sans direction ; la première étape du Flight Leader est faite dès qu'un groupe a un nom ;
ce qui rend une étape faite se dit en infobulle, sur la liste, le menu et l'état de chaque fiche. Les contrôles passent par le DOM ; les attentes sont des attentes d'état."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
from banc_attente import attendre, attendre_barre_stable, attendre_outil, attendre_shell
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '@@'); } } catch (e) {} })();"
ETATS = "() => [...document.querySelectorAll('[data-trame][data-step]')].map(e => e.dataset.trame + e.dataset.step + ':' + e.dataset.etat)"
MOT = {'fr': 'À faire maintenant', 'en': 'To do now'}
# ce qui rend chaque étape faite, dans l'ordre de la trame (MC 1 à 3, FL 1 à 4), puis « se coche aussi à la main »
COMMENT = {'fr': ['Faite quand le briefing a une photo', 'Faite au premier champ rempli du briefing', 'Faite à la sauvegarde du .miz', 'Faite quand un groupe a un nom',
                  'Faite quand une route a au moins 2 points', 'Faite à l’export de la datacard', 'Faite à l’export du paquet de vol, ou au partage du travail'],
           'en': ['Done once the briefing has a photo', 'Done at the first filled-in field of the briefing', 'Done when the .miz is saved', 'Done once a group has a name',
                  'Done once a route has at least 2 points', 'Done when the datacard is exported', 'Done when the flight package is exported, or the work is shared']}
MAIN = {'fr': ' ; se coche aussi à la main sur l’accueil', 'en': '; can also be ticked by hand on the home screen'}
# l'ordre de la trame -> l'identifiant de la fiche : MC rs, bg, hq ; FL fc, rp, dg, la bande
FICHES = ['#card-rs', '#card-bg', '#card-hq', '#card-fc', '#card-rp', '#card-dg', '#tr-band-fl']


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w=1280, h=800, lang='fr'):
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.set_default_navigation_timeout(90000)
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    pg.wait_for_function("() => document.querySelector('[data-trame][data-step]') && document.querySelector('.mp-tab .tr-prog').textContent !== ''", timeout=15000)
    return pg


def etats(pg, attendu, delai=10000):
    pg.wait_for_function("(a) => JSON.stringify((%s)()) === JSON.stringify(a)" % ETATS, arg=attendu, timeout=delai)


def poser_vols(pg, flights, attendu):
    """Écrit la fiche des groupes telle que le Flight Configurator l'écrit (un tableau flights) et attend l'état de la trame."""
    pg.evaluate("(f) => { localStorage.setItem('flight_set_v1', JSON.stringify({ format: 'dcs-flight-set-v1', theatre: '', flights: f })); trameRefresh(); }", flights)
    etats(pg, attendu)


def unite(**kw):
    return dict({'type': '', 'loadout': {}, 'radios': {}}, **kw)


VIDE = ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire']
FL1_FAITE = ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:option', 'fl4:afaire']


# ---------------------------------------------------------------- a. le mot et le signe
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_step_to_do_now_says_so_with_a_plain_dot_on_the_cards_the_list_and_the_menu(browser, lang):
    """a : l'état de l'étape à faire maintenant est « À faire maintenant » / « To do now », précédé d'un point plein (● : ni ▶ ni autre signe d'action), à l'accueil (fiches), dans la liste ▾ d'un outil et dans le menu Check-list ;
    aucun état ne dit « Suivante » ni « Next ». Les boutons « ▶ Commencer l'étape N » et la ligne « Étape N · SIGLE ▶ » gardent leur flèche."""
    pg = shell(browser, lang=lang)
    etats(pg, VIDE)
    cartes = pg.evaluate("() => ['card-bg', 'card-fc'].map(id => { const e = document.querySelector('#' + id + ' .tr-etat'); return [e.querySelector('.tr-ico').textContent, e.querySelector('.tr-txt').textContent, document.querySelector('#' + id + ' .cta').textContent.trim()]; })")
    assert [c[:2] for c in cartes] == [['●', MOT[lang]]] * 2, cartes
    assert cartes[0][2] == ('▶ Commencer l’étape 2' if lang == 'fr' else '▶ Start step 2')       # le bouton garde sa flèche : c'est un lien
    # le menu Check-list
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    menu = pg.evaluate("() => [...document.querySelectorAll('#cl-panel .tb-sw-suivante')].map(e => [e.querySelector('.tb-sw-ico').textContent, e.textContent.replace(/^./, '').trim()])")
    assert menu == [['●', MOT[lang]]] * 2, menu
    tous = pg.evaluate("() => [...document.querySelectorAll('#cl-panel .tb-sw-st')].map(e => e.textContent)")
    assert not [x for x in tous if 'uivante' in x or 'Next' in x or '▶' in x], tous
    pg.keyboard.press('Escape')
    attendre(pg, "!document.getElementById('cl-panel')", 'le menu fermé')
    # la liste ▾ d'un outil
    pg.evaluate("() => openModule('bg')")
    fr = attendre_outil(pg, 'bg', 90000)
    attendre_barre_stable(fr)
    fr.locator('.toolbar .tb-brand').click()
    attendre(fr, "!!document.querySelector('.tb-sw-panel')", 'la liste des outils ouverte')
    liste = fr.evaluate("() => [...document.querySelectorAll('.tb-sw-panel .tb-sw-suivante')].map(e => [e.querySelector('.tb-sw-ico').textContent, e.textContent.replace(/^./, '').trim()])")
    assert liste == [['●', MOT[lang]]] * 2, liste
    assert not [x for x in fr.evaluate("() => [...document.querySelectorAll('.tb-sw-panel .tb-sw-st')].map(e => e.textContent)") if 'uivante' in x or 'Next' in x or '▶' in x]
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_band_of_step_4_says_to_do_now_when_it_is_the_step_to_do(browser, lang):
    """a : la bande de l'étape 4 (remise du vol) prend le même mot quand c'est l'étape à faire maintenant (les trois autres du Flight Leader faites ou facultatives) ; aucune carte de l'accueil ne dit « Suivante »."""
    pg = shell(browser, lang=lang)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:option', 'fl4:suivante'])
    assert pg.evaluate("() => { const e = document.querySelector('#tr-band-fl .tr-etat'); return [e.querySelector('.tr-ico').textContent, e.querySelector('.tr-txt').textContent]; }") == ['●', MOT[lang]]
    tous = pg.evaluate("() => [...document.querySelectorAll('.tr-etat')].map(e => e.textContent)")
    assert not [x for x in tous if 'uivante' in x or 'Next' in x], tous


def test_the_field_manual_and_its_plates_say_to_do_now_and_no_more_next_step_as_a_state():
    """a : le Field Manual construit (textes et planche de l'accueil) dit « À faire maintenant » / « To do now » et plus « étape suivante » / « next step » comme état ; la flèche de la ligne « Étape N · SIGLE ▶ » reste."""
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    for mot in ('● à faire maintenant', '● to do now', 'À faire maintenant', 'To do now'):
        assert mot in fm, mot
    for ancien in ('▶ étape suivante', '▶ next step', 'Fait, Étape suivante', 'Done, Next step', '>Suivante<', '>Next<'):
        assert ancien not in fm, ancien
    assert '« Étape 2 · BG ▶ »' in fm or 'Étape 2 · BG ▶' in fm


# ---------------------------------------------------------------- b. FL 1
@needs_pw
def test_the_flight_configurator_step_is_done_as_soon_as_a_group_has_a_name(browser):
    """b : un groupe nommé suffit, même sans appareil, sans emport et sans radio ; un groupe sans nom (vide ou d'espaces) ne suffit pas, même avec un appareil, un emport et une fréquence ; la route reste une autre étape."""
    pg = shell(browser)
    etats(pg, VIDE)
    avec_tout = unite(type='Mi-24P', loadout={'pylons': {'1': {'CLSID': '{ABC}'}}}, radios={'1': {'1': '251.0'}})
    poser_vols(pg, [{'fcId': 'a', 'name': '', 'units': [avec_tout]}], VIDE)                      # sans nom : pas faite
    poser_vols(pg, [{'fcId': 'a', 'name': '   ', 'units': [avec_tout]}], VIDE)                   # que des espaces : pas faite
    poser_vols(pg, [{'fcId': 'a', 'name': 'CAESAR', 'units': [unite()]}], FL1_FAITE)             # nommé, sans appareil, ni emport, ni radio : faite
    poser_vols(pg, [{'fcId': 'a', 'name': '', 'units': []}, {'fcId': 'b', 'name': ' LEAD ', 'units': []}], FL1_FAITE)   # un seul des groupes suffit
    poser_vols(pg, [{'fcId': 'a', 'name': 'CAESAR', 'units': []}], FL1_FAITE)                    # même sans unité
    poser_vols(pg, [], VIDE)                                                                     # plus de groupe : à faire
    pg.evaluate("() => { localStorage.setItem('flight_set_v1', JSON.stringify({ format: 'dcs-flight-set-v1', theatre: '', flights: [{ fcId: 'a', name: 7, units: [] }] })); trameRefresh(); }")
    etats(pg, VIDE)                                                                              # un nom qui n'est pas du texte ne compte pas
    assert not pg.errs


@needs_pw
def test_naming_the_group_in_the_flight_configurator_makes_step_1_done_and_the_route_stays_to_do(browser):
    """b, de bout en bout : un groupe ajouté au Flight Configurator, sans nom, laisse l'étape 1 à faire ; son nom saisi (sans appareil choisi, ni emport, ni radio) la rend faite au retour à l'accueil, et le Route Planner devient l'étape à faire maintenant."""
    pg = shell(browser)
    fr = ouvrir_outil(pg, 'fc')
    fr.locator('[data-act="add-flight"]').first.click()
    pg.wait_for_function("() => { const g = JSON.parse(localStorage.getItem('flight_set_v1') || '{}'); return Array.isArray(g.flights) && g.flights.length === 1; }", timeout=15000)
    pg.evaluate("() => trameRefresh()")
    etats(pg, VIDE)                                                                       # un groupe sans nom : pas faite
    fr.locator('input[data-k="name"]').first.fill('COLT')
    pg.wait_for_function("() => { const g = JSON.parse(localStorage.getItem('flight_set_v1') || '{}'); return Array.isArray(g.flights) && g.flights[0] && g.flights[0].name === 'COLT'; }", timeout=15000)
    pg.evaluate("() => goHub()")
    etats(pg, FL1_FAITE)                                                                  # nommé : faite ; l'appareil, l'emport et les radios n'y changent rien
    assert not pg.errs


def ouvrir_outil(pg, tid):
    pg.evaluate("(t) => openModule(t)", tid)
    fr = attendre_outil(pg, tid)
    attendre_barre_stable(fr)
    return fr


# ---------------------------------------------------------------- c. ce qui rend une étape faite
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_each_of_the_seven_steps_says_in_a_tooltip_what_makes_it_done(browser, lang):
    """c : l'infobulle de chaque ligne de la liste ▾, de chaque ligne du menu Check-list et de l'état de chaque fiche (la bande comprise) dit ce qui rend l'étape faite, puis « se coche aussi à la main sur l'accueil » ;
    l'état d'une fiche dit en plus, sur sa 2e ligne, le geste de la ligne (cocher, décocher) ; l'aria-label des lignes garde numéro, outil et état."""
    pg = shell(browser, lang=lang)
    voulu = [c + MAIN[lang] for c in COMMENT[lang]]
    # les fiches de l'accueil
    cartes = pg.evaluate("(ids) => ids.map(id => document.querySelector(id + ' .tr-etat').title.split('\\n'))", FICHES)
    assert [c[0] for c in cartes] == voulu, cartes
    assert all(len(c) == 2 for c in cartes), cartes
    # le menu Check-list
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    menu = pg.evaluate("() => [...document.querySelectorAll('#cl-panel li.tbm-opt')].map(l => [l.title, l.getAttribute('aria-label')])")
    assert [m[0] for m in menu] == voulu, menu
    assert all(m[1].startswith(('Étape ', 'Step ')) and m[1].endswith(MOT[lang]) is (i in (1, 3)) for i, m in enumerate(menu)), menu       # numéro, outil, état (à vide : BG et FC sont à faire maintenant)
    pg.keyboard.press('Escape')
    attendre(pg, "!document.getElementById('cl-panel')", 'le menu fermé')
    # la liste ▾ d'un outil
    fr = ouvrir_outil(pg, 'rp')
    fr.locator('.toolbar .tb-brand').click()
    attendre(fr, "!!document.querySelector('.tb-sw-panel')", 'la liste ouverte')
    liste = fr.evaluate("() => [...document.querySelectorAll('.tb-sw-panel li.tbm-opt')].filter(l => l.querySelector('.tb-sw-n')).map(l => l.title)")
    assert liste == voulu, liste
    assert fr.evaluate("() => [...document.querySelectorAll('.tb-sw-panel li.tbm-opt')].filter(l => !l.querySelector('.tb-sw-n')).every(l => !l.title)")       # la ligne de retour et le Field Manual n'en ont pas
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_tooltips_follow_a_change_of_language(browser, lang):
    pg = shell(browser, lang=lang)
    autre = 'en' if lang == 'fr' else 'fr'
    pg.evaluate("() => toggleLang()")
    attendre(pg, "document.querySelector('#card-fc .tr-etat').title.split('\\n')[0] === %s" % json.dumps(COMMENT[autre][3] + MAIN[autre]), 'les infobulles dans l’autre langue', lu="document.querySelector('#card-fc .tr-etat').title")
    assert not pg.errs
