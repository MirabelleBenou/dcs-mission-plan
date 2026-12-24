"""Le lot de release v2.2 : des règles, pas des faits du lot. Les captures du README, le doigt (la marque de la barre et le Sommaire du manuel), le nom accessible
de la plaque 0 en anglais, la règle du carburant en kg (la borne affichée est celle qui est permise) et le crédit des menaces de l'accueil.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucune requête externe) ; les contrôles passent par le DOM, jamais par une capture."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_lecture_stable, attendre_outil, attendre_shell, exemple
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
TOOLS = ['bg', 'dg', 'rp', 'fc', 'rs', 'hq', 'fm']          # les six cartes de l'accueil, et le manuel (le bouton du rail)

# La hauteur de la rangée du sommaire du manuel à la souris, mesurée sur la base (MP-V2.1.0+56) : inchangée. La largeur de la marque .tb-switch ne se fige plus : elle se lit de la règle (voir le test).
BASE_MOUSE_FMNAV_SEC = 40.0


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


# ----- les captures du README, sans navigateur -----

def test_every_screenshot_is_cited_by_the_readme_and_every_cited_one_exists():
    cited = set(re.findall(r'screenshots/([\w.\-]+\.(?:jpg|jpeg|png))', read('README.md')))
    on_disk = {p.name for p in (ROOT / 'docs' / 'screenshots').iterdir() if p.is_file()}
    assert cited, 'le README ne cite aucune capture'
    assert on_disk - cited == set(), 'captures que rien ne cite : %s' % sorted(on_disk - cited)
    assert cited - on_disk == set(), 'captures citées et absentes : %s' % sorted(cited - on_disk)


def test_the_readme_acknowledgments_name_the_threat_sources():
    ack = read('README.md').split('## 🙏', 1)[-1] if '## 🙏' in read('README.md') else read('README.md').split('Acknowledg', 1)[-1]
    for name in ('DCS World', 'pydcs', 'Goldwolf', 'Whiskey 188'):
        assert name in ack, name


# ----- le navigateur -----

@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w, h, lang='en', touch=False):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    pg.wait_for_function("() => typeof window.MP_WORK_EXAMPLE === 'function' && !!document.getElementById('card-hq')", timeout=60000)
    attendre_shell(pg, 60000)        # un état, plus 1 s fixe
    return pg


def open_tool(pg, tid):
    pg.evaluate("(t) => (t === 'fm' ? document.getElementById('btn-fm') : document.getElementById('card-' + t)).click()", tid)
    pg.wait_for_selector('#iframe-' + tid, state='attached')
    fr = attendre_outil(pg, tid, delai=30000)        # un état (le cadre chargé, sa barre posée, deux images), plus 2,5 s fixes
    attendre_images(fr, 2)
    return fr


SWITCH_JS = "() => { const e = document.querySelector('.tb-switch'); if (!e) return null; const r = e.getBoundingClientRect(), cs = getComputedStyle(e); const k = Array.from(e.children).filter(c => getComputedStyle(c).display !== 'none').map(c => c.getBoundingClientRect().width + parseFloat(getComputedStyle(c).marginLeft) + parseFloat(getComputedStyle(c).marginRight)); return [r.width, r.height, Math.max.apply(null, k) + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight), parseFloat(cs.paddingRight), parseFloat(getComputedStyle(e, '::after').width)]; }"
SEC_JS = "() => ({ sec: Array.from(document.querySelectorAll('.fmnav-sec')).map(e => e.getBoundingClientRect().height).filter(h => h > 0),"\
         " ch: Array.from(document.querySelectorAll('.fmnav-ch')).map(e => e.getBoundingClientRect().height).filter(h => h > 0) })"


@needs_pw
@pytest.mark.parametrize('w,h', [(412, 915), (780, 1024)])
@pytest.mark.parametrize('tool', TOOLS)
def test_the_tool_switch_is_44_px_at_the_finger_and_unchanged_at_the_mouse(browser, tool, w, h):
    for touch in (True, False):
        pg = shell(browser, w, h, touch=touch)
        fr = open_tool(pg, tool)
        size = fr.evaluate(SWITCH_JS)
        assert size, (tool, w, touch, 'pas de marque')
        if touch:
            assert size[0] >= 44 - 0.01 and size[1] >= 44 - 0.01, (tool, w, size)
        else:
            # la marque prend sa vraie largeur : son texte (le plus large de ses lignes), plus la place de la case du ▾ (24 px, bordure comprise) à droite ; 44 px de haut
            assert size[0] == pytest.approx(size[2], abs=0.11) and size[1] == pytest.approx(44.0, abs=0.01) and size[4] == 24 and size[3] >= 25, (tool, w, size)
        if tool == 'fm':
            fr.evaluate("() => fmTocSet(true, false)")
            attendre_lecture_stable(fr, SEC_JS, 'les hauteurs des sections et des chapitres du sommaire au repos')
            m = fr.evaluate(SEC_JS)
            assert m['sec'] and m['ch'], m
            if touch:
                assert min(m['sec']) >= 44 - 0.01 and min(m['ch']) >= 44 - 0.01, (w, m)
            else:
                assert min(m['sec']) == pytest.approx(BASE_MOUSE_FMNAV_SEC, abs=0.11), (w, m)
        assert pg.errs == []
        pg.context.close()


# ----- le nom accessible de la plaque 0 -----

@needs_pw
def test_in_english_no_index_plaque_is_named_by_its_french_text(browser):
    pg, fr = banc_outil.ouvert(browser, 'fm', 1280, 900, lang='en')       # le manuel par son fichier : ce test lit ses plaques, pas le lien au shell
    fr.evaluate("() => navigate('index')")
    attendre(fr, "document.querySelectorAll('.fm-plaque[aria-label]').length > 0", "l'index du manuel affiché (ses plaques)", lu="document.querySelectorAll('.fm-plaque').length")
    snap = """() => Array.from(document.querySelectorAll('.fm-plaque[aria-label]')).map(e => [e.getAttribute('data-module'), e.getAttribute('aria-label'),
        (e.querySelector('.fm-plaque-name') || {}).textContent])"""
    en = fr.evaluate(snap)
    fr.evaluate("() => { CURRENT_LANG = 'fr'; applyI18n(); }")
    fra = fr.evaluate(snap)
    fr.evaluate("() => { CURRENT_LANG = 'en'; applyI18n(); }")
    assert en and [x[0] for x in en] == [x[0] for x in fra]
    for e, f in zip(en, fra):
        if e[2] != f[2]:                       # le nom de la plaque change avec la langue : son nom accessible aussi
            assert e[1] != f[1], (e, f)
    assert dict((x[0], x[1]) for x in fra)['start'] == '0 — Par où commencer'
    assert dict((x[0], x[1]) for x in en)['start'] == '0 — Where to start'
    pg.context.close()


# ----- le crédit des menaces et la phrase du réseau -----

@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_home_credits_threats_names_its_four_sources(browser, lang):
    pg = shell(browser, 1280, 900, lang=lang)
    pg.click('#credits .mpc-i')
    txt = pg.evaluate("() => { const e = [...document.querySelectorAll('#credits .mpc-pop p')].find(p => p.textContent.includes('Flak 38')); return e ? e.textContent : null; }")
    assert txt, 'le crédit des menaces est absent de la bulle de l\'accueil'
    for name in ('DCS World', 'pydcs', 'Goldwolf', 'Whiskey 188'):
        assert name in txt, (lang, name, txt)
    assert (txt.startswith('Menaces') if lang == 'fr' else txt.startswith('Threats')), txt
    assert pg.errs == []
    pg.context.close()


# ----- le carburant en kg : la borne affichée est celle qui est permise -----

def open_fc(br, lang):
    pg, fr = banc_outil.ouvert(br, 'fc', 1280, 900, groupe='fl', lang=lang)       # l'outil par son fichier : ces tests lisent la borne du carburant, pas le lien au shell
    fr.evaluate("() => { window.__t = []; const o = showToast; showToast = function (m, x) { window.__t.push(String(m)); return o.apply(this, arguments); }; }")
    return pg, fr


TYPE_JS = "(t) => { const s = selUnit(); s.u.type = t; s.u.loadout = null; s.u.props = {}; renderRight(); }"
READ_JS = """() => { const i = document.querySelector('#blk-cmp input[data-k=fuel]');
  return { label: i.closest('.ed-field').querySelector('label').textContent, max: i.getAttribute('max'), value: i.value }; }"""
TRY_JS = """(v) => { const s = selUnit(); s.u.loadout = null; renderRight(); window.__t = [];
  const i = document.querySelector('#blk-cmp input[data-k=fuel]'); i.value = v; i.dispatchEvent(new Event('change', { bubbles: true }));
  const lo = selUnit().u.loadout;
  return { value: document.querySelector('#blk-cmp input[data-k=fuel]').value, stored: lo ? lo.fuel : String(payloadDefaults(selUnit().u.type).fuel), toast: window.__t.length ? window.__t[window.__t.length - 1] : null }; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['en', 'fr'])
def test_fuel_in_kg_shows_the_rounded_bound_and_allows_exactly_that(browser, lang):
    pg, fr = open_fc(browser, lang)
    types = fr.evaluate("() => PAYLOAD_TYPES.filter(t => payloadKnown(t, 'fuel')).map(t => [t, AIRCRAFT_LIMITS[t].fuel_max])")
    frac = [t for t in types if t[1] != int(t[1])]
    assert len(frac) >= 11, frac
    whole = [t for t in types if t[1] == int(t[1])]
    assert whole
    for t, fm in frac + whole[:6]:
        fr.evaluate(TYPE_JS, t)
        bound = fr.evaluate("(fm) => Math.round(fm)", fm)
        attendre(fr, "document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max') === arg", 'la borne du plein à %s' % bound, lu="document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max')", arg=str(bound))
        shown = fr.evaluate("(n) => cmpNum(n)", bound)
        s = fr.evaluate(READ_JS)
        assert s['label'].endswith('max ' + shown), (t, s)                   # la note : la borne arrondie, au format de cmpNum
        assert s['max'] == str(bound), (t, s)                                  # l'attribut max du champ
        ok = fr.evaluate(TRY_JS, str(bound))
        assert ok['toast'] is None, (t, ok)                                    # saisir la borne affichée est permis
        assert ok['value'] == str(bound), (t, ok)                              # le champ montre la borne arrondie
        assert ok['stored'] == str(min(bound, fm)), (t, ok)                    # et l'emport s'écrit sans passer le maximum exact
        if fm != int(fm):
            below = round(fm - 0.001, 3)                                      # une saisie sous le maximum exact reste permise, même au-dessus de la borne affichée
            lo = fr.evaluate(TRY_JS, repr(below))
            assert lo['toast'] is None and lo['value'] == repr(below).rstrip('0').rstrip('.'), (t, lo)
        allowed = max(bound, fm)
        over = fr.evaluate(TRY_JS, str(int(allowed) + 1))
        assert over['toast'] and (cmp1 := fr.evaluate("(n) => cmpNum(n)", int(allowed) + 1)) and (cmp1 + ' kg') in over['toast'] and over['toast'].endswith(shown + ' kg'), (t, over)
        assert over['value'] != str(int(allowed) + 1), (t, over)
        half = fr.evaluate(TRY_JS, str(bound + 0.5))                           # la saisie, avec ses décimales (celles de la langue), contre la borne : jamais deux nombres égaux
        dec = ',' if lang == 'fr' else '.'
        assert half['toast'] and (shown + dec + '5 kg') in half['toast'] and half['toast'].endswith(shown + ' kg'), (t, half)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_fuel_in_lb_is_unchanged(browser):
    pg, fr = open_fc(browser, 'en')
    fr.evaluate("() => { UMASS = 'lb'; renderRight(); }")
    attendre_images(fr, 2)
    for t, fm in fr.evaluate("() => PAYLOAD_TYPES.filter(t => payloadKnown(t, 'fuel')).slice(0, 14).map(t => [t, AIRCRAFT_LIMITS[t].fuel_max])"):
        fr.evaluate(TYPE_JS, t)
        lb = fr.evaluate("(fm) => Math.round(payloadMassIn(fm, 'lb'))", fm)
        attendre(fr, "document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max') === arg", 'la borne du plein à %s lb' % lb, lu="document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max')", arg=str(lb))
        s = fr.evaluate(READ_JS)
        assert s['label'].endswith('max ' + str(lb)) and s['max'] == str(lb), (t, s)       # la note et la borne : la livre arrondie, sans séparateur dans la note
        assert fr.evaluate(TRY_JS, str(lb))['toast'] is None, t
        over = fr.evaluate(TRY_JS, str(lb + 1))
        assert over['toast'] and over['toast'].endswith(fr.evaluate("(n) => cmpNum(n)", lb) + ' lb'), (t, over)
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('w', [345, 360, 412])
def test_the_toolbar_of_every_tool_fits_at_the_finger_with_the_44_px_mark(browser, w):
    for tool in TOOLS:
        pg = shell(browser, w, 800, touch=True)
        fr = open_tool(pg, tool)
        got = fr.evaluate("() => { const b = document.querySelector('.toolbar'); return { over: b.classList.contains('tb-over'), sw: [b.scrollWidth, b.clientWidth] }; }")
        assert not got['over'] and got['sw'][0] <= got['sw'][1], (tool, w, got)
        pg.context.close()
