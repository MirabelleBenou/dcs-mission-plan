"""L'indicateur de sauvegarde, en mots : la phrase sous le nom de « Sauvegarder » de l'accueil et des outils qui sauvegardent le travail (et sur une ligne sous la barre quand le bouton n'a plus son nom).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py).
C3 le cycle (vide, n, s, u, rechargement), C4 l'ouverture d'un fichier, C5 les outils, C6 la ligne de l'accueil, C7 l'anglais et le jour d'avant."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_stockage  # noqa: E402
from banc_attente import attendre, attendre_accueil_stable, attendre_outil, attendre_shell, exemple  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
REF_KEY = 'mp_work_saved_v1'
MOIS = {'fr': 'janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.'.split(), 'en': 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()}
# la phrase de l'accueil : { st, mot, caché, rect du mot, ligne sous la barre (texte, cachée), infobulle, nom accessible, restes du point et du tampon }
LIRE = """() => { const b = document.getElementById('btn-work-save'), w = b.querySelector('.mp-sv-word'), l = document.getElementById('mp-sv-hub'), r = e => { const x = e.getBoundingClientRect(); return [x.width, x.height]; };
  return { st: w ? (w.dataset.st || '') : '', word: w ? w.textContent : null, hidden: w ? w.hidden : true, w: w ? r(w) : [0, 0], line: l ? l.textContent : null, lineHidden: l ? l.hidden : null,
           tip: b.title, aria: b.getAttribute('aria-label'), dots: document.querySelectorAll('.mp-dirty-dot').length, stamp: !!document.getElementById('mp-savestamp') }; }"""
# le mot d'un outil sous « Sauvegarder » (BG, RS, RP, FC) ou « Sauvegarder » du DG (#btn-json-export)
MOT_OUTIL = "() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'), w = b && b.querySelector('.mp-sv-word'); if (!w) return null; const r = w.getBoundingClientRect(), l = document.querySelector('.mp-sv-line'); return { word: w.textContent, st: w.dataset.st, hidden: w.hidden, w: r.width, h: r.height, tip: b.title, aria: b.getAttribute('aria-label'), dots: document.querySelectorAll('.mp-dirty-dot').length, line: l ? l.textContent : null, lineHidden: l ? l.hidden : null }; }"
CSS_TOAST = '.toast, #toast, [class*="toast"] { display: none !important; }'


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
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def shell(br, w, h, lang='fr', seed=None, touch=False):
    """Le shell, sans exemple ; seed : { clé: texte } posées avant le chargement (une seule fois par onglet)."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True, **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    if seed:
        ctx.add_init_script("(() => { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } })()" % json.dumps(seed))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    pg.add_style_tag(content=CSS_TOAST)
    return pg


def stamp_state(pg, st, delai=15000):
    """La phrase de l'accueil est à l'état st (data-st du mot), ou absente pour « vide » ; rend la lecture."""
    if st == 'vide':
        attendre(pg, "(() => { const w = document.querySelector('#btn-work-save .mp-sv-word'); return !w || w.hidden; })()", 'le mot caché', lu="document.getElementById('btn-work-save').outerHTML", delai=delai, polling=100)
    else:
        attendre(pg, "(() => { const w = document.querySelector('#btn-work-save .mp-sv-word'); return !!w && !w.hidden && w.dataset.st === arg && w.textContent !== ''; })()", "le mot à l'état " + st,
                 lu="document.getElementById('btn-work-save').outerHTML", arg=st, delai=delai, polling=100)
    return pg.evaluate(LIRE)


def save_work(pg):
    """Sauvegarder : la fenêtre du nom, OK ; rend le texte du fichier téléchargé."""
    pg.evaluate('() => window.MP_WORK_SAVE()')
    with pg.expect_download(timeout=30000) as dl:
        pg.click('#mp-work-go')
    return Path(dl.value.path()).read_text(encoding='utf-8')


def editor_type(fr, path, value):
    fr.evaluate("(p) => { const d = document.querySelector('#editor [data-path=\"' + p + '\"]').closest('details'); if (d && !d.open) d.open = true; }", path)
    f = fr.locator('#editor [data-path="%s"]' % path)
    f.scroll_into_view_if_needed()
    f.fill(value)
    f.press('Tab')
    attendre(fr, "getPath(curCard(), arg[0]) === arg[1]", '%s = %r' % (path, value), lu="getPath(curCard(), arg[0])", arg=[path, value], delai=15000)


def open_dg(pg):
    pg.evaluate("() => MP_OPEN_MODULE('dg')")
    fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout", "l'aperçu mesuré", delai=30000)
    fr.add_style_tag(content=CSS_TOAST)
    return fr


def test_cycle_et_ouverture(browser):
    """C3 puis C4 : vide, n, s, u, rechargement ; le fichier rouvert, Restaurer, un Exemple."""
    pg = shell(browser, 1280, 800)
    # stockage vierge : « vide », ni mot ni ligne, ni point ni tampon nulle part
    lu = stamp_state(pg, 'vide')
    assert lu['hidden'] and lu['w'] == [0, 0] and lu['lineHidden'] is True and lu['tip'] == lu['aria'] == 'Sauvegarder tout le travail de Mission Plan (JSON)'
    assert lu['dots'] == 0 and lu['stamp'] is False
    assert not any(k.startswith('mp_work') for k in pg.evaluate('() => Object.keys(localStorage)'))
    # l'Exemple « fl » : jamais sauvegardé
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'n')
    assert lu['word'] == 'Jamais sauvegardé' and lu['w'][0] > 0 and lu['w'][1] > 0 and lu['line'] == 'Jamais sauvegardé' and lu['lineHidden'] is True      # la ligne : à 1 280 px le bouton a son nom
    assert lu['tip'].startswith('Jamais sauvegardé — ') and lu['aria'] == lu['tip']
    fr = open_dg(pg)
    stamp_state(pg, 'n')
    # Sauvegarder : « Sauvegardé à HH h MM » ; la référence ne part pas dans le fichier
    texte = save_work(pg)
    assert REF_KEY not in json.loads(texte)['keys']
    lu = stamp_state(pg, 's')
    assert re.fullmatch(r'Sauvegardé à \d{1,2} h \d\d', lu['word'])      # l'accueil est caché derrière le DG : pas de rectangle
    assert lu['tip'].startswith(lu['word'] + ' — ')
    d = fr.evaluate(MOT_OUTIL)
    assert d['word'] == lu['word'] and d['st'] == 's' and d['w'] > 0 and d['dots'] == 0
    ref = json.loads(pg.evaluate("(k) => localStorage.getItem(k)", REF_KEY))
    assert set(ref) == {'sig', 'at', 'dirtyAt'} and re.fullmatch(r'[0-9a-f]{8}:\d+', ref['sig']) and ref['dirtyAt'] is None
    # une saisie au DG : « Non sauvegardé depuis HH h MM », à l'accueil et au DG
    editor_type(fr, 'meta.operation', 'ZZ')
    lu = stamp_state(pg, 'u')
    assert re.fullmatch(r'Non sauvegardé depuis \d{1,2} h \d\d', lu['word'])
    d = fr.evaluate(MOT_OUTIL)
    assert d['word'] == lu['word'] and d['st'] == 'u' and d['w'] > 0 and d['h'] > 0 and d['tip'].startswith(lu['word'] + ' — ') and d['aria'] == d['tip'] and d['dots'] == 0
    depuis = lu['word']
    pg.evaluate('() => goHub()')                         # l'accueil se montre : le mot de « Sauvegarder » a un rectangle
    pg.wait_for_function("() => document.querySelector('#btn-work-save .mp-sv-word').getBoundingClientRect().width > 0", timeout=15000)
    assert pg.evaluate(LIRE)['w'][0] > 0
    # le rechargement : toujours « non sauvegardé », la même heure
    banc_stockage.reopen(pg, lambda p: attendre_shell(p, 60000), outil='hub')
    pg.add_style_tag(content=CSS_TOAST)
    lu = stamp_state(pg, 'u')
    assert lu['word'] == depuis
    pg.evaluate("() => openModule('dg')")                # C4 : l'outil ouvert, il se rouvre à l'ouverture du fichier
    attendre_outil(pg, 'dg', delai=60000)
    # C4 : le fichier sauvegardé rouvert : « sauvegardé » une fois les outils calmes ; Restaurer : « non sauvegardé »
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    lu = stamp_state(pg, 's', delai=30000)
    assert lu['word'].startswith('Sauvegardé à ')
    pg.evaluate("() => document.querySelector('.toast-action').click()")
    stamp_state(pg, 'u', delai=30000)
    # rouvert de nouveau, puis un Exemple chargé : « non sauvegardé »
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    stamp_state(pg, 's', delai=30000)
    exemple(pg, 'mc')                                    # un Exemple que le fichier ne porte pas
    stamp_state(pg, 'u', delai=30000)
    assert pg.errs == []


def test_effacer_et_restaurer_ne_touchent_pas_la_reference(browser):
    """La référence n'est ni dans SUITE_KEYS ni dans SUITE_SETTINGS : le texte du fichier ne la porte pas."""
    pg = shell(browser, 1280, 800)
    lu = pg.evaluate("() => ({ keys: SUITE_KEYS.indexOf('%s'), set: SUITE_SETTINGS.indexOf('%s'), sig: suiteSig({}), sig2: suiteSig({ a: 'é' }) })" % (REF_KEY, REF_KEY))
    assert lu['keys'] == -1 and lu['set'] == -1
    assert re.fullmatch(r'[0-9a-f]{8}:2', lu['sig']) and re.fullmatch(r'[0-9a-f]{8}:\d+', lu['sig2'])
    exemple(pg, 'fl')
    stamp_state(pg, 'n')
    assert REF_KEY not in json.loads(pg.evaluate('() => suiteWorkText()'))['keys']


@pytest.mark.parametrize('w,h,touch', [(1280, 800, False), (390, 844, True)])
def test_outils(browser, w, h, touch):
    """C5 : en « u », la phrase sous le nom de « Sauvegarder » de BG, RS, RP, FC et de l'export JSON du DG (à 1 280 px), ou sur une ligne sous la barre (à 390 px) ; absente de HQ ;
    l'infobulle commence par la phrase ; en « s », « Sauvegardé à… » ; jamais de point."""
    seed = {REF_KEY: json.dumps({'sig': '00000000:0', 'at': 1, 'dirtyAt': None})}
    pg = shell(browser, w, h, seed=seed, touch=touch)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'u')
    phrase = lu['word']
    assert phrase.startswith('Non sauvegardé depuis ')

    def lire(fr, tid, st, phrase):
        attendre(fr, "(() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'), w = b && b.querySelector('.mp-sv-word'); return !!w && w.dataset.st === arg && w.textContent !== ''; })()",
                 'la phrase de ' + tid, lu="document.documentElement.outerHTML.length", arg=st, delai=30000, polling=100)
        d = fr.evaluate(MOT_OUTIL)
        assert d['word'] == phrase and d['dots'] == 0, (tid, d)
        assert d['tip'].startswith(phrase + ' — ') and d['aria'] == d['tip'], (tid, d)
        assert d['tip'].count('Non sauvegardé') == (1 if st == 'u' else 0)      # l'infobulle n'est jamais préfixée deux fois
        if touch:                                                                # sans le nom du bouton : la ligne sous la barre, pas le mot
            assert d['w'] == 0 and d['line'] == phrase and d['lineHidden'] is False, (tid, d)
        else:
            assert d['w'] > 0 and d['h'] > 0 and d['lineHidden'] is True, (tid, d)
        return d
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc', 'hq'):
        pg.evaluate("(t) => MP_OPEN_MODULE(t)", tid)
        fr = attendre_outil(pg, tid, delai=60000)
        if tid == 'hq':
            attendre(fr, "!!document.getElementById('btn-save')", 'le bouton Sauvegarder de HQ', delai=30000)
            assert fr.evaluate("() => !document.getElementById('btn-save').querySelector('.mp-sv-word') && !document.querySelector('.mp-sv-line') && !(document.getElementById('btn-save').title || '').startsWith('Non sauvegardé')")
            continue
        lire(fr, tid, 'u', phrase)
    # « s » : la référence devient la signature courante : « Sauvegardé à… »
    pg.evaluate("(k) => { const o = JSON.parse(localStorage.getItem(k)); o.sig = suiteSig(suiteWorkKeys()); localStorage.setItem(k, JSON.stringify(o)); suiteSaveRecalc(); }", REF_KEY)
    lu = stamp_state(pg, 's')
    assert lu['word'].startswith('Sauvegardé ')      # la référence date de 1 ms : « Sauvegardé le 1 janv., 0 h 00 »
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc'):
        pg.evaluate("(t) => MP_OPEN_MODULE(t)", tid)                 # un outil caché n'a pas de boîte : on l'affiche pour mesurer
        lire(attendre_outil(pg, tid, delai=60000), tid, 's', lu['word'])
    assert pg.errs == []


@pytest.mark.parametrize('w', [1280, 1100, 1000, 761, 760, 390])
def test_la_ligne_de_l_accueil(browser, w):
    """C6 : à l'accueil, la phrase est sous le nom de « Sauvegarder » tant que le bouton a son nom ; sinon (étape 5 de la barre, ou 760 px et moins) sur une ligne de 26 px sous la barre, dans le flux : elle ne couvre rien."""
    seed = {REF_KEY: json.dumps({'sig': '00000000:0', 'at': 1, 'dirtyAt': None})}
    pg = shell(browser, w, 900, seed=seed, touch=w < 700)
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'u')
    pg.evaluate("() => document.fonts.ready")
    pg.wait_for_function("() => document.fonts.status === 'loaded'")
    attendre_accueil_stable(pg)                                                  # la barre de l'accueil a fini de se placer (réduction, ligne de l'indicateur) avant qu'on la mesure
    r = pg.evaluate("""() => { const bar = document.querySelector('.rail .ctrl'), l = document.getElementById('mp-sv-hub'), wall = document.getElementById('dir-wall'), w = document.querySelector('#btn-work-save .mp-sv-word'), lab = document.querySelector('#btn-work-save [data-i18n="work.save.btn"]');
      const b = e => e.getBoundingClientRect();
      return { st5: bar.classList.contains('tb-st5'), lineHidden: l.hidden, line: [b(l).top, b(l).bottom, b(l).width], rail: b(document.querySelector('.rail')).bottom, wall: b(wall).top, word: b(w).width, label: b(lab).width, text: l.textContent }; }""")
    narrow = r['st5'] or w <= 760
    assert r['lineHidden'] is (not narrow), (w, r)
    if narrow:
        assert r['word'] == 0 and r['text'] == lu['word'] and abs(r['line'][1] - r['line'][0] - 26) < 0.5 and r['line'][0] >= r['rail'] - 0.5 and r['wall'] >= r['line'][1] - 0.5, (w, r)
    else:
        assert r['word'] > 0 and r['label'] > 0, (w, r)
    assert pg.errs == []


def test_anglais_et_jour_d_avant(browser):
    """C7 : « Never saved » ; « Saved at HH:MM » ; « Unsaved since HH:MM » ; un dirtyAt d'hier : « Unsaved since Mon j, HH:MM » ; la langue recompose la phrase (fr : « Non sauvegardé depuis le j mois, HH h MM »)."""
    pg = shell(browser, 1280, 800, lang='en')
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'n')
    assert lu['word'] == 'Never saved' and lu['tip'].startswith('Never saved — ')
    save_work(pg)
    lu = stamp_state(pg, 's')
    assert re.fullmatch(r'Saved at \d\d:\d\d', lu['word']) and lu['tip'].startswith(lu['word'] + ' — ')
    pg.evaluate("() => { const o = JSON.parse(localStorage.getItem('datacard_state_v1')); o.__t = 1; localStorage.setItem('datacard_state_v1', JSON.stringify(o)); }")
    lu = stamp_state(pg, 'u')
    assert re.fullmatch(r'Unsaved since \d\d:\d\d', lu['word']) and lu['tip'].startswith(lu['word'] + ' — ')
    # un dirtyAt d'hier
    hier = pg.evaluate("""(k) => { const o = JSON.parse(localStorage.getItem(k)); const d = new Date(Date.now() - 86400000); o.dirtyAt = d.getTime(); localStorage.setItem(k, JSON.stringify(o)); suiteSaveRecalc();
        return [d.getMonth(), d.getDate(), d.getHours(), d.getMinutes()]; }""", REF_KEY)
    mo, j, hh, mm = hier
    lu = pg.evaluate(LIRE)
    assert lu['word'] == 'Unsaved since %s %d, %02d:%02d' % (MOIS['en'][mo], j, hh, mm), lu
    # la langue recompose
    pg.evaluate("() => { setLang('fr'); }")
    lu = pg.evaluate(LIRE)
    assert lu['word'] == 'Non sauvegardé depuis le %d %s, %d h %02d' % (j, MOIS['fr'][mo], hh, mm), lu
    assert lu['tip'].startswith('Non sauvegardé depuis le ') and lu['aria'] == lu['tip']
    assert pg.errs == []
