"""La trame de l'accueil de Mission Plan, jouée sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : l'ordre des fiches, le contrat DOM à vide, les états déduits du travail,
les coches (décocher, recharger), les gestes qui marquent une étape, l'ouverture du .miz depuis la barre de l'accueil (HQ caché, le nom de la mission, le BG qui la voit, HQ modifié et sa question),
la ligne « Étape N · SIGLE ▶ » sous le sous-titre des outils (la même forme, la même place, hors de la marque, sans mutation de la barre), le bouton « N ▶ » là où le sous-titre part, les correctifs de la relecture
(déduction, partage, .miz, états). Les contrôles passent par le DOM, jamais par une capture."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
from banc_attente import attendre_barre_stable, attendre_fenetre, attendre_lecture_stable, attendre_outil, attendre_shell, attendre_suite_a_jour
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
VIDE = ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire']


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w=1280, h=800, lang='fr', touch=False):
    """Le shell sans travail (aucun exemple posé) : le contexte est neuf, le stockage vide."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True, **kw)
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


def attendre_etats(pg, attendu, delai=30000):       # un plafond, pas une attente : rend dès que les états sont posés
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
@pytest.mark.parametrize('lang,prog', [('fr', ['0 / 2 faites', '0 / 3 faites']), ('en', ['0 / 2 done', '0 / 3 done'])])
def test_the_empty_dom_contract(browser, lang, prog):
    pg = shell(browser, lang=lang)
    assert pg.evaluate(ETATS) == VIDE
    assert pg.evaluate(PROG) == prog
    assert not pg.errs


@needs_pw
def test_states_after_the_flight_leader_example_and_the_unticking_survives_a_reload(browser):
    pg = shell(browser)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:option', 'fl4:suivante'])
    assert pg.evaluate(PROG) == ['0 / 2 faites', '2 / 3 faites']
    # décocher FL2 : le RP redevient « suivante », la coche est écrite (une marque qui diffère de la déduction)
    pg.locator('#card-rp .tr-etat').click()
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:option', 'fl4:afaire'])
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')")) == {'format': 1, 'marks': {'2': False}, 'base': {'2': True}}       # la marque garde la déduction qu'elle contredit
    assert pg.evaluate("() => document.getElementById('landing') && getComputedStyle(document.getElementById('landing')).display !== 'none'")
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='trame')
    pg.wait_for_function("() => document.querySelector('.mp-tab .tr-prog').textContent !== ''", timeout=15000)
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:suivante', 'fl3:option', 'fl4:afaire'])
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
    attendre_etats(pg, ['mc1:option', 'mc2:fait', 'mc3:suivante', 'fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire'])
    assert pg.evaluate(PROG) == ['1 / 2 faites', '0 / 3 faites']
    # les gestes (HQ écrit le .miz ; le DG exporte ; le FC exporte le paquet) marquent leur étape par MP_TRAME_MARK
    pg.evaluate("() => window.MP_TRAME_MARK('mc', 3)")
    pg.evaluate("() => window.MP_TRAME_MARK('fl', 3)")
    pg.evaluate("() => window.MP_TRAME_MARK('fl', 4)")
    attendre_etats(pg, ['mc1:option', 'mc2:fait', 'mc3:fait', 'fl1:suivante', 'fl2:afaire', 'fl3:fait', 'fl4:fait'])
    assert pg.evaluate(PROG)[0] == 'prêt'      # tout ce qui est demandé au Mission Commander est fait
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_mc_v1')"))['marks'] == {'3': True}
    assert json.loads(pg.evaluate("() => localStorage.getItem('trame_fl_v1')"))['marks'] == {'3': True, '4': True}
    assert not pg.errs


def recharger(pg, gone=(), outil='trame'):
    """Le rechargement du banc (reopen). Tant qu'une mission est ouverte, le shell retient la page (beforeunload, navMissionOpen) : Chromium montre la question « quitter la page ? » dès que la page a reçu un clic, et Playwright la refuse par défaut,
    ce qui annule le rechargement (ERR_ABORTED) ou l'attend sans fin. Ici la question beforeunload est acceptée, et seulement celle-là (un autre dialogue fait échouer le test) ; l'écouteur est retiré après le rechargement.
    Rend les types de dialogue vus (['beforeunload'] si le shell a retenu la page, [] sinon)."""
    vus = []

    def sur_dialogue(d):
        vus.append(d.type)
        if d.type == 'beforeunload':
            d.accept()
        else:
            d.dismiss()
            raise AssertionError('dialogue inattendu pendant le rechargement : %s %r' % (d.type, d.message))
    pg.on('dialog', sur_dialogue)
    try:
        reopen(pg, lambda p: attendre_shell(p, 60000), gone=gone, outil=outil)
    finally:
        pg.remove_listener('dialog', sur_dialogue)
    assert all(t == 'beforeunload' for t in vus), vus
    return vus


@needs_pw
def test_the_shell_asks_before_a_reload_only_while_a_mission_is_open(browser, tmp_path):
    """F1 : sans mission ouverte, le rechargement ne pose aucune question ; une mission ouverte (clic sur la page fait), il pose la question beforeunload du shell."""
    pg = shell(browser)
    pg.locator('body').click(position={'x': 5, 'y': 5})
    assert recharger(pg, outil='sans-mission') == []
    pg.locator('body').click(position={'x': 5, 'y': 5})
    ouvrir_miz(pg, miz(tmp_path))
    pg.locator('body').click(position={'x': 5, 'y': 5})
    assert recharger(pg, gone=('mission_snapshot_v1',), outil='miz') == ['beforeunload']
    pg.wait_for_function("() => document.getElementById('btn-miz-label').textContent === 'Ouvrir un .miz…'", timeout=15000)
    assert not pg.errs


def miz(tmp_path):
    import miz_fixture
    p = tmp_path / 'Op_Frelon_v3.miz'
    miz_fixture.make(str(p))
    return str(p)


def ouvrir_miz(pg, chemin, nom='Op_Frelon_v3'):
    with pg.expect_file_chooser() as fc:
        pg.locator('#btn-miz-open').click()
    fc.value.set_files(chemin)
    pg.wait_for_function("(n) => document.getElementById('btn-miz-label').textContent === n", arg=nom, timeout=30000)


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
    avant = pg.evaluate("() => document.getElementById('tr-prog-fl').textContent")
    assert pg.evaluate("(t) => window.MP_WORK_OPEN_TEXT(t, 'travail.json').then(() => true)", texte) is True
    pg.wait_for_function("(v) => document.getElementById('tr-prog-fl').textContent !== v", arg=avant, timeout=15000)       # le travail ouvert est relu par la trame : on attend ce changement, non une durée ni un texte d'une langue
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
    pg.locator('body').click(position={'x': 5, 'y': 5})
    assert recharger(pg, gone=('mission_snapshot_v1',), outil='miz') == ['beforeunload']
    pg.wait_for_function("() => document.getElementById('btn-miz-label').textContent === 'Ouvrir un .miz…'", timeout=15000)
    assert not pg.errs


LIGNE = """() => { const tb = document.querySelector('.toolbar'), br = tb.querySelector('.tb-brand'), sub = br.querySelector('.tb-brand-sub'), ln = tb.querySelector('.mp-trame-role'), bt = tb.querySelector('.mp-step-btn');
  const vis = e => !!e && getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0;
  const st = e => { const c = getComputedStyle(e); return [c.fontFamily, c.fontSize, c.fontWeight, c.letterSpacing, c.textTransform, c.lineHeight, c.textDecorationLine, c.fontStyle]; };
  const r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
  return { ln: ln ? ln.textContent : null, tag: ln && ln.tagName, inBrand: !!ln && br.contains(ln), visLn: vis(ln), visBtn: vis(bt), btn: bt ? bt.textContent : null, subShown: vis(sub),       /* subShown : le sous-titre a sa boîte ; subVu : on le lit (il s'efface sous la ligne de l'étape, sa boîte sans hauteur garde sa place) */
    subVu: vis(sub) && getComputedStyle(sub).visibility !== 'hidden', tip: ln && ln.title, aria: ln && ln.getAttribute('aria-label'),
    fit: !!ln && ln.scrollWidth <= ln.clientWidth, stLn: ln && st(ln), stSub: st(sub), colLn: ln && getComputedStyle(ln).color, colSub: getComputedStyle(sub).color,
    colBtn: bt && getComputedStyle(bt).color,       /* le bouton « N ▶ » porte la même couleur d'action (--amber, tel que la barre le résout), même caché */
    subTxt: sub.textContent.trim(), rLn: ln && r(ln), rSub: r(sub), rBr: r(br), rBar: r(tb), cls: tb.className }; }"""
OUTILS = ['rs', 'bg', 'hq', 'fc', 'rp', 'dg']
LIGNES_FR = {'rs': 'Étape 2 · BG ▶', 'bg': 'Étape 3 · HQ ▶', 'hq': 'Étape 3 / 3', 'fc': 'Étape 2 · RP ▶', 'rp': 'Étape 3 · DG ▶', 'dg': 'Étape 4 · FC ▶'}
LIGNES_EN = {'rs': 'Step 2 · BG ▶', 'bg': 'Step 3 · HQ ▶', 'hq': 'Step 3 / 3', 'fc': 'Step 2 · RP ▶', 'rp': 'Step 3 · DG ▶', 'dg': 'Step 4 · FC ▶'}
INFOBULLES_FR = {'rs': 'Étape suivante du Mission Commander : 2 · Rédiger le briefing (Briefing Generator)', 'bg': 'Étape suivante du Mission Commander : 3 · Écrire le .miz final (HQ)',
                 'hq': 'Dernière étape du Mission Commander', 'fc': 'Étape suivante du Flight Leader : 2 · Tracer la route (Route Planner)',
                 'rp': 'Étape suivante du Flight Leader : 3 · Sortir la datacard, si besoin (Datacard Generator)', 'dg': 'Étape suivante du Flight Leader : 4 · Remettre le vol au Mission Commander (Flight Configurator)'}
INFOBULLES_EN = {'rs': 'Next step for the Mission Commander: 2 · Write the briefing (Briefing Generator)', 'bg': 'Next step for the Mission Commander: 3 · Write the final .miz (HQ)', 'hq': 'Last step for the Mission Commander',
                 'fc': 'Next step for the Flight Leader: 2 · Plot the route (Route Planner)', 'rp': 'Next step for the Flight Leader: 3 · Issue the datacard, if needed (Datacard Generator)',
                 'dg': 'Next step for the Flight Leader: 4 · Hand the flight to the Mission Commander (Flight Configurator)'}
ARIA = {'rs': ('2', 'BG', 'Briefing Generator'), 'bg': ('3', 'HQ', 'HQ'), 'fc': ('2', 'RP', 'Route Planner'), 'rp': ('3', 'DG', 'Datacard Generator'), 'dg': ('4', 'FC', 'Flight Configurator')}


def ouvrir_outil(pg, tid):
    pg.evaluate("(t) => openModule(t)", tid)
    fr = attendre_outil(pg, tid)
    attendre_barre_stable(fr)
    attendre_suite_a_jour(pg, fr)       # le shell relit le travail que l'outil écrit à son ouverture (relecture de 2 s) : sa trame réécrit la barre ; on attend cette relecture avant de compter les mutations
    return fr


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_step_line_is_the_same_in_the_five_tools_and_sits_under_the_subtitle(browser, lang):
    """D1 a, b, d : « Étape N · SIGLE ▶ » dans les cinq outils ; la police, la taille, la graisse, l'interlettrage, la casse et la hauteur de ligne du sous-titre de l'outil, la couleur de l'action en plus, aucun soulignement ;
    le bord gauche à ±1 px de celui du sous-titre, juste dessous, à la même place d'un outil à l'autre ; entière (aucune troncature) ; hors de la marque (role=\"button\") ; HQ : « Étape 3 / 3 », sans bouton, à la couleur du sous-titre."""
    pg = shell(browser, w=1280, lang=lang)
    textes, infos = (LIGNES_FR, INFOBULLES_FR) if lang == 'fr' else (LIGNES_EN, INFOBULLES_EN)
    pos = {}
    for tid in OUTILS:
        fr = ouvrir_outil(pg, tid)
        lu = fr.evaluate(LIGNE)
        assert lu['ln'] == textes[tid] and lu['visLn'] and lu['subShown'] and not lu['subVu'] and not lu['visBtn'], (tid, lu)
        assert not lu['inBrand'], (tid, lu)       # D1 d : un frère de la marque, jamais son descendant
        assert lu['stLn'] == lu['stSub'] and lu['stLn'][6] == 'none', (tid, lu['stLn'], lu['stSub'])      # la même typographie que le sous-titre propre de l'outil, sans soulignement
        assert abs(lu['rLn'][0] - lu['rSub'][0]) <= 1, (tid, lu)           # le bord gauche du sous-titre, à 1 px
        assert -1 <= lu['rLn'][1] - lu['rSub'][3] <= 3, (tid, lu)           # juste sous lui
        assert lu['rLn'][2] <= lu['rBr'][2], (tid, lu)    # la ligne tient dans la largeur de la marque (sa largeur comparée à celle de la marque, non un scrollWidth)
        if tid == 'hq':
            assert lu['tag'] == 'SPAN' and lu['btn'] is None and lu['colLn'] == lu['colSub'], lu
        else:
            assert lu['tag'] == 'BUTTON' and lu['colLn'] == lu['colBtn'] and lu['colLn'] != lu['colSub'], lu      # la couleur de l'action (--amber, celle du bouton « N ▶ »), que le sous-titre n'a pas
        assert lu['tip'] == infos[tid], (tid, lu['tip'])           # l'infobulle, dans la langue, pour les six outils
        if tid != 'hq':
            n, sig, nom = ARIA[tid]
            assert lu['aria'] == ('Étape ' if lang == 'fr' else 'Step ') + n + ' · ' + sig + ' : ' + nom, (tid, lu['aria'])       # le nom accessible : la ligne, puis l'outil qu'elle ouvre
        pos[tid] = (round(lu['rLn'][0] - lu['rBr'][0], 1), round(lu['rLn'][1] - lu['rBar'][1], 1), round(lu['rLn'][3] - lu['rLn'][1], 1))
    assert len(set(pos.values())) == 1, pos           # la même place, la même hauteur, dans les six outils (ligne d'étape de HQ comprise)
    assert not pg.errs


def casse(texte, tt):
    """Le texte tel qu'il se lit à l'écran, selon la casse que la feuille lui donne."""
    return texte.upper() if tt == 'uppercase' else texte


@needs_pw
@pytest.mark.parametrize('th', ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit'])
def test_the_step_line_sits_just_under_the_subtitle_in_the_six_themes(browser, th):
    """E1 a, b, c : dans les six thèmes (BG, RP, FC et HQ à 1 280) : le bord gauche de la ligne à 1 px de celui du sous-titre, son haut au bas du sous-titre ou dessous (aucun chevauchement), les mêmes styles que le sous-titre
    sauf la couleur (HQ : la même couleur) et, sous les thèmes Cartes, la casse qui se lit comme celle du sous-titre (capitales) ; la couleur de la ligne n'est pas celle du sous-titre (hors HQ)."""
    from test_lisibilite import theme
    pg = shell(browser, w=1280)
    for tid in ('bg', 'rp', 'fc', 'hq'):
        fr = ouvrir_outil(pg, tid)
        theme(pg, {tid: fr}, th)
        attendre_barre_stable(fr)
        lu = fr.evaluate(LIGNE)
        assert lu['visLn'] and lu['subShown'] and not lu['subVu'], (th, tid, lu)
        assert abs(lu['rLn'][0] - lu['rSub'][0]) <= 1, (th, tid, lu['rLn'], lu['rSub'])
        assert lu['rLn'][1] >= lu['rSub'][3] - 0.05, (th, tid, lu['rLn'], lu['rSub'])             # aucun chevauchement
        assert lu['rLn'][1] - lu['rSub'][3] <= 4, (th, tid, lu['rLn'], lu['rSub'])                # et juste dessous
        sans_casse = lambda st: st[:4] + st[5:]
        assert sans_casse(lu['stLn']) == sans_casse(lu['stSub']) and lu['stLn'][6] == 'none', (th, tid, lu['stLn'], lu['stSub'])
        cl, cs = casse(lu['ln'], lu['stLn'][4]), casse(lu['subTxt'], lu['stSub'][4])
        assert cl == cl.upper() and cs == cs.upper(), (th, tid, cl, cs)                             # la même casse : des capitales des deux côtés
        if tid == 'hq':
            assert lu['colLn'] == lu['colSub'], (th, tid, lu)
        else:
            assert lu['colLn'] != lu['colSub'], (th, tid, lu)
            if th.startswith('cartes-'):          # R2 : sous Cartes, la couleur d'action du thème, --c-or, exactement
                or_ = fr.evaluate("() => { const e = document.createElement('i'); e.style.color = 'var(--c-or)'; document.body.appendChild(e); const c = getComputedStyle(e).color; e.remove(); return c; }")
                assert lu['colLn'] == or_ and or_ not in ('', 'rgb(0, 0, 0)'), (th, tid, lu['colLn'], or_)
    assert not pg.errs


PIED = """() => [...document.querySelectorAll('.active-row .print')].map(c => {
  const cs = getComputedStyle(c), r = c.getBoundingClientRect(), b = c.querySelector('.cta').getBoundingClientRect(), e = c.querySelector('.tr-etat'), t = c.querySelector('.tr-txt');
  const box = { l: r.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft), r: r.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight) };
  return { id: c.id, etat: c.dataset.etat, cta: c.querySelector('.cta').textContent.trim(), dr: b.right - box.r, dl: b.left - box.l, lignes: t.getClientRects().length, coupe: e.scrollWidth > e.clientWidth + 1, hors: r.right > innerWidth + 1 }; })"""


@needs_pw
@pytest.mark.parametrize('th', ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit'])
def test_the_button_of_every_card_stays_inside_the_card_and_its_state_stays_on_one_line(browser, th):
    """G2 : dans les six thèmes, à 1 391, 1 280, 1 100, 900, 760 et 390 px, pour chaque fiche de l'accueil (état vide, puis l'exemple du Mission Commander, où d'autres fiches sont les suivantes) : le bouton est dans la boîte de contenu
    de la fiche (bord droit <= bord droit moins la marge, à 1 px près), l'état tient sur une ligne et n'est pas coupé, aucune fiche ne sort de la fenêtre."""
    pg = shell(browser, w=1391, h=900)
    pg.evaluate("(t) => setTheme(t)", th)
    for etat in ('vide', 'mc'):
        if etat == 'mc':
            assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')") is True
            attendre_etats(pg, ['mc1:option', 'mc2:fait', 'mc3:suivante', 'fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire'])
        for w in (1391, 1280, 1100, 900, 760, 390):
            pg.set_viewport_size({'width': w, 'height': 900})
            attendre_fenetre(pg, w, 900); attendre_lecture_stable(pg, PIED, 'les fiches de l\'accueil au repos à cette largeur (boutons, états, lignes)')
            for c in pg.evaluate(PIED):
                assert c['dr'] <= 1 and c['dl'] >= -1, (th, etat, w, c)
                assert c['lignes'] == 1 and not c['coupe'] and not c['hors'], (th, etat, w, c)
    assert not pg.errs


@needs_pw
def test_the_step_line_does_not_change_the_bar_nor_move_it_once_posed(browser):
    """D1 c : aucune mutation de .toolbar en 2 s une fois la barre posée (1 280 px, BG et RP) ; la ligne n'élargit pas la marque : sa largeur ne dépasse pas celle du nom de l'outil."""
    pg = shell(browser, w=1280)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')") is True
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    for tid in ('bg', 'rp'):
        fr = ouvrir_outil(pg, tid)
        n = fr.evaluate("""() => new Promise(res => { let n = 0; const mo = new MutationObserver(rs => { n += rs.length; });
            mo.observe(document.querySelector('.toolbar'), { childList: true, subtree: true, attributes: true, characterData: true });
            setTimeout(() => { mo.disconnect(); res(n); }, 2000); })""")
        assert n == 0, (tid, n)
        lu = fr.evaluate(LIGNE)
        assert lu['rLn'][2] - lu['rLn'][0] <= lu['rBr'][2] - lu['rBr'][0], (tid, lu)
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('tid,suivant', [('rp', 'dg'), ('dg', 'fc'), ('rs', 'bg')])
def test_the_step_line_opens_the_next_tool(browser, tid, suivant):
    pg = shell(browser, w=1280)
    fr = ouvrir_outil(pg, tid)
    fr.locator('.toolbar .mp-trame-role').click()
    attendre_outil(pg, suivant)
    assert pg.evaluate("() => activeModule") == suivant
    if suivant == 'fc':      # l'étape 4 demande aussi la remise : la fenêtre, ou le bandeau d'un vol incomplet
        fc = attendre_outil(pg, 'fc')
        fc.wait_for_function("() => !document.getElementById('fn-modal').hidden || UI.exportTried === true", timeout=30000)
    assert not pg.errs


@needs_pw
def test_keys_and_menus_still_work_from_the_step_line(browser):
    """D1 d : sans stopPropagation, Échap, Ctrl+S et la fermeture des menus passent quand le focus est sur la ligne ; la marque garde sa liste des outils."""
    pg = shell(browser, w=1280)
    fr = ouvrir_outil(pg, 'rp')
    fr.evaluate("() => { window.__touches = []; document.addEventListener('keydown', e => window.__touches.push((e.ctrlKey ? 'Ctrl+' : '') + e.key)); }")
    fr.locator('#btn-display').click()
    fr.wait_for_function("() => !!document.querySelector('.tbm-panel')", timeout=5000)
    fr.locator('.toolbar .mp-trame-role').focus()
    pg.keyboard.press('Escape')
    fr.wait_for_function("() => !document.querySelector('.tbm-panel')", timeout=5000)       # le menu ouvert se ferme depuis la ligne
    # la marque, elle, ouvre la liste des outils (son clic ne passe pas par la ligne)
    fr.locator('.toolbar .tb-brand .tb-brand-main').click()
    fr.wait_for_function("() => !!document.querySelector('.tb-sw-panel')", timeout=5000)
    assert pg.evaluate("() => activeModule") == 'rp'
    pg.keyboard.press('Escape')
    fr.wait_for_function("() => !document.querySelector('.tb-sw-panel')", timeout=5000)
    fr.locator('.toolbar .mp-trame-role').focus()
    pg.keyboard.press('Control+s')
    touches = fr.evaluate("() => window.__touches")
    assert 'Escape' in touches and 'Ctrl+s' in touches, touches      # les touches arrivent au document de l'outil
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('w,tools,touch', [(1280, OUTILS, False), (1000, ['bg', 'fc', 'dg'], False), (760, OUTILS, False), (450, OUTILS, False), (420, OUTILS, False), (479, ['rs', 'fc', 'hq'], True), (390, OUTILS, True), (360, ['rs', 'bg', 'rp'], True)])
def test_the_line_or_the_button_never_both_and_the_button_takes_over_where_the_subtitle_goes(browser, w, tools, touch):
    """D1 e (à la souris à 1 280, 1 000, 760, 450 et 420 px ; au toucher à 479, 390 et 360) : tant que la marque montre son sous-titre, la ligne est là et le bouton « N ▶ » n'y est pas ; dès que le sous-titre part (étape 7 de la séquence, ou sa feuille propre), c'est l'inverse ; jamais les deux ; HQ n'a jamais de bouton."""
    pg = shell(browser, w=w, h=844 if w < 500 else 800, touch=touch)
    for tid in tools:
        fr = ouvrir_outil(pg, tid)
        lu = fr.evaluate(LIGNE)
        assert not (lu['visLn'] and lu['visBtn']), (w, tid, lu)
        assert lu['visLn'] == lu['subShown'], (w, tid, lu)                 # la ligne suit le sous-titre
        assert not (lu['visLn'] and lu['subVu']), (w, tid, lu)             # et le remplace à la lecture
        assert lu['visLn'] or lu['visBtn'] or tid == 'hq', (w, tid, lu)    # exactement une des deux formes (HQ : la ligne ou rien) : jamais aucune hors HQ
        if lu['visLn']:
            assert lu['rLn'][1] >= lu['rSub'][3] - 0.05, (w, tid, lu['rLn'], lu['rSub'])        # R3 : si la ligne est visible, elle est sous le sous-titre (à 420 et 450 px souris elle est cachée et le bouton présent : fixé par les assertions ci-dessus)
        if tid == 'hq':
            assert not lu['visBtn'] and lu['btn'] is None
        else:
            assert lu['visBtn'] == (not lu['subShown']), (w, tid, lu)
            if lu['visBtn']:
                nk = {'rs': 2, 'bg': 3, 'fc': 2, 'rp': 3, 'dg': 4}[tid]
                assert lu['btn'] == '%d ▶' % nk, (w, tid, lu)
        assert fr.evaluate("() => { const b = document.querySelector('.toolbar'); return b.scrollWidth <= b.clientWidth + 1; }"), (w, tid)
    assert not pg.errs


@needs_pw
def test_a_coarse_pointer_has_the_button_and_no_line(browser):
    """D1 e : pointeur grossier (tablette, 1 024 px) : le bouton « N ▶ » (44 px) et pas de ligne, la marque garde sa hauteur de 44 px."""
    pg = shell(browser, w=1024, h=768, touch=True)
    for tid, nk in (('bg', 3), ('rp', 3)):
        fr = ouvrir_outil(pg, tid)
        lu = fr.evaluate(LIGNE)
        assert not lu['visLn'] and lu['visBtn'] and lu['btn'] == '%d ▶' % nk, (tid, lu)
        assert fr.evaluate("() => { const b = document.querySelector('.toolbar .mp-step-btn').getBoundingClientRect(), m = document.querySelector('.toolbar .tb-brand').getBoundingClientRect(); return [Math.round(b.height), Math.round(m.height)]; }") == [44, 44]
        assert fr.evaluate("() => { const b = document.querySelector('.toolbar'); return b.scrollWidth <= b.clientWidth + 1; }")
    assert not pg.errs


# ---------------------------------------------------------------------------------------------------- les correctifs de la relecture (addendum 3, D2)
def marques(pg, cle):
    return json.loads(pg.evaluate("(k) => localStorage.getItem(k)", cle))['marks']


@needs_pw
def test_a_missing_or_unreadable_key_purges_no_mark_and_a_pass_reads_each_key_once(browser):
    """D2 b : « absente » n'est pas « fausse » : une clé absente ou illisible ne retire aucune marque ; une marque que la déduction rejoint est retirée ; une seule lecture de chaque clé par passage."""
    pg = shell(browser)
    pg.evaluate("() => { localStorage.setItem('trame_fl_v1', JSON.stringify({ format: 1, marks: { '2': false, '3': true } })); trameRefresh(); }")
    assert marques(pg, 'trame_fl_v1') == {'2': False, '3': True}                 # route_set_v1 absente : rien n'est retiré
    pg.evaluate("() => { localStorage.setItem('route_set_v1', '{illisible'); trameRefresh(); }")
    assert marques(pg, 'trame_fl_v1') == {'2': False, '3': True}                 # illisible : rien non plus
    pg.evaluate("() => { localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ points: [{}, {}] }] })); trameRefresh(); }")
    assert marques(pg, 'trame_fl_v1') == {'2': False, '3': True}                 # la route dit « fait », la marque « à faire » : la marque l'emporte
    assert pg.evaluate(ETATS)[4] == 'fl2:afaire'
    pg.evaluate("() => { localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ points: [{}] }] })); trameRefresh(); }")
    assert marques(pg, 'trame_fl_v1') == {'3': True}                             # la déduction (fausse) a rejoint la marque : elle est retirée
    # une seule lecture de chaque clé par passage
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')") is True and pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    pg.evaluate("() => { window.MP_TRAME_MARK('mc', 3); window.MP_TRAME_MARK('fl', 3); }")
    lus = pg.evaluate("""() => { const orig = Storage.prototype.getItem, c = {}; Storage.prototype.getItem = function (k) { c[k] = (c[k] || 0) + 1; return orig.call(this, k); };
        try { trameRefresh(); } finally { Storage.prototype.getItem = orig; } return c; }""")
    for k in ('briefing_state_v2', 'flight_set_v1', 'route_set_v1', 'trame_mc_v1', 'trame_fl_v1'):
        assert lus.get(k) == 1, (k, lus)
    assert not pg.errs


@needs_pw
def test_a_new_briefing_and_a_new_flight_leave_their_steps_to_do_and_a_photo_without_an_image_is_if_needed(browser):
    """D2 b : un briefing neuf (les valeurs par défaut du BG, écrites) et un vol neuf (celui du FC) ne font ni MC2 ni FL1 ; MC1 : une photo sans image reste « si besoin », avec une image elle est faite."""
    pg = shell(browser)
    fr = ouvrir_outil(pg, 'bg')
    fr.evaluate("() => { state = structuredClone(DEFAULTS); persistState(); }")
    pg.wait_for_function("() => localStorage.getItem('briefing_state_v2') !== null", timeout=15000)
    pg.evaluate("() => trameRefresh()")
    assert pg.evaluate(ETATS)[:3] == ['mc1:option', 'mc2:suivante', 'mc3:afaire']
    fc = ouvrir_outil(pg, 'fc')
    pg.wait_for_function("() => localStorage.getItem('flight_set_v1') !== null", timeout=15000)
    pg.evaluate("() => trameRefresh()")
    assert pg.evaluate(ETATS)[3:5] == ['fl1:suivante', 'fl2:afaire']
    pg.evaluate("() => { localStorage.setItem('briefing_state_v2', JSON.stringify({ photos: [{ img: '' }] })); trameRefresh(); }")
    assert pg.evaluate(ETATS)[0] == 'mc1:option'
    pg.evaluate("() => { localStorage.setItem('briefing_state_v2', JSON.stringify({ photos: [{ img: 'data:image/png;base64,AAAA' }] })); trameRefresh(); }")
    assert pg.evaluate(ETATS)[0] == 'mc1:fait'
    assert not pg.errs


@needs_pw
def test_clearing_everything_clears_the_flight_leader_marks_and_only_those(browser):
    """E2 c : « Tout effacer » (gsClearAll, celui des trois outils du Flight Leader, FC, RP et DG) retire trame_fl_v1 ; les gestes du Mission Commander (trame_mc_v1) restent."""
    pg = shell(browser)
    pg.evaluate("() => { window.MP_TRAME_MARK('mc', 3); window.MP_TRAME_MARK('fl', 3); }")
    assert marques(pg, 'trame_mc_v1') == {'3': True} and marques(pg, 'trame_fl_v1') == {'3': True}
    for tid in ('fc', 'rp', 'dg'):
        pg.evaluate("() => { window.MP_TRAME_MARK('fl', 3); }")
        fr = ouvrir_outil(pg, tid)
        assert fr.evaluate("() => gsClearAll()") is True
        assert pg.evaluate("() => [localStorage.getItem('trame_mc_v1') !== null, localStorage.getItem('trame_fl_v1')]") == [True, None], tid
        pg.evaluate("() => goHub()")
    pg.evaluate("() => trameRefresh()")
    assert pg.evaluate(ETATS)[:3] == ['mc1:option', 'mc2:suivante', 'mc3:fait'] and pg.evaluate(ETATS)[3:] == ['fl1:suivante', 'fl2:afaire', 'fl3:option', 'fl4:afaire']
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang,nom', [('fr', 'Étape faite'), ('en', 'Step done')])
def test_the_state_button_has_a_constant_name_and_the_texts_are_clear(browser, lang, nom):
    """D2 e, f : le nom accessible du bouton d'état ne change pas (aria-pressed dit l'état) ; en anglais « Untick: mark this step as still to do » ; l'exemple dit les outils dans l'ordre de la trame."""
    pg = shell(browser, lang=lang)
    assert pg.evaluate("() => window.MP_WORK_EXAMPLE('fl')") is True
    attendre_etats(pg, ['mc1:option', 'mc2:suivante', 'mc3:afaire', 'fl1:fait', 'fl2:fait', 'fl3:option', 'fl4:suivante'])
    lu = pg.evaluate("() => ['fc', 'dg'].map(id => { const b = document.querySelector('#card-' + id + ' .tr-etat'); return [b.getAttribute('aria-label'), b.getAttribute('aria-pressed'), b.title, b.textContent.trim()]; })")
    assert lu[0][:2] == [nom, 'true'] and lu[1][:2] == [nom, 'false'], lu
    assert lu[0][3] != lu[1][3]                                                   # le libellé visible, lui, change
    assert lu[0][2].split('\n')[1] == ('Décocher : remettre cette étape à faire' if lang == 'fr' else 'Untick: mark this step as still to do')       # la 2e ligne de l'infobulle : le geste ; la 1re dit ce qui rend l'étape faite (test_checklist_clarte)
    assert pg.evaluate("() => [t('ex.mc'), t('ex.fl')]") == ['Mission Commander — Recon Station, Briefing Generator', 'Flight Leader — Flight Configurator, Route Planner, Datacard Generator']
    pg.locator('#card-fc .tr-etat').click()
    assert pg.evaluate("() => document.querySelector('#card-fc .tr-etat').getAttribute('aria-label')") == nom
    assert not pg.errs


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_miz_button_has_its_tip_from_the_start_and_a_name_that_begins_with_its_label(browser, tmp_path, lang):
    """D2 c : l'infobulle de R4 a est juste dès le démarrage ; l'aria-label commence par le libellé visible, avant et après l'ouverture d'une mission."""
    pg = shell(browser, lang=lang)
    tip = {'fr': 'Ouvrir la mission de DCS (.miz) : ses groupes, sa date, son heure et sa météo servent ensuite à tous les outils',
           'en': 'Open the DCS mission (.miz): its groups, date, time and weather then serve every tool'}[lang]
    lu = pg.evaluate("() => { const b = document.getElementById('btn-miz-open'); return [b.title, b.getAttribute('aria-label'), document.getElementById('btn-miz-label').textContent]; }")
    assert lu[0] == tip and lu[1].startswith(lu[2]) and lu[1] == lu[2] + ' — ' + tip, lu
    ouvrir_miz(pg, miz(tmp_path), 'Op_Frelon_v3')
    lu = pg.evaluate("() => { const b = document.getElementById('btn-miz-open'); return [b.title, b.getAttribute('aria-label'), document.getElementById('btn-miz-label').textContent]; }")
    assert lu[2] == 'Op_Frelon_v3' and lu[1].startswith(lu[2]) and lu[0].startswith('Op_Frelon_v3 — '), lu
    assert not pg.errs


@needs_pw
def test_the_miz_says_it_is_loading_refuses_a_second_file_and_stops_waiting_for_a_dead_hq(browser, tmp_path):
    """D2 c : « Chargement de la mission… » au clic, tout de suite ; un second fichier pendant un chargement : « Une mission est déjà en cours d'ouverture. » ; un cadre d'HQ chargé sans que HQ ait démarré :
    l'attente s'arrête (toast d'erreur, le bouton tel qu'il était) bien avant les 20 s."""
    pg = shell(browser)
    pg.evaluate("() => { window.__toasts = []; const o = showToast; showToast = function (m) { window.__toasts.push(String(m)); return o.apply(this, arguments); }; }")
    chemin = miz(tmp_path)
    ouvrir_miz(pg, chemin)
    toasts = pg.evaluate("() => window.__toasts")
    assert toasts[0] == 'Chargement de la mission…', toasts
    # un second fichier pendant un chargement
    pg.evaluate("() => { window.__toasts = []; }")
    deux = pg.evaluate("""async () => { const f = new File([new Uint8Array(8)], 'x.miz'); const p = window.MP_MIZ_OPEN_FILE(f); const r2 = await window.MP_MIZ_OPEN_FILE(f); await p; return r2; }""")
    assert deux is False
    assert 'Une mission est déjà en cours d’ouverture.' in pg.evaluate("() => window.__toasts")
    # HQ chargé mais mort : le cadre est prêt, MP_HQ n'y est pas
    pg.evaluate("() => { window.__toasts = []; iframes.hq.contentWindow.MP_HQ = undefined; }")
    t0 = pg.evaluate("() => Date.now()")
    res = pg.evaluate("async () => { const f = new File([new Uint8Array(8)], 'y.miz'); const r = await window.MP_MIZ_OPEN_FILE(f); return [r, Date.now()]; }")
    assert res[0] is False and res[1] - t0 < pg.evaluate('() => MIZ.graceMs') + 3000, res       # R8 : la sortie en erreur est bornée par la grâce lue dans la page, plus 3 s
    assert '⚠ HQ ne répond pas : le .miz n’a pas été ouvert.' in pg.evaluate("() => window.__toasts")
    assert pg.evaluate("() => document.getElementById('btn-miz-label').textContent") == 'Ouvrir un .miz…'       # le bouton tel qu'il était : HQ ne dit plus la mission
    assert not pg.errs


@needs_pw
def test_a_failed_open_keeps_the_name_of_the_mission_already_open_and_a_dead_frame_is_made_again(browser, tmp_path):
    """E2 b, E3 : un fichier qui ne s'ouvre pas ne retire pas le nom d'une mission déjà ouverte (le bouton garde son nom, son infobulle et son nom accessible dit le nom une seule fois) ; un cadre d'HQ mort est retiré à l'erreur, le clic suivant en crée un neuf
    et la mission s'ouvre."""
    pg = shell(browser)
    chemin = miz(tmp_path)
    ouvrir_miz(pg, chemin)
    pg.evaluate("() => { window.__toasts = []; const o = showToast; showToast = function (m) { window.__toasts.push(String(m)); return o.apply(this, arguments); }; }")
    r = pg.evaluate("async () => await window.MP_MIZ_OPEN_FILE(new File([new Uint8Array(8)], 'mauvais.miz'))")
    lu = pg.evaluate("() => { const b = document.getElementById('btn-miz-open'); return [document.getElementById('btn-miz-label').textContent, b.title, b.getAttribute('aria-label')]; }")
    assert lu[0] == 'Op_Frelon_v3' and lu[1] == 'Op_Frelon_v3 — Changer de mission…' and lu[2] == 'Op_Frelon_v3 — Changer de mission…', (r, lu, pg.evaluate("() => window.__toasts"))
    # HQ chargé mais mort, aucune mission : le cadre est retiré à l'erreur, le bouton est tel qu'il était
    pg.evaluate("() => { iframes.hq.contentWindow.MP_HQ = undefined; }")
    assert pg.evaluate("async () => await window.MP_MIZ_OPEN_FILE(new File([new Uint8Array(8)], 'y.miz'))") is False
    assert pg.evaluate("() => [!!iframes.hq, !!document.getElementById('iframe-hq')]") == [False, False]
    assert pg.evaluate("() => document.getElementById('btn-miz-label').textContent") == 'Ouvrir un .miz…'
    # le clic suivant : un cadre neuf, la mission s'ouvre
    ouvrir_miz(pg, chemin)
    assert pg.evaluate("() => !!iframes.hq") is True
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


@needs_pw
def test_closing_the_display_menu_under_the_more_menu_refits_the_bar(browser):
    """D2 d : Affichage est parti sous « ⋯ » (360 px, BG) ; à la fermeture de son menu, le bouton d'origine rend la place de « ⋯ » et la barre est recalculée : uiBarFit est appelé, Affichage est de nouveau écarté, la barre tient."""
    ctx = browser.new_context(viewport={'width': 360, 'height': 640}, locale='fr-FR', has_touch=True, is_mobile=True)
    ctx.add_init_script(SEED.replace('@@', 'fr'))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    fr = ouvrir_outil(pg, 'bg')
    assert fr.evaluate("() => document.getElementById('btn-display').hasAttribute('data-mp-off')") is True
    fr.locator('.tb-more-btn').click()
    fr.locator('.tb-more-panel li', has_text='Affichage').click()
    fr.wait_for_function("() => document.getElementById('btn-display').getAttribute('aria-expanded') === 'true'", timeout=5000)
    fr.evaluate("() => { window.__fits = 0; const o = window.uiBarFit; window.uiBarFit = function () { window.__fits++; return o.apply(this, arguments); }; }")
    pg.keyboard.press('Escape')
    fr.wait_for_function("() => !document.getElementById('btn-display').hasAttribute('data-mp-anchor') && window.__fits > 0", timeout=5000)
    attendre_barre_stable(fr)
    r = fr.evaluate("() => { const b = document.querySelector('.toolbar'); return [document.getElementById('btn-display').hasAttribute('data-mp-off'), b.scrollWidth <= b.clientWidth, window.__fits > 0]; }")
    assert r == [True, True, True], r
    assert not pg.errs
    ctx.close()
