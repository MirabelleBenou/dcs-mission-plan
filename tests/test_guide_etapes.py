"""La check-list de la préparation, jouée sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : la liste ▾ des outils (numéros, états, comptes, mise à jour en direct, une phrase par ligne),
le bouton « Check-list » de l'accueil (menu, ouverture d'un outil, barre sur UNE ligne aux largeurs d'avant le bouton, icône seule là où le texte part, téléphone), la datacard « si besoin », l'ascenseur commun
(les sept outils et le Field Manual, contraste poignée / piste dans les six thèmes) et la page « Préparer une mission : le minimum » du Field Manual. Les contrôles passent par le DOM et les couleurs calculées ;
les attentes sont des attentes d'état (banc_attente), jamais une durée fixe (la seule durée est la fenêtre de 2 s qui compte les mutations de la barre)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
from banc_attente import attendre, attendre_accueil_stable, attendre_barre_stable, attendre_outil, attendre_shell
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '@@'); } } catch (e) {} })();"
TOOLS = ['bg', 'dg', 'fc', 'hq', 'rs', 'rp', 'fm']
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit']
ETATS = "() => [...document.querySelectorAll('[data-trame][data-step]')].map(e => e.dataset.trame + e.dataset.step + ':' + e.dataset.etat)"
PROG = "() => [document.getElementById('tr-prog-mc').textContent, document.getElementById('tr-prog-fl').textContent]"
# les lignes de la liste ouverte (liste d'un outil ou menu de l'accueil) : groupes (titre, compte) et étapes (numéro, nom, état, mot de l'état, phrase)
LIGNES = """(sel) => [...document.querySelectorAll(sel + ' li')].filter(li => !li.classList.contains('tb-sw-sep')).map(li => li.classList.contains('tbm-group')
    ? ['g', (li.querySelector('.tb-sw-gt') || li).textContent, (li.querySelector('.tb-sw-count') || { textContent: '' }).textContent]
    : ['o', (li.querySelector('.tb-sw-n') || { textContent: '' }).textContent, li.querySelector('.tbm-txt').textContent,
       li.querySelector('.tb-sw-st') ? li.querySelector('.tb-sw-st').className.replace('tb-sw-st tb-sw-', '') : '',
       li.querySelector('.tb-sw-st') ? li.querySelector('.tb-sw-st').textContent.replace(/[✓○●◇]/g, '').trim() : '', li.getAttribute('aria-label') || ''])"""

# le mot de l'état « à faire maintenant » (data-etat « suivante ») est le même partout (liste ▾, menu Check-list, fiches de l'accueil, bande) : plus de forme courte
MOTS = {'fr': {'fait': 'Fait', 'suivante': 'À faire maintenant', 'afaire': 'À faire', 'option': 'Si besoin'},
        'en': {'fait': 'Done', 'suivante': 'To do now', 'afaire': 'To do', 'option': 'If needed'}}
LONGS = MOTS
NOMS = {'fr': {'rs': 'Recon Station', 'bg': 'Briefing Generator', 'hq': 'HQ', 'fc': 'Flight Configurator', 'rp': 'Route Planner', 'dg': 'Datacard Generator', 'rem': 'Remettre le vol'},
        'en': {'rs': 'Recon Station', 'bg': 'Briefing Generator', 'hq': 'HQ', 'fc': 'Flight Configurator', 'rp': 'Route Planner', 'dg': 'Datacard Generator', 'rem': 'Hand over the flight'}}
ROLES = {'fr': ['Mission Commander', 'Flight Leader'], 'en': ['Mission Commander', 'Flight Leader']}
FAITES = {'fr': '%d / %d faites', 'en': '%d / %d done'}
STEP = {'fr': 'Étape %d, %s, %s', 'en': 'Step %d, %s, %s'}


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'], ignore_default_args=['--hide-scrollbars'])
        yield br
        br.close()


def shell(br, w=1280, h=800, lang='fr', touch=False):
    """Le shell sans travail : le contexte est neuf, le stockage vide."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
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


def etats(pg, attendu, delai=30000):       # un plafond, pas une attente : la fonction rend dès que les états sont posés ; sous charge (suite entière), l'écriture d'un exemple peut passer 10 s
    pg.wait_for_function("(a) => JSON.stringify((%s)()) === JSON.stringify(a)" % ETATS, arg=attendu, timeout=delai)


def travail_reel(pg):
    """Les deux exemples, puis la route décochée : MC = RS si besoin, BG fait, HQ suivante ; FL = FC fait, RP suivante, DG si besoin, remise à faire."""
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc') && window.MP_WORK_EXAMPLE('fl')") is True
    etats(pg, ['mc1:option', 'mc2:fait', 'mc3:suivante', 'fl1:fait', 'fl2:fait', 'fl3:option', 'fl4:suivante'])
    pg.locator('#card-rp .tr-etat').click()
    etats(pg, ['mc1:option', 'mc2:fait', 'mc3:suivante', 'fl1:fait', 'fl2:suivante', 'fl3:option', 'fl4:afaire'])


def attendu_liste(lang, mc, fl, comptes):
    """La liste attendue : [(rôle, compte), (numéro, nom, état)…] à partir des états de chaque rôle (mc : 3 états ; fl : 4)."""
    n, mots, longs = NOMS[lang], MOTS[lang], LONGS[lang]
    out = []
    for role, noms, ets, cpt in (('mc', ['rs', 'bg', 'hq'], mc, comptes[0]), ('fl', ['fc', 'rp', 'dg', 'rem'], fl, comptes[1])):
        out.append(['g', ROLES[lang][0 if role == 'mc' else 1], cpt])
        for k, (tid, et) in enumerate(zip(noms, ets)):
            out.append(['o', str(k + 1), n[tid], et, mots[et], STEP[lang] % (k + 1, n[tid], longs[et])])
    return out


def retour(pg):
    """Le bouton retour de l'outil ouvert, puis l'accueil."""
    pg.evaluate("() => { const b = document.querySelector('iframe:not([style*=\"display: none\"])'); const x = b && b.contentDocument.querySelector('.mp-back-injected'); if (x) x.click(); }")
    attendre(pg, "document.getElementById('landing').style.display !== 'none' && !activeModule", "l'accueil")
    attendre_accueil_stable(pg)       # la barre de l'accueil se replace au retour (réduction) : un menu ouvert avant qu'elle ait fini serait refermé ou refait sous le clic


def fenetre_de_remise(pg):
    """L'étape 4 ouvre aussi « Remettre mon vol » : la fenêtre, qu'on ferme."""
    fc = attendre_outil(pg, 'fc', 90000)
    attendre(fc, "!document.getElementById('fn-modal').hidden", 'la fenêtre « Remettre mon vol »')
    fc.evaluate("() => document.getElementById('fn-close').click()")
    attendre(fc, "document.getElementById('fn-modal').hidden", 'la fenêtre fermée')


def liste_outil(pg, tid):
    """Ouvre l'outil et sa liste ▾ ; rend (cadre, sélecteur des lignes)."""
    pg.evaluate("(t) => openModule(t)", tid)
    fr = attendre_outil(pg, tid, 90000)
    attendre_barre_stable(fr)
    fr.locator('.toolbar .tb-brand').click()
    attendre(fr, "!!document.querySelector('.tb-sw-panel')", 'la liste des outils ouverte')
    return fr, '.tb-sw-panel'


# ---------------------------------------------------------------- la liste ▾ des outils
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_list_says_the_number_the_state_and_the_count_of_each_step_empty_and_in_a_real_state(browser, lang):
    pg = shell(browser, lang=lang)
    # à vide : RS si besoin, BG suivante, HQ à faire ; FC suivante, RP à faire, DG si besoin, remise à faire
    fr, sel = liste_outil(pg, 'bg')
    vide = fr.evaluate(LIGNES, sel)
    att = attendu_liste(lang, ['option', 'suivante', 'afaire'], ['suivante', 'afaire', 'option', 'afaire'], [FAITES[lang] % (0, 2), FAITES[lang] % (0, 3)])
    assert vide[1:1 + len(att)] == att, vide
    # la suite : la ligne de retour en tête, puis la documentation
    assert vide[0][0] == 'o' and vide[0][2].startswith('◄') and vide[0][3] == ''
    assert [l[2] for l in vide[1 + len(att):] if l[0] == 'o'] == ['Field Manual']
    fr.evaluate("() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
    attendre(fr, "!document.querySelector('.tb-sw-panel')", 'la liste fermée')
    # un travail réel : la liste de l'outil ouvert dit la même chose que les cartes de l'accueil
    retour(pg)
    travail_reel(pg)
    fr, sel = liste_outil(pg, 'bg')
    reel = fr.evaluate(LIGNES, sel)
    att = attendu_liste(lang, ['option', 'fait', 'suivante'], ['fait', 'suivante', 'option', 'afaire'], [FAITES[lang] % (1, 2), FAITES[lang] % (1, 3)])
    assert reel[1:1 + len(att)] == att, reel
    assert not pg.errs


@needs_pw
def test_the_open_list_follows_a_tick_of_the_home_and_a_write_of_the_marks_and_the_bar_does_not_mutate(browser):
    pg = shell(browser)
    travail_reel(pg)
    fr, sel = liste_outil(pg, 'bg')
    # 0 mutation de la barre en 2 s, la liste ouverte
    n = fr.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(r => { n += r.length; }); mo.observe(document.querySelector('.toolbar'), { childList: true, subtree: true, characterData: true, attributes: true });
        setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
    assert n == 0, n
    etat_fl = lambda: [l[3] for l in fr.evaluate(LIGNES, sel) if l[0] == 'o' and l[1]][3:]
    assert etat_fl() == ['fait', 'suivante', 'option', 'afaire']
    # une coche de l'accueil (le geste de la ligne d'état) : la liste ouverte se refait, sans qu'on la rouvre
    pg.evaluate("() => trameToggle('fl', 2)")
    attendre(fr, "(() => { const e = [...document.querySelectorAll('.tb-sw-panel li.tbm-opt')].filter(l => l.querySelector('.tb-sw-n')).map(l => l.querySelector('.tb-sw-st').className.replace('tb-sw-st tb-sw-', '')); return e.slice(3).join() === 'fait,fait,option,suivante'; })()",
             'la liste refaite après la coche de la route', lu="[...document.querySelectorAll('.tb-sw-panel .tb-sw-st')].map(e => e.className).join()")
    assert [l[2] for l in fr.evaluate(LIGNES, sel) if l[0] == 'g' and l[2]] == ['1 / 2 faites', '2 / 3 faites']
    # une écriture de la marque du Mission Commander (un autre onglet, le stockage) : relue, la liste suit
    pg.evaluate("() => localStorage.setItem('trame_mc_v1', JSON.stringify({ format: 1, marks: { '3': true } }))")
    attendre(fr, "[...document.querySelectorAll('.tb-sw-panel .tbm-group .tb-sw-count')][0].textContent === '2 / 2 faites' || [...document.querySelectorAll('.tb-sw-panel .tbm-group .tb-sw-count')][0].textContent === 'prêt'",
             'le compte du Mission Commander mis à jour par la marque de HQ', lu="[...document.querySelectorAll('.tb-sw-panel .tb-sw-count')].map(e => e.textContent).join()")
    assert [l[3] for l in fr.evaluate(LIGNES, sel) if l[0] == 'o' and l[1]][:3] == ['option', 'fait', 'fait']
    # toujours 0 mutation de la barre, la liste ouverte, après ces mises à jour
    n = fr.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(r => { n += r.length; }); mo.observe(document.querySelector('.toolbar'), { childList: true, subtree: true, characterData: true, attributes: true });
        setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
    assert n == 0, n
    # la liste fermée : 0 mutation aussi
    fr.evaluate("() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
    attendre(fr, "!document.querySelector('.tb-sw-panel')", 'la liste fermée')
    n = fr.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(r => { n += r.length; }); mo.observe(document.querySelector('.toolbar'), { childList: true, subtree: true, characterData: true, attributes: true });
        setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
    assert n == 0, n
    assert not pg.errs


@needs_pw
def test_a_click_on_a_row_of_the_list_opens_the_tool_and_each_row_has_one_sentence(browser):
    pg = shell(browser)
    travail_reel(pg)
    fr, sel = liste_outil(pg, 'bg')
    rows = fr.evaluate(LIGNES, sel)
    etapes = [l for l in rows if l[0] == 'o' and l[1]]
    assert len(etapes) == 7
    for l in etapes:                                                  # numéro, outil, état : une phrase par ligne, qui reprend les trois
        assert re.fullmatch(r'Étape \d, .+, .+', l[5]) and l[5] == STEP['fr'] % (int(l[1]), l[2], LONGS['fr'][l[3]]), l
    assert etapes[4][5] == 'Étape 2, Route Planner, À faire maintenant'
    fr.locator('.tb-sw-panel li.tbm-opt').filter(has=fr.locator('.tbm-txt', has_text=re.compile('^Route Planner$'))).first.click()
    attendre_outil(pg, 'rp', 90000)
    assert pg.evaluate('activeModule') == 'rp'
    assert not pg.errs


# ---------------------------------------------------------------- le bouton « Check-list » de l'accueil
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_checklist_button_opens_its_menu_and_a_click_opens_the_tool(browser, lang):
    pg = shell(browser, 1440, 800, lang)
    travail_reel(pg)
    b = pg.locator('#btn-checklist')
    assert b.get_attribute('aria-haspopup') == 'menu' and b.get_attribute('aria-expanded') == 'false'
    assert (b.get_attribute('aria-label') or '').strip() and (b.get_attribute('title') or '').strip()
    assert b.inner_text().strip().lower() == ('check-list' if lang == 'fr' else 'checklist')
    b.click()
    attendre(pg, "!!document.getElementById('cl-panel') && document.getElementById('btn-checklist').getAttribute('aria-expanded') === 'true'", 'le menu ouvert')
    att = attendu_liste(lang, ['option', 'fait', 'suivante'], ['fait', 'suivante', 'option', 'afaire'], [FAITES[lang] % (1, 2), FAITES[lang] % (1, 3)])
    assert pg.evaluate(LIGNES, '#cl-panel') == att
    assert pg.evaluate("() => document.getElementById('cl-panel').querySelector('[role=menu]') !== null")
    pg.keyboard.press('Escape')
    attendre(pg, "!document.getElementById('cl-panel')", 'le menu fermé par Échap')
    b.click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu rouvert')
    pg.locator('#cl-panel li.tbm-opt').filter(has=pg.locator('.tbm-txt', has_text=re.compile('^' + NOMS[lang]['rp'] + '$'))).first.click()
    attendre_outil(pg, 'rp', 90000)
    assert pg.evaluate('activeModule') == 'rp' and not pg.evaluate("() => !!document.getElementById('cl-panel')")
    assert not pg.errs


RAIL = """() => { const r = document.querySelector('#landing .rail'), cl = document.getElementById('btn-checklist'), fm = document.getElementById('btn-fm'), cs = e => { const s = e.querySelector('span:not(.mp-chev)'); return !!s && getComputedStyle(s).display !== 'none' && s.getBoundingClientRect().width > 0; };
    return { h: Math.round(r.getBoundingClientRect().height), clTxt: cs(cl), fmTxt: cs(fm), ctrl: document.querySelector('.rail .ctrl').className, clW: Math.round(cl.getBoundingClientRect().width),
             over: document.querySelector('.rail .ctrl').scrollWidth > document.querySelector('.rail .ctrl').clientWidth, clOff: cl.hasAttribute('data-mp-off'), fmOff: fm.hasAttribute('data-mp-off') }; }"""


def rail_pose(pg, largeur):
    pg.set_viewport_size({'width': largeur, 'height': 800})
    attendre(pg, "innerWidth === %d && document.querySelector('#landing .rail').getBoundingClientRect().width > 0" % largeur, 'la fenêtre à %d px' % largeur)
    # la barre se pose : sa hauteur et les classes d'icône ne bougent plus sur trois images de suite (le compte repart à chaque mesure)
    pg.evaluate("() => { window.__rk = null; window.__rn = 0; }")
    attendre(pg, "(() => { const r = document.querySelector('#landing .rail'), k = r.getBoundingClientRect().height + '|' + document.getElementById('btn-checklist').className + '|' + document.getElementById('btn-fm').className; window.__rn = window.__rk === k ? window.__rn + 1 : 0; window.__rk = k; return window.__rn >= 3; })()", 'la barre posée')
    return pg.evaluate(RAIL)


@needs_pw
@pytest.mark.parametrize('lang,limite', [('fr', 1190), ('en', 1100)])
def test_the_home_bar_stays_on_one_line_down_to_the_widths_it_held_before_the_button_and_the_text_leaves_in_order(browser, lang, limite):
    pg = shell(browser, 1440, 800, lang)
    plein = rail_pose(pg, 1440)
    assert plein['h'] < 90 and plein['clTxt'] and plein['fmTxt'], plein
    vus = []
    for w in range(1440, limite - 1, -10):                     # d'abord le texte de « Check-list », puis celui du Field Manual : jamais l'inverse
        r = rail_pose(pg, w)
        assert r['h'] < 90 and not r['over'] and not r['clOff'], (w, r)       # UNE ligne, et le bouton est là
        assert not (r['fmTxt'] is False and r['clTxt'] is True), (w, r)
        vus.append((r['clTxt'], r['fmTxt']))
    assert vus[0] == (True, True) and vus[-1] == (False, False), vus
    assert [v for v in vus if v == (True, False)] == [], vus
    assert vus == sorted(vus, reverse=True), vus                 # monotone : une fois le texte parti, il ne revient pas en rétrécissant
    # le nom reste là où le texte est parti
    assert pg.evaluate("() => { const b = document.getElementById('btn-checklist'); return [b.getAttribute('aria-label'), b.title].every(x => x && x.length > 3); }")
    # la barre qui s'élargit rend le texte (pas d'état resté coincé)
    assert rail_pose(pg, 1440)['clTxt'] and pg.evaluate(RAIL)['fmTxt']
    assert not pg.errs


@needs_pw
def test_the_icon_only_state_is_steady_no_mutation_of_the_bar_at_the_narrowest_one_line_width(browser):
    pg = shell(browser, 1440, 800, 'fr')
    r = rail_pose(pg, 1190)
    assert r['h'] < 90 and not r['clTxt'] and not r['fmTxt'], r
    n = pg.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(m => { n += m.length; }); mo.observe(document.querySelector('#landing .rail'), { childList: true, subtree: true, characterData: true, attributes: true });
        setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
    assert n == 0, n
    assert not pg.errs


@needs_pw
def test_on_a_phone_the_checklist_button_is_there_and_the_field_manual_is_under_the_more_menu(browser):
    pg = shell(browser, 390, 800, 'fr', touch=True)
    attendre(pg, "document.getElementById('btn-fm').hasAttribute('data-mp-off')", 'le Field Manual parti sous « ⋯ »')
    r = pg.evaluate(RAIL)
    assert not r['clOff'] and r['clW'] >= 44 and r['fmOff'], r
    pg.locator('#btn-checklist').tap()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu Check-list ouvert au toucher')
    pg.keyboard.press('Escape')
    attendre(pg, "!document.getElementById('cl-panel')", 'le menu fermé')
    pg.locator('.rail .tb-more-btn').tap()
    attendre(pg, "!!document.querySelector('.tbm-panel')", 'le menu « ⋯ » ouvert')
    assert 'Field Manual' in pg.evaluate("() => [...document.querySelectorAll('.tbm-panel li')].map(l => l.textContent).join('|')")
    assert not pg.errs


# ---------------------------------------------------------------- la datacard « si besoin »
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_datacard_is_if_needed_the_next_step_skips_it_and_done_stays_out_of_the_count(browser, lang):
    pg = shell(browser, lang=lang)
    mot = MOTS[lang]
    assert pg.evaluate(ETATS)[5] == 'fl3:option' and pg.evaluate(PROG)[1] == FAITES[lang] % (0, 3)
    assert pg.evaluate("() => document.querySelector('#card-dg .tr-etat').textContent.replace(/[✓○●◇]/g, '').trim()") == mot['option']
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:option', 'fl4:suivante'])    # la suivante saute la datacard : c'est la remise
    assert pg.evaluate(PROG)[1] == FAITES[lang] % (2, 3)
    pg.locator('#card-dg .tr-etat').click()                                                                         # « Fait » : hors du compte (N / 3)
    etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:fait', 'fl4:suivante'])
    assert pg.evaluate(PROG)[1] == FAITES[lang] % (2, 3)
    assert pg.evaluate("() => document.querySelector('#card-dg .tr-etat').textContent.replace(/[✓○●◇]/g, '').trim()") == mot['fait']
    fr, sel = liste_outil(pg, 'bg')
    ligne = [l for l in fr.evaluate(LIGNES, sel) if l[0] == 'o' and l[2] == NOMS[lang]['dg']][0]
    assert ligne[3] == 'fait' and ligne[4] == mot['fait'], ligne
    assert [l[2] for l in fr.evaluate(LIGNES, sel) if l[0] == 'g' and l[2]] == ['0 / 2 faites' if lang == 'fr' else '0 / 2 done', FAITES[lang] % (2, 3)]
    assert not pg.errs


# ---------------------------------------------------------------- l'ascenseur commun
CONTRASTE = """() => { const noms = ['.editor', '.panel', '.app', '.preview-wrap', '#fm-root', '.hq-right', '.hq-win-body', '.ui-panel', '.export-png-list', '.kb-pick', '.bnd-list', '.fn-del', '.rpmap-choices', '.dr-sheet'];
    const cv = document.createElement('canvas'); cv.width = cv.height = 1; const cx = cv.getContext('2d', { willReadFrequently: true });
    const rgb = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1); return [...cx.getImageData(0, 0, 1, 1).data].slice(0, 3); };
    const out = [];
    noms.forEach(n => { const e = document.querySelector(n); if (!e) return; const w = getComputedStyle(e, '::-webkit-scrollbar').width, t = getComputedStyle(e, '::-webkit-scrollbar-thumb').backgroundColor, p = getComputedStyle(e, '::-webkit-scrollbar-track').backgroundColor;
        const cs = getComputedStyle(e); out.push({ n, w, thumb: rgb(t), track: rgb(p), sw: cs.scrollbarWidth, scrolls: e.scrollHeight > e.clientHeight + 1 && ['auto', 'scroll'].includes(cs.overflowY), bar: e.offsetWidth - e.clientWidth - (parseFloat(cs.borderLeftWidth) || 0) - (parseFloat(cs.borderRightWidth) || 0) }); });
    return out; }"""


def lum(c):
    v = [x / 255 for x in c]
    f = lambda x: x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(v[0]) + 0.7152 * f(v[1]) + 0.0722 * f(v[2])


def contraste(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_no_tool_keeps_its_own_dead_scrollbar_rule_and_the_common_rule_is_in_the_seven_tools_and_the_field_manual():
    for f in sorted(ROOT.glob('build_*.py')):
        if f.name == 'build_mission_plan.py':
            continue
        src = f.read_text(encoding='utf-8')
        assert not re.search(r'^\.(editor|preview-wrap)::-webkit-scrollbar', src, re.M), f.name        # l'ascenseur est celui de ui_block.py
    ui = (ROOT / 'ui_block.py').read_text(encoding='utf-8')
    assert ui.count('::-webkit-scrollbar-thumb { background: var(--sb-thumb, var(--khaki))') == 1
    for tid in ('bg', 'dg', 'fc', 'hq', 'rs', 'rp', 'fm'):
        html = (ROOT / 'dist' / ('dcs_%s.html' % {'bg': 'briefing_generator', 'dg': 'datacard_generator', 'fc': 'flight_configurator', 'hq': 'hq', 'rs': 'recon_station', 'rp': 'route_planner', 'fm': 'field_manual'}[tid])).read_text(encoding='utf-8')
        assert html.count('::-webkit-scrollbar-thumb { background: var(--sb-thumb, var(--khaki))') == 1, tid
        assert not re.search(r'^\.(editor|preview-wrap)::-webkit-scrollbar', html, re.M), tid


@needs_pw
def test_the_scrollbar_thumb_stands_out_from_its_track_at_3_to_1_in_the_six_themes_in_the_seven_tools(browser):
    pg = shell(browser)
    pires = {}
    for tid in TOOLS:
        pg.evaluate("(t) => openModule(t)", tid)
        fr = attendre_outil(pg, tid, 90000)
        attendre_barre_stable(fr)
        for th in THEMES:
            pg.evaluate("(t) => setTheme(t)", th)
            attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème %s dans %s' % (th, tid), arg=th)
            zones = fr.evaluate(CONTRASTE)
            assert zones, (tid, th)                                                  # l'ascenseur commun est posé sur au moins une zone de l'outil
            for z in zones:
                assert z['w'] == '10px', (tid, th, z)
                assert z['sw'] == 'auto', (tid, th, z)                                   # aucune zone ne garde un scrollbar-width autre que auto (la règle commune n'est pas annulée)
                assert not z['scrolls'] or z['bar'] == 10, (tid, th, z)                  # et quand elle défile, l'ascenseur occupe 10 px
                c = contraste(z['thumb'], z['track'])
                pires[th] = min(pires.get(th, 99), c)
                assert c >= 3.0, (tid, th, z, round(c, 2))
        retour(pg)
    assert set(pires) == set(THEMES), pires
    assert not pg.errs


# ---------------------------------------------------------------- le Field Manual
def test_the_minimum_page_is_after_start_in_the_order_and_in_the_contents_in_both_languages():
    src = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    ordre = re.search(r"^_ORDER = \[([^\]]*)\]", src, re.M).group(1).replace("'", '').replace(' ', '').split(',')
    assert ordre[ordre.index('start') + 1] == 'minimum' and ordre[0] == 'index', ordre
    html = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    toc = [m for m in re.findall(r'data-page="([a-z]+)"', html) if m in ordre]
    assert toc[toc.index('start') + 1] == 'minimum', toc                                     # le sommaire suit l'ordre des pages
    assert html.count('id="page-minimum"') == 1 and 'fmGo(&#39;minimum&#39;)' in html
    for cle, fr, en in (('minimum.hero.title', 'Préparer une mission : le minimum', 'Preparing a mission: the minimum'), ('index.minimum.name', 'Préparer une mission : le minimum', 'Preparing a mission: the minimum')):
        assert ("'%s': '%s'" % (cle, fr)) in html and ("'%s': '%s'" % (cle, en)) in html, cle
    # Par où commencer renvoie à la nouvelle page au lieu de répéter la trame
    page = html.split('<section id="page-start"', 1)[1].split('<!-- /page-start -->', 1)[0]
    assert "[[minimum" not in page and 'minimum' in page and 'fm-lnk' in page
    assert '2 / 4' not in page and '1 Recon Station' not in page and '1 Flight Configurator' not in page


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_minimum_page_lists_the_steps_of_both_roles_and_start_points_to_it(browser, lang):
    pg = shell(browser, lang=lang)
    pg.evaluate("() => openModule('fm')")
    fr = attendre_outil(pg, 'fm', 90000)
    fr.evaluate("() => navigate('minimum')")
    attendre(fr, "!document.getElementById('page-minimum').classList.contains('hidden')", 'la page minimum affichée')
    pas = fr.evaluate("() => [...document.querySelectorAll('#page-minimum .fm-min')].map(ol => [...ol.querySelectorAll('.fm-min-step')].map(li => li.dataset.step + (li.classList.contains('opt') ? 'o' : 'r')).join())")
    assert pas == ['1o,2r,3r', '1r,2r,3o,4r'], pas                                           # RS et DG « si besoin », les autres obligatoires
    vu = fr.evaluate("() => [...document.querySelectorAll('#page-minimum .fm-min-step')].map(li => li.querySelector('.fm-min-tag:not([hidden])') && [...li.querySelectorAll('.fm-min-tag')].filter(e => e.offsetParent !== null).map(e => e.textContent.trim()).join())")
    assert vu == (['Si besoin', 'Obligatoire', 'Obligatoire', 'Obligatoire', 'Obligatoire', 'Si besoin', 'Obligatoire'] if lang == 'fr' else ['If needed', 'Required', 'Required', 'Required', 'Required', 'If needed', 'Required']), vu
    fr.evaluate("() => navigate('start')")
    attendre(fr, "!document.getElementById('page-start').classList.contains('hidden')", 'la page start affichée')
    lien = fr.evaluate("() => [...document.querySelectorAll('#page-start .fm-lnk')].filter(a => a.offsetParent !== null && /minimum/.test(a.getAttribute('onclick') || '')).length")
    assert lien >= 1
    assert not pg.errs


@needs_pw
def test_on_a_touch_screen_the_common_rule_sets_no_width_on_the_scrollbar(browser):
    pg = shell(browser, 412, 900, touch=True)
    for tid in ('bg', 'rp'):
        pg.evaluate("(t) => openModule(t)", tid)
        fr = attendre_outil(pg, tid, 90000)
        attendre_barre_stable(fr)
        zones = fr.evaluate(CONTRASTE)
        assert zones and all(z['w'] != '10px' for z in zones), (tid, zones)
        assert fr.evaluate("() => matchMedia('(pointer: coarse)').matches")
        assert fr.evaluate("() => [...document.querySelectorAll('.editor, .panel, .app')].every(e => getComputedStyle(e).scrollbarColor !== 'auto')")       # la couleur seule reste
        retour(pg)
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('largeur,themes', [(1280, THEMES), (1190, ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east']), (1230, ['cartes-nuit', 'cartes-jour'])])
def test_the_home_bar_stays_on_one_line_in_every_theme_set_after_the_start_and_does_not_mutate(browser, largeur, themes):
    pg = shell(browser, largeur, 800, 'fr')
    for th in themes:
        pg.evaluate("(t) => setTheme(t)", th)
        attendre(pg, "document.body.getAttribute('data-theme') === arg", 'le thème %s posé' % th, arg=th)
        r = rail_pose(pg, largeur)
        assert r['h'] < 90 and not r['over'], (largeur, th, r)
    n = pg.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(m => { n += m.length; }); mo.observe(document.querySelector('#landing .rail'), { childList: true, subtree: true, characterData: true, attributes: true });
        setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
    assert n == 0, n
    assert not pg.errs


@needs_pw
def test_the_open_list_and_the_open_menu_keep_the_focused_row_when_the_state_changes(browser):
    pg = shell(browser)
    travail_reel(pg)
    fr, sel = liste_outil(pg, 'bg')
    fr.evaluate("() => { const l = [...document.querySelectorAll('.tb-sw-panel li.tbm-opt')].find(x => /^Étape 4,/.test(x.getAttribute('aria-label') || '')); l.focus(); }")
    pg.evaluate("() => trameToggle('fl', 2)")
    attendre(fr, "(document.activeElement.getAttribute('aria-label') || '').startsWith('Étape 4, Remettre le vol')", 'le focus resté sur la ligne 4', lu="document.activeElement.getAttribute('aria-label')")
    fr.evaluate("() => { const l = [...document.querySelectorAll('.tb-sw-panel li.tbm-opt')].find(x => /^Étape 2, Route Planner/.test(x.getAttribute('aria-label') || '')); l.focus(); }")
    pg.evaluate("() => trameToggle('fl', 2)")
    attendre(fr, "(document.activeElement.getAttribute('aria-label') || '').startsWith('Étape 2, Route Planner')", 'le focus resté sur la ligne 2', lu="document.activeElement.getAttribute('aria-label')")
    fr.evaluate("() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
    attendre(fr, "!document.querySelector('.tb-sw-panel')", 'la liste fermée')
    retour(pg)
    # le menu de l'accueil : la clé est rôle:numéro (la ligne 1 et la ligne 4 du Flight Leader ouvrent le même outil)
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    pg.evaluate("() => document.querySelector('#cl-panel [data-key=\"fl:4\"]').focus()")
    pg.evaluate("() => trameToggle('fl', 2)")
    attendre(pg, "document.activeElement.getAttribute('data-key') === 'fl:4' && /^Étape 4/.test(document.activeElement.getAttribute('aria-label'))", 'le focus resté sur fl:4 (pas sur fl:1)', lu="document.activeElement.getAttribute('data-key')")
    assert pg.evaluate("() => [...document.querySelectorAll('#cl-panel [data-key]')].map(e => e.getAttribute('data-key')).length") == 7
    assert not pg.errs


@needs_pw
def test_a_click_on_hand_over_the_flight_opens_the_flight_configurator_from_the_list_and_from_the_menu(browser):
    pg = shell(browser)
    travail_reel(pg)
    fr, sel = liste_outil(pg, 'bg')
    fr.locator('.tb-sw-panel li.tbm-opt').filter(has=fr.locator('.tbm-txt', has_text=re.compile('^Remettre le vol$'))).first.click()
    attendre_outil(pg, 'fc', 90000)
    assert pg.evaluate('activeModule') == 'fc'
    fenetre_de_remise(pg)
    retour(pg)
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    pg.locator('#cl-panel li.tbm-opt').filter(has=pg.locator('.tbm-txt', has_text=re.compile('^Remettre le vol$'))).first.click()
    attendre_outil(pg, 'fc', 90000)
    assert pg.evaluate('activeModule') == 'fc'
    fenetre_de_remise(pg)
    assert not pg.errs


@needs_pw
def test_a_language_change_translates_the_open_checklist_menu_and_keeps_it_placed(browser):
    pg = shell(browser)
    travail_reel(pg)
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    pg.evaluate("() => toggleLang()")
    attendre(pg, "(document.querySelector('#cl-panel [data-key=\"fl:2\"]') || { getAttribute: () => '' }).getAttribute('aria-label') === 'Step 2, Route Planner, To do now'", 'le menu en anglais', lu="[...document.querySelectorAll('#cl-panel li')].map(l => l.textContent).join('|')")
    assert pg.evaluate("() => document.getElementById('cl-panel').querySelector('[role=menu]').getAttribute('aria-label')") == 'Preparation checklist'
    box = pg.evaluate("() => { const p = document.getElementById('cl-panel').getBoundingClientRect(), b = document.getElementById('btn-checklist').getBoundingClientRect(); return [p.left >= 0, p.right <= innerWidth, p.top >= b.bottom - 1]; }")
    assert box == [True, True, True], box
    assert not pg.errs
