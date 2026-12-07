"""L'indicateur de sauvegarde : le point de « Sauvegarder » et le tampon de l'accueil, le point dans les outils qui sauvegardent le travail.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py).
C3 le cycle (vide, n, s, u, rechargement), C4 l'ouverture d'un fichier, C5 les outils, C6 le tampon ne couvre rien, C7 l'anglais et le jour d'avant.
MP_SAVE_RECTS=<fichier> : le tableau des rectangles de C6 y est écrit."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_stockage  # noqa: E402
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402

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
STAMP = '#mp-savestamp'
MOIS = {'fr': 'janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.'.split(), 'en': 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()}
# le texte du tampon : { st, ligne 1, ligne 2 ou None, caché, rect du tampon, rect du point de « Sauvegarder » }
LIRE = """() => { const s = document.getElementById('mp-savestamp'), d = document.querySelector('#btn-work-save .mp-dirty-dot'), r = e => { const b = e.getBoundingClientRect(); return [b.width, b.height]; };
  return { st: s.dataset.st || '', hidden: s.hidden, w: r(s), l1: s.querySelector('span') ? s.querySelector('span').textContent : null, l2: s.querySelector('small') ? s.querySelector('small').textContent : null,
           dot: d ? r(d) : null, dh: d ? d.hidden : null, tip: document.getElementById('btn-work-save').title, aria: document.getElementById('btn-work-save').getAttribute('aria-label') }; }"""
DOT_OUTIL = "() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'), d = b && b.querySelector('.mp-dirty-dot'); if (!d) return null; const r = d.getBoundingClientRect(); return { w: r.width, h: r.height, tip: b.title, aria: b.getAttribute('aria-label') }; }"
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
    """Le tampon de l'accueil est à l'état st (data-st), ou caché pour « vide » ; rend la lecture."""
    if st == 'vide':
        attendre(pg, "document.getElementById('mp-savestamp').hidden", 'le tampon caché', lu="document.getElementById('mp-savestamp').outerHTML", delai=delai, polling=100)
    else:
        attendre(pg, "!document.getElementById('mp-savestamp').hidden && document.getElementById('mp-savestamp').dataset.st === arg", "le tampon à l'état " + st,
                 lu="document.getElementById('mp-savestamp').outerHTML", arg=st, delai=delai, polling=100)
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
    # stockage vierge : « vide », ni point ni tampon
    lu = stamp_state(pg, 'vide')
    assert lu['hidden'] and lu['dot'] == [0, 0] and lu['dh'] is True and lu['tip'] == lu['aria'] == 'Sauvegarder tout le travail de Mission Plan (JSON)'
    assert not any(k.startswith('mp_work') for k in pg.evaluate('() => Object.keys(localStorage)'))
    # l'Exemple « fl » : jamais sauvegardé
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'n')
    assert (lu['l1'], lu['l2']) == ('Jamais sauvegardé', None) and lu['w'][0] > 0 and lu['dot'][0] > 0
    assert lu['tip'].startswith('Jamais sauvegardé — ') and lu['aria'] == lu['tip']
    fr = open_dg(pg)
    stamp_state(pg, 'n')
    # Sauvegarder : « Sauvegardé / à HH h MM », le point caché ; la référence ne part pas dans le fichier
    texte = save_work(pg)
    assert REF_KEY not in json.loads(texte)['keys']
    lu = stamp_state(pg, 's')
    assert lu['l1'] == 'Sauvegardé' and re.fullmatch(r'à \d{1,2} h \d\d', lu['l2']) and lu['dh'] is True
    assert lu['tip'].startswith('Sauvegardé ' + lu['l2'] + ' — ')
    assert fr.evaluate(DOT_OUTIL)['w'] == 0
    ref = json.loads(pg.evaluate("(k) => localStorage.getItem(k)", REF_KEY))
    assert set(ref) == {'sig', 'at', 'dirtyAt'} and re.fullmatch(r'[0-9a-f]{8}:\d+', ref['sig']) and ref['dirtyAt'] is None
    # une saisie au DG : « Non sauvegardé / depuis HH h MM », le point au shell et au DG
    editor_type(fr, 'meta.operation', 'ZZ')
    lu = stamp_state(pg, 'u')
    assert lu['l1'] == 'Non sauvegardé' and re.fullmatch(r'depuis \d{1,2} h \d\d', lu['l2']) and lu['dh'] is False
    d = fr.evaluate(DOT_OUTIL)
    assert d['w'] > 0 and d['h'] > 0 and d['tip'].startswith('Non sauvegardé ' + lu['l2'] + ' — ') and d['aria'] == d['tip']
    depuis = lu['l2']
    pg.evaluate('() => goHub()')                         # l'accueil se montre : le point de « Sauvegarder » a un rectangle
    pg.wait_for_function("() => document.querySelector('#btn-work-save .mp-dirty-dot').getBoundingClientRect().width > 0", timeout=15000)
    assert pg.evaluate(LIRE)['w'][0] > 0
    # le rechargement : toujours « non sauvegardé », la même heure
    banc_stockage.reopen(pg, lambda p: attendre_shell(p, 60000), outil='hub')
    pg.add_style_tag(content=CSS_TOAST)
    lu = stamp_state(pg, 'u')
    assert lu['l2'] == depuis
    pg.evaluate("() => openModule('dg')")                # C4 : l'outil ouvert, il se rouvre à l'ouverture du fichier
    attendre_outil(pg, 'dg', delai=60000)
    # C4 : le fichier sauvegardé rouvert : « sauvegardé » une fois les outils calmes ; Restaurer : « non sauvegardé »
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    lu = stamp_state(pg, 's', delai=30000)
    assert lu['l1'] == 'Sauvegardé'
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
    """C5 : en « u », le point visible sur « Sauvegarder » de BG, RS, RP, FC et sur l'export JSON du DG, absent de HQ ; l'infobulle commence par la phrase ; en « s », aucun point."""
    seed = {REF_KEY: json.dumps({'sig': '00000000:0', 'at': 1, 'dirtyAt': None})}
    pg = shell(browser, w, h, seed=seed, touch=touch)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'u')
    phrase = lu['l1'] + ' ' + lu['l2']
    pas = {}
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc', 'hq'):
        pg.evaluate("(t) => MP_OPEN_MODULE(t)", tid)
        fr = attendre_outil(pg, tid, delai=60000)
        if tid == 'hq':
            attendre(fr, "!!document.getElementById('btn-save')", 'le bouton Sauvegarder de HQ', delai=30000)
            assert fr.evaluate("() => !document.getElementById('btn-save').querySelector('.mp-dirty-dot') && !(document.getElementById('btn-save').title || '').startsWith('Non sauvegardé')")
            continue
        attendre(fr, "(() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'); return !!b && !!b.querySelector('.mp-dirty-dot') && !b.querySelector('.mp-dirty-dot').hidden; })()",
                 'le point de ' + tid, lu="document.documentElement.outerHTML.length", delai=30000, polling=100)
        d = fr.evaluate(DOT_OUTIL)
        pas[tid] = d
        assert d['w'] > 0 and d['h'] > 0, (tid, d)
        assert d['tip'].startswith(phrase[:14]) and d['aria'] == d['tip'], (tid, d)
        # l'infobulle n'est jamais préfixée deux fois
        assert d['tip'].count('Non sauvegardé') == 1
    # « s » : la référence devient la signature courante, plus aucun point
    pg.evaluate("(k) => { const o = JSON.parse(localStorage.getItem(k)); o.sig = suiteSig(suiteWorkKeys()); localStorage.setItem(k, JSON.stringify(o)); suiteSaveRecalc(); }", REF_KEY)
    stamp_state(pg, 's')
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc'):
        fr = pg.query_selector('#iframe-' + tid).content_frame()
        attendre(fr, "(() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'); const d = b.querySelector('.mp-dirty-dot'); return !!d && d.hidden; })()", 'le point de %s caché' % tid, lu="1", delai=15000, polling=100)
        d = fr.evaluate(DOT_OUTIL)
        assert d['w'] == 0 and d['tip'].startswith('Sauvegardé '), (tid, d)
    assert pg.errs == []


RECTS_JS = """() => { const q = s => Array.from(document.querySelectorAll(s)), out = {};
  const add = (n, els) => { out[n] = els.map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.left * 10) / 10, Math.round(r.top * 10) / 10, Math.round(r.right * 10) / 10, Math.round(r.bottom * 10) / 10]; }).filter(r => r[2] - r[0] > 0 && r[3] - r[1] > 0); };
  add('stamp', q('#mp-savestamp')); add('bigstamp', q('#bigstamp')); add('tab', q('.wall-head .tab')); add('crest', q('#mp-crest')); add('pin', q('.props .pin')); add('clip', q('.props .clip')); add('mp-tab', q('.mp-tab'));
  return out; }"""


def test_tampon_ne_couvre_rien(browser):
    """C6 : à chaque largeur, le tampon (état « u ») ne recouvre ni #bigstamp, ni les onglets du mur, ni l'écusson, ni les punaises, ni le trombone, ni les .mp-tab."""
    seed = {REF_KEY: json.dumps({'sig': '00000000:0', 'at': 1, 'dirtyAt': None})}
    table, couvre = {}, []
    for w in (1280, 1100, 1099, 1000, 999, 820, 761, 760, 390, 360):
        touch = w < 700
        pg = shell(browser, w, 900, seed=seed, touch=touch)
        exemple(pg, 'fl')
        stamp_state(pg, 'u')
        pg.evaluate("() => document.fonts.ready")
        pg.wait_for_function("() => { const a = document.getElementById('mp-savestamp').getBoundingClientRect(); return a.width > 0 && document.fonts.status === 'loaded'; }")
        rects = pg.evaluate(RECTS_JS)
        table[w] = rects
        assert len(rects['stamp']) == 1, (w, rects)
        s = rects['stamp'][0]
        for name in ('bigstamp', 'tab', 'crest', 'pin', 'clip', 'mp-tab'):
            for r in rects[name]:
                ix = min(s[2], r[2]) - max(s[0], r[0])
                iy = min(s[3], r[3]) - max(s[1], r[1])
                if ix > 0 and iy > 0:
                    couvre.append('à %d px le tampon %s recouvre %s %s' % (w, s, name, r))
        # le tampon reste dans la page
        if not (s[0] >= 0 and s[2] <= w):
            couvre.append('à %d px le tampon %s sort de la page' % (w, s))
        pg.context.close()
    out = os.environ.get('MP_SAVE_RECTS')
    if out:
        Path(out).write_text(json.dumps(table, indent=1), encoding='utf-8')
    assert not couvre, '\n'.join(couvre)


def test_anglais_et_jour_d_avant(browser):
    """C7 : « Never saved » ; « Saved » / « at HH:MM » ; « Unsaved » / « since HH:MM » ; un dirtyAt d'hier : « since Mon j, HH:MM » ; la langue recompose le tampon (fr : « depuis le j mois, HH h MM »)."""
    pg = shell(browser, 1280, 800, lang='en')
    exemple(pg, 'fl')
    lu = stamp_state(pg, 'n')
    assert (lu['l1'], lu['l2']) == ('Never saved', None) and lu['tip'].startswith('Never saved — ')
    save_work(pg)
    lu = stamp_state(pg, 's')
    assert lu['l1'] == 'Saved' and re.fullmatch(r'at \d\d:\d\d', lu['l2']) and lu['tip'].startswith('Saved ' + lu['l2'] + ' — ')
    pg.evaluate("() => { const o = JSON.parse(localStorage.getItem('datacard_state_v1')); o.__t = 1; localStorage.setItem('datacard_state_v1', JSON.stringify(o)); }")
    lu = stamp_state(pg, 'u')
    assert lu['l1'] == 'Unsaved' and re.fullmatch(r'since \d\d:\d\d', lu['l2']) and lu['tip'].startswith('Unsaved ' + lu['l2'] + ' — ')
    # un dirtyAt d'hier
    hier = pg.evaluate("""(k) => { const o = JSON.parse(localStorage.getItem(k)); const d = new Date(Date.now() - 86400000); o.dirtyAt = d.getTime(); localStorage.setItem(k, JSON.stringify(o)); suiteSaveRecalc();
        return [d.getMonth(), d.getDate(), d.getHours(), d.getMinutes()]; }""", REF_KEY)
    mo, j, hh, mm = hier
    lu = pg.evaluate(LIRE)
    assert lu['l1'] == 'Unsaved' and lu['l2'] == 'since %s %d, %02d:%02d' % (MOIS['en'][mo], j, hh, mm), lu
    # la langue recompose
    pg.evaluate("() => { setLang('fr'); }")
    lu = pg.evaluate(LIRE)
    assert lu['l1'] == 'Non sauvegardé' and lu['l2'] == 'depuis le %d %s, %d h %02d' % (j, MOIS['fr'][mo], hh, mm), lu
    assert lu['tip'].startswith('Non sauvegardé depuis le ') and lu['aria'] == lu['tip']
    assert pg.errs == []
