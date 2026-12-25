"""« Tout effacer » dans la barre de l'accueil, joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : le bouton à sa place (six thèmes, 1280 et 1024, sans retour à la ligne),
la question (Annuler et Échap ne changent rien), l'effacement du contenu (FL et MC) sans toucher gabarits, presets, réglages ni théâtre, la fermeture du .miz ouvert (nom dans la question, modifications perdues, « Restaurer » ne le rouvre pas), la check-list qui repart, « Restaurer » à l'octet, l'anglais."""
import base64
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
import miz_fixture
from banc_attente import attendre, attendre_accueil_stable, attendre_menu, attendre_outil, attendre_shell, compter_toasts
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '@@'); } } catch (e) {} })();"
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit']
CONTENU = ['fc_state_v1', 'flight_set_v1', 'flight_set_v1_illisible', 'route_set_v1', 'route_state_v1', 'route_layers_v1', 'datacard_state_v1', 'briefing_state_v2', 'recon_state_v1', 'trame_mc_v1', 'trame_fl_v1']
GARDE = {'mp_theatre_v1': '{"theatre":"Syria"}', 'mp_units_v1': '{"u":"metric"}', 'mp_nav_v1': '{"hdg":"mag"}', 'bg_templates_v1': '{"v":1,"items":[{"name":"mon gabarit"}]}',
         'fc_presets_v1': '{"v":1,"presets":[{"name":"mon preset"}]}'}
TRAVAIL = {'flight_set_v1': json.dumps({'format': 'dcs-flight-set-v1', 'theatre': 'Syria', 'flights': [{'fcId': 'a', 'name': 'CAESAR', 'units': []}]}),
           'briefing_state_v2': json.dumps({'v': 2, 'op': 'STEPPE'}), 'route_state_v1': json.dumps({'name': 'ROUTE 1', 'points': [{'lat': 1, 'lon': 2}], 'refs': []}),
           'trame_mc_v1': json.dumps({'marks': {'3': 1}, 'base': {}}), 'trame_fl_v1': json.dumps({'marks': {'4': 1}, 'base': {}})}
ETATS = "() => [...document.querySelectorAll('[data-trame][data-step]')].map(e => e.dataset.trame + e.dataset.step + ':' + e.dataset.etat)"
VIDE = ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire']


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


def travail(pg):
    """Pose un travail (contenu), les clés à garder et le .miz ; rend la table de tout le stockage."""
    pg.evaluate("(o) => { Object.keys(o).forEach(k => localStorage.setItem(k, o[k])); trameRefresh(); }", dict(TRAVAIL, **GARDE))
    attendre(pg, "document.querySelector('[data-trame=\"fl\"][data-step=\"1\"]').dataset.etat === 'fait'", 'FL 1 faite')


def stock(pg):
    return pg.evaluate("() => { const o = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k !== 'mp_work_saved_v1') o[k] = localStorage.getItem(k); } return o; }")


def ouvrir_question(pg):
    pg.locator('#btn-work-clear').click()
    attendre(pg, "!document.getElementById('ui-confirm').hidden", 'la question ouverte')


# ---------------------------------------------------------------- 1. le bouton
@needs_pw
@pytest.mark.parametrize('largeur', [1280, 1024])
def test_the_button_sits_after_example_before_the_separator_on_one_line_in_the_six_themes(browser, largeur):
    pg = shell(browser, w=largeur)
    # dans la barre à 1280 comme à 1024 : après la liste du thème, avant le drapeau, après le séparateur des fichiers ; icône seule (son libellé n'est lu que sous « ⋯ »)
    assert pg.evaluate("() => { const b = document.getElementById('btn-work-clear'), r = b.getBoundingClientRect(); return [b.previousElementSibling.id, b.nextElementSibling.id, b.className, b.getAttribute('aria-label'), b.title, b.disabled, r.width > 0 && r.height > 0, b.querySelector('.tb-btn-label').getBoundingClientRect().width, (document.querySelector('.tb-files-end').compareDocumentPosition(b) & 4) !== 0]; }") \
        == ['theme-sel', 'flag-btn', 'mp-railbtn tb-btn', 'Effacer tout le travail…', 'Effacer tout le travail…', False, True, 0, True]
    for th in THEMES:
        pg.evaluate("(t) => setTheme(t)", th)
        attendre_accueil_stable(pg)
        r = pg.evaluate("""() => { const c = document.querySelector('.rail .ctrl'), ids = ['btn-work-open', 'btn-work-save', 'btn-work-clear', 'flag-btn'], b = document.getElementById('btn-work-clear').getBoundingClientRect();
          return { tops: ids.map(i => Math.round(document.getElementById(i).getBoundingClientRect().top)), w: b.width, h: b.height, fit: c.scrollWidth <= c.clientWidth + 1 }; }""")
        assert r['w'] > 0 and r['h'] > 0 and r['fit'], (th, r)
        assert max(r['tops']) - min(r['tops']) <= 8, (th, r)       # une seule ligne : aucun bouton ne passe à la ligne
    assert not pg.errs


# ---------------------------------------------------------------- 2. la question
@needs_pw
def test_cancel_escape_and_the_cross_change_nothing_and_the_focus_returns_to_the_bin(browser):
    pg = shell(browser)
    travail(pg)
    avant = stock(pg)
    for geste in ('cancel', 'escape', 'cross'):
        ouvrir_question(pg)
        assert pg.evaluate("() => [document.getElementById('ui-confirm-title').textContent, document.getElementById('ui-confirm-ok').textContent, document.getElementById('ui-confirm-ok').classList.contains('danger'), document.activeElement.id]") \
            == ['Effacer tout le travail ?', 'Tout effacer', True, 'ui-confirm-cancel']
        if geste == 'cancel':
            pg.locator('#ui-confirm-cancel').click()
        elif geste == 'escape':
            pg.keyboard.press('Escape')
        else:
            pg.locator('#ui-confirm-close').click()
        attendre(pg, "document.getElementById('ui-confirm').hidden", 'la question fermée')
        assert pg.evaluate("() => document.activeElement.id") == 'btn-work-clear'
        assert stock(pg) == avant, geste
    assert not pg.errs


# ---------------------------------------------------------------- 3. l'effet, la check-list, « Restaurer »
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_clear_all_empties_the_work_keeps_the_rest_and_restore_gives_it_back_byte_for_byte(browser, lang):
    pg = shell(browser, lang=lang)
    travail(pg)
    avant = stock(pg)
    ouvrir_question(pg)
    if lang == 'en':
        assert pg.evaluate("() => [document.getElementById('ui-confirm-title').textContent, document.getElementById('ui-confirm-ok').textContent, document.getElementById('ui-confirm-cancel').textContent]") == ['Clear the whole work?', 'Clear everything', 'Cancel']
    pg.locator('#ui-confirm-ok').click()
    attendre(pg, "document.getElementById('ui-confirm').hidden && !!document.querySelector('.toast-action')", 'effacé, toast « Restaurer »')
    assert pg.evaluate("() => document.querySelector('.toast-action').textContent") == ('Restaurer' if lang == 'fr' else 'Restore')
    pg.wait_for_function("(a) => JSON.stringify((%s)()) === JSON.stringify(a)" % ETATS, arg=VIDE, timeout=10000)       # FL 1 / MC 1 « à faire maintenant » : la check-list repart
    apres = stock(pg)
    for k in CONTENU:
        assert k not in apres, k
    for k, v in GARDE.items():
        assert apres.get(k) == v, k
    assert apres.get('lang_v1') == avant.get('lang_v1')
    pg.evaluate("() => document.querySelector('.toast-action').click()")
    attendre(pg, "document.querySelector('[data-trame=\"fl\"][data-step=\"1\"]').dataset.etat === 'fait'", 'le travail revenu')
    rendu = stock(pg)
    for k in list(TRAVAIL) + list(GARDE):
        assert rendu.get(k) == avant.get(k), k
    assert not pg.errs


@needs_pw
def test_clear_all_with_a_legacy_preset_state_keeps_its_presets(browser):
    pg = shell(browser)
    travail(pg)
    pg.evaluate("() => localStorage.setItem('fc_state_v1', JSON.stringify({ v: 2, sel: { f: 0, u: 0 }, mine: { 'Mi-24P': [{ id: 'p1', name: 'ancien', pylons: { 1: {} } }] } }))")
    ouvrir_question(pg)
    pg.locator('#ui-confirm-ok').click()
    attendre(pg, "!!document.querySelector('.toast-action')", 'effacé')
    fc = pg.evaluate("() => localStorage.getItem('fc_state_v1')")
    assert fc is not None and 'ancien' in fc and 'sel' not in json.loads(fc)
    assert not pg.errs


# ---------------------------------------------------------------- 4. sur téléphone : sous « ⋯ »
def telephone(br, w, h, lang='fr'):
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=True, is_mobile=True, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    pg.wait_for_function("() => !!document.getElementById('tb-more-btn') && document.getElementById('tb-more-btn').getBoundingClientRect().width > 0", timeout=15000)
    return pg


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (412, 915)])
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_on_a_phone_clear_all_is_under_more_before_the_theme_and_its_row_opens_the_question(browser, w, h, lang):
    pg = telephone(browser, w, h, lang)
    assert pg.evaluate("() => { const b = document.getElementById('btn-work-clear'); return b.hasAttribute('data-mp-off') || b.getBoundingClientRect().width === 0; }")       # plus dans la barre
    pg.locator('#tb-more-btn').tap()
    attendre_menu(pg, '.tb-more-panel')
    rows = [r.upper() for r in pg.evaluate("() => [...document.querySelectorAll('.tb-more-panel .tbm-opt')].map(li => li.innerText.replace(/\\s+/g, ' ').trim())")]
    mot = 'TOUT EFFACER…' if lang == 'fr' else 'CLEAR EVERYTHING…'
    assert any(mot in r for r in rows), rows
    assert rows.index(next(r for r in rows if mot in r)) < rows.index(next(r for r in rows if r.startswith(('LANGUE', 'LANGUAGE'))))       # la ligne précède celle de la langue (ordre du DOM)
    i = [k for k, r in enumerate(rows) if mot in r][0]
    pg.locator('.tb-more-panel .tbm-opt').nth(i).tap()
    attendre(pg, "!document.getElementById('ui-confirm').hidden", 'la question ouverte')
    assert pg.evaluate("() => document.getElementById('ui-confirm-title').textContent") == ('Effacer tout le travail ?' if lang == 'fr' else 'Clear the whole work?')
    pg.locator('#ui-confirm-cancel').tap()
    attendre(pg, "document.getElementById('ui-confirm').hidden", 'la question fermée')
    assert not pg.errs


# ---------------------------------------------------------------- 5. le .miz ouvert est fermé aussi
def ouvrir_miz(pg, tmp_path, nom='essai.miz'):
    """Ouvre un .miz réel dans le shell (HQ caché le lit)."""
    miz = tmp_path / nom
    miz_fixture.make(str(miz))
    octets = base64.b64encode(miz.read_bytes()).decode()
    ok = pg.evaluate("async ([b, n]) => { const u = Uint8Array.from(atob(b), c => c.charCodeAt(0)); return await window.MP_MIZ_OPEN_FILE(new File([u], n, { type: 'application/zip' })); }", [octets, nom])
    assert ok is True
    attendre(pg, "mizName() === arg && !!localStorage.getItem('mission_snapshot_v1')", 'le .miz ouvert (nom lu, mission_snapshot_v1 écrite)', lu="[mizName(), !!localStorage.getItem('mission_snapshot_v1')]", arg=nom[:-4])


def cadre_hq(pg):
    return pg.query_selector('#iframe-hq').content_frame()


NOTE = "() => { const e = document.getElementById('ui-confirm-miz'); return [e.hidden, e.textContent]; }"


@needs_pw
def test_clear_all_closes_the_open_miz_once_and_restore_gives_back_the_work_not_the_miz(browser, tmp_path):
    pg = shell(browser)
    travail(pg)
    ouvrir_miz(pg, tmp_path)
    avant = stock(pg)
    assert 'mission_snapshot_v1' in avant
    compter_toasts(pg)
    compter_toasts(cadre_hq(pg))
    ouvrir_question(pg)
    assert pg.evaluate(NOTE) == [False, 'Le .miz « essai » est fermé ; « Restaurer » ne le rouvre pas.']
    pg.locator('#ui-confirm-ok').click()
    attendre(pg, "document.getElementById('ui-confirm').hidden && !!document.querySelector('.toast-action')", 'effacé, toast « Restaurer »')
    attendre(pg, "mizName() === '' && localStorage.getItem('mission_snapshot_v1') === null && document.getElementById('btn-miz-label').textContent === 'Ouvrir un .miz…'", 'le .miz fermé', lu="[mizName(), localStorage.getItem('mission_snapshot_v1') === null, document.getElementById('btn-miz-label').textContent]")
    assert pg.evaluate("() => window.__banc_toasts") == 1       # un seul toast, celui du shell
    assert cadre_hq(pg).evaluate("() => window.__banc_toasts") == 0       # HQ n'a rien annoncé
    pg.evaluate("() => document.querySelector('.toast-action').click()")
    attendre(pg, "document.querySelector('[data-trame=\"fl\"][data-step=\"1\"]').dataset.etat === 'fait'", 'le travail revenu')
    rendu = stock(pg)
    for k in TRAVAIL:
        assert rendu.get(k) == avant.get(k), k
    assert 'mission_snapshot_v1' not in rendu
    assert pg.evaluate("() => [mizName(), document.getElementById('btn-miz-label').textContent]") == ['', 'Ouvrir un .miz…']
    assert not pg.errs


@needs_pw
def test_cancel_with_an_open_miz_changes_nothing(browser, tmp_path):
    pg = shell(browser)
    travail(pg)
    ouvrir_miz(pg, tmp_path)
    avant = stock(pg)
    ouvrir_question(pg)
    pg.locator('#ui-confirm-cancel').click()
    attendre(pg, "document.getElementById('ui-confirm').hidden", 'la question fermée')
    assert stock(pg) == avant
    assert pg.evaluate("() => [mizName(), document.getElementById('btn-miz-label').textContent]") == ['essai', 'essai']
    assert not pg.errs


@needs_pw
def test_without_a_miz_the_note_stays_hidden_and_the_question_is_unchanged(browser):
    pg = shell(browser)
    travail(pg)
    ouvrir_question(pg)
    assert pg.evaluate(NOTE) == [True, '']
    assert pg.evaluate("() => document.getElementById('ui-confirm-text').textContent") == 'Le travail du Mission Commander et du Flight Leader est effacé : groupes, routes, calques, datacards, briefing, Recon Station, étapes de la check-list. Vos gabarits, vos presets, vos réglages et le théâtre restent ; « Restaurer » le rend.'
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang,dirty,attendu', [
    ('fr', 1, 'Le .miz « essai » est fermé ; « Restaurer » ne le rouvre pas. 1 modification de la mission non sauvegardée est perdue.'),
    ('fr', 3, 'Le .miz « essai » est fermé ; « Restaurer » ne le rouvre pas. 3 modifications de la mission non sauvegardées sont perdues.'),
    ('en', 2, 'The .miz “essai” is closed; “Restore” does not reopen it. 2 unsaved changes to the mission are lost.')])
def test_unsaved_hq_changes_are_announced_as_lost(browser, tmp_path, lang, dirty, attendu):
    pg = shell(browser, lang=lang)
    travail(pg)
    ouvrir_miz(pg, tmp_path)
    cadre_hq(pg).evaluate("(n) => { _HQ_DIRTY = n; }", dirty)       # l'état qu'un Appliquer laisse (chaque geste d'HQ ajoute 1) : le shell ne lit que MP_HQ.dirty()
    assert cadre_hq(pg).evaluate("() => MP_HQ.dirty()") == dirty
    ouvrir_question(pg)
    assert pg.evaluate(NOTE) == [False, attendu]
    assert not pg.errs


@needs_pw
def test_hq_own_clear_still_toasts_and_moves_the_focus(browser, tmp_path):
    pg = shell(browser)
    ouvrir_miz(pg, tmp_path)
    pg.evaluate("() => openModule('hq')")       # HQ à l'écran : le focus ne se pose pas dans un cadre caché
    hq = attendre_outil(pg, 'hq')
    compter_toasts(hq)
    hq.evaluate("() => { hqClearRun(); }")
    attendre(hq, "window.__banc_toasts === 1 && document.activeElement.id === 'btn-open'", "le toast d'HQ et le focus sur « Ouvrir .miz »", lu="[window.__banc_toasts, document.activeElement.id]")
    assert hq.evaluate("() => MP_HQ.name()") == ''
    assert not pg.errs
