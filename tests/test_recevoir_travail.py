"""Recevoir un travail d'une autre page (formats/README.md, « Send a work file from another page ») : « #recevoir=bg », trois messages, une origine admise, l'ouverture par le chemin d'« Ouvrir… ».
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : la page ouvrante et la suite sont servies par context.route, sur une ou deux origines, sans Ready Room.
Chaque geste attend un état. Une absence (aucun message, aucune réponse) se lit après un repère envoyé par la suite à la page ouvrante : les messages arrivent dans l'ordre où ils partent."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_ouvrir_sans_perdre import ASK, CLES, ENTREE, PREV, STOCK, TOAST, doc, leur, mien  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = 'https://mirabellebenou.github.io'
ICI = 'https://suite.test'
AUTRE = 'https://autre.test'
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
READY, RECU = 'dcs-mission-plan-ready', 'dcs-mission-plan-received'
# la page ouvrante : elle écoute avant d'ouvrir ; son cadre sert à envoyer depuis une autre fenêtre
PAGE = """<!doctype html><meta charset="utf-8"><title>page</title><iframe id="autre"></iframe>
<script>window.got = []; addEventListener('message', e => got.push({ origin: e.origin, data: e.data }));
function ouvrir(u) { window.w = open(u); }</script>"""
# les écouteurs « message » posés sur la fenêtre de la suite (pas sur ses outils), comptés avant tout script de la page
ECOUTES = """(() => { if (window !== window.top) return; window.__ecoutes = 0; const a = window.addEventListener;
  window.addEventListener = function (t) { if (t === 'message') window.__ecoutes++; return a.apply(this, arguments); }; })()"""
# l'espion : la suite voit à la place de window.opener un relais qui note la cible de chaque postMessage (et e.source rend ce relais)
CIBLES = """(() => { if (window !== window.top) return; const vraie = window.opener; if (!vraie) return; window.__envois = [];
  const relais = { postMessage: (o, origine) => { window.__envois.push([o.type, o.ok === undefined ? null : o.ok, origine]); vraie.postMessage(o, origine); } };
  Object.defineProperty(window, 'opener', { configurable: true, get: () => relais });
  const source = Object.getOwnPropertyDescriptor(MessageEvent.prototype, 'source').get;
  Object.defineProperty(MessageEvent.prototype, 'source', { configurable: true, get() { const s = source.call(this); return s === vraie ? relais : s; } }); })()"""
ETAT = """() => ({ module: activeModule, question: !document.getElementById('mp-ask-modal').hidden, toast: document.getElementById('toast').textContent })"""
OP = "() => (JSON.parse(localStorage.getItem('briefing_state_v2') || '{}').meta || {}).operation || ''"
VOLS = "() => (JSON.parse(localStorage.getItem('flight_set_v1') || '{}').flights || []).map(f => f.name)"


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture(scope='module')
def html():
    return (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8')


@pytest.fixture
def banc(browser, html, tmp_path):
    ctxs, erreurs = [], []

    def contexte(seed=None, lang='fr', espion=False):
        ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, locale=lang + '-' + lang.upper(), accept_downloads=True)
        ctxs.append(ctx)

        def servir(route):
            u = route.request.url
            if u.startswith(('file:', 'data:', 'blob:')):
                route.continue_()
            elif '/mp/' in u:
                route.fulfill(body=html, content_type='text/html; charset=utf-8')
            elif '/page/' in u:
                route.fulfill(body=PAGE, content_type='text/html; charset=utf-8')
            else:
                route.abort()
        ctx.route('**/*', servir)
        d = dict(seed or {}, lang_v1=lang)
        ctx.add_init_script("(() => { try { if (window === window.top && !localStorage.getItem('__seme')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); localStorage.setItem('__seme', '1'); } } catch (e) {} })()" % json.dumps(d))
        ctx.add_init_script(ECOUTES)
        if espion:
            ctx.add_init_script(CIBLES)
        return ctx

    def ouvrir(page=ICI, suite=ICI, adresse='#recevoir=bg', seed=None, lang='fr', requete='', espion=False):
        """La page ouvrante (origine `page` ; None : un fichier du disque) ouvre la suite (origine `suite` ; None : du disque) ; rend (ouvrante, suite)."""
        ctx = contexte(seed, lang, espion)
        p = ctx.new_page()
        if page is None:
            f = tmp_path / 'page.html'
            f.write_text(PAGE, encoding='utf-8')
            p.goto('file://' + str(f))
        else:
            p.goto(page + '/page/')
        url = (SHELL if suite is None else suite + '/mp/') + requete + adresse
        with ctx.expect_page() as info:
            p.evaluate('(u) => ouvrir(u)', url)
        m = info.value
        m.on('pageerror', lambda e: erreurs.append(str(e)[:200]))
        attendre_shell(m, 60000)
        return p, m

    ouvrir.contexte = contexte
    yield ouvrir
    for c in ctxs:
        c.close()
    assert erreurs == [], erreurs


def recus(p, type_):
    return p.evaluate('(t) => got.filter(x => x.data && x.data.type === t)', type_)


def pret(p):
    attendre(p, "got.some(x => x.data && x.data.type === '%s')" % READY, '« prêt » reçu par la page ouvrante', delai=30000)


def envoyer(p, texte, nom='Frappe'):
    """Le message de la page ouvrante ; nom=... : pas de champ « name »."""
    msg = {'type': 'dcs-mission-plan-work', 'text': texte}
    if nom is not ...:
        msg['name'] = nom
    p.evaluate("(m) => w.postMessage(m, '*')", msg)


def reponse(p, n=1):
    attendre(p, "got.filter(x => x.data && x.data.type === '%s').length >= %d" % (RECU, n), '%d réponse(s) « received »' % n, delai=30000)
    r = recus(p, RECU)
    assert len(r) == n, r
    return r[-1]['data']


def repere(p, m):
    """Un message de la suite à la page ouvrante, attendu : tout ce qui est parti avant lui est arrivé."""
    p.evaluate("() => { got = got.filter(x => !x.data || x.data.type !== 'repere'); }")
    m.evaluate("() => window.opener.postMessage({ type: 'repere' }, '*')")
    attendre(p, "got.some(x => x.data && x.data.type === 'repere')", 'le repère de la suite')


def bg_ouvert(m, op='THEIRS'):
    attendre_outil(m, 'bg', delai=60000)
    assert m.evaluate(OP) == op
    # la prise de « Restaurer » finie (reprise au « load » du BG) : une référence prise à ce moment-là dirait « sauvegardé »
    attendre(m, '!!SUITE.restore && !SUITE.restore.pending', 'la prise de « Restaurer » finie', delai=30000)
    attendre(m, "document.getElementById('btn-work-save').title.startsWith(t('sv.n'))", 'le bouton « Sauvegarder » dit : pas encore sauvegardé', lu="document.getElementById('btn-work-save').title")
    assert m.evaluate('suiteSaveState()') == 'n'


def question(m):
    attendre(m, ASK, 'la question « vous avez déjà un travail en cours »', delai=30000)


# ---------- rien en cours ----------
@pytest.mark.parametrize('page,suite', [(ICI, ICI), (PUBLIC, ICI), (PUBLIC, PUBLIC)])
def test_nothing_in_progress_the_work_opens_in_the_briefing_generator(banc, page, suite):
    p, m = banc(page, suite)
    pret(p)
    assert recus(p, READY) == [{'origin': suite, 'data': {'type': READY, 'tool': 'bg'}}]
    assert m.evaluate('location.hash') == '' and m.evaluate('__ecoutes') == 1
    envoyer(p, doc(leur()))
    assert reponse(p) == {'type': RECU, 'ok': True}
    bg_ouvert(m)
    assert m.evaluate(ASK) is False and 'Travail ouvert : Frappe' in m.evaluate(TOAST)
    repere(p, m)
    assert len(recus(p, READY)) == 1


def test_a_second_work_is_ignored(banc):
    p, m = banc()
    pret(p)
    envoyer(p, doc(leur()))
    reponse(p)
    bg_ouvert(m)
    avant = m.evaluate(CLES)
    m.evaluate("() => { window.__vus = 0; window.addEventListener('message', () => { window.__vus++; }); }")
    envoyer(p, doc(mien()))
    attendre(m, 'window.__vus === 1', 'le second message arrivé')
    repere(p, m)
    assert len(recus(p, RECU)) == 1 and m.evaluate(CLES) == avant and m.evaluate(ASK) is False


# ---------- qui est écouté ----------
def rien_ecrit_rien_montre(p, m, texte):
    avant, etat = m.evaluate(STOCK), m.evaluate(ETAT)
    envoyer(p, texte)
    assert reponse(p) == {'type': RECU, 'ok': False, 'reason': 'origin'}
    repere(p, m)
    assert m.evaluate(STOCK) == avant and m.evaluate(ETAT) == etat and etat == {'module': None, 'question': False, 'toast': etat['toast']}
    assert 'Frappe' not in etat['toast'] and m.evaluate(ENTREE) is None


@pytest.mark.parametrize('seed', [None, 'mien'])
@pytest.mark.parametrize('page,suite', [(AUTRE, ICI), (AUTRE, PUBLIC), (ICI, PUBLIC)])
def test_a_foreign_origin_writes_nothing_and_shows_nothing(banc, page, suite, seed):
    p, m = banc(page, suite, seed=mien() if seed else None)
    pret(p)
    rien_ecrit_rien_montre(p, m, doc(leur()))


@pytest.mark.parametrize('suite', [ICI, None])
def test_the_null_origin_is_refused_even_when_the_suite_is_opened_from_disk(banc, suite):
    p, m = banc(None, suite)
    pret(p)
    assert m.evaluate('location.origin') == ('file://' if suite is None else ICI)
    rien_ecrit_rien_montre(p, m, doc(leur()))


def test_a_message_from_another_window_than_the_opener_is_ignored(banc):
    p, m = banc()
    pret(p)
    avant = m.evaluate(STOCK)
    # le cadre de la page envoie un travail valable, puis la page elle-même un travail illisible : la seule réponse est pour elle
    p.evaluate("""(t) => { const c = document.getElementById('autre').contentWindow; c.got = []; c.addEventListener('message', e => c.got.push(e.data));
      const s = c.document.createElement('script'); s.textContent = 'window.envoi = t => parent.w.postMessage({ type: "dcs-mission-plan-work", text: t }, "*")'; c.document.body.appendChild(s); c.envoi(t);
      w.postMessage({ type: 'dcs-mission-plan-work', text: '{' }, '*'); }""", doc(leur()))
    assert reponse(p) == {'type': RECU, 'ok': False, 'reason': 'work'}
    repere(p, m)
    assert p.evaluate("document.getElementById('autre').contentWindow.got") == [] and m.evaluate(STOCK) == avant and m.evaluate(ETAT)['module'] is None


# ---------- un seul travail lisible ----------
@pytest.mark.parametrize('texte,cle', [('{', 'work.err.json'), ('{"a":1}', 'work.err.format'), (None, 'work.err.format'),
                                       (' ' * (10 * 1024 * 1024 + 1), 'recv.err.size'),
                                       ('é' * (5 * 1024 * 1024 + 1), 'recv.err.size')],        # moins de 10 Mi caractères, plus de 10 Mio
                         ids=['pas-du-json', 'autre-format', 'sans-texte', 'trop-long', 'trop-lourd'])
def test_an_unreadable_or_too_large_work_is_answered_said_and_the_suite_listens_on(banc, texte, cle):
    p, m = banc()
    pret(p)
    avant = m.evaluate(CLES)
    envoyer(p, texte)
    assert reponse(p) == {'type': RECU, 'ok': False, 'reason': 'work'}
    attendre(m, "document.getElementById('toast').textContent === t(arg)", 'le message du refus', arg=cle)
    assert m.evaluate(CLES) == avant and m.evaluate(ETAT)['module'] is None
    envoyer(p, doc(leur()))
    assert reponse(p, 2) == {'type': RECU, 'ok': True}
    bg_ouvert(m)


def test_the_new_texts_in_both_languages(banc):
    for lang, attendu in (('fr', ['travail reçu', '⚠ Travail reçu trop gros (10 Mo au plus) : rien n’a changé.']),
                          ('en', ['received work', '⚠ The received work is too large (10 MB at most): nothing has changed.'])):
        p, m = banc(lang=lang)
        assert m.evaluate("[t('recv.name'), t('recv.err.size')]") == attendu


# ---------- un travail en cours ----------
def demande(banc, sauvegarde=False, nom='Frappe'):
    p, m = banc(seed=mien())
    pret(p)
    if sauvegarde:
        m.evaluate('() => suiteRefTake(suiteWorkKeys(), Date.now())')
        assert m.evaluate('suiteSaveState()') == 's'
    avant = m.evaluate(CLES)
    envoyer(p, doc(leur()), nom)
    assert reponse(p) == {'type': RECU, 'ok': True}
    question(m)
    assert m.evaluate(CLES) == avant and m.evaluate('activeModule') is None
    return p, m, avant


@pytest.mark.parametrize('sauvegarde', [False, True])
def test_replace_opens_the_briefing_generator_and_back_returns_the_work(banc, sauvegarde):
    p, m, avant = demande(banc, sauvegarde)
    m.click('#mp-ask-replace')
    bg_ouvert(m)
    attendre(m, '(() => { const i = suitePrevInfo(); return !!i; })()', 'le travail d\'avant gardé')
    m.evaluate('() => goHub()')
    m.click('#btn-work-open')
    attendre(m, PREV, 'la fenêtre « Ouvrir un travail »')
    m.click('#mp-prev-back')
    attendre(m, "(JSON.parse(localStorage.getItem('briefing_state_v2') || '{}').meta || {}).operation === arg", 'le travail d\'avant revenu', arg='MINE')
    assert m.evaluate(VOLS) == ['ALFA', 'BRAVO']
    attendre(m, 'suiteSaveState() === arg', 'l\'indicateur d\'avant', arg='s' if sauvegarde else 'n')


def test_restore_after_replace_returns_the_work(banc):
    p, m, avant = demande(banc)
    m.click('#mp-ask-replace')
    bg_ouvert(m)
    m.click('#toast .toast-action')
    attendre(m, "(JSON.parse(localStorage.getItem('briefing_state_v2') || '{}').meta || {}).operation === arg", '« Restaurer » a rendu le travail', arg='MINE')
    assert m.evaluate(VOLS) == ['ALFA', 'BRAVO']


def test_add_keeps_the_home_screen_and_the_briefing(banc):
    p, m, avant = demande(banc)
    m.click('#mp-ask-add')
    attendre(m, "(JSON.parse(localStorage.getItem('flight_set_v1')).flights || []).length === 5", 'les trois vols ajoutés')
    assert m.evaluate(ASK) is False and m.evaluate('activeModule') is None
    assert m.evaluate(CLES)['briefing_state_v2'] == avant['briefing_state_v2']


def test_cancel_changes_nothing(banc):
    p, m, avant = demande(banc)
    m.click('#mp-ask-cancel')
    attendre(m, "document.getElementById('mp-ask-modal').hidden", 'la question fermée')
    assert m.evaluate(CLES) == avant and m.evaluate('activeModule') is None and m.evaluate(ENTREE) is None


# ---------- le nom ----------
@pytest.mark.parametrize('nom,montre', [(..., 'travail reçu'), (12, 'travail reçu'), ('  \n ', 'travail reçu'),
                                        ('<img src=x onerror="window.__html=1">', '<img src=x onerror="window.__html=1">'),
                                        ("  Pont \n\t $& $' {1}  ", "Pont $& $' {1}"), ('x' * 79 + '\U0001F6E9' + 'yz', 'x' * 79 + '\U0001F6E9')])
def test_the_name_is_cleaned_cut_and_shown_as_text(banc, nom, montre):
    p, m, avant = demande(banc, nom=nom)
    assert montre in m.evaluate("document.getElementById('mp-ask-has').textContent")
    assert m.evaluate("document.querySelectorAll('#mp-ask-modal img').length") == 0
    m.click('#mp-ask-replace')
    attendre(m, "document.getElementById('toast').textContent.includes(arg)", 'le toast avec le nom', arg='Travail ouvert : ' + montre)
    assert m.evaluate("document.querySelectorAll('#toast img').length") == 0 and m.evaluate('window.__html') is None


# ---------- l'adresse ----------
@pytest.mark.parametrize('adresse,requete', [('', ''), ('#recevoir=fc', ''), ('#recevoir=', ''), ('#recevoir=bg&x', ''),
                                             ('#recevoir=bg', '?partage=x'), ('#recevoir=bg', '?event=x&occ=y')])
def test_without_the_exact_address_no_listener_and_no_message(banc, adresse, requete):
    p, m = banc(adresse=adresse, requete=requete)
    repere(p, m)
    assert m.evaluate('__ecoutes') == 0 and p.evaluate('got.map(x => x.data.type)') == ['repere']
    assert m.evaluate('location.hash') == ''


def test_without_an_opener_no_listener(banc):
    ctx = banc.contexte()
    m = ctx.new_page()
    m.goto(ICI + '/mp/#recevoir=bg')
    attendre_shell(m, 60000)
    assert m.evaluate('window.opener') is None and m.evaluate('__ecoutes') == 0
    assert m.evaluate('[location.hash, activeModule]') == ['', None]


def test_a_reload_waits_for_nothing(banc):
    p, m = banc()
    pret(p)
    m.reload()
    attendre_shell(m, 60000)
    repere(p, m)
    assert m.evaluate('__ecoutes') == 0 and len(recus(p, READY)) == 1


# ---------- la cible de chaque message de la suite ----------
@pytest.mark.parametrize('page', [ICI, PUBLIC])
def test_only_ready_and_the_origin_refusal_are_sent_to_any_origin(banc, page):
    p, m = banc(page, ICI, espion=True)
    pret(p)
    envoyer(p, '{')
    reponse(p)
    envoyer(p, doc(leur()))
    assert reponse(p, 2) == {'type': RECU, 'ok': True}
    assert m.evaluate('__envois') == [[READY, None, '*'], [RECU, False, page], [RECU, True, page]]


@pytest.mark.parametrize('page', [AUTRE, None])
def test_the_origin_refusal_is_sent_to_any_origin(banc, page):
    p, m = banc(page, ICI, espion=True)
    pret(p)
    envoyer(p, doc(leur()))
    assert reponse(p)['reason'] == 'origin'
    assert m.evaluate('__envois') == [[READY, None, '*'], [RECU, False, '*']]


# ---------- les fenêtres ouvertes à l'arrivée ----------
def test_an_open_save_window_is_closed_by_a_received_work(banc):
    p, m = banc(seed=mien())
    pret(p)
    m.click('#btn-work-save')
    attendre(m, "!document.getElementById('mp-work-modal').hidden", 'la fenêtre du nom')
    envoyer(p, doc(leur()))
    reponse(p)
    question(m)
    assert m.evaluate("document.getElementById('mp-work-modal').hidden") is True


def test_an_open_clear_question_is_cancelled_by_a_received_work(banc):
    p, m = banc(seed=mien())
    pret(p)
    avant = m.evaluate(CLES)
    m.click('#btn-work-clear')
    attendre(m, "!document.getElementById('ui-confirm').hidden && !!SUITE.cf", 'la question de « Tout effacer »')
    envoyer(p, doc(leur()))
    reponse(p)
    question(m)
    assert m.evaluate("[document.getElementById('ui-confirm').hidden, SUITE.cf]") == [True, None] and m.evaluate(CLES) == avant


def test_an_unreadable_work_leaves_the_open_window(banc):
    p, m = banc(seed=mien())
    pret(p)
    m.click('#btn-work-save')
    attendre(m, "!document.getElementById('mp-work-modal').hidden", 'la fenêtre du nom')
    envoyer(p, '{')
    reponse(p)
    assert m.evaluate("document.getElementById('mp-work-modal').hidden") is False


# ---------- des bibliothèques seules ----------
@pytest.mark.parametrize('seed', [None, 'mien'])
def test_a_file_with_only_libraries_is_refused_nothing_is_merged_and_the_suite_listens_on(banc, seed):
    libs = {'bg_templates_v1': '{"templates":[{"name":"T","data":{}}]}', 'fc_presets_v1': '{"presets":[{"name":"P"}]}'}
    p, m = banc(seed=mien() if seed else None)
    pret(p)
    avant = m.evaluate(STOCK)
    envoyer(p, doc(libs))
    assert reponse(p) == {'type': RECU, 'ok': False, 'reason': 'work'}
    attendre(m, "document.getElementById('toast').textContent === t('work.err.empty')", 'le message du refus')
    assert m.evaluate(STOCK) == avant and m.evaluate(ETAT)['module'] is None and m.evaluate(ASK) is False
    envoyer(p, doc(leur()))
    assert reponse(p, 2) == {'type': RECU, 'ok': True}
