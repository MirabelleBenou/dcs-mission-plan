"""Archives : deux thèmes (archives-jour, archives-nuit) pour toute la suite, l'accueil en chemise, le panneau du Briefing Generator en formulaire et son briefing en ordre d'opération,
les panneaux du Datacard Generator, du Flight Configurator, du Route Planner, de Recon Station et de HQ en formulaires eux aussi.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), à deux tailles de fenêtre au plus par cas ; les contrôles passent par le DOM et le calcul (couleurs calculées, contraste WCAG 2),
jamais par une capture comparée au pixel.
MP_ARCHIVES_OUT=<fichier> : la paire de contraste la plus basse par outil et par thème y est écrite (JSON)."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre, attendre_accueil_stable, attendre_images, attendre_miz, attendre_style_pose, attendre_theme  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, needs_pw, CONTRASTE_JS  # noqa: E402,F401
from test_v3_nuit import ouvre_bg, empreinte, BASE_JOUR, APERCU_PRET, STATE_KEY, apercu_repos  # noqa: E402,F401
from test_route_heures import shell as shell_route, open_rp, open_dg, nav_open, route_open, set_margin, dg_pick  # noqa: E402
from test_route_vitesses import lock_two  # noqa: E402

ARCHIVES = ('archives-jour', 'archives-nuit')
ORDRE = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit']
NOMS = {'fr': ['Archives · jour', 'Archives · nuit'], 'en': ['Archives · day', 'Archives · night']}
OUTILS = ['bg', 'rs', 'rp', 'dg', 'fc', 'fm', 'hq']
JOUR = {'bond': '#efe9d8', 'champ': '#f6f1e4', 'kraft': '#dcc898', 'encre': '#1b1a17', 'encre2': '#4f4a3e', 'bleu': '#22407e', 'rouge': '#9a1e16', 'od': '#4b5320'}
NUIT = {'bond': '#121722', 'champ': '#171d2b', 'kraft': '#1a2030', 'encre': '#dcd6c4', 'encre2': '#a7a394', 'bleu': '#9db3ea', 'rouge': '#ec7a6c', 'od': '#9aa86a'}
PAL = {'archives-jour': JOUR, 'archives-nuit': NUIT}
PAGE = {'jour': {'pg': '#efe9d8', 'pi': '#1b1a17'}, 'nuit': {'pg': '#121722', 'pi': '#dcd6c4'}}
TAILLES = ((1366, 820, False), (390, 844, True))
POLICES = ["400 14px 'Courier Prime'", "700 14px 'Courier Prime'", "800 18px 'Big Shoulders Stencil Display'"]
TAILLES_TEXTE = [12, 13, 14, 16, 18, 24, 40, 44, 52, 68, 92]
AUTRES_DIST = ['briefing_generator', 'datacard_generator', 'field_manual', 'flight_configurator', 'hq', 'recon_station', 'route_planner']
MESURES = {}


def rgb(h):
    h = h.lstrip('#')
    return 'rgb(%d, %d, %d)' % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


@pytest.fixture(scope='module', autouse=True)
def ecrit_mesures():
    yield
    out = os.environ.get('MP_ARCHIVES_OUT')
    if out:
        Path(out).write_text(json.dumps(MESURES, ensure_ascii=False, indent=1), encoding='utf-8')


def pose_theme(pg, th):
    pg.evaluate("(t) => setTheme(t)", th)
    attendre_theme(pg, th)


def polices(cible):
    return cible.evaluate("""async (f) => { await Promise.all(f.map(x => document.fonts.load(x))); await document.fonts.ready;
      return f.map(x => [...document.fonts].some(ff => ff.status === 'loaded' && x.includes("'" + ff.family.replace(/["']/g, '') + "'") && x.startsWith(ff.weight + ' '))); }""", POLICES)


def pret(fr):
    attendre(fr, APERCU_PRET, "l'aperçu refait", delai=30000)
    apercu_repos(fr)


def bg_en(br, th, lang='fr', fmt='simple', w=1366, h=820, touch=False):
    pg, fr = ouvre_bg(br, w, h, touch=touch, lang=lang)
    theme(pg, {'bg': fr}, th)
    fr.evaluate("(f) => setFormat(f)", fmt)
    attendre(fr, "Promise.resolve(document.fonts.status) && document.fonts.status === 'loaded'", 'les polices', delai=30000)
    pret(fr)
    return pg, fr


# ---------------------------------------------------------------- La liste des thèmes, et le passage de l'un à l'autre

@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_les_deux_options(browser, lang):
    pg = shell(browser, 1366, 820, lang=lang)
    frs = ouvre(pg, OUTILS)
    vals = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.value)")
    noms = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.textContent)")
    assert vals == ORDRE and noms[-2:] == NOMS[lang], (vals, noms)
    for tid, fr in frs.items():
        o = fr.evaluate("() => [...document.querySelectorAll('select option[data-i18n^=\"theme.\"]')].map(o => [o.value, o.textContent])")
        if o:       # le Field Manual et HQ n'ont pas de liste à eux
            assert [v for v, _n in o] == ORDRE and [n for _v, n in o][-2:] == NOMS[lang], (tid, o)
    assert pg.evaluate("() => document.body.getAttribute('data-theme')") == 'cw-nato'
    assert pg.errs == [], pg.errs


@needs_pw
def test_passage_entre_les_themes(browser):
    """Cold War OTAN, Archives, Salle des cartes, Archives · nuit, puis retour : titres, page et mode justes à chaque fois ; au retour, l'aperçu est celui de la base à l'octet."""
    pg, fr = ouvre_bg(browser)
    pret(fr)
    attendu = {'cw-nato': ('01 EN-TÊTE', 0, 0, None), 'archives-jour': ('A. EN-TÊTE', 1, 0, None), 'cartes-jour': ('En-tête', 0, 1, None),
               'archives-nuit': ('A. EN-TÊTE', 1, 0, 'night'), 'cartes-nuit': ('En-tête', 0, 1, 'night')}
    for th in ('cw-nato', 'archives-jour', 'cartes-jour', 'archives-nuit', 'cartes-nuit', 'archives-jour', 'cw-nato'):
        theme(pg, {'bg': fr}, th)
        titre, cart, dmeta, mode = attendu[th]
        attendre(fr, "document.querySelector('.ed-section > summary').textContent.trim() === arg[0] && document.querySelectorAll('#preview .op-cart').length === arg[1]"
                     " && Math.min(1, document.querySelectorAll('#preview .p-dmeta').length) === arg[2]", 'titres et page du thème ' + th, arg=[titre, cart, dmeta], delai=30000)
        pret(fr)
        assert fr.evaluate("() => document.getElementById('preview').getAttribute('data-mode')") == mode, th
        assert fr.evaluate("() => !!document.querySelector('.ar-form').checkVisibility()") is th.startswith('archives-'), th
    assert empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['bg_simple']
    assert pg.errs == [], pg.errs


@needs_pw
def test_l_apercu_de_cold_war_otan_reste_celui_de_la_base(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg'])
    theme(pg, frs, ARCHIVES[0])
    theme(pg, frs, 'cw-nato')
    lu = empreintes(pg)
    assert lu == {k: BASE_JOUR[k] for k in ('bg_simple', 'bg_full', 'dg')}, lu


def empreintes(pg):
    """L'empreinte de #preview : BG (deux formats) et DG."""
    out = {}
    fr = montre(pg, 'bg')
    for fmt in ('simple', 'full'):
        fr.evaluate("(f) => setFormat(f)", fmt)
        pret(fr)
        out['bg_' + fmt] = empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML"))
    dg = montre(pg, 'dg')
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1 && dgMeasurable() && !DG_UI.needLayout", 'la datacard', delai=30000)
    apercu_repos(dg)
    out['dg'] = empreinte(dg.evaluate("() => document.getElementById('preview').innerHTML"))
    return out


# ---------------------------------------------------------------- Les jetons, et rien hors des deux thèmes

def selecteurs(liste):
    """Les sélecteurs d'une liste, coupée aux virgules hors parenthèses."""
    out, niveau, mot = [], 0, ''
    for c in liste:
        niveau += (c == '(') - (c == ')')
        if c == ',' and niveau == 0:
            out.append(mot)
            mot = ''
        else:
            mot += c
    return [s.strip() for s in out + [mot]]


@pytest.mark.parametrize('nom', AUTRES_DIST + ['mission_plan'])
def test_les_jetons_ne_servent_que_sous_archives(nom):
    s = (ROOT / 'dist' / ('dcs_%s.html' % nom)).read_text(encoding='utf-8')
    fautes = []
    for css in re.findall(r'<style[^>]*>(.*?)</style>', s, re.S):
        css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        for sel, corps in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
            if 'var(--ar-' in corps:
                fautes += [x for x in selecteurs(sel) if 'archives' not in x]
    assert fautes == [], fautes[:10]


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_palettes(browser, th):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg', 'rp'])
    theme(pg, frs, th)
    p = PAL[th]
    for tid, cible in [('accueil', pg)] + list(frs.items()):
        v = cible.evaluate("(ks) => { const cs = getComputedStyle(document.body); return ks.map(k => cs.getPropertyValue('--ar-' + k).trim()); }", list(p))
        assert v == list(p.values()), (tid, v)
        d = cible.evaluate("() => { const cs = getComputedStyle(document.body); return ['--rad', '--grain', '--scan', '--rot'].map(k => cs.getPropertyValue(k).trim()); }")
        assert d == ['0', '0', '0', '0deg'], (tid, d)


# ---------------------------------------------------------------- Les polices

@needs_pw
def test_les_polices_dans_le_shell_et_les_cadres(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg'])
    assert frs['bg'].evaluate("() => document.querySelectorAll('#mp-ar-fonts').length") == 0
    for th in ('cartes-jour', 'archives-jour', 'archives-nuit', 'cw-nato', 'archives-jour'):
        theme(pg, frs, th)
    assert polices(pg) == [True] * 3
    assert polices(frs['bg']) == [True] * 3
    assert frs['bg'].evaluate("() => document.querySelectorAll('#mp-ar-fonts').length") == 1


@pytest.mark.parametrize('nom', AUTRES_DIST)
def test_les_autres_dist_n_embarquent_pas_ces_polices(nom):
    s = (ROOT / 'dist' / ('dcs_%s.html' % nom)).read_text(encoding='utf-8')
    assert not re.search(r"@font-face\s*\{[^}]*font-family:\s*'(Courier Prime|Big Shoulders Stencil Display)'", s)


@needs_pw
def test_l_export_lance_aussitot_les_emploie(browser):
    """Le thème choisi, un export PNG demandé sans attendre : au moment du rendu, les trois polices sont chargées."""
    pg, fr = ouvre_bg(browser)
    fr.evaluate("""(f) => { const o = window.html2canvas; window.__polices = []; window.html2canvas = (el, x) => { window.__polices.push(f.map(p => document.fonts.check(p))
      && [...document.fonts].filter(ff => ff.status === 'loaded' && /Courier Prime|Big Shoulders/.test(ff.family)).length); return o(el, x); }; }""", POLICES)
    pg.evaluate("(t) => setTheme(t)", 'archives-jour')
    attendre(fr, "document.body.getAttribute('data-theme') === 'archives-jour'", 'le thème', delai=15000)
    taille = fr.evaluate("async () => { const r = await MP_KB_PAGES({ op: 'render', pages: [1] }); return r.pngs[0].size; }")
    assert taille > 10000
    assert fr.evaluate("() => window.__polices") == [3]


# ---------------------------------------------------------------- L'accueil

ACCUEIL = """() => [...document.querySelectorAll('.mp-grp')].map(g => ({
  prog: g.querySelector('.mp-tab .tr-prog').textContent, cartouche: document.getElementById('ar-prog-' + g.id.slice(4)).textContent,
  pleins: [...g.querySelectorAll('.cta')].filter(c => c.checkVisibility() && getComputedStyle(c).backgroundColor !== 'rgba(0, 0, 0, 0)').map(c => c.closest('.print, .tr-band').id),
  suivantes: [...g.querySelectorAll('.tr-suivante')].map(c => c.id) }))"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_bordereau(browser, th, w, h, touch):
    pg = shell(browser, w, h, touch=touch, seed={'theme_v1': th}, exemples=False)
    attendre_accueil_stable(pg)
    d = pg.evaluate("""() => { const v = e => e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().width > 0;
      return { caches: [...document.querySelectorAll('#landing .print :is(.pin, .shot, .tr-tampon)')].filter(v).length, bande: document.querySelector('.ar-bande').textContent, onglet: v(document.querySelector('.ar-onglet')),
        h1: [...document.querySelectorAll('.wall-head h1 .x')].length, ruban: document.querySelector('.ribbon').textContent.trim(), titre: document.querySelector('.ar-titre').textContent.replace(/\\s+/g, ' ').trim(),
        groupes: [...document.querySelectorAll('.mp-tab b')].map(b => getComputedStyle(b, '::before').content), lignes: document.querySelectorAll('#landing .print').length,
        petits: [...document.querySelectorAll('.print .cta, .tr-band .cta, .print .pstatus, .tr-band .pstatus')].filter(v).map(e => Math.round(e.getBoundingClientRect().height)).filter(x => x < 44) }; }""")
    assert d['caches'] == 0 and d['bande'] == 'DIFFUSION RESTREINTE — ENTRAÎNEMENT' and d['onglet'], d
    assert not d['ruban'].startswith('/') and d['titre'] == 'Bordereau des pièces dans l’ordre du travail' and d['lignes'] == 6, d
    assert len(d['groupes']) == 2 and all('upper-alpha' in x for x in d['groupes']), d
    if touch:
        assert d['petits'] == [], d
    avant = pg.evaluate(ACCUEIL)
    for g in avant:
        assert g['cartouche'] == g['prog'] and g['pleins'] == g['suivantes'] and len(g['pleins']) == 1, avant
    case = "() => getComputedStyle(document.querySelector('#card-bg .tr-ico')).backgroundImage"
    assert pg.evaluate(case) == 'none'
    pg.click('#card-bg .pstatus')
    attendre(pg, "document.getElementById('card-bg').classList.contains('tr-fait')", 'la case cochée', delai=15000)
    apres = pg.evaluate(ACCUEIL)
    assert apres[0]['cartouche'] == apres[0]['prog'] != avant[0]['prog'], apres
    assert apres[0]['pleins'] == apres[0]['suivantes'] == ['card-hq'], apres
    assert pg.evaluate(case).count('linear-gradient') == 2
    pg.click('#card-bg .pstatus')
    attendre(pg, "!document.getElementById('card-bg').classList.contains('tr-fait')", 'la case décochée', delai=15000)
    assert pg.evaluate(ACCUEIL) == avant
    assert pg.errs == [], pg.errs


DEBORDS = """() => { const c = document.documentElement.clientWidth; return [document.documentElement.scrollWidth - c,
  [...document.querySelectorAll('#landing .ar-wrap *, .ar-bande, .rail .ctrl *')].filter(e => { if (!e.checkVisibility()) return false; const r = e.getBoundingClientRect();
    return r.width > 0 && (r.right > c + 1 || r.left < -1); }).slice(0, 5).map(e => e.tagName + '.' + e.className)]; }"""


@needs_pw
@pytest.mark.parametrize('w1,w2', [(1920, 1366), (1280, 1100), (1024, 1023), (820, 761), (760, 720), (719, 390), (360, 360)])
def test_aucun_debord(browser, w1, w2):
    for lang in ('fr', 'en'):
        pg = shell(browser, w1, 900, lang=lang, exemples=False)
        for w in (w1, w2):
            pg.set_viewport_size({'width': w, 'height': 900})
            for th in ARCHIVES:
                pose_theme(pg, th)
                attendre_accueil_stable(pg)
                assert pg.evaluate(DEBORDS) == [0, []], (lang, th, w, pg.evaluate(DEBORDS))
                cols = pg.evaluate("() => getComputedStyle(document.querySelector('.ar-chemise')).gridTemplateColumns.split(' ').length")
                assert cols == (2 if w >= 1024 else 1), (w, cols)
        pg.context.close()


# ---------------------------------------------------------------- Le panneau en formulaire

PANNEAU = """() => { document.querySelectorAll('#editor .ed-section').forEach(d => { d.open = true; });
  const v = e => e.checkVisibility() && e.getBoundingClientRect().width > 0;
  return { titres: [...document.querySelectorAll('#editor .ed-section > summary > span[data-i18n]')].filter(v).map(e => e.textContent.trim()),
    numeros: [...document.querySelectorAll('#editor .ed-content > .ed-field-row > .ed-field > label')].filter(v).map(e => e.dataset.arn),
    colonnes: [...document.querySelectorAll('#editor .ed-content > .ed-field-row')].filter(v).map(r => getComputedStyle(r).gridTemplateColumns.split(' ').length) }; }"""


@needs_pw
@pytest.mark.parametrize('lang,entete,formulaire', [('fr', 'A. EN-TÊTE', 'Formulaire BG-1Rédaction du briefing'), ('en', 'A. HEADER', 'Form BG-1Writing the briefing')])
def test_lettres_et_numeros(browser, lang, entete, formulaire):
    pg, fr = bg_en(browser, 'archives-jour', lang=lang)
    assert fr.evaluate("() => document.querySelector('.ar-form').textContent.trim()") == formulaire
    for fmt in ('simple', 'full'):
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre_images(fr, 2)
        d = fr.evaluate(PANNEAU)
        assert d['titres'][0] == entete, d
        assert [t[:3] for t in d['titres']] == ['%s. ' % chr(65 + i) for i in range(len(d['titres']))], d
        assert d['numeros'] == [str(i + 1) for i in range(len(d['numeros']))] and len(d['numeros']) >= 4, d
        assert set(d['colonnes']) == {2}, d
    arbre = fr.locator('.ed-section[data-section="header"]').aria_snapshot()        # le numéro dessiné n'entre pas dans le nom d'un champ
    assert 'textbox' in arbre and not re.search(r'"\d+\. ', arbre), arbre
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_les_cases_et_les_zones_de_texte(browser, w, h, touch):
    pg, fr = bg_en(browser, 'archives-jour', w=w, h=h, touch=touch)
    fr.evaluate(PANNEAU)
    attendre_style_pose(fr)
    coupes = fr.evaluate("() => [...document.querySelectorAll('#editor textarea')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 0 && e.scrollHeight > e.clientHeight + 1).map(e => [e.value.slice(0, 40), e.scrollHeight, e.clientHeight])")
    assert coupes == [], coupes
    case = fr.evaluate("""() => { const f = document.querySelector('#editor .ed-field-row > .ed-field'), i = f.querySelector('input'); i.scrollIntoView({ block: 'center' }); const r = f.getBoundingClientRect(), l = f.querySelector('label').getBoundingClientRect();
      return [document.elementFromPoint(l.left + 4, l.top + 4) === i, document.elementFromPoint(r.left + r.width / 2, r.bottom - 4) === i, Math.round(r.height)]; }""")
    assert case[:2] == [True, True] and case[2] >= 44, case
    assert pg.errs == [], pg.errs


# ---------------------------------------------------------------- L'ordre d'opération

ORDRE_OP = """() => { const pages = [...document.querySelectorAll('#preview .page')], t = e => e.textContent.replace(/\\s+/g, ' ').trim();
  return pages.map(p => { const f = p.querySelector('.p-footer'), haut = f.offsetTop, k = p.getBoundingClientRect().height / p.offsetHeight, y = p.getBoundingClientRect().top;
    return { paras: [...p.querySelectorAll('.op-para')].map(t), subs: [...p.querySelectorAll('.op-sub')].map(t), annexe: [...p.querySelectorAll('.p-section')].map(t),
      cart: [...p.querySelectorAll('.op-cart em')].map(t), logos: p.querySelectorAll('.p-header-logo').length, doc: p.querySelectorAll('.p-dmeta, .p-sub').length, note: [...p.querySelectorAll('.op-note')].map(t),
      deux: p.querySelectorAll('.p-2col .op-para').length, foot: t(f),
      deborde: [...p.children].filter(e => e !== f && getComputedStyle(e).position !== 'absolute' && e.getBoundingClientRect().height && (e.getBoundingClientRect().bottom - y) / k > haut + 1).length }; }); }"""


def refaire(fr, geste=None):
    if geste:
        fr.evaluate(geste)
    fr.evaluate("() => renderPreview()")
    pret(fr)
    return fr.evaluate(ORDRE_OP)


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_l_ordre_d_operation(browser, lang):
    pg, fr = bg_en(browser, 'archives-jour', lang=lang)
    d = refaire(fr)
    fr_ = lang == 'fr'
    noms = ['SITUATION', 'MISSION', 'EXÉCUTION' if fr_ else 'EXECUTION', 'TRANSMISSIONS' if fr_ else 'SIGNAL', 'SOUTIEN' if fr_ else 'SUPPORT']
    assert [x.upper() for x in d[0]['paras']] == ['%d. %s.' % (i + 1, n) for i, n in enumerate(noms)], d[0]
    subs = ['a. Généralités.', 'b. Forces ennemies. Voir annexe A.', 'c. Météo.'] if fr_ else ['a. General.', 'b. Enemy forces. See annex A.', 'c. Weather.']
    assert [s[:len(x)] for s, x in zip(d[0]['subs'], subs)] == subs, d[0]['subs']
    assert d[0]['cart'] == ['STEPPE WIND', 'M3', '22 MAR 1989', '0800L'], d[0]['cart']
    assert d[0]['logos'] == 1 and d[0]['doc'] == 0 and d[0]['deux'] == 2 and '01 / 04' in d[0]['foot'], d[0]
    assert d[0]['note'] == ["Plans d'aérodrome : annexes B et C." if fr_ else 'Airfield charts: annexes B and C.'], d[0]['note']
    titres = [p['annexe'][0] for p in d[1:]]
    assert titres[0] == ('ANNEXE A — FORCES ENNEMIES.' if fr_ else 'ANNEX A — ENEMY FORCES.'), titres
    assert titres[1].startswith('ANNEXE B — PLAN, ' if fr_ else 'ANNEX B — CHART, ') and titres[2].startswith('ANNEXE C — ' if fr_ else 'ANNEX C — '), titres
    assert all(p['cart'] == [] and p['paras'] == [] for p in d[1:]) and sum(p['deborde'] for p in d) == 0, d
    reperes = fr.evaluate("() => [...document.querySelectorAll('#preview [data-bgp]')].map(e => e.getAttribute('data-bgp'))")
    theme(pg, {'bg': fr}, 'cw-nato')
    pret(fr)
    base = fr.evaluate("() => [...document.querySelectorAll('#preview [data-bgp]')].map(e => e.getAttribute('data-bgp'))")
    assert set(base) - set(reperes) == set(), set(base) - set(reperes)
    assert pg.errs == [], pg.errs


@needs_pw
def test_les_paragraphes_vides_et_la_suite(browser):
    pg, fr = bg_en(browser, 'archives-jour')
    memo = fr.evaluate("() => JSON.stringify(state)")

    def cas(geste):
        fr.evaluate("(m) => { const s = JSON.parse(m); Object.keys(s).forEach(k => { state[k] = s[k]; }); }", memo)
        return refaire(fr, geste)

    num = lambda d: [x.split('. ')[1].upper() for x in d[0]['paras']]
    d = cas("() => { state.mission.objectives = []; }")
    assert num(d) == ['SITUATION.', 'EXÉCUTION.', 'TRANSMISSIONS.', 'SOUTIEN.'] and [x[0] for x in d[0]['paras']] == list('1234'), d[0]['paras']
    d = cas("() => { state.mission.threats = {}; }")
    assert not any('ennemies' in s for s in d[0]['subs']) and d[0]['subs'][1].startswith('b. Météo.'), d[0]['subs']
    assert d[1]['annexe'][0].startswith('ANNEXE A — PLAN, ') and d[0]['note'] == ["Plans d'aérodrome : annexes A et B."], (d[1], d[0]['note'])
    d = cas("() => { state.mission.threats = {}; state.sitac.metar = ''; }")
    assert d[0]['subs'] == [], d[0]['subs']
    d = cas("() => { state.charts = []; }")
    assert d[0]['note'] == [] and len(d) == 2, d
    d = cas("() => { state.charts = state.charts.slice(0, 1); }")
    assert d[0]['note'] == ["Plan d'aérodrome : annexe B."], d[0]['note']
    d = cas("""() => { state.sitac.points = []; state.sitac.metar = ''; state.sitac.mapImage = ''; state.mission.threats = {}; state.mission.objectives = []; state.mission.farp = []; state.mission.targets = [];
      state.phases = []; state.radioPlan.items = []; state.charts = []; state.photos = []; state.meta.operation = ''; state.meta.time = ''; }""")
    assert len(d) == 1 and d[0]['paras'] == [] and d[0]['cart'][0] == '' and d[0]['cart'][3] == '', d
    d = cas("() => { const l = []; for (let i = 0; i < 26; i++) l.push('Point ' + i); state.sitac.points = l; state.mission.objectives = l.slice(); }")
    ordre = [p for p in d if p['paras']]
    assert len(ordre) >= 2 and ordre[1]['cart'] == [] and ordre[1]['annexe'] == [], ordre
    paras = [x for p in ordre for x in p['paras']]
    assert [x.split('. ')[0] for x in paras] == [str(i + 1) for i in range(len(paras))] and len(paras) == 5, paras
    assert sum(p['deborde'] for p in d) == 0, d
    assert pg.errs == [], pg.errs


# ---------------------------------------------------------------- Le format Avancé

PAGES = """() => { const net = x => String(x).replace(/\\s+/g, ' ').replace(/(\\d):(\\d)/g, '$1$2').trim().toUpperCase(), saisies = new Set();
  (function lit(o) { if (typeof o === 'string') { if (o.length >= 3 && o.length < 200 && !/^(data|blob|https?):/.test(o)) saisies.add(net(o)); } else if (o && typeof o === 'object') Object.values(o).forEach(lit); })(state);
  return [...document.querySelectorAll('#preview .page')].map(p => { const f = p.querySelector('.p-footer'), k = p.getBoundingClientRect().height / p.offsetHeight, y = p.getBoundingClientRect().top;
  const corps = f.previousElementSibling.cloneNode(true); corps.querySelectorAll('.op-cart').forEach(x => x.remove());       // le corps : l'en-tête et le pied d'Archives sont les siens
  const texte = net(corps.textContent);
  return { valeurs: [...saisies].filter(v => texte.includes(v)).sort(), titres: [...p.querySelectorAll('.p-section, .p-subsection')].map(e => e.textContent.replace(/\\s+/g, ' ').trim().toUpperCase()), cart: p.querySelectorAll('.op-cart').length,
    classif: [...p.querySelectorAll('.stamp-classif')].filter(e => e.checkVisibility()).length, recu: [...p.querySelectorAll('.stamp-receipt')].filter(e => e.checkVisibility()).length,
    deborde: [...p.children].filter(e => e !== f && getComputedStyle(e).position !== 'absolute' && e.getBoundingClientRect().height && (e.getBoundingClientRect().bottom - y) / k > f.offsetTop + 1).length }; }); }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_memes_pages_meme_ordre(browser, lang):
    pg, fr = bg_en(browser, 'cw-nato', lang=lang, fmt='full')
    base = fr.evaluate(PAGES)
    for th in ARCHIVES:
        theme(pg, {'bg': fr}, th)
        attendre(fr, "document.querySelectorAll('#preview .op-cart').length === 1", 'la page refaite', delai=30000)
        pret(fr)
        d = fr.evaluate(PAGES)
        assert [p['titres'] for p in d] == [p['titres'] for p in base], (th, d, base)
        assert any(p['valeurs'] for p in base), base
        for i, (a, b) in enumerate(zip(base, d)):
            assert set(a['valeurs']) <= set(b['valeurs']), (th, i + 1, sorted(set(a['valeurs']) - set(b['valeurs'])))
        assert [p['cart'] for p in d] == [1] + [0] * (len(d) - 1), d
        assert d[0]['recu'] == 1 and sum(p['classif'] for p in d) == 0 and sum(p['deborde'] for p in d) == 0, d
    assert pg.errs == [], pg.errs


# ---------------------------------------------------------------- Le mode

LIT_MODE = "() => [state.meta.mode || null, document.getElementById('preview').getAttribute('data-mode'), getComputedStyle(document.querySelector('#preview .page')).backgroundColor, getComputedStyle(document.querySelector('#preview .page')).color]"


@needs_pw
@pytest.mark.parametrize('th,defaut,autre', [('archives-nuit', 'night', 'day'), ('archives-jour', 'day', 'night')])
def test_le_mode(browser, th, defaut, autre):
    pg, fr = bg_en(browser, th)
    page = lambda m: PAGE['nuit' if m == 'night' else 'jour']
    mode = lambda m: 'night' if m == 'night' else None
    assert fr.evaluate(LIT_MODE) == [None, mode(defaut), rgb(page(defaut)['pg']), rgb(page(defaut)['pi'])]
    fr.evaluate("(m) => setMode(m)", autre)
    pret(fr)
    assert fr.evaluate(LIT_MODE) == [autre, mode(autre), rgb(page(autre)['pg']), rgb(page(autre)['pi'])]
    fr.evaluate("""() => { const o = window.html2canvas; window.__clone = null; window.html2canvas = (el, x) => { window.__clone = [el.getAttribute('data-mode'), getComputedStyle(el).backgroundColor, getComputedStyle(el).boxShadow]; return o(el, x); }; }""")
    fr.evaluate("async () => { await MP_KB_PAGES({ op: 'render', pages: [1] }); }")
    assert fr.evaluate("() => window.__clone") == [mode(autre), rgb(page(autre)['pg']), 'none']
    fr.evaluate("(m) => setMode(m)", defaut)
    pret(fr)
    assert fr.evaluate(LIT_MODE)[:2] == [None, mode(defaut)]
    dg = ouvre(pg, ['dg'])['dg']
    attendre(dg, "!!document.querySelector('#preview .dc-page') && document.querySelector('#preview .dc-page').getAttribute('data-mode') === arg", 'le mode de la datacard', arg=defaut, delai=30000)


# ---------------------------------------------------------------- Les autres outils

@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_autres_outils(browser, th):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['rs', 'rp', 'dg', 'fc', 'fm', 'hq'])
    theme(pg, frs, th)
    p = PAL[th]
    for tid, fr in frs.items():
        montre(pg, tid)
        v = fr.evaluate("() => [getComputedStyle(document.querySelector('.toolbar')).backgroundColor, getComputedStyle(document.querySelector('.toolbar .tb-classif')).color]")
        assert v == [rgb(p['bond']), rgb(p['rouge'])], (tid, v)
    fr = montre(pg, 'fc')
    fr.evaluate("() => document.querySelector('.fc-flight .fc-route .fc-see').click()")
    attendre(fr, "!!document.querySelector('#rt-paper')", 'la fiche de la route', delai=15000)
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#rt-paper')).getPropertyValue('--paper-light').trim().toLowerCase()") == '#e3d6b5'
    assert pg.errs == [], pg.errs


# ---------------------------------------------------------------- La datacard au trait

DC_PAGE = {'day': {'pg': '#efe9d8', 'ink': '#1b1a17'}, 'night': {'pg': '#121722', 'ink': '#dcd6c4'}}
DC_EXCEPTIONS = {'dc-ttl': 30, 'dc-obj': 18, 'dc-steps': 18}       # les seules tailles qui descendent : le titre, l'objectif, les étapes
DC_PRET = "dgMeasurable() && !DG_UI.needLayout && document.fonts.status === 'loaded' && !!document.querySelector('#preview .dc-page')"

# la carte pleine : une carte libre, huit horaires, douze points de navigation, dix canaux, posés par l'état du document
DC_PLEINE = """() => { const c = JSON.parse(JSON.stringify(curCard())); delete c.gsId; delete c.frz; delete c.loadoutFc;
  c.times = Array.from({ length: 8 }, (_, i) => ({ label: 'HORAIRE ' + (i + 1), value: '10:0' + i }));
  c.nav = Array.from({ length: 12 }, (_, i) => ({ name: 'POINT ' + (i + 1), course: '270', distance: '12', altitude: '300', tos: '10:' + (10 + i), note: 'NOTE', coord: '' }));
  c.radios = [{ name: 'R-863', channels: Array.from({ length: 10 }, (_, i) => ({ channel: String(i), label: 'CANAL ' + (i + 1), frequency: '127.50', modulation: 'AM' })) }];
  setDoc({ format: doc.format, cards: [c] }); }"""
DC_COMPTE = """() => { const q = s => [...document.querySelectorAll('#preview .dc-page ' + s)];
  return [q('.dc-times .dc-trow:not(.dc-bl)').length, q('table.dc-nav tbody tr').filter(r => /POINT \\d/.test(r.textContent)).length, q('.dc-radio tbody tr').filter(r => /CANAL \\d/i.test(r.textContent)).length]; }"""
DC_DEBORDS = """() => [...document.querySelectorAll('#preview .dc-page .dc-body')].map(b => { const s = dgeScale(), rows = b.querySelectorAll(':scope > .dc-row'), r = rows[rows.length - 1];
  return [b.scrollHeight - b.clientHeight, Math.round((b.getBoundingClientRect().bottom - r.getBoundingClientRect().bottom) / s)]; })"""
DC_TAILLES = """() => [...document.querySelectorAll('#preview .dc-page')].map(p => [...p.querySelectorAll('*')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
  .map(e => { const z = e.closest('[data-block], .dc-head, .dc-top, .dc-foot');       // la boîte du texte : elle le retrouve d'un découpage à l'autre
    return [['dc-ttl', 'dc-obj', 'dc-steps'].find(c => e.closest('.' + c)) || '', (z.dataset.block || z.classList[z.classList.length - 1]) + ' ' + e.tagName + '.' + e.className, parseFloat(getComputedStyle(e).fontSize)]; }))"""
DC_HAUTEURS = """() => [...document.querySelectorAll('#preview .dc-page')].map(p => [...p.querySelectorAll('.dc-block')].map(b => [b.dataset.block, Math.round(b.getBoundingClientRect().height / dgeScale() * 10) / 10]))"""
DC_HTML = """() => document.getElementById('preview').innerHTML.replace(/ style="counter-reset: bloc \\d+"/g, '')"""
DC_PALETTE = """() => { const p = document.querySelector('#preview .dc-page'), f = s => { const e = p.querySelector(s); return e ? getComputedStyle(e).fontFamily.split(',')[0].replace(/["']/g, '') : null; }, c = getComputedStyle(p);
  return [p.getAttribute('data-mode'), c.backgroundColor, c.color, f('.dc-obj'), f('.dc-tv'), f('.dc-cs'), f('.dc-bh')]; }"""
DC_COULEURS = """() => { fillPrintRoot(); const P = ['color', 'background-color', 'border-top-color', 'border-bottom-color', 'border-left-color', 'border-right-color', 'outline-color', 'box-shadow', 'background-image'];
  const out = [...document.querySelectorAll('#preview .dc-page, #preview .dc-page *, #print-root .dc-psheet, #print-root .dc-psheet *')].map(e => e.tagName + '.' + e.className + ' ' + P.map(p => getComputedStyle(e).getPropertyValue(p)).join('|')); clearPrintRoot(); return out; }"""
# le contraste de chaque texte de la page, son opacité et celle de ses parents comptées
DC_CONTRASTES = """() => [...document.querySelectorAll('#preview .dc-page *')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && /[\\p{L}\\p{N}]/u.test(n.textContent))).map(e => {
  let o = 1; for (let x = e; x && !x.classList.contains('dc-page'); x = x.parentElement) o *= +getComputedStyle(x).opacity;
  const m = getComputedStyle(e).color.match(/[\\d.]+/g).map(Number), r = window.__contraste(e, 'rgba(' + m[0] + ', ' + m[1] + ', ' + m[2] + ', ' + ((m.length > 3 ? m[3] : 1) * o) + ')');
  return { el: e.tagName + '.' + e.className, ratio: r.ratio }; })"""


def dg_en(br, th, mode=None):
    pg = shell(br, 1366, 820)
    fr = ouvre(pg, ['dg'])['dg']
    if th:
        dg_theme(pg, fr, th)
    if mode:
        dg_mode(fr, mode)
    return pg, fr


def dg_theme(pg, fr, th):
    theme(pg, {'dg': fr}, th)
    if th.startswith('archives-'):
        attendre(fr, "['800 18px \\'Big Shoulders Stencil Display\\'', '700 14px \\'Courier Prime\\''].every(f => document.fonts.check(f))", 'les polices d’Archives', delai=30000)
    attendre(fr, DC_PRET, 'la datacard', delai=30000)


def dg_mode(fr, mode):
    fr.evaluate("(m) => { doc.mode = m; renderPreview(); }", mode)
    attendre(fr, "document.querySelector('#preview .dc-page').getAttribute('data-mode') === arg", 'le mode', arg=mode, delai=15000)


def numeros_affiches(pg, apres='CONFIDENTIEL'):
    """Les numéros de bloc réellement mis en page (le texte des ::before), lus dans la mise en page de Chromium."""
    cdp = pg.context.new_cdp_session(pg)
    s = cdp.send('DOMSnapshot.captureSnapshot', {'computedStyles': []})
    cdp.detach()
    for d in s['documents']:
        t = [s['strings'][i] if i >= 0 else '' for i in d['layout']['text']]
        debut = next((i for i, x in enumerate(t) if apres in x.upper()), None)
        n = [int(t[i - 1]) for i in range(debut + 1, len(t)) if t[i] == '. ' and t[i - 1].isdigit()] if debut is not None else []       # le compteur et son point : deux morceaux de texte
        if n:
            return n
    return []


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_la_datacard_au_trait(browser, th):
    """(a) la palette et les polices sous les deux thèmes et les deux modes, puis Cold War OTAN revenue ; (d) les textes ; D3 : le mode décide, jamais le thème de l'interface."""
    pg, fr = dg_en(browser, None)
    for mode in ('day', 'night'):
        dg_mode(fr, mode)
        dg_theme(pg, fr, 'cw-nato')
        base, html = fr.evaluate(DC_PALETTE), fr.evaluate(DC_HTML)
        dg_theme(pg, fr, th)
        d = DC_PAGE[mode]
        assert fr.evaluate(DC_PALETTE) == [mode, rgb(d['pg']), rgb(d['ink']), 'Courier Prime', 'Courier Prime', 'Big Shoulders Stencil Display', 'Barlow Condensed']
        assert fr.evaluate(DC_HTML) == html
        ici = fr.evaluate(DC_COULEURS)
        dg_theme(pg, fr, ARCHIVES[1 - ARCHIVES.index(th)])
        assert fr.evaluate(DC_COULEURS) == ici
        dg_theme(pg, fr, 'cw-nato')
        assert fr.evaluate(DC_PALETTE) == base and base[3] == 'Oswald' and base[1] == rgb({'day': '#f1ecdf', 'night': '#121310'}[mode])
        assert 'counter-reset' not in fr.evaluate("() => document.getElementById('preview').innerHTML")
    assert pg.errs == [], pg.errs


@needs_pw
def test_les_numeros_se_suivent(browser):
    """(b) à l'écran, au PNG (la page 2 exportée seule comprise), au kneeboard et à l'impression : ce qui est rendu."""
    pg, fr = dg_en(browser, 'archives-jour')
    n = fr.evaluate("() => [...document.querySelectorAll('#preview .dc-page')].map(p => p.querySelectorAll('.dc-block').length)")
    assert len(n) == 2 and min(n) >= 1
    tous = list(range(1, sum(n) + 1))
    assert numeros_affiches(pg) == tous
    fr.evaluate("""() => { const o = window.html2canvas; window.__n = []; window.html2canvas = (el, x) => o(el, Object.assign({}, x, { onclone: (d, c) => window.__n.push([...c.querySelectorAll('.dc-bh')].map(h => parseInt(h.textContent, 10))) })); }""")
    fr.evaluate("async () => { await MP_KB_PAGES({ op: 'render', items: [{ card: (await MP_KB_PAGES({ op: 'list' })).cards[0].ref, cs: curCard().flight.callsign.trim(), page: 2 }] }); }")
    assert fr.evaluate("() => window.__n") == [tous[n[0]:]]
    fr.evaluate("async () => { window.__n = []; for (const p of allExportPages()) await renderPageToPng(p.html); }")
    assert fr.evaluate("() => window.__n") == [tous[:n[0]], tous[n[0]:]]
    # la feuille d'impression, montrée seule à l'écran : ses compteurs sont mis en page par le même moteur
    fr.add_style_tag(content='#print-root { display: block !important; } .toolbar, .app { display: none !important; }')
    fr.evaluate("() => { DGX.print = [1]; fillPrintRoot(); }")
    assert numeros_affiches(pg) == tous[n[0]:]
    fr.evaluate("() => { DGX.print = null; fillPrintRoot(); }")
    assert numeros_affiches(pg) == tous
    assert pg.errs == [], pg.errs


@needs_pw
def test_l_export_de_la_datacard_lance_aussitot(browser):
    """(c) le thème choisi, un export demandé sans attendre : le rendu part après les polices, et après un découpage mesuré avec elles."""
    pg, fr = dg_en(browser, None)
    fr.evaluate("""(f) => { const load = document.fonts.load.bind(document.fonts);
      document.fonts.load = (...a) => load(...a).then(r => new Promise(ok => setTimeout(() => ok(r), 400)));
      const chargees = () => [...document.fonts].filter(ff => ff.status === 'loaded' && /Courier Prime|Big Shoulders/.test(ff.family)).length;
      const m = window.overflowsHtml; window.__mesures = []; window.overflowsHtml = h => { window.__mesures.push(chargees()); return m(h); };
      const o = window.html2canvas; window.__rendus = []; window.html2canvas = (el, x) => { window.__rendus.push([chargees(), window.__mesures.slice(-1)[0], f.every(p => document.fonts.check(p)), el.querySelector('.dc-body').getAttribute('style')]); return o(el, x); }; }""", POLICES)
    pg.evaluate("(t) => setTheme(t)", 'archives-jour')
    attendre(fr, "document.body.getAttribute('data-theme') === 'archives-jour'", 'le thème', delai=15000, polling=20)
    tailles = fr.evaluate("""async () => { const c = (await MP_KB_PAGES({ op: 'list' })).cards[0]; const r = await MP_KB_PAGES({ op: 'render', items: [1, 2].map(page => ({ card: c.ref, cs: c.cs, page })) }); return r.pngs.map(b => b.size); }""")
    assert min(tailles) > 10000
    rendus = fr.evaluate("() => window.__rendus")
    assert [r[:3] for r in rendus] == [[3, 3, True]] * 2 and rendus[0][3] is None and rendus[1][3].startswith('counter-reset: bloc ')
    assert pg.errs == [], pg.errs


@needs_pw
def test_la_carte_pleine_et_les_tailles(browser):
    """(e) la carte pleine ne déborde d'aucune page ; E1 : deux pages et les hauteurs de Cold War OTAN ; D1 : page par page, seuls le titre, l'objectif et les étapes descendent."""
    pg, fr = dg_en(browser, 'cw-nato', 'day')
    for pleine in (False, True):
        if pleine:
            fr.evaluate(DC_PLEINE)
        dg_theme(pg, fr, 'cw-nato')
        base, hb = fr.evaluate(DC_TAILLES), fr.evaluate(DC_HAUTEURS)
        dg_theme(pg, fr, 'archives-jour')
        ici, ha = fr.evaluate(DC_TAILLES), fr.evaluate(DC_HAUTEURS)
        # E1 : les mêmes pages, les mêmes blocs, chacun à la hauteur de Cold War OTAN à 2 px près
        assert len(ha) == len(hb) == 2 and [[n for n, _ in p] for p in ha] == [[n for n, _ in p] for p in hb], (ha, hb)
        ecarts = [(n, a, b) for p, q in zip(ha, hb) for (n, a), (_, b) in zip(p, q) if abs(a - b) > 2]
        assert ecarts == [], ecarts
        MESURES['hauteurs %s' % ('carte pleine' if pleine else 'exemple')] = {'ratio': 0, 'cw-nato': hb, 'archives': ha}
        if pleine:
            assert fr.evaluate(DC_COMPTE) == [8, 12, 10]
        else:
            assert len(ici) == 2
        debords = fr.evaluate(DC_DEBORDS)
        assert all(h <= 1 and bas >= 8 for h, bas in debords), debords
        assert fr.evaluate("() => document.getElementById('dc-warn').hidden")
        MESURES['pages %s' % ('carte pleine' if pleine else 'exemple')] = {'ratio': 0, 'cw-nato': len(base), 'archives': len(ici)}
        # page par page : la taille de chaque texte face à la même boîte de Cold War OTAN (le découpage de la carte pleine peut différer : la boîte est cherchée dans toute la carte)
        assert [[x[:2] for x in p] for p in base] == [[x[:2] for x in p] for p in ici]
        for n, (p, q) in enumerate(zip(base, ici)):
            baisses = [y for x, y in zip(p, q) if y[2] < x[2]]
            assert all(y[0] in DC_EXCEPTIONS and y[2] == DC_EXCEPTIONS[y[0]] for y in baisses), (n, baisses)
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('mode', ['day', 'night'])
def test_le_tampon_de_menace_et_les_contrastes(browser, mode):
    """(f) R3 par les rectangles ; (g) 4,5 : 1 pour tout texte de la page."""
    pg, fr = dg_en(browser, 'archives-jour', mode)
    for menace in ('high', 'moderate', 'low'):
        fr.evaluate("(m) => { curCard().flight.threat = m; renderPreview(); }", menace)
        r = fr.evaluate("""() => { const p = document.querySelector('#preview .dc-page'), q = s => p.querySelector(s).getBoundingClientRect(), s = dgeScale();
          const h = p.querySelector('.dc-head'); return [(q('.dc-pill').top - q('.dc-dt').bottom) / s, (q('.dc-head').bottom - q('.dc-pill').bottom) / s - parseFloat(getComputedStyle(h).borderBottomWidth),
            getComputedStyle(p.querySelector('.dc-pill')).color, p.querySelector('.dc-pill').textContent]; }""")
        assert r[0] > 0 and r[1] > 0 and r[3].strip(), (menace, r)
        assert r[2] == rgb({'day': {'high': '#9a1e16', 'moderate': '#8a4503', 'low': '#2a6b45'}, 'night': {'high': '#ec7a6c', 'moderate': '#e0a43c', 'low': '#7fcf9a'}}[mode][menace])
        m = fr.evaluate(DC_CONTRASTES)
        bas = min(m, key=lambda x: x['ratio'])
        MESURES['datacard %s %s' % (mode, menace)] = bas
        assert bas['ratio'] >= 4.5, (menace, bas)
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('th,mode', [(t, m) for t in ARCHIVES for m in ('day', 'night')])
def test_la_pastille_orange(browser, th, mode):
    """D2 : une heure à reprendre dans la datacard : l'encre sombre sur l'orange, à 4,5 : 1 au moins."""
    pg = shell_route(browser, 1280, 800)
    fr = open_rp(pg)
    lock_two(fr, pg)
    nav_open(fr)
    set_margin(fr, 20)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", 'la route a des heures')
    dg_pick(dg, 3, 5)
    pose_theme(pg, th)
    attendre(dg, "document.body.getAttribute('data-theme') === arg", 'le thème', arg=th, delai=15000)
    dg.evaluate("(m) => { doc.mode = m; renderPreview(); }", mode)
    attendre(dg, "!!document.querySelector('#preview .dc-page[data-mode=\"' + arg + '\"] .tm-amb')", 'la pastille orange', arg=mode, delai=15000)
    for encre, fond in dg.evaluate("() => [...document.querySelectorAll('#preview .tm-amb')].map(e => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor])"):
        assert encre == rgb('#1b1a17') and fond == rgb('#e07a12'), (encre, fond)
        a, b = sorted((luminance(encre), luminance(fond)))
        assert (b + .05) / (a + .05) >= 4.5
    assert pg.errs == [], pg.errs


def luminance(c):
    v = [int(x) / 255 for x in re.findall(r'\d+', c)[:3]]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


# ---------------------------------------------------------------- La lisibilité

LISIBLE = r"""(hors) => {
  const out = [], W = window.__contraste;
  const rgba = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const op = e => { let o = 1; for (; e; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o; };
  const nom = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].slice(0, 3).map(c => '.' + c).join('');
  const vu = e => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && !e.closest('[disabled],[aria-disabled="true"],.rt-row.off,.leaflet-container,#measure-root' + (hors ? ',' + hors : ''));
  const juge = (e, col, quoi, seuil, sur) => { const c = rgba(col); if (!c) return; const a = c[3] * op(e); if (a < 0.05) return;
    const r = W(sur || e, 'rgba(' + c[0] + ', ' + c[1] + ', ' + c[2] + ', ' + a + ')'); out.push({ el: nom(e.parentElement) + ' > ' + nom(e), quoi, ratio: r.ratio, fg: r.fg, fond: r.fond, seuil }); };
  for (const e of document.body.querySelectorAll('*')) {
    if (/^(SCRIPT|STYLE|OPTION|IFRAME|TEMPLATE)$/.test(e.tagName) || !vu(e)) continue;
    const r = e.getBoundingClientRect(); if (r.width <= 2 || r.height <= 2 || r.right < 0 || r.bottom < 0) continue;
    const cs = getComputedStyle(e);
    if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA' || e.tagName === 'SELECT') {
      if (/^(checkbox|radio|range|file|color|hidden)$/.test(e.type)) continue;
      if (e.value) juge(e, cs.webkitTextFillColor || cs.color, 'saisie', 4.5); else if (e.placeholder) juge(e, getComputedStyle(e, '::placeholder').color, 'indice', 4.5);
    } else if ([...e.childNodes].some(n => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.textContent))) juge(e, e instanceof SVGElement ? cs.fill : (cs.webkitTextFillColor || cs.color), 'texte', 4.5);
    if (e.matches('input:not([type=checkbox],[type=radio],[type=range],[type=file],[type=color],[type=hidden]), textarea, select, .tbm-trigger.tbm-field') && parseFloat(cs.borderBottomWidth) > 0 && cs.borderBottomStyle !== 'none')
      juge(e, cs.borderBottomColor, 'filet', 3, e.parentElement);
  }
  return out;
}"""
# les documents gardent la palette de Cold War OTAN : hors du compte ; la page du BG, habillée par Archives, y est
# ce que chaque outil ouvre depuis sa barre, en large puis au toucher ; chacun des sept en a au moins un
LARGE = {'bg': ['#btn-display'], 'rs': ['#btn-export', '#btn-reset'], 'rp': ['#btn-export-menu', '#btn-display', '#btn-clear'], 'dg': ['#btn-display', '#btn-reset'],
         'fc': ['#btn-display', '#btn-clear'], 'fm': ['#btn-toc'], 'hq': ['#btn-wing']}
ETROIT = {'bg': ['#tb-more-btn'], 'rs': ['#btn-export', '#tb-more-btn'], 'rp': ['#btn-export-menu', '#tb-more-btn'], 'dg': ['#tb-more-btn'], 'fc': ['#tb-more-btn'], 'fm': ['#btn-toc'], 'hq': ['#btn-wing', '#tb-more-btn']}
OUVERTS = """() => [...document.querySelectorAll('[role=menu], [role=listbox], [role=dialog], [role=alertdialog], [aria-expanded="true"], .ui-modal, .ui-panel, .tbm-panel')].filter(e => e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().width > 0).length"""
DOCUMENTS = '.dc-page, .dc-psheet, #print-root, #rt-paper, .rt-svg, .cover-overlay, .fm-plaque-monogram'


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_contrastes(browser, th, w, h, touch):
    pg = shell(browser, w, h, touch=touch, seed={'theme_v1': th})
    attendre_accueil_stable(pg)
    echecs = {}

    def mesure(ou, cible):
        for m in cible.evaluate(LISIBLE, DOCUMENTS):
            if m['quoi'] != 'filet':
                k = '%s %s' % (ou, th)
                if k not in MESURES or m['ratio'] < MESURES[k]['ratio']:
                    MESURES[k] = m
            if m['ratio'] < m['seuil']:
                echecs[(ou, m['el'], m['quoi'])] = (m['ratio'], m['fg'], m['fond'])

    mesure('accueil', pg)
    frs = ouvre(pg, OUTILS)
    theme(pg, frs, th)
    for tid in OUTILS:
        fr = montre(pg, tid)
        attendre_style_pose(fr)
        mesure(tid, fr)
        mesure(tid, pg)
        for btn in (ETROIT if touch else LARGE)[tid]:        # chaque menu ou fenêtre de l'outil, ouvert
            el = fr.query_selector(btn)
            assert el and el.is_visible() and el.is_enabled(), (tid, btn, 'absent')
            avant = fr.evaluate(OUVERTS)
            el.click()
            attendre(fr, "(%s)() > arg" % OUVERTS, '%s : rien ne s’ouvre sur %s' % (tid, btn), arg=avant, delai=10000)
            attendre_style_pose(fr)
            mesure(tid, fr)
            fr.press('body', 'Escape')
            attendre_style_pose(fr)
        if fr.evaluate("typeof showToast === 'function'"):
            fr.evaluate("showToast('Message de contrôle', { ms: 60000 })")
            attendre(fr, "!!document.querySelector('.toast.show, #toast.show')", 'le message affiché', delai=15000)
            fr.add_style_tag(content='.toast.show, #toast.show { display: block !important; opacity: 1 !important; }')
            attendre_style_pose(fr)
            mesure(tid, fr)
    assert echecs == {}, echecs
    assert pg.errs == [], pg.errs


# ce que la greffe met au-dessus de 12 px et qu'une liste « rien sous 12 px » ne doit pas y ramener
ATTENDUES = {'dg': {'.nav-oth-h': '16px', '.rt-ph': '16px', '.pt-head span': '13px', '.pt-tm-w': '13px'},
             'rp': {'.pt-head span': '13px', '.pt-tm-w': '13px', '.rs-groups b': '13px', '.rs-groups em': '13px'},
             'rs': {'.ed-label': '14px', '.btn-replace': '14px'},
             'fc': {'.fc-ch label': '14px', '.fc-set .ed-field label': '14px'},
             'hq': {'.snap-meta': '14px', '.pk-count': '14px', '.snap-unit-livery': '14px', '.snap-unit-radio': '14px'}}
CORPS = "([p, s]) => [...new Set([...document.querySelectorAll(p + ' ' + s)].map(e => getComputedStyle(e).fontSize))]"


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_les_tailles_de_ce_qui_est_habille(browser, tmp_path, w, h, touch):
    """L'accueil, le panneau et la page du Briefing Generator, les cinq autres panneaux : des tailles de la liste ; des éléments nommés, leur taille."""
    hors = """([racine, ok]) => { const out = [];
      for (const e of document.querySelectorAll(racine)) for (const x of [e, ...e.querySelectorAll('*')]) {
        if (!x.checkVisibility({ visibilityProperty: true })) continue;
        const t = x.matches('input, textarea') ? x.value || x.placeholder : [...x.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('');
        if (/[\\p{L}\\p{N}]/u.test(t || '') && !ok.includes(parseFloat(getComputedStyle(x).fontSize))) out.push([x.tagName, String(x.className), getComputedStyle(x).fontSize]); }
      return out.slice(0, 10); }"""
    pg = shell(browser, w, h, touch=touch, seed={'theme_v1': 'archives-jour'})
    attendre_accueil_stable(pg)
    assert pg.evaluate(hors, ['#landing', TAILLES_TEXTE]) == []
    frs = ouvre(pg, ['bg'])
    fr = frs['bg']
    theme(pg, frs, 'archives-jour')
    for fmt in ('simple', 'full'):
        fr.evaluate("(f) => setFormat(f)", fmt)
        fr.evaluate(PANNEAU)
        attendre_style_pose(fr)
        assert fr.evaluate(hors, ['#editor', TAILLES_TEXTE]) == [], fmt
        if w > 800:
            pret(fr)
            assert fr.evaluate(hors, ['#preview .page', TAILLES_TEXTE]) == [], fmt
    pg.context.close()
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch)
    for tid in CINQ:
        fr = vue(pg, tid)
        fr.evaluate(OUVRE_TOUT, PANNEAUX[tid])
        attendre_images(fr, 3)
        attendre_style_pose(fr)
        if tid == 'hq':        # la mission d'essai n'a pas de préréglage radio : la ligne est posée à côté de la livrée
            fr.evaluate("() => document.querySelector('#editor-panel .snap-unit-row').appendChild(Object.assign(document.createElement('span'), { className: 'snap-unit-radio', textContent: 'R-863' }))")
        assert fr.evaluate(hors.replace('if (!x.checkVisibility', "if (x.closest('svg, .sheet, " + DOCUMENTS + "')) continue;\n        if (!x.checkVisibility"), [PANNEAUX[tid], TAILLES_TEXTE]) == [], tid
        for sel, corps in ATTENDUES[tid].items():
            assert fr.evaluate(CORPS, [PANNEAUX[tid], sel]) == [corps], (tid, sel, fr.evaluate(CORPS, [PANNEAUX[tid], sel]))


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_focus_se_voit(browser, th):
    pg = shell(browser, 1366, 820, seed={'theme_v1': th})
    attendre_accueil_stable(pg)
    vu = """() => { const e = document.activeElement, cs = getComputedStyle(e); return [e.id || e.className, cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 2]; }"""
    pg.focus('#card-bg')
    pg.keyboard.press('Tab')
    pg.keyboard.press('Shift+Tab')
    assert pg.evaluate(vu)[1], pg.evaluate(vu)
    frs = ouvre(pg, ['bg'])
    theme(pg, frs, th)
    fr = frs['bg']
    fr.focus('#editor input[data-bind="meta.operation"]')
    fr.press('#editor input[data-bind="meta.operation"]', 'Tab')
    assert fr.evaluate(vu)[1], fr.evaluate(vu)


# ---------------------------------------------------------------- Le focus

CONTOUR = r"""() => { const e = document.activeElement;
  const P = c => { const v = (c.match(/[\d.]+/g) || [0, 0, 0, 0]).map(Number); if (c.startsWith('color(srgb')) [0, 1, 2].forEach(i => { v[i] *= 255; }); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
  const fond = x => { const st = []; for (; x; x = x.parentElement) { const c = P(getComputedStyle(x).backgroundColor); if (c[3] > 0) { st.push(c); if (c[3] >= 1) break; } }
    return st.reverse().reduce((r, c) => r.map((v, k) => c[k] * c[3] + v * (1 - c[3])), [255, 255, 255]); };
  const L = c => c.slice(0, 3).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }).reduce((s, x, i) => s + x * [.2126, .7152, .0722][i], 0);
  if (!e || e === document.body || e.tagName === 'IFRAME') return null;
  const cs = getComputedStyle(e, e.classList.contains('cover-img-box') ? '::after' : null), nom = e.tagName + '#' + e.id + '.' + e.className;       // la couverture du manuel porte son contour sur son voile
  if (!e.matches(':focus-visible') || cs.outlineStyle === 'none' || !parseFloat(cs.outlineWidth)) return { nom, ratio: null };
  const sous = fond(parseFloat(cs.outlineOffset) < 0 ? e : e.parentElement), o = P(cs.outlineColor), col = sous.map((v, k) => o[k] * o[3] + v * (1 - o[3])), a = L(col), b = L(sous);
  return { nom, ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05) }; }"""


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_focus_a_l_accueil(browser, th):
    """Chaque élément atteint par Tab : un contour, à 3 : 1 au moins du fond qu'il touche."""
    pg = shell(browser, 1366, 820, seed={'theme_v1': th})
    attendre_accueil_stable(pg)
    vus, fautes = set(), []
    for _i in range(120):
        pg.keyboard.press('Tab')
        d = pg.evaluate(CONTOUR)
        if not d:
            continue
        cle = pg.evaluate("() => { const e = document.activeElement; if (e.dataset.vu) return null; e.dataset.vu = '1'; return 1; }")
        if not cle:
            break
        vus.add(d['nom'])
        if d['ratio'] is None or d['ratio'] < 3:
            fautes.append(d)
    assert any('tr-etat' in n for n in vus) and len(vus) >= 12, vus
    assert fautes == [], fautes


# ce qui, dans les outils, est posé sur un aplat, un voile ou la carte
FOCUS_OUTILS = {'bg': ['.ui-vsplit', '#bg-full-btn', '.ed-img-card-rm'], 'rs': ['.dr-tool', '.ui-vsplit'], 'rp': ['.rp-info', '.wp-icon', '.ui-vsplit'], 'dg': ['.ui-vsplit'], 'fm': ['.cover-img-box[tabindex]']}


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_focus_dans_les_outils(browser, th):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, list(FOCUS_OUTILS))
    theme(pg, frs, th)
    fautes = []
    for tid, sels in FOCUS_OUTILS.items():
        fr = montre(pg, tid)
        fr.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
        attendre_style_pose(fr)
        pg.keyboard.press('Tab')
        for sel in sels:
            n = fr.evaluate("(s) => { window.__f = [...document.querySelectorAll(s)].filter(e => e.getClientRects().length && !e.disabled); return window.__f.length; }", sel)
            assert n, (tid, sel, 'absent')
            for i in range(n):
                fr.evaluate("(i) => window.__f[i].focus({ preventScroll: true })", i)
                d = fr.evaluate(CONTOUR)
                if not d or d['ratio'] is None or d['ratio'] < 3:
                    fautes.append((tid, sel, d))
    assert fautes == [], fautes[:10]


# ---------------------------------------------------------------- Les titres des autres outils

TITRES = r"""() => [...document.querySelectorAll('.ed-section > summary, button.ed-head, summary.fc-bh, .ui-fa-box .ui-fold-head')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 0)
  .map(e => [e.innerText.replace(/\s+/g, ' ').trim(), [e, ...e.querySelectorAll('*')].map(x => getComputedStyle(x, '::before').content).filter(c => c !== 'none' && c !== '""')])"""


@needs_pw
def test_les_titres_des_autres_outils(browser):
    """Le texte affiché des titres de section : sous Archives, la lettre remplace le numéro (celui du style comme celui du texte), le reste est celui de Cold War OTAN."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['rs', 'rp', 'dg', 'fc'])

    def lit():
        out = {}
        for tid in frs:
            fr = montre(pg, tid)
            attendre_style_pose(fr)
            out[tid] = fr.evaluate(TITRES)
        return out

    base = lit()
    assert all(base.values()), base
    assert base['dg'][0][0].startswith('01 ') and base['rp'][0][1], base
    nu = lambda t: re.sub(r'^(\d\d|[A-Z]\.)\s+', '', t).upper()
    for th in ARCHIVES:
        theme(pg, frs, th)
        d = lit()
        for tid, titres in d.items():
            assert [t[:3] for t, _b in titres] == ['%s. ' % chr(65 + i) for i in range(len(titres))], (th, tid, titres)
            assert [nu(t) for t, _b in titres] == [nu(t) for t, _b in base[tid]], (th, tid, base[tid], titres)
            assert not any(b for _t, b in titres), (th, tid, titres)
    theme(pg, frs, 'cw-nato')
    assert lit() == base


# ---------------------------------------------------------------- Les points d'un long paragraphe, et l'étape 4

LONG = "() => { const l = []; for (let i = 1; i <= %d; i++) l.push('Point ' + i + ' : tenir la position au nord de la rivière jusqu’au passage des éléments amis, puis rendre compte au poste de commandement'); state.%s = l; }"
POINTS = """(cle) => ({ reperes: [...document.querySelectorAll('#preview li[data-bgp^="' + cle + '."]')].map(e => +e.getAttribute('data-bgp').split('.').pop()),
  listes: [...document.querySelectorAll('#preview ul.p-bullets')].filter(u => u.querySelector('li[data-bgp^="' + cle + '."]'))
    .map(u => [+(u.style.counterReset.split(' ')[1] || 0), +u.querySelector('li').getAttribute('data-bgp').split('.').pop(), u.children.length]) })"""


@needs_pw
@pytest.mark.parametrize('n', [22, 40])
@pytest.mark.parametrize('cle', ['sitac.points', 'mission.objectives'])
def test_un_long_paragraphe_se_decoupe(browser, cle, n):
    pg, fr = bg_en(browser, 'archives-jour')
    d = refaire(fr, LONG % (n, cle))
    assert sum(p['deborde'] for p in d) == 0, d
    p = fr.evaluate(POINTS, cle)
    assert p['reperes'] == list(range(n)), p
    assert all(debut == premier for debut, premier, _k in p['listes']) and sum(k for _d, _p, k in p['listes']) == n, p
    if n == 40:
        assert len(p['listes']) >= 2, p
    subs = [x for page in d for x in page['subs']]
    assert any(x.startswith('b. Forces ennemies. Voir annexe A.') for x in subs) and any(x.startswith('c. Météo.') for x in subs), subs
    titres = [x.split('. ')[0] for page in d for x in page['paras']]
    assert titres == ['1', '2', '3', '4', '5'], d
    # le titre et le sous-titre restent avec le premier point
    assert fr.evaluate("(c) => !!document.querySelector('#preview li[data-bgp=\"' + c + '.0\"]').closest('.page').querySelectorAll('.op-para').length", cle)
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('fmt', ['simple', 'full'])
def test_le_repere_des_points_ne_touche_pas_le_texte(browser, fmt):
    pg, fr = bg_en(browser, 'archives-jour', fmt=fmt)
    fr.evaluate("() => { const l = []; for (let i = 1; i <= 99; i++) l.push('Point ' + i); state.sitac.points = l; }")
    refaire(fr)
    d = fr.evaluate("""() => [...document.querySelectorAll('#preview li[data-bgp^="sitac.points."]')].map(li => { const m = getComputedStyle(li, '::before');
      return [parseFloat(getComputedStyle(li).paddingLeft), parseFloat(m.left) + parseFloat(m.width)]; })""")
    assert len(d) == 99 and len({a for a, _b in d}) == 1, (len(d), d[:3])
    assert all(a - b >= 6 for a, b in d), max(d, key=lambda x: x[1])


@needs_pw
@pytest.mark.parametrize('lang,ligne', [('fr', 'Remettre le vol au Mission Commander'), ('en', None)])
def test_la_ligne_de_la_quatrieme_etape(browser, lang, ligne):
    pg = shell(browser, 1366, 820, lang=lang, seed={'theme_v1': 'archives-jour'})
    attendre_accueil_stable(pg)
    d = pg.evaluate("() => { const q = document.querySelector('#tr-band-fl .tr-quoi'), n = q.querySelector('.tr-quoi-n'); return [q.innerText.trim(), q.textContent.trim(), n.textContent]; }")
    assert d[2].strip().endswith('·') and '4' in d[2] and d[1] == (d[2] + d[0]).strip(), d
    if ligne:
        assert d[0] == ligne, d


# ---------------------------------------------------------------- L'impression

PLACES = """() => [...document.querySelectorAll('#preview .page')].map(p => { const r = p.getBoundingClientRect(), k = r.width / p.offsetWidth;
  return ['.p-classif', '.op-doc', 'h1', '.op-cart'].map(s => [...p.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect(); return [(b.x - r.x) / k, (b.y - r.y) / k, b.width / k]; })); })"""


@needs_pw
@pytest.mark.parametrize('fmt', ['simple', 'full'])
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_haut_de_page_imprime_comme_a_l_ecran(browser, th, fmt):
    """Classification, référence, titre et cartouche : à l'impression, la place et la largeur de l'écran, à 1 px près, sur la première page et les suivantes."""
    pg, fr = bg_en(browser, th, fmt=fmt)
    ecran = fr.evaluate(PLACES)
    assert len(ecran) >= 2 and all(ecran[0]) and ecran[1][0] and ecran[1][2], ecran[:2]
    pg.emulate_media(media='print')
    attendre(fr, "matchMedia('print').matches", 'la feuille d’impression', delai=10000)
    papier = fr.evaluate(PLACES)
    assert len(papier) == len(ecran), (len(ecran), len(papier))
    ecarts = [(i + 1, s, a, b) for i, (x, y) in enumerate(zip(ecran, papier)) for s, a, b in zip(('classif', 'doc', 'h1', 'cart'), x, y)
              if len(a) != len(b) or any(abs(u - v) > 1 for m, n in zip(a, b) for u, v in zip(m, n))]
    assert ecarts == [], ecarts


# ---------------------------------------------------------------- Les formulaires de DG, FC, RP, RS et HQ

CINQ = ['dg', 'rp', 'rs', 'fc', 'hq']
PANNEAUX = {'bg': '#editor', 'dg': '#editor', 'rp': '#panel', 'rs': '#editor-panel', 'fc': '#editor-panel', 'hq': '#editor-panel'}
TETES = {'fr': {'dg': ['Formulaire DG-1Datacard'], 'rp': ['Formulaire RP-1Route'], 'rs': ['Formulaire RS-1Photo de reconnaissance'],
                'fc': ['Formulaire FC-1Paquet de vol', 'Formulaire FC-2Route, emport'], 'hq': ['Formulaire HQ-1Groupes de la mission', 'Formulaire HQ-2Actions, mission']},
         'en': {'dg': ['Form DG-1Datacard'], 'rp': ['Form RP-1Route'], 'rs': ['Form RS-1Reconnaissance photo'],
                'fc': ['Form FC-1Flight package', 'Form FC-2Route, loadout'], 'hq': ['Form HQ-1Mission groups', 'Form HQ-2Actions, mission']}}
TETES_VUES = "() => [...document.querySelectorAll('.ar-form')].filter(e => e.checkVisibility()).map(e => e.textContent.trim())"
# les titres qui portent une lettre, dans l'ordre de l'outil (la colonne de gauche d'abord), visibles ou non (le DG et le RP n'en montrent qu'une partie selon l'onglet du bas)
LETTRES = {'dg': "() => [...document.querySelectorAll('#ed-sections details.ed-section > summary > span[data-i18n], #ed-sections details.ed-section > summary > span:first-child')].map(e => e.textContent.trim())",
           'rp': "() => [...document.querySelectorAll('#panel > .ed-section .ed-title')].map(e => e.textContent.trim())",
           'rs': "() => [...document.querySelectorAll('#editor-panel > details.ed-section > summary > span:first-child')].map(e => e.textContent.trim())",
           'fc': "() => [...document.querySelectorAll('#col-left details.fc-block > summary, #col-right details.fc-block > summary')].map(e => e.firstChild.nodeValue.trim())",
           'hq': "() => [...document.querySelectorAll('#hq-checked-title, #hq-right summary [data-i18n=\"snap.sourceMission\"]')].map(e => e.textContent.trim())"}
OUVRE_TOUT = "(s) => { document.querySelectorAll(s + ' details').forEach(d => { d.open = true; }); document.querySelectorAll(s + ' button.ed-head[aria-expanded=\"false\"]').forEach(b => b.click()); }"


def cinq(br, tmp_path, th='archives-jour', lang='fr', w=1366, h=820, touch=False, outils=CINQ):
    """Le shell, les outils ouverts sous le thème th ; HQ avec une mission chargée."""
    pg = shell(br, w, h, lang=lang, touch=touch)
    frs = ouvre(pg, list(outils))
    theme(pg, frs, th)
    if 'hq' in frs:
        miz = str(tmp_path / 'essai.miz')
        miz_fixture.make(miz)
        montre(pg, 'hq')
        frs['hq'].set_input_files('#miz-file-input', miz)
        attendre_miz(frs['hq'])
    return pg, frs


def vue(pg, tid):
    fr = montre(pg, tid)
    attendre_style_pose(fr)
    return fr


def lettrees(titres):
    return titres and [t[:3] for t in titres] == ['%s. ' % chr(65 + i) for i in range(len(titres))]


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_les_tetes_des_formulaires(browser, tmp_path, lang, w, h, touch):
    pg, frs = cinq(browser, tmp_path, lang=lang, w=w, h=h, touch=touch)
    for tid in CINQ:
        fr = vue(pg, tid)
        if tid == 'rp':       # au téléphone, la tête du formulaire est dans l'onglet Route (l'outil s'ouvre sur Carte)
            fr.evaluate("() => { const t = document.querySelector('#tab-bar [data-tab=\"route\"]'); if (t && t.offsetWidth) t.click(); }")
        assert fr.evaluate(TETES_VUES) == TETES[lang][tid], tid
    # la colonne se redessine : la tête reste, une seule
    fr = vue(pg, 'fc')
    fr.evaluate("() => { renderAll(); renderAll(); }")
    assert fr.evaluate(TETES_VUES) == TETES[lang]['fc']
    fr = vue(pg, 'hq')
    fr.evaluate(OUVRE_TOUT, '#editor-panel')
    fr.evaluate("() => { const c = [...document.querySelectorAll('#hq-left input[type=checkbox]')][0]; c.click(); }")
    fr.evaluate("() => renderSnapshot(HQ_SNAPSHOT)")
    assert fr.evaluate(TETES_VUES) == TETES[lang]['hq']
    theme(pg, frs, 'cw-nato')
    for tid in CINQ:
        assert vue(pg, tid).evaluate(TETES_VUES) == [], tid
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_les_lettres_des_cinq_outils(browser, tmp_path, w, h, touch):
    """Cold War OTAN → Archives → Salle des cartes → Archives : les lettres sous Archives, les titres de chaque thème ailleurs."""
    pg, frs = cinq(browser, tmp_path, th='cw-nato', w=w, h=h, touch=touch)
    lit = lambda: {t: vue(pg, t).evaluate(LETTRES[t]) for t in CINQ}
    base = lit()
    assert all(base.values()) and not any(lettrees(v) for v in base.values()), base
    theme(pg, frs, 'archives-jour')
    ar = lit()
    assert all(lettrees(v) for v in ar.values()), ar
    theme(pg, frs, 'cartes-jour')
    cartes = lit()
    assert not any(t[1:3] == '. ' for v in cartes.values() for t in v), cartes
    theme(pg, frs, 'archives-nuit')
    assert lit() == ar
    theme(pg, frs, 'cw-nato')
    assert lit() == base
    theme(pg, frs, 'archives-jour')
    for tid in CINQ:        # un changement de langue : les lettres tout de suite, sur les titres de l'autre langue
        fr = vue(pg, tid)
        fr.evaluate("() => setLang('en')")
        attendre_style_pose(fr)
        en = fr.evaluate(LETTRES[tid])
        assert lettrees(en) and en != ar[tid], (tid, en)
    assert pg.errs == [], pg.errs


@needs_pw
def test_la_lettre_du_dg_ne_depend_pas_de_l_onglet(browser, tmp_path):
    pg, frs = cinq(browser, tmp_path, w=390, h=844, touch=True, outils=['dg'])
    fr = vue(pg, 'dg')
    tous = fr.evaluate(LETTRES['dg'])
    assert lettrees(tous) and len(tous) >= 5, tous
    for onglet in ('group', 'nav', 'radio', 'weather', 'meta', 'mission'):
        fr.evaluate("(o) => document.querySelector('#tab-bar [data-tab=\"' + o + '\"]').click()", onglet)
        attendre_style_pose(fr)
        assert fr.evaluate(LETTRES['dg']) == tous, onglet
    fr.evaluate("() => setLang('en')")
    attendre(fr, "(%s)()[0] === 'A. Header'" % LETTRES['dg'], 'les titres en anglais')
    assert lettrees(fr.evaluate(LETTRES['dg'])), fr.evaluate(LETTRES['dg'])
    assert pg.errs == [], pg.errs


@needs_pw
def test_les_lettres_du_fc_suivent_la_route(browser, tmp_path):
    pg, frs = cinq(browser, tmp_path, outils=['fc'])
    fr = vue(pg, 'fc')
    fr.evaluate("() => document.querySelector('[data-act=\"route-remove\"]').click()")
    attendre(fr, "!document.querySelector('#rt-paper')", 'la route retirée')
    sans = fr.evaluate(LETTRES['fc'])
    assert lettrees(sans), sans
    fr.evaluate("() => document.querySelector('#blk-route [data-act=\"route-pick\"]').click()")
    attendre(fr, "!!document.querySelector('#rt-paper')", 'la route reprise')
    avec = fr.evaluate(LETTRES['fc'])
    assert lettrees(avec) and len(avec) >= 3, avec
    fr.evaluate("() => removeFlight(0)")        # sans groupe, des boîtes disparaissent
    attendre(fr, "!document.querySelector('.fc-flight') && (%s)().length < %d" % (LETTRES['fc'], len(avec)), 'le groupe et ses boîtes retirés')
    seul = fr.evaluate(LETTRES['fc'])
    assert lettrees(seul), seul
    fr.evaluate("() => addFlight()")            # puis reviennent
    attendre(fr, "!!document.querySelector('.fc-flight') && (%s)().length > %d" % (LETTRES['fc'], len(seul)), 'les boîtes revenues')
    revenu = fr.evaluate(LETTRES['fc'])
    assert lettrees(revenu) and len(revenu) > len(seul), (seul, revenu)
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_les_numeros_du_dg(browser, tmp_path, w, h, touch):
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['dg'])
    fr = vue(pg, 'dg')
    lit = "() => [...document.querySelectorAll('#ed-sections .ed-section > .ed-content > .ed-field-row > .ed-field > label')].map(l => l.dataset.arn || null)"
    d = fr.evaluate(lit)
    assert len(d) >= 10 and d == [str(i + 1) for i in range(len(d))], d
    fr.evaluate(OUVRE_TOUT, '#editor')
    arbre = fr.locator('#tp-header').aria_snapshot()        # le numéro dessiné n'entre pas dans le nom d'un champ
    assert 'textbox' in arbre and not re.search(r'"\d+\. ', arbre), arbre
    fr.evaluate("() => renderEditor()")
    attendre(fr, "!!document.querySelector('#ed-sections label[data-arn=\"1\"]')", 'les numéros du redessin')
    assert fr.evaluate(lit) == d
    assert pg.errs == [], pg.errs


@needs_pw
def test_rp_le_resume_ne_passe_pas_sous_l_icone(browser, tmp_path):
    for w, h, touch in ((1366, 820, False), (1024, 800, False)):       # au téléphone, l'onglet n'a qu'une section, sans en-tête
        pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['rp'])
        fr = vue(pg, 'rp')
        d = fr.evaluate("""() => [...document.querySelectorAll('#panel > .ed-section .ed-head.ui-fa-on')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 0).map(h => {
          const ic = h.parentElement.querySelector('.ui-foldic').getBoundingClientRect(); const r = [...h.children].filter(x => !x.classList.contains('ui-foldic') && x.getBoundingClientRect().width).map(x => x.getBoundingClientRect().right);
          return [h.textContent.replace(/\\s+/g, ' ').trim(), Math.round(Math.max(0, ...r)), Math.round(ic.left)]; })""")
        assert d and all(droite <= icone for _t, droite, icone in d) and any('points' in t for t, _d, _i in d), (w, d)
        pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_dg_les_deux_rangees_d_une_unite(browser, tmp_path, w, h, touch):
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['dg'])
    fr = vue(pg, 'dg')
    if touch:
        fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"group\"]').click()")
    fr.evaluate(OUVRE_TOUT, '#editor')
    attendre_style_pose(fr)
    d = fr.evaluate("""() => [...document.querySelectorAll('#editor .li-u')].map(u => [...u.querySelectorAll('.li-grid')].map(g => { const r = g.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.right)]; }))""")
    assert d and all(len(u) == 2 and u[0] == u[1] and u[0][0] > 0 for u in d), d


@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (360, 800)])
def test_fc_au_telephone_la_tete_d_un_groupe(browser, tmp_path, w, h):
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=True, outils=['fc'])
    fr = vue(pg, 'fc')
    d = fr.evaluate("""() => { const h = document.querySelector('.fc-fhead'); const b = s => { const r = h.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right, r.height]; };
      return { titre: b('.fc-ftitle'), croix: b('.pk-x'), repli: b('.ui-foldic'), tags: [...h.querySelectorAll('.snap-flight-tag')].map(t => { const r = t.getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; }) }; }""")
    t, c, r = d['titre'], d['croix'], d['repli']
    milieu = lambda x: (x[0] + x[1]) / 2
    assert abs(milieu(t) - milieu(c)) <= 4 and abs(milieu(c) - milieu(r)) <= 1 and t[3] <= c[2] and c[3] <= r[2] + 1 and c[4] >= 44 and r[4] >= 44, d
    assert all(x[3] <= c[2] or x[0] >= t[1] for x in d['tags']), d
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_hq_et_rs_les_reprises(browser, tmp_path, w, h, touch):
    """HQ : le nom d'un groupe à 16 px à la machine ; RS : une section repliée qui porte un résumé garde 6 px au-dessus et au-dessous, sans chevauchement."""
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['rs', 'hq'])
    fr = vue(pg, 'hq')
    d = fr.evaluate("() => [...document.querySelectorAll('.snap-flight-header .pk-chk')].map(e => { const c = getComputedStyle(e); return [c.fontSize, c.fontFamily.indexOf('Courier Prime') >= 0]; })")
    assert d and all(x == ['16px', True] for x in d), d
    fr = vue(pg, 'rs')
    d = fr.evaluate("""() => [...document.querySelectorAll('#editor-panel > details.ed-section:not([open]) > summary')].map(s => { const u = s.querySelector('.ui-sum'); if (!u || !u.getClientRects().length) return null;
      const h = s.getBoundingClientRect(), t = s.querySelector('span:first-child').getBoundingClientRect(), r = u.getBoundingClientRect(); return [t.top - h.top, h.bottom - r.bottom, r.top - t.bottom]; }).filter(Boolean)""")
    assert d and all(a >= 5.5 and b >= 5.5 and c >= -0.5 for a, b, c in d), d
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_fc_la_place_est_une_case_comme_les_autres(browser, tmp_path, w, h, touch):
    """Un groupe qui a une base : la « Place » d'une unité et les « Places » du groupe, le libellé dans la case de 60 px, au-dessus de la liste ou du bouton."""
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['fc'])
    fr = vue(pg, 'fc')
    base = [o['v'] for o in fr.evaluate("() => fpBaseOptions(S.flights[0])") if o['v']][0]
    fr.evaluate("(v) => fpSetBase(S.flights[0], v)", base)
    attendre(fr, "!!document.querySelector('#editor-panel .fp-unit:not([hidden])')", 'la place de l’unité')
    fr.evaluate(OUVRE_TOUT, '#editor-panel')
    attendre_style_pose(fr)
    d = fr.evaluate("""() => ['.fp-unit', '.fp-places'].map(s => { const f = document.querySelector('#editor-panel ' + s), l = f.querySelector(':scope > label').getBoundingClientRect();
      const c = [...f.querySelectorAll('.tbm-trigger, select, .fp-planbtn')].find(e => e.getBoundingClientRect().width), r = c.getBoundingClientRect();
      return [s, r.height, l.top - r.top, r.top + parseFloat(getComputedStyle(c).paddingTop) - l.bottom]; })""")
    assert all(abs(hc - 60) <= 1 and dans >= 0 and dessous >= 0 for _s, hc, dans, dessous in d), d
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
def test_dg_nom_et_heure_des_horaires(browser, tmp_path, w, h, touch):
    """Une saisie sans libellé d'une liste : 44 px, le texte au milieu."""
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['dg'])
    fr = vue(pg, 'dg')
    fr.evaluate(OUVRE_TOUT, '#editor')
    attendre_style_pose(fr)
    d = fr.evaluate("""() => [...document.querySelectorAll('#editor .li-grid > .ed-field:not(:has(> label)) > input')].map(e => { const c = getComputedStyle(e); return [c.height, c.paddingTop, c.paddingBottom]; })""")
    assert d and all(hc == '44px' and haut == bas for hc, haut, bas in d), d


@needs_pw
@pytest.mark.parametrize('w,h,touch', ((1366, 820, False), (1024, 800, False)))
def test_rp_un_nom_de_onze_caracteres_tient(browser, tmp_path, w, h, touch):
    pg, frs = cinq(browser, tmp_path, w=w, h=h, touch=touch, outils=['rp'])
    fr = vue(pg, 'rp')
    attendre(fr, "!!document.querySelector('#panel .pt-row.pts input[data-k=\"name\"]')", 'les points')
    d = fr.evaluate("""() => [...document.querySelectorAll('#panel .pt-row.pts input[data-k="name"]')].filter(e => e.checkVisibility()).map(e => { e.value = 'KARAVOSTASI'; return [e.scrollWidth, e.clientWidth]; })""")
    assert d and all(tout <= case for tout, case in d), d


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_rp_le_focus_du_numero_choisi(browser, tmp_path, th):
    pg, frs = cinq(browser, tmp_path, th=th, outils=['rp'])
    fr = vue(pg, 'rp')
    attendre(fr, "!!document.querySelector('#panel .pt-row .pt-num')", 'les points')
    fr.locator('#panel .pt-row .pt-num').first.click()
    attendre(fr, "!!document.querySelector('#panel .pt-row.sel .pt-num')", 'le point choisi')
    attendre_style_pose(fr)
    pg.keyboard.press('Tab')        # le focus vient du clavier
    fr.evaluate("() => document.querySelector('#panel .pt-row.sel .pt-num').focus()")
    d = fr.evaluate(CONTOUR)
    assert d and d['ratio'] is not None and d['ratio'] >= 3, d


@needs_pw
def test_fc_l_emport_reste_en_grand_sur_un_grand_ecran(browser, tmp_path):
    """À 1 920 px, la feuille de droite garde au moins 900 px de contenu : le grand mode de l'emport, sous Archives comme sous Cold War OTAN."""
    pg, frs = cinq(browser, tmp_path, th='cw-nato', w=1920, h=1080, outils=['fc'])
    fr = vue(pg, 'fc')
    for th in ('cw-nato',) + ARCHIVES:
        theme(pg, frs, th)
        attendre_style_pose(fr)
        d = fr.evaluate("() => { renderRight(); return [CMP.small, colW(document.getElementById('col-right')), !!document.getElementById('cmp-wrap')]; }")
        assert d[0] is False and d[1] >= 900 and d[2], (th, d)
    assert pg.errs == [], pg.errs


DEBORD_PANNEAU = r"""(sel) => { const out = [], d = document.documentElement, p = document.querySelector(sel); if (d.scrollWidth > d.clientWidth + 1) out.push('page ' + d.scrollWidth + ' > ' + d.clientWidth);
  if (!p.checkVisibility() || !p.getBoundingClientRect().width) return out;
  if (p.scrollWidth > p.clientWidth + 1) out.push('panneau ' + p.scrollWidth + ' > ' + p.clientWidth);
  const R = p.getBoundingClientRect();
  for (const e of p.querySelectorAll('*')) { if (e.ownerSVGElement || !e.checkVisibility({ visibilityProperty: true })) continue; const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
    let coupe = false; for (let s = e.parentElement; s && s !== p; s = s.parentElement) if (getComputedStyle(s).overflowX !== 'visible') { coupe = true; break; }
    if (!coupe && (r.right > R.right + 1 || r.left < R.left - 1)) out.push(e.tagName + '#' + e.id + '.' + e.getAttribute('class')); }
  return out.slice(0, 6); }"""
LARGEURS = (1920, 1366, 1280, 1100, 1024, 1023, 820, 761, 760, 390, 360)


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('tid', CINQ)
def test_les_formulaires_ne_debordent_pas(browser, tmp_path, tid, lang):
    for touch, largeurs in ((False, LARGEURS[:7]), (True, LARGEURS[7:])):
        pg, frs = cinq(browser, tmp_path, lang=lang, w=largeurs[0], h=900, touch=touch, outils=[tid])
        fr = vue(pg, tid)
        for w in largeurs:
            pg.set_viewport_size({'width': w, 'height': 900})
            fr.evaluate(OUVRE_TOUT, PANNEAUX[tid])
            for th in ARCHIVES:
                theme(pg, frs, th)
                attendre_images(fr, 3)
                attendre_style_pose(fr)
                assert fr.evaluate(DEBORD_PANNEAU, PANNEAUX[tid]) == [], (w, th, fr.evaluate(DEBORD_PANNEAU, PANNEAUX[tid]))
        assert pg.errs == [], pg.errs
        pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_contrastes_des_formulaires(browser, tmp_path, th, w, h, touch):
    """Les cinq panneaux, sections ouvertes, HQ avec sa mission : 4,5 : 1 pour le texte, 3 : 1 pour le filet d'un champ."""
    pg, frs = cinq(browser, tmp_path, th=th, w=w, h=h, touch=touch)
    echecs = {}
    for tid in CINQ:
        fr = vue(pg, tid)
        fr.evaluate(OUVRE_TOUT, PANNEAUX[tid])
        attendre_images(fr, 3)
        attendre_style_pose(fr)
        for m in fr.evaluate(LISIBLE, DOCUMENTS):
            if m['quoi'] != 'filet':
                k = '%s %s' % (tid, th)
                if k not in MESURES or m['ratio'] < MESURES[k]['ratio']:
                    MESURES[k] = m
            if m['ratio'] < m['seuil']:
                echecs[(tid, m['el'], m['quoi'])] = (m['ratio'], m['fg'], m['fond'])
    assert echecs == {}, echecs
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_le_focus_dans_les_formulaires(browser, tmp_path, th):
    """Chaque élément d'un panneau qui prend le focus : un contour de 2 px à 3 : 1, que rien ne coupe sur les côtés."""
    pg, frs = cinq(browser, tmp_path, th=th)
    coupe = r"""() => { const e = document.activeElement, c = getComputedStyle(e), r = e.getBoundingClientRect(), x = Math.max(0, parseFloat(c.outlineOffset) + parseFloat(c.outlineWidth));
      for (let s = e.parentElement; s && s !== document.body; s = s.parentElement) { if (getComputedStyle(s).overflowX === 'visible') continue; const R = s.getBoundingClientRect();
        if (r.left - x < R.left - .5 || r.right + x > R.right + .5) return e.tagName + '#' + e.id + '.' + e.className + ' dans ' + s.id + '.' + s.className; }
      return null; }"""
    fautes = {}
    for tid in CINQ:
        fr = vue(pg, tid)
        fr.evaluate(OUVRE_TOUT, PANNEAUX[tid])
        attendre_style_pose(fr)
        pg.keyboard.press('Tab')
        n = fr.evaluate("(s) => { window.__f = [...document.querySelectorAll(s + ' :is(input, textarea, select, button, summary, a[href], [tabindex])')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 4 && !e.disabled && e.tabIndex >= 0); return window.__f.length; }", PANNEAUX[tid])
        assert n > 3, (tid, n)
        for i in range(n):
            fr.evaluate("(i) => window.__f[i].focus()", i)
            d, cp = fr.evaluate(CONTOUR), fr.evaluate(coupe)
            if not d or d['ratio'] is None or d['ratio'] < 3 or cp:
                fautes[(tid, d and d['nom'], cp)] = d and d['ratio']
    assert fautes == {}, fautes


@needs_pw
def test_le_panneau_du_bg_garde_sa_tete_sa_case_et_son_titre(browser):
    """Sous Archives, trois choses du panneau du BG sont lues : le texte de la tête, le corps, la graisse, la police et la hauteur de la première case d'une rangée, la police d'un titre de section."""
    pg, fr = bg_en(browser, 'archives-jour')
    d = fr.evaluate("""() => { const f = s => { const c = getComputedStyle(document.querySelector(s)); return [c.fontSize, c.fontWeight, c.fontFamily.split(',')[0].replace(/"/g, ''), c.height]; };
      return { tete: document.querySelector('#editor .ar-form').textContent.trim(), saisie: f('#editor .ed-field-row > .ed-field > input'), titre: f('#editor .ed-section > summary > span[data-i18n]')[2] }; }""")
    assert d == {'tete': 'Formulaire BG-1Rédaction du briefing', 'saisie': ['16px', '700', "'Courier Prime'".strip("'"), '60px'], 'titre': 'Barlow Condensed'}, d
    assert pg.errs == [], pg.errs


# ---------------------------------------------------------------- Les champs à état gardent leur couleur

SIGNAL = {'archives-jour': {'rouge': '#9a1e16', 'orange': '#8a4503'}, 'archives-nuit': {'rouge': '#ec7a6c', 'orange': '#e0a43c'}}
LIT_CHAMPS = """(sel) => [...document.querySelectorAll(sel)].filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 0).map(e => { const c = getComputedStyle(e);
  return { texte: c.color, filet: c.borderBottomColor, style: c.borderBottomStyle, large: parseFloat(c.borderBottomWidth), ratio: window.__contraste(e, c.color).ratio }; })"""


def signal(cible, sel, th, teinte, filet_seul=False):
    """Les champs visibles de `sel` : texte et filet à la couleur du signal, 4,5 : 1 sur la feuille."""
    cible.evaluate(CONTRASTE_JS)
    r = cible.evaluate(LIT_CHAMPS, sel)
    assert r, (sel, 'aucun champ visible')
    c = rgb(SIGNAL[th][teinte])
    for x in r:
        assert x['texte'] == c and x['filet'] == c and x['style'] != 'none' and x['large'] >= 1, (sel, th, x)
        assert x['ratio'] >= 4.5, (sel, th, x)
        MESURES['champ %s %s %s' % (th, teinte, sel)] = x


def toutes(fr):
    """Toutes les sections du panneau dépliées."""
    fr.evaluate("() => document.querySelectorAll('.ed-section').forEach(d => { if (d.tagName === 'DETAILS') d.open = true; else if (d.dataset.open !== 'true') d.querySelector('.ed-head').click(); })")


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_heures_orange_et_rouges_des_panneaux(browser, th):
    pg = shell_route(browser, 1280, 800)
    pose_theme(pg, th)
    fr = open_rp(pg)
    lock_two(fr, pg)
    nav_open(fr)
    set_margin(fr, 20)
    route_open(fr)
    signal(fr, '#panel input.pt-t.amb', th, 'orange')
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.has === true", 'la route a des heures')
    toutes(dg)
    signal(dg, '#editor input.pt-t.amb', th, 'orange')
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    nav_open(fr)
    set_margin(fr, 5)
    route_open(fr)
    signal(fr, '#panel input.pt-t.red', th, 'rouge')
    # la vitesse déduite, puis en erreur : la classe posée sur un vrai champ de la table
    for cls, teinte in (('gs-auto', 'orange'), ('gs-err', 'rouge')):
        fr.evaluate("(c) => { const e = document.querySelector('#panel .pt-row.pts input.in[class*=\"gs-\"]'); e.classList.remove('gs-dflt', 'gs-own', 'gs-auto', 'gs-err'); e.classList.add(c); }", cls)
        signal(fr, '#panel input.in.' + cls, th, teinte)
    open_dg(pg)
    attendre(dg, "!!document.querySelector('#editor input.pt-t.red')", 'l’heure rouge au DG', delai=15000)
    signal(dg, '#editor input.pt-t.red', th, 'rouge')
    assert pg.errs == [], pg.errs


@needs_pw
@pytest.mark.parametrize('th', ARCHIVES)
def test_les_champs_refuses_des_panneaux(browser, th):
    """DG : la date, une fréquence, la Mise en route tardive et son ⚠ ; FC : une fréquence hors bande ; BG : la date."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['dg', 'fc', 'bg'])
    theme(pg, frs, th)
    dg = montre(pg, 'dg')
    dg.evaluate("""() => { const c = curCard(); c.meta.date = 'abc'; const su = c.times.find(x => x.role === 'su'), to = c.times.find(x => x.role === 'to'); su.value = '11:00'; to.value = '09:45'; renderEditor(true); }""")
    toutes(dg)
    dg.evaluate("() => { const e = document.querySelector('#editor .rc-row.on .rc-freq input'); dgFreqMsg(e, 'x'); }")
    d = dg.locator('#editor [data-path="meta.date"]')
    d.fill('abc')
    signal(dg, '#editor [data-path="meta.date"].bad', th, 'rouge')
    signal(dg, '#editor .rc-freq input.bad', th, 'rouge')
    signal(dg, '#editor input.tm-redin', th, 'rouge')
    assert dg.evaluate("() => getComputedStyle(document.querySelector('#editor .tm-redw .tm-warn')).color") == rgb(SIGNAL[th]['rouge'])
    fc = montre(pg, 'fc')
    toutes(fc)
    fc.evaluate("() => document.querySelectorAll('#editor-panel details').forEach(d => { d.open = true; })")
    champ = fc.locator('#editor-panel .fc-ch input[data-k="chan"]:not([disabled])').first
    champ.scroll_into_view_if_needed()
    champ.fill('999.999')
    champ.press('Tab')
    attendre(fc, "!!document.querySelector('#editor-panel .fc-ch input.bad')", 'la fréquence refusée', delai=15000)
    signal(fc, '#editor-panel .fc-ch input[data-k="chan"].bad', th, 'rouge')       # la case « imprimer » du canal porte aussi la classe : rien à y colorer
    bg = montre(pg, 'bg')
    toutes(bg)
    bg.locator('#editor input[data-bind="meta.date"]').fill('abc')
    signal(bg, '#editor input[data-bind="meta.date"].bad', th, 'rouge')
    assert pg.errs == [], pg.errs
