"""La trame de l'accueil de Mission Plan, jouée sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : l'ordre des fiches, le contrat DOM à vide, les états déduits du travail,
les coches (décocher, recharger), les gestes qui marquent une étape, l'ouverture du .miz depuis la barre de l'accueil (HQ caché, le nom de la mission, le BG qui la voit, HQ modifié et sa question),
le bouton d'étape de la barre des outils (sa forme longue et ses formes courtes). Les contrôles passent par le DOM, jamais par une capture."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
from banc_attente import attendre_barre_stable, attendre_outil, attendre_shell
from banc_stockage import reopen
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '@@'); } } catch (e) {} })();"
ETATS = "() => [...document.querySelectorAll('[data-trame][data-step]')].map(e => e.dataset.trame + e.dataset.step + ':' + e.dataset.etat)"
PROG = "() => [document.getElementById('tr-prog-mc').textContent, document.getElementById('tr-prog-fl').textContent]"
ORDRE = "() => [...document.querySelectorAll('#grp-mc [id^=card-], #grp-fl [id^=card-]')].map(e => e.id)"
VIDE = ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:suivante', 'fl2:afaire', 'fl3:afaire', 'fl4:afaire']


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w=1280, h=800, lang='fr'):
    """Le shell sans travail (aucun exemple posé) : le contexte est neuf, le stockage vide."""
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.set_default_navigation_timeout(90000)
    pg.errs = []
    pg.on('dialog', lambda d: d.accept())      # « quitter la page ? » tant qu'une mission est ouverte dans HQ
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    pg.wait_for_function("() => document.querySelector('[data-trame][data-step]') && document.querySelector('.mp-tab .tr-prog').textContent !== ''", timeout=15000)
    return pg


def attendre_etats(pg, attendu, delai=10000):
    pg.wait_for_function("(a) => JSON.stringify((%s)()) === JSON.stringify(a)" % ETATS, arg=attendu, timeout=delai)


@needs_pw
def test_the_cards_follow_the_order_of_the_trame(browser):
    pg = shell(browser)
    assert pg.evaluate(ORDRE) == ['card-rs', 'card-bg', 'card-hq', 'card-fc', 'card-rp', 'card-dg']
    # chaque fiche est un groupe, son numéro est celui de l'étape, son état est un bouton à bascule
    for role, ids in (('mc', ['rs', 'bg', 'hq']), ('fl', ['fc', 'rp', 'dg'])):
        for k, tid in enumerate(ids):
            card = pg.evaluate("(id) => { const c = document.getElementById('card-' + id); const s = c.querySelector('.tr-etat'); return [c.getAttribute('role'), c.dataset.trame, c.dataset.step, s.tagName, s.getAttribute('aria-pressed') !== null]; }", tid)
            assert card == ['group', role, str(k + 1), 'BUTTON', True], tid
    # la bande de l'étape 4 : sous les cartes du Flight Leader
    assert pg.evaluate("() => !!document.querySelector('#grp-fl #tr-band-fl')")
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang,prog', [('fr', ['0 / 2 faites', '0 / 4 faites']), ('en', ['0 / 2 done', '0 / 4 done'])])
def test_the_empty_dom_contract(browser, lang, prog):
    pg = shell(browser, lang=lang)
    assert pg.evaluate(ETATS) == VIDE
    assert pg.evaluate(PROG) == prog
    assert not pg.errs


@needs_pw
def test_states_after_the_flight_leader_example_and_the_unticking_survives_a_reload(browser):
    pg = shell(browser)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:suivante', 'fl4:afaire'])
    assert pg.evaluate(PROG) == ['0 / 2 faites', '2 / 4 faites']
    # décocher FL2 : le RP redevient « suivante », la coche est écrite (une marque qui diffère de la déduction)
    pg.locator('#card-rp .tr-etat').click()
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:afaire', 'fl4:afaire'])
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')")) == {'format': 1, 'marks': {'2': False}}
    assert pg.evaluate("() => document.getElementById('landing') && getComputedStyle(document.getElementById('landing')).display !== 'none'")
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='trame')
    pg.wait_for_function("() => document.querySelector('.mp-tab .tr-prog').textContent !== ''", timeout=15000)
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:afaire', 'fl4:afaire'])
    # cocher DG : une marque qui diffère de la déduction ; recocher RP : la marque est retirée quand la déduction la rejoint
    pg.locator('#card-dg .tr-etat').click()
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:fait', 'fl4:afaire'])
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')"))['marks'] == {'2': False, '3': True}
    pg.locator('#card-rp .tr-etat').click()
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')"))['marks'] == {'3': True}
    assert not pg.errs


@needs_pw
def test_the_mission_commander_example_and_the_gesture_marks(browser):
    pg = shell(browser)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')") is True
    attendre_etats(pg, ['mc1:option', 'mc2:fait', 'mc3:suivante', 'fl1:suivante', 'fl2:afaire', 'fl3:afaire', 'fl4:afaire'])
    assert pg.evaluate(PROG) == ['1 / 2 faites', '0 / 4 faites']
    # les gestes (HQ écrit le .miz ; le DG exporte ; le FC exporte le paquet) marquent leur étape par MP_TRAME_MARK
    pg.evaluate("() => window.MP_TRAME_MARK('mc', 3)")
    pg.evaluate("() => window.MP_TRAME_MARK('fl', 3)")
    pg.evaluate("() => window.MP_TRAME_MARK('fl', 4)")
    attendre_etats(pg, ['mc1:option', 'mc2:fait', 'mc3:fait', 'fl1:suivante', 'fl2:afaire', 'fl3:fait', 'fl4:fait'])
    assert pg.evaluate(PROG)[0] == 'prêt'      # tout ce qui est demandé au Mission Commander est fait
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_mc_v1')"))['marks'] == {'3': True}
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')"))['marks'] == {'3': True, '4': True}
    assert not pg.errs


def miz(tmp_path):
    import miz_fixture
    p = tmp_path / 'Op_Frelon_v3.miz'
    miz_fixture.make(str(p))
    return str(p)


def ouvrir_miz(pg, chemin):
    with pg.expect_file_chooser() as fc:
        pg.locator('#btn-miz-open').click()
    fc.value.set_files(chemin)
    pg.wait_for_function("() => document.getElementById('btn-miz-label').textContent === 'Op_Frelon_v3'", timeout=30000)


@needs_pw
def test_the_miz_opens_from_the_home_bar_and_the_home_stays(browser, tmp_path):
    pg = shell(browser)
    assert pg.evaluate("() => document.getElementById('btn-miz-label').textContent") == 'Ouvrir un .miz…'
    ouvrir_miz(pg, miz(tmp_path))
    # l'accueil est toujours à l'écran, HQ est chargé mais caché, le bouton porte le nom de la mission
    assert pg.evaluate("() => getComputedStyle(document.getElementById('landing')).display !== 'none'")
    hq = pg.evaluate("() => { const f = document.getElementById('iframe-hq'); return [!!f, f && getComputedStyle(f).display]; }")
    assert hq == [True, 'none']
    assert pg.evaluate("() => document.getElementById('btn-miz-open').title") == 'Op_Frelon_v3 — Changer de mission…'
    assert pg.evaluate("() => !!localStorage.getItem('mission_snapshot_v1')")
    # un travail ouvert par « Ouvrir… » ne change pas la mission
    texte = (ROOT / 'samples' / 'example_work_fr.json').read_text(encoding='utf-8')
    assert pg.evaluate("(t) => window.MP_WORK_OPEN_TEXT(t, 'travail.json').then(() => true)", texte) is True
    pg.wait_for_timeout(500)
    assert pg.evaluate("() => document.getElementById('btn-miz-label').textContent") == 'Op_Frelon_v3'
    # le Briefing Generator voit la mission d'HQ (sa ligne de mission)
    pg.locator('#card-bg').click()
    bg = attendre_outil(pg, 'bg')
    bg.wait_for_function("() => document.querySelector('.mp-ml') && document.querySelector('.mp-ml').textContent !== ''", timeout=15000)
    assert 'Op_Frelon_v3' in bg.evaluate("() => document.querySelector('.mp-ml').textContent")
    assert not pg.errs


@needs_pw
def test_the_miz_button_after_a_reload_and_with_unsaved_hq_changes(browser, tmp_path):
    pg = shell(browser)
    chemin = miz(tmp_path)
    ouvrir_miz(pg, chemin)
    # HQ modifié : le bouton affiche HQ, qui pose sa question avant de perdre les modifications
    hq = pg.query_selector('#iframe-hq').content_frame()
    assert hq.evaluate("() => { _HQ_DIRTY = 1; return window.MP_HQ.dirty(); }") == 1      # _HQ_DIRTY est un « let » de HQ : on l'écrit depuis son cadre
    with pg.expect_file_chooser() as fc:
        pg.locator('#btn-miz-open').click()
    fc.value.set_files(chemin)
    pg.wait_for_function("() => { const f = document.getElementById('iframe-hq'); const d = f && f.contentDocument.getElementById('ui-confirm'); return !!d && !d.hidden && getComputedStyle(f).display !== 'none'; }", timeout=30000)
    assert pg.evaluate("() => getComputedStyle(document.getElementById('landing')).display === 'none'")
    pg.evaluate("() => { document.getElementById('iframe-hq').contentDocument.getElementById('ui-confirm-cancel').click(); }")
    # après un rechargement, la mission n'est plus gardée : « Ouvrir un .miz… »
    hq.evaluate("() => { _HQ_DIRTY = 0; }")
    reopen(pg, lambda p: attendre_shell(p, 60000), gone=('mission_snapshot_v1',), outil='miz')
    pg.wait_for_function("() => document.getElementById('btn-miz-label').textContent === 'Ouvrir un .miz…'", timeout=15000)
    assert not pg.errs


LIEN = """() => { const l = document.querySelector('.toolbar .tb-brand .mp-trame-role'), b = document.querySelector('.toolbar .mp-step-btn'), br = document.querySelector('.toolbar .tb-brand');
  const vis = e => !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0;
  return { lien: vis(l) ? l.textContent : null, tag: l && l.tagName, bouton: vis(b) ? b.textContent : null, tip: l && l.title, wl: l && Math.round(l.getBoundingClientRect().width), wb: br && Math.round(br.getBoundingClientRect().width),
           brandFits: !!l && l.scrollWidth <= l.clientWidth + 1 }; }"""


@needs_pw
@pytest.mark.parametrize('w,tid,lien,bouton', [(1280, 'bg', 'étape 2 / 3 · suivante ▶', None), (1280, 'rp', 'suivante ▶', None), (1000, 'rp', 'suivante ▶', None), (390, 'rp', None, '3 ▶')])
def test_the_next_step_is_a_link_under_the_tool_name_or_a_button_where_the_bar_is_in_icons(browser, w, tid, lien, bouton):
    """B1 : tant que la marque montre son sous-titre, « suivante ▶ » est un bouton-lien sous le nom de l'outil, qui n'élargit pas la marque et raccourcit son texte ; la marque sans sous-titre,
    le bouton « N ▶ » est dans la barre ; jamais les deux."""
    pg = shell(browser, w=w, h=800 if w > 700 else 844)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')") is True
    pg.evaluate("(t) => document.getElementById('card-' + t).click()", tid)
    fr = attendre_outil(pg, tid)
    attendre_barre_stable(fr)
    lu = fr.evaluate(LIEN)
    assert lu['lien'] == lien and lu['bouton'] == bouton, lu
    assert fr.evaluate("() => { const bar = document.querySelector('.toolbar'); return bar.scrollWidth <= bar.clientWidth + 1; }")
    suivant = {'bg': 'hq', 'rp': 'dg'}[tid]
    if lien:
        assert lu['tag'] == 'BUTTON' and lu['brandFits'] and 'Étape suivante' in lu['tip'], lu
        assert fr.evaluate("() => !!document.querySelector('.toolbar .mp-step-btn') && getComputedStyle(document.querySelector('.toolbar .mp-step-btn')).display === 'none'")
        fr.locator('.toolbar .tb-brand .mp-trame-role').click()
    else:
        assert fr.evaluate("() => document.querySelector('.toolbar .mp-step-btn').previousElementSibling.classList.contains('tb-brand')")
        fr.locator('.toolbar .mp-step-btn').click()
    attendre_outil(pg, suivant)
    assert pg.evaluate("() => activeModule") == suivant
    assert not pg.errs


@needs_pw
def test_the_brand_keeps_its_width_and_hq_has_no_next_link(browser):
    pg = shell(browser, w=1280)
    pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')")
    pg.evaluate("() => document.getElementById('card-hq').click()")
    fr = attendre_outil(pg, 'hq')
    attendre_barre_stable(fr)
    lu = fr.evaluate(LIEN)
    assert lu['tag'] == 'SPAN' and lu['lien'] == 'Mission Commander · étape 3 / 3' and lu['bouton'] is None, lu
    assert fr.evaluate("() => !document.querySelector('.toolbar .mp-step-btn')")
    # le nom de l'outil seul fixe la largeur de la marque : la ligne n'est jamais plus large
    assert lu['wl'] <= lu['wb'], lu
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('w', [360, 345])
def test_the_bar_fits_at_360_and_display_goes_under_the_more_menu(browser, w):
    """A1 : à partir de l'étape 8, Affichage part sous « ⋯ » quand la barre ne tient pas sans ; sa ligne ouvre le même menu. RS et HQ n'ont pas Affichage."""
    ctx = browser.new_context(viewport={'width': w, 'height': 640}, locale='fr-FR', has_touch=True, is_mobile=True)
    ctx.add_init_script(SEED.replace('@@', 'fr'))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for tid in ('rs', 'hq', 'bg', 'fc', 'rp', 'dg'):
        pg.evaluate("(id) => (window.MP_OPEN_MODULE || openModule)(id)", tid)
        fr = attendre_outil(pg, tid)
        attendre_barre_stable(fr)
        r = fr.evaluate("""() => { const bar = document.querySelector('.toolbar'); const d = document.getElementById('btn-display');
            return { fit: bar.scrollWidth <= bar.clientWidth, more: !!document.querySelector('.tb-more-btn') && !document.querySelector('.tb-more-btn').hasAttribute('data-mp-off'),
                     step: !!document.querySelector('.toolbar .mp-step-btn') && getComputedStyle(document.querySelector('.toolbar .mp-step-btn')).display !== 'none',
                     dsp: d ? d.hasAttribute('data-mp-off') : null, back: getComputedStyle(document.querySelector('.mp-back-injected')).display !== 'none' }; }""")
        assert r['fit'] and r['back'], (tid, r)
        if tid in ('bg', 'fc', 'rp', 'dg'):
            assert r['dsp'] is True and r['more'] and r['step'], (tid, r)       # Affichage est sous « ⋯ » ; le bouton d'étape et ◄ restent
            fr.locator('.tb-more-btn').click()
            fr.locator('.tb-more-panel li', has_text='Affichage').click()
            fr.wait_for_function("() => document.getElementById('btn-display').getAttribute('aria-expanded') === 'true'", timeout=5000)
            assert fr.evaluate("() => [...document.querySelectorAll('[class*=panel]')].some(e => /dsp-panel/.test(e.id + ' ' + e.className) && e.getBoundingClientRect().width > 0)")
            pg.keyboard.press('Escape')
            fr.wait_for_function("() => !document.getElementById('btn-display').hasAttribute('data-mp-anchor')", timeout=5000)
        else:
            assert r['dsp'] is None
