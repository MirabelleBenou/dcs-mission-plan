"""La Salle des cartes : deux thèmes neufs (cartes-nuit, cartes-jour) pour toute la suite, l'accueil, le panneau et la page du Briefing Generator.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) à deux tailles de fenêtre au plus par cas : 1 366 x 820 (souris) et 390 x 844 (toucher) ; les contrôles passent par le DOM et le calcul
(couleurs calculées, contraste WCAG 2), jamais par une capture comparée au pixel.
MP_CARTES_OUT=<fichier> : les contrastes mesurés y sont écrits (JSON)."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_accueil_stable, attendre_theme  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, needs_pw  # noqa: E402,F401
from test_v3_nuit import ouvre_bg, empreinte, BASE_JOUR, APERCU_PRET, STATE_KEY, apercu_repos  # noqa: E402,F401

NUIT = dict(fond='#0d1626', surf='#132036', surf2='#1a2a45', filet='#2a3d5e', tx='#e9e4d6', tx2='#a9b4c6', fg_or='#d4af55', prim_bg='#d4af55', prim_fg='#0d1626', mag='#f07cc4', rouge='#ff7a6b',
            pg='#0f192c', pg_ink='#e9e4d6', pg_ink2='#a9b4c6', pg_rule='#2a3d5e', pg_head='#16243d')
JOUR = dict(fond='#e9e6dc', surf='#f6f4ee', surf2='#ece8de', filet='#c9c4b5', tx='#14213d', tx2='#4a5670', fg_or='#7d5f0e', prim_bg='#14213d', prim_fg='#f6f4ee', mag='#a3236f', rouge='#b3261e',
            pg='#fbfaf6', pg_ink='#14213d', pg_ink2='#4a5670', pg_rule='#cfcabb', pg_head='#eef0f3')
PAL = {'cartes-nuit': NUIT, 'cartes-jour': JOUR}
NEUFS = ('cartes-nuit', 'cartes-jour')
NOMS = {'fr': ['Salle des cartes · nuit', 'Salle des cartes · jour'], 'en': ['Chart room · night', 'Chart room · day']}
OUTILS = ('bg', 'dg', 'rp', 'fc', 'hq', 'rs')
TAILLES = ((1366, 820, False), (390, 844, True))
MESURES = []


def rgb(h):
    h = h.lstrip('#')
    return 'rgb(%d, %d, %d)' % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def lum(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


@pytest.fixture(scope='module', autouse=True)
def ecrit_mesures():
    yield
    out = os.environ.get('MP_CARTES_OUT')
    if out:
        Path(out).write_text(json.dumps(MESURES, ensure_ascii=False, indent=1), encoding='utf-8')


def pose_theme(pg, th):
    pg.evaluate("(t) => setTheme(t)", th)
    attendre_theme(pg, th)


# ---------------------------------------------------------------- Les deux thèmes : les options, le thème transmis, les polices

@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_deux_options_a_la_fin(browser, lang):
    """Les deux options, dans l'ordre, à leur place dans les listes du shell et des six outils, en français et en anglais ; le défaut reste Cold War OTAN."""
    pg = shell(browser, 1366, 820, lang=lang)
    frs = ouvre(pg, list(OUTILS))
    vals = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.value)")
    noms = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.textContent)")
    assert vals == ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit'], vals
    assert noms[4:6] == NOMS[lang], noms
    for tid, fr in frs.items():
        v = fr.evaluate("() => [...document.querySelectorAll('select option[data-i18n^=\"theme.\"]')].map(o => o.value)")
        n = fr.evaluate("() => [...document.querySelectorAll('select option[data-i18n^=\"theme.\"]')].map(o => o.textContent)")
        assert v == vals and n[4:6] == NOMS[lang], (tid, v, n)
    assert pg.evaluate("() => document.body.getAttribute('data-theme')") == 'cw-nato'
    assert pg.errs == [], pg.errs


@needs_pw
def test_le_theme_du_shell_passe_a_l_outil_et_l_inconnu_retombe(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg'])
    for th in NEUFS:
        theme(pg, frs, th)
        assert pg.evaluate("() => document.body.getAttribute('data-theme')") == th
        fr = montre(pg, 'bg')
        assert fr.evaluate("() => document.body.getAttribute('data-theme')") == th
        assert pg.evaluate("() => localStorage.getItem('theme_v1')") == th
    pg2 = shell(browser, 1366, 820, seed={'theme_v1': 'inconnu'})
    assert pg2.evaluate("() => document.body.getAttribute('data-theme')") == 'cw-nato'
    fr2 = ouvre(pg2, ['bg'])['bg']
    attendre(fr2, "document.body.getAttribute('data-theme') === 'cw-nato'", 'repli du BG', delai=15000)


@needs_pw
def test_les_trois_polices_se_chargent(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg'])
    theme(pg, frs, 'cartes-nuit')
    for cible in (pg, frs['bg']):
        r = cible.evaluate("""async () => { const f = ["400 16px 'B612'", "700 16px 'B612'", "400 16px 'B612 Mono'", "500 16px 'Barlow Condensed'", "600 16px 'Barlow Condensed'"];
          await Promise.all(f.map(x => document.fonts.load(x))); return f.map(x => document.fonts.check(x)); }""")
        assert r == [True] * 5, r


# ---------------------------------------------------------------- Les palettes et les jetons

@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_les_palettes_des_deux_themes(browser, th):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, list(OUTILS))
    theme(pg, frs, th)
    p = PAL[th]
    attendu = {'--c-fond': p['fond'], '--c-pg': p['pg'], '--mp-action': p['prim_bg']}
    for tid, cible in [('accueil', pg)] + list(frs.items()):
        v = cible.evaluate("(ks) => ks.map(k => getComputedStyle(document.body).getPropertyValue(k).trim().toLowerCase())", list(attendu))
        assert v == list(attendu.values()), (tid, th, v)
    # ni kraft, ni grain, ni balayage, ni rotation ; coins de 6 px
    d = frs['bg'].evaluate("() => { const cs = getComputedStyle(document.body); return [cs.getPropertyValue('--rad').trim(), cs.getPropertyValue('--grain').trim(), cs.getPropertyValue('--scan').trim(), cs.getPropertyValue('--rot').trim()]; }")
    assert d == ['6px', '0', '0', '0deg'], d


BASE_NATO = {
    'accueil': {'body_bg': 'rgb(26, 22, 16)', 'body_col': 'rgb(216, 201, 165)', 'h1_font': '"Stardos Stencil", Impact, sans-serif', 'h1_col': 'rgb(31, 28, 22)', 'rib_col': 'rgb(70, 63, 48)',
                'rib_font': '"Roboto Mono", "Courier New", monospace'},
    'outil': {'body_bg': 'rgb(26, 30, 16)', 'bar_img': 'linear-gradient(rgb(44, 50, 30) 0%, rgb(26, 30, 16) 100%)', 'bar_col': 'rgb(230, 220, 196)', 'bar_font': 'Oswald, "Arial Narrow", sans-serif',
              'sec_bg': 'rgba(20, 24, 12, 0.5)', 'sec_col': 'rgb(216, 201, 165)', 'sec_font': 'Oswald, "Arial Narrow", sans-serif', 'btn_col': 'rgb(230, 220, 196)'},
}
LIT_ACCUEIL = """() => { const g = (s, p) => { const e = document.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
  return { body_bg: g('body', 'backgroundColor'), body_col: g('body', 'color'), h1_font: g('.wall-head h1', 'fontFamily'), h1_col: g('.wall-head h1', 'color'), rib_col: g('.ribbon', 'color'), rib_font: g('.ribbon', 'fontFamily') }; }"""
LIT_OUTIL = """() => { const g = (s, p) => { const e = document.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
  return { body_bg: g('body', 'backgroundColor'), bar_img: g('.toolbar', 'backgroundImage'), bar_col: g('.toolbar .tb-brand-main', 'color'), bar_font: g('.toolbar .tb-brand-main', 'fontFamily'),
           sec_bg: g('.ed-section', 'backgroundColor'), sec_col: g('.ed-section', 'color'), sec_font: g('.ed-section', 'fontFamily'), btn_col: g('.toolbar .tb-btn', 'color') }; }"""


@needs_pw
def test_cold_war_otan_ne_bouge_pas(browser):
    """Sous Cold War OTAN, les couleurs et polices calculées de l'accueil, de la barre et du panneau sont celles de la base."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg', 'rp'])
    theme(pg, frs, 'cw-nato')
    assert pg.evaluate(LIT_ACCUEIL) == BASE_NATO['accueil']
    for tid in ('bg', 'dg', 'rp'):
        assert frs[tid].evaluate(LIT_OUTIL) == BASE_NATO['outil'], tid


# ---------------------------------------------------------------- L'accueil

CACHES = ".atmos, .soviet-star, .pin, .tape, .props, #bigstamp, .print .shot, .print .logo"


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES)
@pytest.mark.parametrize('th', NEUFS)
def test_accueil(browser, th, w, h, touch):
    pg = shell(browser, w, h, touch=touch, seed={'theme_v1': th})
    attendre_accueil_stable(pg)
    assert pg.evaluate("() => document.body.getAttribute('data-theme')") == th
    d = pg.evaluate("""(sel) => { const vis = e => e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().width > 0;
      const de = document.documentElement, h1 = document.querySelector('.wall-head h1'), rb = document.querySelector('.ribbon');
      const sym = [...document.querySelectorAll('.print .ct-sym')];
      return { caches: [...document.querySelectorAll(sel)].filter(vis).map(e => e.className || e.id), h1: h1.textContent, h1h: Math.round(h1.getBoundingClientRect().height), ribbon: rb.textContent.trim(),
        sym: sym.length, symVis: sym.filter(vis).length, rp: getComputedStyle(document.querySelector('#card-rp .ct-sym')).color, hq: getComputedStyle(document.querySelector('#card-hq .ct-sym')).color,
        sw: de.scrollWidth, cw: de.clientWidth, ticks: vis(document.querySelector('.ct-ticks')), route: vis(document.querySelector('.ct-route')),
        cta: Math.round(document.querySelector('.print .cta').getBoundingClientRect().height) }; }""", CACHES)
    assert d['caches'] == [], d
    assert d['h1'] == 'Mission Plan' and not d['ribbon'].startswith('/'), d
    assert d['sym'] == 6 and d['symVis'] == 6, d
    assert d['rp'] == rgb(PAL[th]['mag']) and d['hq'] != d['rp'], d
    assert d['sw'] <= d['cw'], d
    assert d['ticks'] is (w >= 760) and d['route'] is (w >= 760), d
    assert d['cta'] >= 44, d
    MESURES.append({'quoi': 'hauteur du titre de l\'accueil', 'theme': th, 'largeur': w, 'px': d['h1h']})
    # les autres thèmes gardent le titre en capitales et le ruban en « // »
    pose_theme(pg, 'cw-nato')
    t = pg.evaluate("() => [document.querySelector('.wall-head h1').textContent, document.querySelector('.ribbon').textContent.trim()]")
    assert t[0] == 'MISSION PLAN' and t[1].startswith('//'), t
    pose_theme(pg, th)
    assert pg.evaluate("() => document.querySelector('.wall-head h1').textContent") == 'Mission Plan'


# ---------------------------------------------------------------- Les titres du panneau du Briefing Generator

TITRES = "() => [...document.querySelectorAll('.ed-section > summary')].filter(e => e.checkVisibility()).map(e => e.textContent.replace(/\\s+/g, ' ').trim())"


@needs_pw
@pytest.mark.parametrize('lang,premier,radio', [('fr', 'En-tête', 'Plan radio'), ('en', 'Header', 'Radio plan')])
def test_titres_du_panneau(browser, lang, premier, radio):
    pg, fr = ouvre_bg(browser, lang=lang)
    fr.evaluate("() => setFormat('full')")
    theme(pg, {'bg': fr}, 'cartes-nuit')
    attendre(fr, "!/^[0-9][0-9] /.test(document.querySelector('.ed-section > summary').textContent.trim())", 'titres sans numéro', delai=15000)
    t = fr.evaluate(TITRES)
    assert t[0] == premier and not any(x[:3].strip().isdigit() or x[:2].isdigit() for x in t), t
    assert any(x.startswith('SITAC') for x in t) and any(x.startswith(radio) for x in t), t
    pose_theme(pg, 'cw-nato')
    attendre(fr, "/^01 /.test(document.querySelector('.ed-section > summary').textContent.trim())", 'titres numérotés', delai=15000)
    assert fr.evaluate(TITRES)[0] == ('01 EN-TÊTE' if lang == 'fr' else '01 HEADER')
    pose_theme(pg, 'cartes-jour')
    attendre(fr, "!/^[0-9][0-9] /.test(document.querySelector('.ed-section > summary').textContent.trim())", 'titres sans numéro (jour)', delai=15000)
    fr.evaluate("(l) => setLang(l)", 'en' if lang == 'fr' else 'fr')
    autre = 'Header' if lang == 'fr' else 'En-tête'
    attendre(fr, "document.querySelector('.ed-section > summary').textContent.trim().indexOf(arg) === 0", 'titre dans l\'autre langue', arg=autre, delai=15000)


# ---------------------------------------------------------------- La page de briefing

PAGE_JS = """async ([fmt, groupes]) => { setFormat(fmt);
  await new Promise(r => { const t = setInterval(() => { if (document.querySelectorAll('#preview .page').length >= 1 && !previewTimer) { clearInterval(t); r(); } }, 100); });
  await document.fonts.ready;
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));       /* la page est posée : polices chargées, deux images de rendu passées */
  const q = (s) => [...document.querySelectorAll('#preview ' + s)];
  const pgs = q('.page');
  return { pages: pgs.length, logos: pgs.map(p => p.querySelectorAll('.p-header-logo').length), h1: q('.p-header h1').map(e => e.textContent), sub: q('.p-sub').map(e => e.textContent),
    dt: q('.p-dmeta')[0] ? [...q('.p-dmeta')[0].querySelectorAll('dt')].map(e => e.textContent) : [], classif: q('.p-classif').length,
    secs: q('.p-section').map(e => e.textContent.trim()), subs: q('.p-subsection').map(e => e.textContent.trim()), foot: q('.p-footer').map(e => e.textContent.replace(/\\s+/g, ' ').trim()),
    tables: q('table').map(t => ({ c: t.className, cols: t.rows[0] ? t.rows[0].cells.length : 0, thead: t.querySelectorAll('thead').length })),
    metarRight: (() => { const m = document.querySelector('#preview .metar-line'); const c = m && m.closest('.p-2col'); return !!(c && [...c.children].indexOf(m.closest('.p-2col > div')) === 1); })() }; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_la_page_simple_et_complete(browser, lang):
    pg, fr = ouvre_bg(browser, lang=lang)
    theme(pg, {'bg': fr}, 'cartes-nuit')
    attendre(fr, "document.querySelectorAll('#preview .p-dmeta').length >= 1 && !previewTimer", 'la page refaite', delai=30000)
    page = 'page 1 sur ' if lang == 'fr' else 'page 1 of '
    groupes = 'Groupes' if lang == 'fr' else 'Groups'
    for fmt in ('simple', 'full'):
        d = fr.evaluate(PAGE_JS, [fmt, groupes])
        assert d['pages'] >= 2 and d['logos'] == [1] * d['pages'], (fmt, d['logos'])
        titre = fr.evaluate("() => (wingIsSet() ? wingConfig.wing.shortName + ' · ' : '') + 'Briefing'")
        assert set(d['h1']) == {titre}, (d['h1'], titre)
        assert d['sub'][0].startswith('Opération Steppe Wind · Mission M3' if lang == 'fr' else 'Operation Steppe Wind · Mission M3'), d['sub']
        assert d['dt'] == (['Opération', 'Mission', 'Date', 'Heure'] if lang == 'fr' else ['Operation', 'Mission', 'Date', 'Time']), d['dt']
        assert d['classif'] == d['pages']
        # le grand bandeau du nom de la mission n'est pas rendu ; la section « Aperçu Mission » reste (format complet)
        assert not any(s.upper().startswith('MISSION M3') for s in d['secs']), d['secs']
        if fmt == 'full':
            assert ('aperçu mission' if lang == 'fr' else 'mission overview') in [x.lower() for x in d['secs']], d['secs']
        assert d['foot'][0].startswith('DOC ') and d['foot'][0].endswith(page + str(d['pages'])), d['foot'][0]
        # les fréquences (3 colonnes) et les aérodromes (4 colonnes), sans ligne d'en-tête, dans les deux formats
        for classe, colonnes in (('radio-summary', 3), ('p-airfields', 4)):
            tab = [(t['cols'], t['thead']) for t in d['tables'] if t['c'] == classe]
            assert tab and set(tab) == {(colonnes, 0)}, (fmt, classe, tab)
        if fmt == 'simple':
            assert groupes in d['subs'] and d['subs'].index(groupes) < d['subs'].index('Fréquences' if lang == 'fr' else 'Frequencies'), d['subs']
            assert [t['thead'] for t in d['tables'] if t['c'] == 'p-flights'] == [1], d['tables']
            assert ('Aérodromes' if lang == 'fr' else 'Airfields') in d['subs'] and 'Terrains' not in d['subs'], d['subs']
            assert d['metarRight'] is True
    # les autres thèmes : l'ancien bandeau MISSION et l'ancienne mise en page
    pose_theme(pg, 'cw-nato')
    attendre(fr, "document.querySelectorAll('#preview .p-dmeta').length === 0 && !previewTimer", 'la page ancienne', delai=30000)
    d = fr.evaluate(PAGE_JS, ['simple', groupes])
    assert any(s.upper().startswith('MISSION') for s in d['secs']), d['secs']


# La casse de la page : les textes de la suite en casse de titre ; ce que l'utilisateur a tapé reste tel quel, sauf une valeur toute en capitales (casse de titre) ; le nom court du wing toujours tel que tapé
CASSE_POSE = """() => { state.meta.operation = 'STEPPE WIND'; state.meta.mission = 'M3'; wingConfig.wing.shortName = 'ALPHA WING';
  state.phases[0].title = 'Frappe sur le site SAM'; state.phases[1].title = 'DÉFENSE POLIS';
  state.annexes = [{ title: 'Carte IP/VP', caption: '', img: '' }, { title: '"STEPPE" PLAN', caption: '', img: '' }];
  state.cover.title = 'FRAPPE SUR SITE'; state.radioPlan.items[2].label = 'GROUPE UN'; state.radioPlan.items[4].label = 'Tactique FM'; schedulePreview(); }"""
CASSE_LIT = """() => { const q = (s) => [...document.querySelectorAll('#preview ' + s)];
  const marques = (e) => e.querySelectorAll('[data-bgk]').length;
  return { h1: [...new Set(q('.p-header h1').map(e => e.textContent))], sub: q('.p-sub').map(e => e.textContent)[0], subMarques: q('.p-sub').map(marques),
    secs: q('.p-section').map(e => e.textContent.trim()), reseaux: q('.radio-summary .rs-net > span').map(e => e.textContent),
    droite: q('.p-dmeta dd').slice(0, 2).map(e => [e.textContent, (e.querySelector('[data-bgp]') || {}).dataset ? e.querySelector('[data-bgp]').dataset.bgp : null]),
    imbriques: q('.rs-net [data-bgk] [data-bgk]').length, tdMarque: q('.rs-net').filter(e => e.hasAttribute('data-bgk')).length }; }"""


@needs_pw
def test_la_casse_des_valeurs_saisies(browser):
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, 'cartes-nuit')
    fr.evaluate(CASSE_POSE)
    fr.evaluate("() => setFormat('full')")
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 4 && !previewTimer && !!document.querySelector('#preview .p-dmeta')", 'le format complet refait', delai=30000)
    apercu_repos(fr)
    d = fr.evaluate(CASSE_LIT)
    assert d['h1'] == ['ALPHA WING · Briefing'], d['h1']                                       # le nom court du wing, tel que tapé
    assert d['sub'] == 'Opération Steppe Wind · Mission M3', d['sub']                          # une valeur toute en capitales : casse de titre
    for attendu in ('Mission 1 · Frappe sur le site SAM',                                      # une valeur avec minuscules : telle que tapée, sigle compris
                    'Mission 2 · Défense Polis', 'Annexe · Carte IP/VP', 'Annexe · "Steppe" Plan', 'Frappe Sur Site', 'Aperçu Mission'):
        assert attendu in d['secs'], (attendu, d['secs'])
    assert {'ATC', 'Mission', 'Groupe Un', 'Groupe 2', 'Tactique FM'} <= set(d['reseaux']), d['reseaux']
    # le sous-titre ne porte pas de repère de saisie ; le bloc de droite garde le sien et la valeur telle que tapée
    assert d['subMarques'] and set(d['subMarques']) == {0}, d['subMarques']
    assert d['droite'] == [['STEPPE WIND', 'meta.operation'], ['M3', 'meta.mission']], d['droite']
    # le libellé du réseau a son repère à lui : ni cellule marquée, ni repères imbriqués
    assert d['imbriques'] == 0 and d['tdMarque'] == 0, d
    # sous Cold War OTAN, la mise en capitales d'aujourd'hui
    pose_theme(pg, 'cw-nato')
    attendre(fr, "document.querySelectorAll('#preview .p-dmeta').length === 0 && !previewTimer", 'la page ancienne', delai=30000)
    secs = fr.evaluate("() => [...document.querySelectorAll('#preview .p-section')].map(e => e.textContent.trim())")
    assert 'MISSION 1 · FRAPPE SUR LE SITE SAM' in secs and 'ANNEXE · Carte IP/VP' in secs, secs
    assert pg.errs == [], pg.errs


@needs_pw
def test_la_saisie_sur_place_prend_les_blocs_neufs(browser):
    """Le bloc de droite de l'en-tête, le tableau des aérodromes et le pied d'une ligne sont des blocs de saisie : la boîte prend le bloc."""
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, 'cartes-nuit')
    attendre(fr, "!!document.querySelector('#preview .p-dmeta') && !previewTimer", 'la page refaite', delai=30000)
    r = fr.evaluate("""() => { const pris = (sel, marque) => { const a = document.querySelector('#preview ' + sel + ' ' + marque); const b = a && bgeBlock(a.closest('[data-bgk]')); return b ? b.className + '|' + b.tagName.toLowerCase() : null; };
      return [pris('.p-dmeta', '[data-bgk]'), pris('table.p-airfields', '[data-bgk]'), pris('.p-foot1', '[data-bgk]')]; }""")
    assert r == ['p-dmeta|dl', 'p-airfields|table', 'p-foot1|span'], r


def fonds(fr):
    return fr.evaluate("""() => { const g = (s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).backgroundColor : null; };
      return { body: g('body'), wrap: g('.preview-wrap'), page: g('#preview .page') }; }""")


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_l_impression_garde_son_blanc(browser, th):
    """Le fond de l'interface ne bat pas le blanc de l'impression (Briefing Generator et Datacard Generator) ; la page imprimée garde les couleurs de son mode."""
    pg, fr = ouvre_bg(browser)
    frs = ouvre(pg, ['dg'])
    theme(pg, {'bg': fr, 'dg': frs['dg']}, th)
    bg = montre(pg, 'bg')
    attendre(bg, APERCU_PRET, 'la page', delai=30000)
    ecran = fonds(bg)
    assert ecran['body'] == rgb(PAL[th]['fond']) and ecran['wrap'] == rgb(PAL[th]['fond']), ecran
    pg.emulate_media(media='print')
    try:
        imp = fonds(bg)
        assert imp['body'] == 'rgb(255, 255, 255)' and imp['wrap'] == 'rgb(255, 255, 255)', imp
        assert imp['page'] == rgb(PAL[th]['pg']), imp                                             # la page garde les couleurs de son mode (nuit : marine, jour : blanc de carte)
        assert bg.evaluate("() => getComputedStyle(document.querySelector('#preview .page')).boxShadow") == 'none'
        dg = montre(pg, 'dg')
        assert dg.evaluate("() => getComputedStyle(document.body).backgroundColor") == 'rgb(255, 255, 255)'
    finally:
        pg.emulate_media(media='screen')


TYPES_PANNEAU = """() => { const o = {}; for (const e of document.querySelectorAll('.editor input')) { const t = e.getAttribute('type') || 'text'; const cs = getComputedStyle(e);
  (o[t] = o[t] || []).push([cs.backgroundColor, cs.borderBottomStyle + ' ' + cs.borderBottomWidth, cs.borderRadius]); } return o; }"""


@needs_pw
def test_les_cases_et_les_selecteurs_du_panneau_gardent_leur_forme(browser):
    """Une case, un bouton radio, le sélecteur de couleur, le curseur et le choix de fichier ne prennent pas le champ à filet bas du panneau ; un champ de texte le prend."""
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, 'cartes-nuit')
    fr.evaluate("() => setFormat('full')")
    attendre(fr, "state.meta.format === 'full' && !previewTimer", 'le format complet posé', lu="[state.meta.format, !!previewTimer]"); apercu_repos(fr)
    t = fr.evaluate(TYPES_PANNEAU)
    MESURES.append({'quoi': 'types de champs du panneau (nombre)', 'types': {k: len(v) for k, v in t.items()}})
    assert 'text' in t and all(v[0] == rgb(NUIT['surf2']) and v[1] == 'solid 2px' for v in t['text']), t.get('text')
    for k in ('checkbox', 'radio', 'color', 'range', 'file'):
        for fond, bord, _ in t.get(k, []):
            assert bord != 'solid 2px', (k, fond, bord)
            if k not in ('checkbox', 'radio'):                       # la case dessinée a le fond des champs (--mp-field-bg), qui est ici celui du panneau
                assert fond != rgb(NUIT['surf2']), (k, fond, bord)


@needs_pw
def test_innerhtml_cold_war_otan_egal_a_la_base(browser):
    """Sous Cold War OTAN, l'innerHTML de #preview du BG (deux formats) et du DG est celui de la base, comme avant le lot."""
    pg, fr = ouvre_bg(browser)
    ouvre(pg, ['dg'])
    for fmt in ('simple', 'full'):
        fr = montre(pg, 'bg')
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
        apercu_repos(fr)
        assert empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['bg_' + fmt], fmt
    dg = montre(pg, 'dg')
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1", 'DG', delai=30000)
    apercu_repos(dg)
    assert empreinte(dg.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['dg']


# toute couleur de la page est une couleur de la page de son mode (jamais la nuit des autres thèmes, ni le papier de Cold War OTAN)
COULEURS_JS = """() => { const hex = (s) => { const m = s.match(/rgba?\\(([^)]*)\\)/); if (!m) return null; const p = m[1].split(',').map(Number); if (p.length > 3 && p[3] < 1) return null; return '#' + p.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join(''); };
  const out = {}; for (const e of document.querySelectorAll('#preview .page *')) { if (e.closest('svg, img, .threat-chip') || !e.checkVisibility()) continue; const cs = getComputedStyle(e);
    const note = (k, v) => { if (v) (out[k + ' ' + v] = out[k + ' ' + v] || []).push(e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]); };
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) note('texte', hex(cs.color));
    note('fond', hex(cs.backgroundColor)); for (const s of ['Top', 'Right', 'Bottom', 'Left']) if (cs['border' + s + 'Width'] !== '0px' && cs['border' + s + 'Style'] !== 'none') note('trait', hex(cs['border' + s + 'Color'])); }
  const pg = document.querySelector('#preview .page'); return { couleurs: out, fondPage: hex(getComputedStyle(pg).backgroundColor), mode: document.getElementById('preview').getAttribute('data-mode') }; }"""


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
@pytest.mark.parametrize('mode', ['night', 'day'])
def test_format_complet_les_couleurs_de_la_page_du_mode(browser, th, mode):
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, th)
    fr.evaluate("(m) => { setFormat('full'); setMode(m); }", mode)
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 2 && !previewTimer && (document.getElementById('preview').getAttribute('data-mode') === 'night') === (arg === 'night')", 'le format complet', arg=mode, delai=30000)
    apercu_repos(fr)
    p = PAL['cartes-nuit' if mode == 'night' else 'cartes-jour']
    permis = {p[k] for k in ('pg', 'pg_ink', 'pg_ink2', 'pg_rule', 'pg_head', 'fg_or', 'rouge')}
    r = fr.evaluate(COULEURS_JS)
    assert r['fondPage'] == p['pg'], r['fondPage']
    assert (r['mode'] == 'night') is (mode == 'night')
    hors = {k: v[:3] for k, v in r['couleurs'].items() if k.split(' ')[1] not in permis}
    assert hors == {}, hors


# ---------------------------------------------------------------- Le mode de la page

def clique_mode(fr, mode):
    if not fr.evaluate("() => !!document.querySelector('.dsp-panel') && document.querySelector('.dsp-panel').checkVisibility()"):
        fr.click('#btn-display')
        attendre(fr, "!!document.querySelector('.dsp-panel [data-mode]')", 'le panneau Affichage', delai=15000)
    fr.click('.dsp-panel [data-mode="%s"]' % mode)
    attendre(fr, "!previewTimer && (document.getElementById('preview').getAttribute('data-mode') === 'night') === (arg === 'night')", "la page refaite dans le mode %s" % mode, lu="[!!previewTimer, document.getElementById('preview').getAttribute('data-mode')]", arg=mode); apercu_repos(fr)


def etat(fr):
    return fr.evaluate("() => ({ attr: document.getElementById('preview').getAttribute('data-mode'), mode: state.meta.mode === undefined ? null : state.meta.mode, bg: getComputedStyle(document.querySelector('#preview .page')).backgroundColor })")


@needs_pw
@pytest.mark.parametrize('th,defaut,autre', [('cartes-nuit', 'night', 'day'), ('cartes-jour', 'day', 'night'), ('cw-nato', 'day', 'night')])
def test_le_mode(browser, th, defaut, autre):
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, th)
    attendre(fr, APERCU_PRET, 'la page', delai=30000)
    apercu_repos(fr)
    pj, pn = PAL['cartes-jour']['pg'], PAL['cartes-nuit']['pg']
    e = etat(fr)
    if th.startswith('cartes-'):
        assert e['mode'] is None and (e['attr'] == 'night') is (defaut == 'night') and e['bg'] == rgb(pn if defaut == 'night' else pj), e
    # le choix qui diffère du défaut écrit la clé ; le retour au défaut l'efface
    clique_mode(fr, autre)
    e = etat(fr)
    assert e['mode'] == autre and (e['attr'] == 'night') is (autre == 'night'), e
    if th.startswith('cartes-'):
        assert e['bg'] == rgb(pn if autre == 'night' else pj), e         # la page prend les couleurs de son mode, pas celles de l'interface
    clique_mode(fr, defaut)
    e = etat(fr)
    assert e['mode'] is None and (e['attr'] == 'night') is (defaut == 'night'), e
    assert 'mode' not in json_etat(fr)['meta']
    assert pg.errs == [], pg.errs


def json_etat(fr):
    return json.loads(fr.evaluate("(k) => localStorage.getItem(k)", STATE_KEY))


@needs_pw
@pytest.mark.parametrize('th,mode', [('cartes-nuit', None), ('cartes-nuit', 'day'), ('cartes-jour', 'night')])
def test_le_clone_d_export(browser, th, mode):
    """Le clone d'export porte la structure de la page et les couleurs du mode (nuit si bgIsNight())."""
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, th)
    if mode:
        fr.evaluate("(m) => setMode(m)", mode)
    attendre(fr, APERCU_PRET, 'la page', delai=30000)
    apercu_repos(fr)
    fr.evaluate("""() => { const orig = window.html2canvas; window.__clones = []; window.html2canvas = (el, o) => { const cs = getComputedStyle(el);
      window.__clones.push({ mode: el.getAttribute('data-mode'), bg: cs.backgroundColor, dmeta: el.querySelectorAll('.p-dmeta dt').length, logos: el.querySelectorAll('.p-header-logo').length,
        foot: (el.querySelector('.p-footer') || {}).textContent || '', cls: el.className }); return orig(el, o); }; }""")
    fr.evaluate("async () => { await renderPageToPng(document.querySelector('#preview .page')); }")
    c = fr.evaluate("() => window.__clones[window.__clones.length - 1]")
    nuit = (mode == 'night') or (mode is None and th == 'cartes-nuit')
    assert (c['mode'] == 'night') is nuit and 'page--for-png' in c['cls'], c
    assert c['bg'] == rgb(PAL['cartes-nuit' if nuit else 'cartes-jour']['pg']), c
    assert c['dmeta'] == 4 and c['logos'] == 1 and 'page 1 sur' in c['foot'], c


# ---------------------------------------------------------------- Les autres outils

@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_les_autres_outils(browser, th):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['dg', 'rp', 'fc', 'rs', 'hq', 'bg'])
    theme(pg, frs, th)
    p = PAL[th]
    for tid in ('dg', 'rp', 'fc'):
        bg = frs[tid].evaluate("() => getComputedStyle(document.querySelector('.toolbar')).backgroundColor")
        assert bg == rgb(p['surf']), (tid, bg)
    classif = {}
    for tid, fr in frs.items():
        c = fr.evaluate("() => { const e = document.querySelector('.toolbar .tb-classif'); return e ? getComputedStyle(e).color : null; }")
        if c is not None:
            classif[tid] = c
    assert classif and set(classif.values()) == {rgb(p['rouge'])}, classif
    # la datacard prend ses jetons --dc-* du mode du thème (nuit sous cartes-nuit, jour sous cartes-jour) ; la fiche de la route du FC garde la palette de document de Cold War OTAN
    dg = frs['dg']
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1", 'la datacard', delai=30000)
    v = dg.evaluate("() => { const cs = getComputedStyle(document.querySelector('#preview .dc-page')); return ['--dc-pg', '--dc-ink', '--dc-alt', '--dc-acc'].map(k => cs.getPropertyValue(k).trim().toLowerCase()); }")
    assert v == {'cartes-nuit': ['#0f192c', '#e9e4d6', '#16243d', '#d4af55'], 'cartes-jour': ['#fbfaf6', '#14213d', '#eef0f3', '#7d5f0e']}[th], v
    fr = montre(pg, 'fc')
    fr.evaluate("() => document.querySelector('.fc-flight .fc-route .fc-see').click()")        # la route de l'exemple : la fiche s'ouvre
    attendre(fr, "!!document.querySelector('#rt-paper')", 'la fiche de la route', delai=15000)
    fc = fr.evaluate("() => getComputedStyle(document.querySelector('#rt-paper')).getPropertyValue('--paper-light').trim().toLowerCase()")
    assert fc == '#e3d6b5', fc


@needs_pw
def test_l_avertissement_sous_le_jour(browser):
    """Le texte d'un avertissement prend #8a4503 sous cartes-jour (4,5 : 1 au moins sur fond, surface et surface 2) ; sous cartes-nuit et Cold War OTAN, il ne change pas."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['fc'])
    fr = frs['fc']
    mk = "() => { const h = document.createElement('div'); h.className = 'fc-block'; h.innerHTML = '<span class=\"cmp-over\">a</span><p class=\"ui-avert\">b</p><span class=\"fc-msg\">c</span>'; document.body.appendChild(h); " \
         "const r = [...h.children].map(e => getComputedStyle(e).color); h.remove(); return r; }"
    theme(pg, frs, 'cartes-jour')
    assert fr.evaluate(mk) == ['rgb(138, 69, 3)'] * 3
    for fond in ('fond', 'surf', 'surf2'):
        assert ratio('#8a4503', JOUR[fond]) >= 4.5, fond
    MESURES.append({'quoi': 'avertissement #8a4503', 'plus_bas': round(min(ratio('#8a4503', JOUR[f]) for f in ('fond', 'surf', 'surf2')), 2)})
    theme(pg, frs, 'cartes-nuit')
    assert fr.evaluate(mk)[1] == 'rgb(232, 128, 106)'
    theme(pg, frs, 'cw-nato')
    assert fr.evaluate(mk)[1] == 'rgb(232, 128, 106)'


# ---------------------------------------------------------------- Lisibilité

PAIRES = (('tx', 'fond'), ('tx', 'surf'), ('tx', 'surf2'), ('tx2', 'fond'), ('tx2', 'surf'), ('tx2', 'surf2'), ('prim_fg', 'prim_bg'), ('fg_or', 'surf'), ('mag', 'surf'), ('rouge', 'surf'),
          ('pg_ink', 'pg'), ('pg_ink', 'pg_head'), ('pg_ink2', 'pg'), ('pg_ink2', 'pg_head'), ('rouge', 'pg'))
CLES = {'fond': '--c-fond', 'surf': '--c-surf', 'surf2': '--c-surf2', 'tx': '--c-tx', 'tx2': '--c-tx2', 'fg_or': '--c-or', 'prim_bg': '--c-prim-bg', 'prim_fg': '--c-prim-fg', 'mag': '--c-mag',
        'rouge': '--c-rouge', 'pg': '--c-pg', 'pg_ink': '--c-pg-ink', 'pg_ink2': '--c-pg-ink2', 'pg_head': '--c-pg-head'}


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_lisibilite_accueil_et_bg(browser, th):
    pa = shell(browser, 1366, 820, seed={'theme_v1': th})
    attendre_accueil_stable(pa)
    pg, fr = ouvre_bg(browser)
    theme(pg, {'bg': fr}, th)
    for ou, cible in (('accueil', pa), ('bg', fr)):
        v = cible.evaluate("(ks) => Object.fromEntries(ks.map(k => [k, getComputedStyle(document.body).getPropertyValue(k).trim().toLowerCase()]))", list(CLES.values()))
        bas = (99, None)
        for a, b in PAIRES:
            r = ratio(v[CLES[a]], v[CLES[b]])
            assert r >= 4.5, (ou, th, a, b, v[CLES[a]], v[CLES[b]], round(r, 2))
            bas = min(bas, (r, '%s/%s' % (a, b)))
        MESURES.append({'ou': ou, 'theme': th, 'paire_la_plus_basse': bas[1], 'ratio': round(bas[0], 2)})
    # le texte réellement peint (accueil : titre, ruban, cartes ; BG : titres du panneau, titre de la page)
    bas = pa.evaluate("""() => { const o = []; for (const s of ['.wall-head h1', '.ribbon', '.print .ptitle', '.print .pdesc', '.print .pstatus']) { const e = document.querySelector(s); if (e && e.checkVisibility()) o.push([s, window.__contraste(e).ratio]); } return o; }""")
    assert len(bas) == 5 and all(r >= 4.5 for s, r in bas), bas
    MESURES.append({'ou': 'accueil texte peint', 'theme': th, 'ratio': min(r for s, r in bas)})
    attendre(fr, "!!document.querySelector('#preview .p-title h1') && !previewTimer", 'la page', delai=30000)
    bas = fr.evaluate("""() => { const o = []; for (const s of ['.ed-section > summary', '#preview .p-title h1', '#preview .p-subsection', '#preview .p-footer']) { const e = document.querySelector(s); if (e && e.checkVisibility()) o.push([s, window.__contraste(e).ratio]); } return o; }""")
    assert len(bas) == 4 and all(r >= 4.5 for s, r in bas), bas
    MESURES.append({'ou': 'bg texte peint', 'theme': th, 'ratio': min(r for s, r in bas)})


@needs_pw
def test_cibles_au_toucher_et_focus(browser):
    pg = shell(browser, 390, 844, touch=True, seed={'theme_v1': 'cartes-nuit'})
    attendre_accueil_stable(pg)
    h = pg.evaluate("() => [...document.querySelectorAll('.print .cta, #theme-sel, .tbm-trigger')].filter(e => e.checkVisibility()).map(e => Math.round(e.getBoundingClientRect().height))")
    assert h and min(h) >= 44, h
    f = pg.evaluate("() => { const e = document.querySelector('#card-bg'); e.focus(); const cs = getComputedStyle(e); return [cs.outlineStyle, cs.outlineWidth, cs.boxShadow]; }")
    assert f[0] != 'none' and f[1] != '0px' or f[2] != 'none', f
