"""La Salle des cartes, suite : le panneau des cinq autres outils (DG, FC, RS, RP, HQ), la datacard et son mode Jour | Nuit, l'annexe du Briefing Generator.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) à deux tailles de fenêtre au plus par cas : 1 366 x 820 (souris) et 390 x 844 (toucher) ; les contrôles passent par le DOM et le calcul
(couleurs calculées, contraste WCAG 2), jamais par une capture comparée au pixel. Un processus par fichier (pas de xdist).
MP_CARTES2_OUT=<fichier> : les contrastes mesurés (le plus bas de chaque outil et thème) y sont écrits (JSON)."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_style_pose  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, needs_pw  # noqa: E402,F401
from test_v3_cartes import PAL, NEUFS, rgb, ratio  # noqa: E402,F401
from test_v3_nuit import ouvre_bg, empreinte, BASE_JOUR, APERCU_PRET, apercu_repos  # noqa: E402,F401
from test_dg_saisie import in_place, value_is, editor_type  # noqa: E402,F401
import miz_fixture  # noqa: E402

MESURES = []
JETONS = {
    'night': {'--dc-pg': '#0f192c', '--dc-ink': '#e9e4d6', '--dc-alt': '#16243d', '--dc-acc': '#d4af55', '--dc-hi': '#ff7a6b', '--dc-mod': '#e0a43c', '--dc-lo': '#7fcf9a', '--dc-rule': '#2a3d5e', '--dc-bd': '#2a3d5e', '--dc-dot': '#2a3d5e',
              '--dc-muted': '#a9b4c6'},
    'day': {'--dc-pg': '#fbfaf6', '--dc-ink': '#14213d', '--dc-alt': '#eef0f3', '--dc-acc': '#7d5f0e', '--dc-hi': '#b3261e', '--dc-mod': '#8a4503', '--dc-lo': '#2a6b45', '--dc-rule': '#cfcabb', '--dc-bd': '#cfcabb', '--dc-dot': '#cfcabb',
            '--dc-muted': '#4a5670'},
}
PAIRES = (('--dc-ink', '--dc-pg'), ('--dc-muted', '--dc-pg'), ('--dc-acc', '--dc-pg'), ('--dc-hi', '--dc-pg'), ('--dc-mod', '--dc-pg'), ('--dc-lo', '--dc-pg'),
          ('--dc-ink', '--dc-alt'), ('--dc-muted', '--dc-alt'), ('--dc-acc', '--dc-alt'), ('--dc-hi', '--dc-alt'), ('--dc-mod', '--dc-alt'), ('--dc-lo', '--dc-alt'))
LANGUES = ('fr', 'en')
OUTILS5 = ('dg', 'fc', 'rs', 'rp', 'hq')
# le premier titre de section de chaque outil
TITRE = {'dg': 'details:not(.ui-impbox) > summary.ui-fold-head > span:first-child',      # la boîte « Importer » (lot mp-lde-fichiers) n'est pas une section
          'rs': 'summary.ui-fold-head > span:first-child', 'hq': 'summary.ui-fold-head > span:first-child', 'fc': 'summary.fc-bh', 'rp': '.ed-title'}

# Les valeurs calculées du panneau du Briefing Generator dans la base du lot, sous chacun des deux thèmes : la règle du panneau, déplacée dans ui_block.py, ne les change pas.
BG_PANNEAU = {
  'cartes-nuit': [
    '.editor | backgroundColor = rgb(19, 32, 54)',
    '.editor | color = rgb(233, 228, 214)',
    '.editor | borderRightWidth = 1px',
    '.editor | borderRightColor = rgb(42, 61, 94)',
    '.editor | paddingBottom = 80px',
    'details.ed-section | backgroundColor = rgba(0, 0, 0, 0)',
    'details.ed-section | borderBottomWidth = 1px',
    'details.ed-section | borderBottomColor = rgb(42, 61, 94)',
    'details.ed-section | borderTopWidth = 0px',
    'details.ed-section | marginBottom = 0px',
    '.editor .ui-fold-head | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor .ui-fold-head | backgroundImage = none',
    '.editor .ui-fold-head | minHeight = 52px',
    '.editor .ui-fold-head | paddingLeft = 18px',
    '.editor .ui-fold-head | paddingRight = 18px',
    '.editor .ui-fold-head | borderBottomWidth = 0px',
    '.editor .ui-fold-head > span:first-child | fontFamily = B612, sans-serif',
    '.editor .ui-fold-head > span:first-child | fontWeight = 700',
    '.editor .ui-fold-head > span:first-child | fontSize = 16px',
    '.editor .ui-fold-head > span:first-child | textTransform = none',
    '.editor .ui-fold-head > span:first-child | letterSpacing = normal',
    '.editor .ui-fold-head > span:first-child | color = rgb(233, 228, 214)',
    '.editor input[type=text] | backgroundColor = rgb(26, 42, 69)',
    '.editor input[type=text] | color = rgb(233, 228, 214)',
    '.editor input[type=text] | borderBottomWidth = 2px',
    '.editor input[type=text] | borderBottomColor = rgb(42, 61, 94)',
    '.editor input[type=text] | borderTopWidth = 0px',
    '.editor input[type=text] | borderLeftWidth = 0px',
    '.editor input[type=text] | fontFamily = B612, sans-serif',
    '.editor input[type=text] | borderTopLeftRadius = 4px',
    '.editor textarea | backgroundColor = rgb(26, 42, 69)',
    '.editor textarea | borderBottomWidth = 2px',
    '.editor textarea | borderBottomColor = rgb(42, 61, 94)',
    '.editor textarea | fontFamily = B612, sans-serif',
    '.editor label | fontFamily = B612, sans-serif',
    '.editor label | fontSize = 12px',
    '.editor label | fontWeight = 400',
    '.editor label | color = rgb(169, 180, 198)',
    '.editor label | textTransform = none',
    '.editor label | letterSpacing = normal',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | color = rgb(233, 228, 214)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopColor = rgb(42, 61, 94)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopWidth = 1px',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopLeftRadius = 4px',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | fontFamily = B612, sans-serif',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | textTransform = none',
    '.editor .ui-foldic | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor .ui-foldic | color = rgb(169, 180, 198)',
    '.editor .ui-foldic | borderLeftWidth = 0px',
    '.editor .ui-sum | fontFamily = "Roboto Mono", "Courier New", monospace',
    '.editor .ui-sum | fontSize = 12px',
    '.editor .ui-sum | fontWeight = 400',
    '.editor .ui-sum | color = rgb(169, 180, 198)',
    '.editor .ui-sum | textTransform = none',
    '.editor select | absent',
    '.editor p | absent',
  ],
  'cartes-jour': [
    '.editor | backgroundColor = rgb(246, 244, 238)',
    '.editor | color = rgb(20, 33, 61)',
    '.editor | borderRightWidth = 1px',
    '.editor | borderRightColor = rgb(201, 196, 181)',
    '.editor | paddingBottom = 80px',
    'details.ed-section | backgroundColor = rgba(0, 0, 0, 0)',
    'details.ed-section | borderBottomWidth = 1px',
    'details.ed-section | borderBottomColor = rgb(201, 196, 181)',
    'details.ed-section | borderTopWidth = 0px',
    'details.ed-section | marginBottom = 0px',
    '.editor .ui-fold-head | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor .ui-fold-head | backgroundImage = none',
    '.editor .ui-fold-head | minHeight = 52px',
    '.editor .ui-fold-head | paddingLeft = 18px',
    '.editor .ui-fold-head | paddingRight = 18px',
    '.editor .ui-fold-head | borderBottomWidth = 0px',
    '.editor .ui-fold-head > span:first-child | fontFamily = B612, sans-serif',
    '.editor .ui-fold-head > span:first-child | fontWeight = 700',
    '.editor .ui-fold-head > span:first-child | fontSize = 16px',
    '.editor .ui-fold-head > span:first-child | textTransform = none',
    '.editor .ui-fold-head > span:first-child | letterSpacing = normal',
    '.editor .ui-fold-head > span:first-child | color = rgb(20, 33, 61)',
    '.editor input[type=text] | backgroundColor = rgb(236, 232, 222)',
    '.editor input[type=text] | color = rgb(20, 33, 61)',
    '.editor input[type=text] | borderBottomWidth = 2px',
    '.editor input[type=text] | borderBottomColor = rgb(201, 196, 181)',
    '.editor input[type=text] | borderTopWidth = 0px',
    '.editor input[type=text] | borderLeftWidth = 0px',
    '.editor input[type=text] | fontFamily = B612, sans-serif',
    '.editor input[type=text] | borderTopLeftRadius = 4px',
    '.editor textarea | backgroundColor = rgb(236, 232, 222)',
    '.editor textarea | borderBottomWidth = 2px',
    '.editor textarea | borderBottomColor = rgb(201, 196, 181)',
    '.editor textarea | fontFamily = B612, sans-serif',
    '.editor label | fontFamily = B612, sans-serif',
    '.editor label | fontSize = 12px',
    '.editor label | fontWeight = 400',
    '.editor label | color = rgb(74, 86, 112)',
    '.editor label | textTransform = none',
    '.editor label | letterSpacing = normal',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | color = rgb(20, 33, 61)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopColor = rgb(201, 196, 181)',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopWidth = 1px',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | borderTopLeftRadius = 4px',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | fontFamily = B612, sans-serif',
    '.editor button:not(.ui-foldic):not(.ed-btn-icon) | textTransform = none',
    '.editor .ui-foldic | backgroundColor = rgba(0, 0, 0, 0)',
    '.editor .ui-foldic | color = rgb(74, 86, 112)',
    '.editor .ui-foldic | borderLeftWidth = 0px',
    '.editor .ui-sum | fontFamily = "Roboto Mono", "Courier New", monospace',
    '.editor .ui-sum | fontSize = 12px',
    '.editor .ui-sum | fontWeight = 400',
    '.editor .ui-sum | color = rgb(74, 86, 112)',
    '.editor .ui-sum | textTransform = none',
    '.editor select | absent',
    '.editor p | absent',
  ],
}


BG_PANNEAU_JS = """() => {
  document.querySelectorAll('.editor details').forEach(d => { d.open = true; });
  const pick = (s) => [...document.querySelectorAll(s)].find(e => e.offsetParent !== null);
  const P = {
    '.editor': ['backgroundColor', 'color', 'borderRightWidth', 'borderRightColor', 'paddingBottom'],
    'details.ed-section': ['backgroundColor', 'borderBottomWidth', 'borderBottomColor', 'borderTopWidth', 'marginBottom'],
    '.editor .ui-fold-head': ['backgroundColor', 'backgroundImage', 'minHeight', 'paddingLeft', 'paddingRight', 'borderBottomWidth'],
    '.editor .ui-fold-head > span:first-child': ['fontFamily', 'fontWeight', 'fontSize', 'textTransform', 'letterSpacing', 'color'],
    '.editor input[type=text]': ['backgroundColor', 'color', 'borderBottomWidth', 'borderBottomColor', 'borderTopWidth', 'borderLeftWidth', 'fontFamily', 'borderTopLeftRadius'],
    '.editor textarea': ['backgroundColor', 'borderBottomWidth', 'borderBottomColor', 'fontFamily'],
    '.editor label': ['fontFamily', 'fontSize', 'fontWeight', 'color', 'textTransform', 'letterSpacing'],
    '.editor button:not(.ui-foldic):not(.ed-btn-icon)': ['backgroundColor', 'color', 'borderTopColor', 'borderTopWidth', 'borderTopLeftRadius', 'fontFamily', 'textTransform'],
    '.editor .ui-foldic': ['backgroundColor', 'color', 'borderLeftWidth'],
    '.editor .ui-sum': ['fontFamily', 'fontSize', 'fontWeight', 'color', 'textTransform'],
    '.editor select': ['backgroundColor', 'borderBottomWidth', 'fontFamily'],
    '.editor p': ['color'],
  };
  const out = [];
  for (const s in P) { const e = pick(s); if (!e) { out.push(s + ' | absent'); continue; } const cs = getComputedStyle(e); P[s].forEach(k => out.push(s + ' | ' + k + ' = ' + cs[k])); }
  return out;
}"""

# Le premier titre : son texte et ce qu'il porte
TITRE_JS = """(sel) => { const e = [...document.querySelectorAll(sel)].find(x => x.getClientRects().length); if (!e) return null; const c = getComputedStyle(e);
  return { text: e.textContent.trim(), tt: c.textTransform, ls: c.letterSpacing, ff: c.fontFamily, fw: c.fontWeight, fs: c.fontSize }; }"""
# Les têtes de section : aucune ne porte un fond ni un dégradé ; la section du premier titre porte un filet bas --c-filet
TETES_JS = """() => { const bad = []; document.querySelectorAll('.ui-fold-head, .fc-bh').forEach(h => { if (!h.getClientRects().length) return; const c = getComputedStyle(h);
  if ((c.backgroundColor !== 'rgba(0, 0, 0, 0)' && c.backgroundColor !== 'transparent') || c.backgroundImage !== 'none') bad.push([h.className, c.backgroundColor, c.backgroundImage]); }); return bad; }"""
SECTION_JS = """(sel) => { const t = [...document.querySelectorAll(sel)].find(x => x.getClientRects().length); const s = t && t.closest('details, .ed-section, .fc-block'); if (!s) return null; const c = getComputedStyle(s);
  return { cls: s.className, bb: c.borderBottomWidth, bc: c.borderBottomColor, bg: c.backgroundColor, bt: c.borderTopWidth, bl: c.borderLeftWidth }; }"""
# Le premier champ de texte visible, les sections ouvertes
CHAMP_JS = """() => { document.querySelectorAll('.editor details, .panel details, details.ed-section').forEach(d => { d.open = true; });
  const e = [...document.querySelectorAll(':is(.editor, .panel) :is(input:not([type]), input[type=text], input[type=number], textarea)')].find(x => x.getClientRects().length && !x.disabled && !x.readOnly);
  if (!e) return null; const c = getComputedStyle(e), r = { bg: c.backgroundColor, bb: c.borderBottomWidth, bc: c.borderBottomColor, bt: c.borderTopWidth, bl: c.borderLeftWidth, br: c.borderRightWidth, h: Math.round(e.getBoundingClientRect().height), ff: c.fontFamily };
  e.focus(); r.focus = getComputedStyle(e).borderBottomColor; return r; }"""
# Le contraste des textes visibles d'un outil (le panneau et ce qui l'entoure, hors documents et cartes), le plus bas
TEXTES_JS = """() => { let pire = 99, qui = null, n = 0; const skip = '.rt-paper, .rt-mini, .rt-thumb, .kb-mini, .cmp-view, .cmp-credit, .cmp-strip, .cmp-st, .leaflet-container, #preview, .cf-popup, svg, script, style, .toolbar, .mp-back-injected, [hidden], .toast, #toast';
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let nd;
  while ((nd = w.nextNode())) { if (!nd.nodeValue.trim()) continue; const e = nd.parentElement; if (!e || e.closest(skip) || !e.getClientRects().length) continue; const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.opacity === '0' || e.closest(':disabled, [disabled], [aria-disabled="true"]')) continue; const r = window.__contraste(e); n++; if (r.ratio < pire) { pire = r.ratio; qui = (e.className || e.tagName) + ' « ' + nd.nodeValue.trim().slice(0, 24) + ' » ' + r.fg + ' sur ' + r.fond; } }
  return { pire: pire, qui: qui, n: n }; }"""
DC_TEXTES_JS = """() => { let pire = 99, qui = null, n = 0; const w = document.createTreeWalker(document.querySelector('#preview'), NodeFilter.SHOW_TEXT); let nd;
  while ((nd = w.nextNode())) { if (!nd.nodeValue.trim()) continue; const e = nd.parentElement; if (!e || !e.closest('.dc-page') || !e.getClientRects().length) continue; const r = window.__contraste(e); n++;
    if (r.ratio < pire) { pire = r.ratio; qui = (e.className || e.tagName) + ' « ' + nd.nodeValue.trim().slice(0, 24) + ' » ' + r.fg + ' sur ' + r.fond; } }
  return { pire: pire, qui: qui, n: n }; }"""


@pytest.fixture(scope='module', autouse=True)
def ecrit_mesures():
    yield
    out = os.environ.get('MP_CARTES2_OUT')
    if out:
        Path(out).write_text(json.dumps(MESURES, ensure_ascii=False, indent=1), encoding='utf-8')


def ouvre_cinq(br, tmp_path, w=1366, h=820, lang='fr', touch=False):
    """Le shell avec les deux exemples, les cinq outils ouverts, le HQ chargé d'un .miz fabriqué ; rend la page et { id: cadre }."""
    pg = shell(br, w, h, lang=lang, touch=touch)
    frs = ouvre(pg, list(OUTILS5))
    miz = tmp_path / 'essai.miz'
    miz_fixture.make(str(miz))
    frs['hq'].set_input_files('#miz-file-input', str(miz))
    attendre(frs['hq'], "typeof HQ_SNAPSHOT !== 'undefined' && !!HQ_SNAPSHOT && !!HQ_SNAPSHOT.sourceMission && document.querySelectorAll('.snap-flight').length > 0", 'le .miz chargé dans le HQ', delai=30000)
    return pg, frs


def dg_pret(fr, mode):
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout && document.querySelector('#preview .dc-page').getAttribute('data-mode') === arg",
             'la datacard mesurée, en mode ' + mode, lu="[!!document.querySelector('#preview .dc-page'), document.querySelector('#preview .dc-page') && document.querySelector('#preview .dc-page').getAttribute('data-mode')]", arg=mode, delai=30000)


def ouvre_dg(br, th, lang='fr', mode=None, w=1366, h=820, touch=False):
    pg = shell(br, w, h, lang=lang, touch=touch)
    frs = ouvre(pg, ['dg'])
    theme(pg, frs, th)
    fr = frs['dg']
    eff = mode or ('night' if th == 'cartes-nuit' else 'day')
    if mode:
        fr.evaluate("(m) => setMode(m)", mode)
    dg_pret(fr, eff)
    return pg, fr


def ouvre_affichage_dg(fr):
    if not fr.evaluate("() => !!document.querySelector('.dsp-panel')"):
        fr.click('#btn-display')
        attendre(fr, "!!document.querySelector('.dsp-panel [data-mode]')", 'le panneau Affichage ouvert', delai=15000)


def clic_mode(fr, m):
    ouvre_affichage_dg(fr)
    fr.click('.dsp-panel [data-mode="%s"]' % m)


def etat_mode(fr):
    return fr.evaluate("() => ({ has: 'mode' in doc, mode: doc.mode || null, eff: dgMode(), page: document.querySelector('#preview .dc-page').getAttribute('data-mode'), dot: !document.getElementById('dsp-dot').hidden, "
                       "marque: [...document.querySelectorAll('.dsp-panel [data-mode]')].filter(b => b.getAttribute('aria-checked') === 'true').map(b => b.getAttribute('data-mode')) })")


# ---------------------------------------------------------------- R1 : le panneau des cinq outils
@needs_pw
@pytest.mark.parametrize('lang', LANGUES)
@pytest.mark.parametrize('th', NEUFS)
def test_r1_les_titres_les_tetes_les_champs(browser, tmp_path, th, lang):
    """Le premier titre de chaque outil : sans numéro, en casse de phrase, B612 gras 15 px, ni capitales ni espacement calculés ; aucune tête de section sur un fond ; un filet bas --c-filet sous la section ; un champ à filet bas
    (fond surface 2, 2 px --c-filet, --c-or au focus), sans filet à la couleur de l'outil ; l'unité choisie du FC porte son trait --c-or ; le HQ chargé : liste des groupes sans cadre, .snap-header en B612."""
    pg, frs = ouvre_cinq(browser, tmp_path, lang=lang)
    theme(pg, frs, th)
    p = PAL[th]
    echecs = []
    for tid in OUTILS5:
        fr = montre(pg, tid)
        attendre_style_pose(fr)
        r = fr.evaluate(TITRE_JS, TITRE[tid])
        if r is None:
            echecs.append('%s : pas de titre (%s)' % (tid, TITRE[tid]))
            continue
        txt = r['text']
        if re.match(r'^\s*\d', txt) or re.search(r'^\d', txt):
            echecs.append('%s : un numéro dans « %s »' % (tid, txt))
        mots = re.findall(r'[^\W\d_]+', txt)
        if txt == txt.upper() and len(mots) > 1 or any(m[0].isupper() and not m.isupper() for m in mots[1:]):
            echecs.append('%s : « %s » n\'est pas en casse de phrase' % (tid, txt))
        if r['tt'] != 'none' or r['ls'] not in ('normal', '0px') or not r['ff'].startswith('B612') or r['fw'] != '700' or r['fs'] != '16px':
            echecs.append('%s : titre %r' % (tid, r))
        bad = fr.evaluate(TETES_JS)
        if bad:
            echecs.append('%s : des têtes sur un fond %r' % (tid, bad[:3]))
        s = fr.evaluate(SECTION_JS, TITRE[tid])
        if tid not in ('rp',) and (s is None or s['bb'] != '1px' or s['bc'] != rgb(p['filet']) or s['bg'] != 'rgba(0, 0, 0, 0)'):
            echecs.append('%s : la section du titre %r' % (tid, s))
        c = fr.evaluate(CHAMP_JS)
        if c is None:
            echecs.append('%s : aucun champ de texte visible' % tid)
        else:
            if c['bg'] != rgb(p['surf2']) or c['bb'] != '2px' or c['bc'] != rgb(p['filet']) or c['bt'] != '0px' or c['bl'] != '0px' or c['br'] != '0px':
                echecs.append('%s : le champ %r' % (tid, c))
            if c['focus'] != rgb(p['fg_or']):
                echecs.append('%s : le focus du champ %s, attendu %s' % (tid, c['focus'], rgb(p['fg_or'])))
    # le FC : l'unité choisie, les autres unités
    fr = montre(pg, 'fc')
    u = fr.evaluate("""() => { const s = document.querySelector('.fc-unit.sel'), o = document.querySelector('.fc-unit:not(.sel)'), f = (e) => { if (!e) return null; const c = getComputedStyle(e); return { w: c.borderLeftWidth, c: c.borderLeftColor, bg: c.backgroundColor, bt: c.borderTopWidth }; };
      return { sel: f(s), autre: f(o) }; }""")
    if not u['sel'] or u['sel']['c'] != rgb(p['fg_or']) or u['sel']['w'] != '3px' or u['sel']['bg'] == 'rgba(0, 0, 0, 0)':
        echecs.append('fc : l\'unité choisie %r' % u['sel'])
    if u['autre'] and (u['autre']['c'] != rgb(p['filet']) or u['autre']['w'] != '3px'):
        echecs.append('fc : une autre unité %r' % u['autre'])
    # le HQ chargé
    fr = montre(pg, 'hq')
    h = fr.evaluate("""() => { const g = document.querySelector('.hq-groups'), s = document.querySelector('.snap-header'), l = document.querySelector('.hq-left'); const c = getComputedStyle(g), d = getComputedStyle(s), e = getComputedStyle(l);
      const fl = document.querySelector('.snap-flight'), f = fl && getComputedStyle(fl);
      return { g: [c.borderTopWidth, c.borderLeftWidth, c.borderRightWidth, c.borderBottomWidth, c.backgroundColor], s: [d.fontFamily, d.fontWeight, d.fontSize, d.textTransform], l: [e.borderRightWidth, e.borderRightColor],
               fl: f && [f.borderBottomWidth, f.borderBottomColor, f.borderTopWidth, f.backgroundColor], tag: [...document.querySelectorAll('.snap-flight-header span')].slice(0, 6).map(x => getComputedStyle(x).textTransform) }; }""")
    if h['g'][:4] != ['0px', '0px', '0px', '0px']:
        echecs.append('hq : .hq-groups encadré %r' % h['g'])
    if not h['s'][0].startswith('B612') or h['s'][1] != '700' or h['s'][2] != '16px' or h['s'][3] != 'none':
        echecs.append('hq : .snap-header %r' % h['s'])
    if h['l'] != ['1px', rgb(p['filet'])]:
        echecs.append('hq : le trait à droite de la colonne %r' % h['l'])
    if not h['fl'] or h['fl'][0] != '1px' or h['fl'][1] != rgb(p['filet']) or h['fl'][2] != '0px':
        echecs.append('hq : .snap-flight %r' % h['fl'])
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r1_telephone_cibles_et_debordement(browser, tmp_path, th):
    """Sur 390 x 844 au toucher : une tête de section et un champ d'au moins 44 px de haut, aucune page qui déborde, le focus d'un champ visible (--c-or)."""
    pg, frs = ouvre_cinq(browser, tmp_path, w=390, h=844, touch=True)
    theme(pg, frs, th)
    echecs = []
    for tid in OUTILS5:
        fr = montre(pg, tid)
        attendre_style_pose(fr)
        r = fr.evaluate("""(sel) => { const h = [...document.querySelectorAll(sel)].find(x => x.getClientRects().length), hh = h && h.closest('summary, button, .ui-fold-head') || h;
          return { head: hh ? Math.round(hh.getBoundingClientRect().height) : null, over: document.documentElement.scrollWidth > innerWidth + 1 }; }""", TITRE[tid])
        if (r['head'] is None and tid != 'rp') or (r['head'] is not None and r['head'] < 44):       # au téléphone, le RP n'a plus de tête : sa barre d'onglets les remplace
            echecs.append('%s : tête de %s px' % (tid, r['head']))
        if r['over']:
            echecs.append('%s : la page déborde' % tid)
        c = fr.evaluate(CHAMP_JS)
        if c is not None and (c['h'] < 44 or c['focus'] != rgb(PAL[th]['fg_or'])):
            echecs.append('%s : champ %s px, focus %s' % (tid, c['h'], c['focus']))
    assert not echecs, '\n'.join(echecs)


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r1_le_panneau_du_bg_garde_ses_valeurs(browser, th):
    """La règle du panneau, déplacée une fois dans ui_block.py et étendue à .panel, ne change aucune valeur calculée du panneau du Briefing Generator (la base du lot)."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg'])
    theme(pg, frs, th)
    fr = frs['bg']
    attendre_style_pose(fr)
    vu = fr.evaluate(BG_PANNEAU_JS)
    assert vu == BG_PANNEAU[th], [(a, b) for a, b in zip(vu, BG_PANNEAU[th]) if a != b]


# Les boutons choisis (aria-pressed, .on, .active) et principaux (.primary) des cinq outils gardent ce que la charte leur donne ; les autres, au trait. Le BG garde sa règle : tous ses boutons au trait, choisis compris.
BOUTON_JS = """(sel) => { const e = [...document.querySelectorAll(sel)].find(x => !x.disabled); if (!e) return null; const c = getComputedStyle(e), r = window.__contraste(e);
  return { bg: c.backgroundColor, color: c.color, bc: c.borderTopColor, ratio: r.ratio, ff: c.fontFamily.split(',')[0], tt: c.textTransform, ls: c.letterSpacing, rad: c.borderTopLeftRadius, vis: e.getClientRects().length > 0 }; }"""
AUTRES_JS = """(p) => { document.querySelectorAll('.editor details, .panel details').forEach(d => { d.open = true; }); const zones = p.zones, bad = []; let n = 0;
  [...document.querySelectorAll(':is(.editor, .panel) :is(button, .ed-btn)')].forEach(b => { if (b.matches(p.etats + ', .ed-btn-icon, .ui-foldic, .ui-fold-head, :disabled, [disabled]') || b.closest(zones)) return; n++; const c = getComputedStyle(b);
    if ((c.backgroundColor !== 'rgba(0, 0, 0, 0)' && c.backgroundColor !== 'transparent') || c.borderTopColor !== p.filet || c.textTransform !== 'none') bad.push([b.tagName + '.' + b.className + (b.id ? '#' + b.id : ''), c.backgroundColor, c.borderTopColor, c.textTransform]); });
  return { n: n, bad: bad.slice(0, 6) }; }"""
ETATS = '[aria-pressed="true"], .on, .active, .primary'
ZONES = '.sheet, .rt-paper, .rt-mini, .rt-thumb, .kb-mini, .cmp-view, .cmp-credit, .cmp-strip, .cmp-st'


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_a3_les_boutons_choisis_et_principaux_gardent_leur_etat(browser, tmp_path, th):
    """Sous les deux thèmes, dans le DG, le FC, le RS et le RP : un bouton choisi (segment du DG, case outil du RP, bouton actif du RS) garde son fond plein et lit 4,5 : 1 ; un bouton principal (FC, RP) garde le trait que la charte lui donne
    (bordure à la couleur du texte, qui lit 4,5 : 1) ; tous deux ont la forme des autres (coins de 4 px, B612, sans capitales) ; les autres boutons restent au trait (fond transparent, filet --c-filet, sans capitales) ; le BG, lui, aplatit tous les siens."""
    pg, frs = ouvre_cinq(browser, tmp_path)
    theme(pg, frs, th)
    p = PAL[th]
    echecs = []
    def plein(tid, sel, quoi, trait=False):
        fr = montre(pg, tid)
        fr.evaluate("() => { document.querySelectorAll('.editor details, .panel details').forEach(d => { d.open = true; }); document.querySelectorAll('.ed-section').forEach(d => d.setAttribute('data-open', 'true')); }")
        attendre_style_pose(fr)
        r = fr.evaluate(BOUTON_JS, sel)
        if r is None:
            echecs.append('%s : %s absent (%s)' % (tid, quoi, sel))
            return
        MESURES.append({'ou': tid, 'theme': th, 'quoi': 'bouton ' + quoi, 'ratio': r['ratio']})
        if r['ratio'] < 4.5:
            echecs.append('%s %s : %s : 1 (< 4,5)' % (tid, quoi, r['ratio']))
        if trait and (r['bc'] != r['color'] or r['bc'] == rgb(p['filet'])):
            echecs.append('%s %s : le trait %r devait être celui de la charte (couleur du texte %s)' % (tid, quoi, r['bc'], r['color']))
        if not trait and r['bg'] in ('rgba(0, 0, 0, 0)', 'transparent'):
            echecs.append('%s %s : fond transparent' % (tid, quoi))
        if (r['ff'], r['tt'], r['ls'], r['rad']) != ('B612', 'none', 'normal', '4px'):
            echecs.append('%s %s : la forme %r' % (tid, quoi, (r['ff'], r['tt'], r['ls'], r['rad'])))
    plein('dg', '.editor .ui-seg-btn[aria-pressed="true"]', 'segment choisi')
    plein('rp', '.panel .tb-btn[aria-pressed="true"]', 'bouton choisi')
    plein('rp', '#btn-add-wp', 'bouton principal', trait=True)
    plein('rs', '.editor button.active', 'bouton actif')
    plein('fc', '.editor .miz-btn.primary', 'bouton principal', trait=True)
    for tid in OUTILS5:
        fr = montre(pg, tid)
        r = fr.evaluate(AUTRES_JS, {'etats': ETATS, 'zones': ZONES, 'filet': rgb(p['filet'])})
        if r['n'] == 0 or r['bad']:
            echecs.append('%s : les autres boutons (%d) %r' % (tid, r['n'], r['bad']))
    assert not echecs, '\n'.join(echecs)


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_a3_le_bg_aplatit_ses_boutons_comme_avant(browser, th):
    """La règle du BG reste la sienne : ses boutons choisis ou principaux sont au trait comme les autres (fond transparent, texte --c-tx, filet --c-filet)."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg'])
    theme(pg, frs, th)
    fr = frs['bg']
    attendre_style_pose(fr)
    r = fr.evaluate("""() => { const host = document.querySelector('.editor details.ed-section'); host.open = true; const out = [];
      ['aria-pressed', 'on', 'active', 'primary'].forEach(k => { const b = document.createElement('button'); b.type = 'button'; b.textContent = 'x'; if (k === 'aria-pressed') b.setAttribute(k, 'true'); else b.className = k; host.appendChild(b);
        const c = getComputedStyle(b); out.push([k, c.backgroundColor, c.color, c.borderTopColor]); b.remove(); });
      return out; }""")
    assert r == [[k, 'rgba(0, 0, 0, 0)', rgb(PAL[th]['tx']), rgb(PAL[th]['filet'])] for k in ('aria-pressed', 'on', 'active', 'primary')], r


# ---------------------------------------------------------------- A2, A5 : le texte d'attente du RS, les étiquettes du HQ
@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_a2_le_texte_d_attente_de_l_image_du_rs(browser, th):
    """« Importer une image pour commencer » (.preview-placeholder) lit 4,5 : 1 sur le fond de la zone, sous les deux thèmes (--c-tx2) ; l'image elle-même n'a pas de texte à lire."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['rs'])
    theme(pg, frs, th)
    fr = montre(pg, 'rs')
    attendre_style_pose(fr)
    r = fr.evaluate("() => { const e = document.querySelector('#preview-placeholder'); if (!e) return null; e.hidden = false; if (!e.getClientRects().length) return null; const c = getComputedStyle(e), q = window.__contraste(e); return { color: c.color, ratio: q.ratio, fond: q.fond }; }")
    assert r is not None, "le texte d'attente n'est pas affiché"
    assert r['ratio'] >= 4.5, r
    assert r['color'] == rgb(PAL[th]['tx2']), r
    MESURES.append({'ou': 'rs', 'theme': th, 'quoi': "texte d'attente de l'image", 'ratio': r['ratio'], 'fond': r['fond']})


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_a5_les_etiquettes_du_hq_sont_les_seules_au_trait(browser, tmp_path, th):
    """Dans l'en-tête d'un groupe du HQ, seules les étiquettes (.snap-flight-tag) sont au trait --c-filet ; le nom du groupe et le « · chaud » du panneau Dynamic Spawn (.snap-meta) ne sont pas encadrés."""
    pg, frs = ouvre_cinq(browser, tmp_path)
    theme(pg, frs, th)
    fr = montre(pg, 'hq')
    attendre_style_pose(fr)
    r = fr.evaluate("""() => { const h = document.createElement('div'); h.className = 'snap-flight-header'; h.innerHTML = '<span class="dyn-name">Groupe</span> <span class="snap-flight-tag">Mi-24P</span> <span class="snap-meta">· chaud</span>';
      document.querySelector('.snap-flight').appendChild(h); const f = (e) => { const c = getComputedStyle(e); return [c.borderTopWidth, c.borderTopColor, c.backgroundColor, c.color]; };
      const out = { nom: f(h.children[0]), tag: f(h.children[1]), meta: f(h.children[2]), vrai: [...document.querySelectorAll('.snap-flight-header .snap-flight-tag')].slice(0, 3).map(f) }; h.remove(); return out; }""")
    p = PAL[th]
    assert r['tag'][:2] == ['1px', rgb(p['filet'])] and r['tag'][3] == rgb(p['tx2']), r['tag']
    assert r['nom'][0] == '0px' and r['meta'][0] == '0px', (r['nom'], r['meta'])
    assert r['vrai'] and all(x[:2] == ['1px', rgb(p['filet'])] for x in r['vrai']), r['vrai']


# ---------------------------------------------------------------- A4 : les icônes « Tout replier »
@needs_pw
def test_a4_les_icones_ne_sont_reposees_que_pour_salle_des_cartes(browser):
    """Les icônes « Tout replier » ne sont reposées qu'au changement de thème dont un des deux thèmes (celui qu'on quitte, celui qu'on prend) est de Salle des cartes : rien entre deux des quatre thèmes d'avant."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['dg'])
    fr = frs['dg']
    fr.evaluate("() => { window.__fold = 0; const o = window.uiFoldIconsPlace; window.uiFoldIconsPlace = function () { window.__fold++; return o.apply(this, arguments); }; }")
    suite = [('cw-nato', 0), ('cw-soviet', 0), ('modern-nato', 0), ('modern-east', 0), ('cartes-nuit', 1), ('cartes-jour', 2), ('cw-nato', 3), ('modern-nato', 3)]
    for th, attendu in suite:
        theme(pg, frs, th)
        attendre(fr, 'window.__fold === arg', 'les icônes de pli placées %d fois en tout' % attendu, lu='window.__fold', arg=attendu); attendre_images(fr, 3)       # et pas une fois de plus
        assert fr.evaluate("() => window.__fold") == attendu, (th, attendu)
    assert pg.errs == []


# ---------------------------------------------------------------- R2 : la datacard
@needs_pw
@pytest.mark.parametrize('mode', ['night', 'day'])
@pytest.mark.parametrize('th', NEUFS)
def test_r2_la_datacard(browser, th, mode):
    """Exemple « fl », deux thèmes x deux modes : les jetons --dc-*, les blocs sans cadre ni fond, le titre sur une bande --dc-alt avec sa pastille, la classification en étiquette, les titres en casse de phrase, la tâche sans capitales
    forcées, les tableaux à filets, les polices, aucun débordement de page."""
    pg, fr = ouvre_dg(browser, th, mode=mode)
    jet = JETONS[mode]
    echecs = []
    v = fr.evaluate("(ks) => { const c = getComputedStyle(document.querySelector('#preview .dc-page')); return ks.map(k => c.getPropertyValue(k).trim().toLowerCase()); }", list(jet))
    if v != list(jet.values()):
        echecs.append('jetons %r' % dict(zip(jet, v)))
    r = fr.evaluate("""() => { const page = document.querySelector('#preview .dc-page'), bh = page.querySelector('.dc-bh'), blk = bh.closest('.dc-block'), cb = getComputedStyle(blk), cbh = getComputedStyle(bh), pb = getComputedStyle(bh, '::before');
      const top = page.querySelector('.dc-top > span:first-child'), ct = getComputedStyle(top), foot = page.querySelector('.dc-foot'), cf = getComputedStyle(foot), head = page.querySelector('.dc-head'), ch = getComputedStyle(head);
      const cs = getComputedStyle(page.querySelector('.dc-cs')), ttl = getComputedStyle(page.querySelector('.dc-ttl')), pill = page.querySelector('.dc-pill'), cp = pill && getComputedStyle(pill);
      const th = page.querySelector('.dc-tab th'), cth = th && getComputedStyle(th), td = page.querySelector('.dc-tab td'), ctd = td && getComputedStyle(td);
      const fsp = [...foot.children].map(x => Math.round(x.getBoundingClientRect().top));
      const p2 = document.querySelectorAll('#preview .dc-page')[1], cs2 = p2 && getComputedStyle(p2.querySelector('.dc-cs'));
      const alt = [...page.querySelectorAll('.dc-tab tbody tr')].filter((x, i) => i % 2 === 1).map(x => getComputedStyle(x.querySelector('td')).backgroundColor);
      const metar = page.querySelector('.dc-metar');
      return { titres: [...document.querySelectorAll('#preview .dc-bh')].map(e => e.textContent.trim()), sub: page.querySelector('.dc-sub').textContent, op: page.querySelector('.dc-op') && page.querySelector('.dc-op').textContent,
        blk: [cb.borderTopWidth, cb.borderLeftWidth, cb.borderBottomWidth, cb.backgroundColor], bh: [cbh.backgroundColor, cbh.fontFamily, cbh.fontWeight, cbh.fontSize, cbh.textTransform, cbh.borderBottomWidth, cbh.borderTopLeftRadius, cbh.paddingTop, cbh.paddingLeft],
        dot: [pb.width, pb.height, pb.borderTopLeftRadius, pb.borderTopColor, pb.borderTopWidth, pb.backgroundColor],
        top: [ct.borderTopWidth, ct.borderTopColor, ct.color, ct.backgroundColor], foot: [cf.borderTopWidth, cf.borderTopColor, cf.backgroundColor, new Set(fsp).size], head: [ch.borderBottomStyle, ch.borderBottomWidth, ch.backgroundColor],
        cs: [cs.fontFamily, cs.fontWeight, cs.fontSize], cs2: cs2 && cs2.fontSize, ttl: [ttl.fontFamily, ttl.fontWeight, ttl.fontSize, ttl.color],
        pill: cp && [cp.borderTopWidth, cp.backgroundColor, cp.fontFamily, cp.fontWeight, cp.fontSize], th: cth && [cth.fontFamily, cth.fontWeight, cth.fontSize, cth.color], td: ctd && [ctd.borderBottomWidth, ctd.borderBottomColor], alt: alt,
        metar: metar && getComputedStyle(metar).fontFamily, over: [...document.querySelectorAll('#preview .dc-page')].map(x => [x.scrollWidth - x.clientWidth, x.scrollHeight - x.clientHeight]), fm: getComputedStyle(page).fontFamily,
        page: [getComputedStyle(page).backgroundColor, getComputedStyle(page).color] }; }""")
    j = jet
    if r['blk'] != ['0px', '0px', '0px', 'rgba(0, 0, 0, 0)']:
        echecs.append('bloc %r' % r['blk'])
    b = r['bh']
    if b[0] != rgb(j['--dc-alt']) or not b[1].startswith('B612') or b[2] != '700' or b[3] != '15px' or b[4] != 'none' or b[5] != '0px' or b[6] != '2px' or b[7] != '6px' or b[8] != '10px':
        echecs.append('.dc-bh %r' % b)
    d = r['dot']
    if d[:3] != ['10px', '10px', '50%'] and d[:2] != ['10px', '10px'] or d[3] != rgb(j['--dc-acc']) or d[4] != '2px':
        echecs.append('pastille %r' % d)
    if r['top'][0] != '1px' or r['top'][1] != rgb(j['--dc-hi']) or r['top'][2] != rgb(j['--dc-hi']) or r['top'][3] != 'rgba(0, 0, 0, 0)':
        echecs.append('classification %r' % r['top'])
    if r['foot'][0] != '1px' or r['foot'][1] != rgb(j['--dc-rule']) or r['foot'][2] != 'rgba(0, 0, 0, 0)' or r['foot'][3] != 1:
        echecs.append('pied %r' % r['foot'])
    if r['head'][:2] != ['double', '3px'] or r['head'][2] != 'rgba(0, 0, 0, 0)':
        echecs.append('en-tête %r' % r['head'])
    if not r['cs'][0].strip('"').startswith('Barlow Condensed') or r['cs'][1:] != ['600', '84px'] or r['cs2'] != '48px':
        echecs.append('indicatif %r %r' % (r['cs'], r['cs2']))
    if not r['ttl'][0].strip('"').startswith('Barlow Condensed') or r['ttl'][1:3] != ['600', '34px'] or r['ttl'][3] != rgb(j['--dc-acc']):
        echecs.append('.dc-ttl %r' % r['ttl'])
    if r['pill'] and (r['pill'][0] not in ('1px', '1.5px') or r['pill'][1] != 'rgba(0, 0, 0, 0)' or not r['pill'][2].startswith('B612') or r['pill'][3:] != ['700', '14px']):
        echecs.append('menace %r' % r['pill'])
    if r['th'] and (not r['th'][0].startswith('B612') or r['th'][1:3] != ['400', '13px'] or r['th'][3] != rgb(j['--dc-muted'])):
        echecs.append('en-tête de tableau %r' % r['th'])
    if r['td'] and (r['td'][0] != '1px' or r['td'][1] != rgb(j['--dc-rule'])):
        echecs.append('rangée %r' % r['td'])
    if any(a != 'rgba(0, 0, 0, 0)' for a in r['alt']):
        echecs.append('rangées alternées %r' % r['alt'])
    if r['metar'] and not r['metar'].strip('"').startswith('B612 Mono'):
        echecs.append('METAR %r' % r['metar'])
    if r['page'] != [rgb(j['--dc-pg']), rgb(j['--dc-ink'])]:
        echecs.append('fond et encre de la page %r' % r['page'])
    if any(w > 1 or h > 2 for w, h in r['over']):
        echecs.append('page qui déborde %r' % r['over'])
    # les titres en casse de phrase ; la tâche, l'opération, tels que le dictionnaire et la saisie les donnent
    for att in ('Mission', 'Radio — Mi-24P', 'Points de référence', 'Navigation · Cap vrai'):
        if att not in r['titres']:
            echecs.append('titre « %s » absent de %r' % (att, r['titres']))
    if any(x == x.upper() and len(x) > 4 for x in r['titres']):
        echecs.append('un titre en capitales %r' % r['titres'])
    if 'Défense de zone' not in r['sub'] or r['sub'] != r['sub'].replace('DÉFENSE', 'Défense'):
        echecs.append('la tâche %r' % r['sub'])
    if r['op'] != 'Opération Steppe Wind · M3':
        echecs.append('opération %r' % r['op'])
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
def test_r2_la_casse_de_la_saisie(browser):
    """Une opération tapée toute en capitales passe en casse de titre, une saisie en casse mixte reste telle que tapée, l'indicatif aussi."""
    pg, fr = ouvre_dg(browser, 'cartes-nuit')
    editor_type(fr, 'meta.operation', 'DESERT FOX')
    attendre(fr, "document.querySelector('#preview .dc-op').textContent === 'Opération Desert Fox · M3'", "l'opération en casse de titre", lu="document.querySelector('#preview .dc-op').textContent")
    editor_type(fr, 'meta.operation', 'Desert fox')
    attendre(fr, "document.querySelector('#preview .dc-op').textContent === 'Opération Desert fox · M3'", "l'opération telle que tapée", lu="document.querySelector('#preview .dc-op').textContent")
    editor_type(fr, 'meta.mission', 'RED DAWN')
    attendre(fr, "document.querySelector('#preview .dc-op').textContent === 'Opération Desert fox · Red Dawn'", 'la mission en casse de titre', lu="document.querySelector('#preview .dc-op').textContent")
    cs = fr.evaluate("() => ({ typed: curCard().flight.callsign, shown: document.querySelector('#preview .dc-cs').textContent, tt: getComputedStyle(document.querySelector('#preview .dc-cs')).textTransform })")
    assert cs['typed'] == cs['shown'] and cs['tt'] == 'none', cs
    assert pg.errs == []


@needs_pw
def test_r2_les_quatre_autres_themes_comme_avant(browser):
    """Sous Cold War OTAN la tâche et les titres sont ceux d'aujourd'hui (capitales) ; la page porte son mode."""
    pg, fr = ouvre_dg(browser, 'cw-nato')
    r = fr.evaluate("() => ({ sub: document.querySelector('#preview .dc-sub').textContent, titres: [...document.querySelectorAll('#preview .dc-bh')].map(e => e.textContent.trim()), mode: document.querySelector('#preview .dc-page').getAttribute('data-mode'),"
                    " bd: getComputedStyle(document.querySelector('#preview .dc-block')).borderTopWidth })")
    assert 'DÉFENSE DE ZONE' in r['sub'] and 'MISSION' in r['titres'] and r['mode'] == 'day', r
    assert r['bd'] != '0px', r


@needs_pw
@pytest.mark.parametrize('mode', ['night', 'day'])
@pytest.mark.parametrize('th', NEUFS)
def test_r2_la_saisie_sur_place(browser, th, mode):
    """Les zones de saisie sur place de la datacard (.dc-block, .dc-head, .dc-top, .dc-bh) répondent sous les deux thèmes et les deux modes : le contour au survol, une valeur changée sur place."""
    pg, fr = ouvre_dg(browser, th, mode=mode)
    for cible in ('#preview .dc-bh', '#preview .dc-head .dc-op', '#preview .dc-top', '#preview section[data-block="weather"] .dc-wgrid .wp:nth-child(3) .wv'):
        fr.locator(cible).first.hover()
        attendre(fr, 'document.querySelectorAll(".dge-box").length === 1', 'le contour au survol de ' + cible, lu='document.querySelectorAll(".dge-box").length')
        w = fr.evaluate("() => { const b = document.querySelector('.dge-box').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; }")
        assert w[0] > 8 and w[1] > 8, (cible, w)
    in_place(pg, fr, '#preview section[data-block="weather"] .dc-wgrid .wp:nth-child(3) .wv', ['1009 hPa'], ['weather.qnh'])
    in_place(pg, fr, '#preview .dc-head .dc-op', ['DESERT FOX', 'M4'], ['meta.operation', 'meta.mission'])
    fr.locator('#preview .dc-top').first.click()
    attendre(fr, '!!DGE.ed || !!document.querySelector(".dge-ed")', 'la saisie du bandeau du haut ouverte', lu='[!!DGE.ed]')
    pg.keyboard.press('Escape')
    attendre(fr, '!DGE.ed', 'la saisie fermée')
    assert pg.errs == []


# ---------------------------------------------------------------- R3 : le mode de la datacard
@needs_pw
def test_r3_le_mode_du_document(browser):
    """doc.mode absent = le défaut du thème ; le segment n'écrit le mode que s'il diffère du défaut et l'efface sinon ; il montre le mode effectif ; le point d'Affichage suit le mode écrit ; un changement de thème redessine la page."""
    pg, fr = ouvre_dg(browser, 'cartes-nuit')
    e = etat_mode(fr)                                    # cartes-nuit, aucun choix : une datacard de nuit, aucun mode écrit
    assert (e['has'], e['eff'], e['page']) == (False, 'night', 'night'), e
    # l'exemple et un document neuf n'ont pas de mode
    assert fr.evaluate("() => 'mode' in newDoc()") is False
    clic_mode(fr, 'day')
    dg_pret(fr, 'day')
    e = etat_mode(fr)
    assert (e['mode'], e['eff'], e['page'], e['dot']) == ('day', 'day', 'day', True), e
    clic_mode(fr, 'night')                               # le défaut du thème : le mode s'efface
    dg_pret(fr, 'night')
    e = etat_mode(fr)
    assert (e['has'], e['eff'], e['page'], e['dot'], e['marque']) == (False, 'night', 'night', False, ['night']), e
    # cartes-jour : une datacard de jour ; Nuit s'écrit, Jour s'efface
    theme(pg, {'dg': fr}, 'cartes-jour')
    dg_pret(fr, 'day')
    e = etat_mode(fr)
    assert (e['has'], e['eff'], e['dot'], e['marque']) == (False, 'day', False, ['day']), e
    clic_mode(fr, 'night')
    dg_pret(fr, 'night')
    e = etat_mode(fr)
    assert (e['mode'], e['page'], e['dot'], e['marque']) == ('night', 'night', True, ['night']), e
    clic_mode(fr, 'day')
    dg_pret(fr, 'day')
    assert etat_mode(fr)['has'] is False
    # Cold War OTAN : Jour efface, Nuit écrit
    theme(pg, {'dg': fr}, 'cw-nato')
    dg_pret(fr, 'day')
    clic_mode(fr, 'night')
    dg_pret(fr, 'night')
    e = etat_mode(fr)
    assert (e['mode'], e['dot']) == ('night', True), e
    clic_mode(fr, 'day')
    dg_pret(fr, 'day')
    e = etat_mode(fr)
    assert (e['has'], e['dot']) == (False, False), e
    # un document lu avec « day » ou « night » le garde, un mode inconnu n'en laisse pas
    r = fr.evaluate("() => [normalizeDoc({ mode: 'day', cards: [] }).mode, normalizeDoc({ mode: 'night', cards: [] }).mode, 'mode' in normalizeDoc({ mode: 'x', cards: [] }), 'mode' in normalizeDoc({ cards: [] })]")
    assert r == ['day', 'night', False, False], r
    assert pg.errs == []


@needs_pw
def test_r3_un_document_en_jour_sous_cartes_nuit_le_garde(browser):
    """Un document lu avec mode « day » sous cartes-nuit reste en jour ; le segment le montre, le point d'Affichage s'allume."""
    pg, fr = ouvre_dg(browser, 'cartes-nuit')
    fr.evaluate("() => { const d = JSON.parse(JSON.stringify(doc)); d.mode = 'day'; doc = normalizeDoc(d); renderPreview(); dgDispSync(); }")
    dg_pret(fr, 'day')
    ouvre_affichage_dg(fr)
    e = etat_mode(fr)
    assert (e['mode'], e['eff'], e['dot'], e['marque']) == ('day', 'day', True, ['day']), e
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('mode', ['night', 'day'])
@pytest.mark.parametrize('th', NEUFS)
def test_r3_l_export_suit_le_mode_effectif(browser, th, mode):
    """La page d'export (PDF, PNG, kneeboard) porte le mode effectif et la structure de la datacard : un mode écrit ou, à défaut, celui du thème."""
    pg, fr = ouvre_dg(browser, th, mode=mode)
    r = fr.evaluate("""() => { fillPrintRoot(); const out = [...document.querySelectorAll('#print-root .dc-psheet')].map(s => ({ mode: s.getAttribute('data-mode'), bh: getComputedStyle(s.querySelector('.dc-bh')).backgroundColor,
        pg: getComputedStyle(s).getPropertyValue('--dc-pg').trim().toLowerCase(), titres: [...s.querySelectorAll('.dc-bh')].map(e => e.textContent.trim()), blk: getComputedStyle(s.querySelector('.dc-block')).borderTopWidth })); clearPrintRoot(); return out; }""")
    assert r and len(r) >= 2, r
    for s in r:
        assert s['mode'] == mode and s['bh'] == rgb(JETONS[mode]['--dc-alt']) and s['pg'] == JETONS[mode]['--dc-pg'] and s['blk'] == '0px', s
        assert all(x != x.upper() or len(x) <= 4 for x in s['titres']), s
    pages = fr.evaluate("() => allExportPages().map(p => /dc-bh/.test(p.html))")
    assert pages and any(pages)
    assert pg.errs == []


# ---------------------------------------------------------------- R4 : l'annexe du Briefing Generator
@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r4_les_noms_de_l_annexe_tels_que_tapes(browser, th):
    """Sous les deux thèmes, le nom d'un groupe (.rmt-group-name) et l'identifiant d'une escadrille (.sq-id) n'ont ni capitales de la feuille ni espacement ; sous Cold War OTAN ils gardent les leurs."""
    pg, fr = ouvre_bg(browser)
    JS = """() => { const pg = document.querySelector('#preview .page'), h = document.createElement('div'); h.innerHTML = '<span class="rmt-group-name">Caesar Flight</span><span class="squadron-chip"><span class="sq-id">Hind</span></span>'; pg.appendChild(h);
      const r = [...h.querySelectorAll('.rmt-group-name, .sq-id')].map(e => { const c = getComputedStyle(e); return [e.className, c.textTransform, c.letterSpacing]; }); h.remove(); return r; }"""
    theme(pg, {'bg': fr}, th)
    attendre_style_pose(fr)
    assert fr.evaluate(JS) == [['rmt-group-name', 'none', 'normal'], ['sq-id', 'none', 'normal']]
    theme(pg, {'bg': fr}, 'cw-nato')
    attendre_style_pose(fr)
    assert fr.evaluate(JS) == [['rmt-group-name', 'uppercase', '2px'], ['sq-id', 'uppercase', '3px']]


# ---------------------------------------------------------------- R5 : les cartes et les documents ne bougent pas
@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r5_les_cartes_gardent_la_palette_de_cold_war_otan(browser, tmp_path, th):
    """La fiche de la route du FC (#rt-paper) et les volets de la carte du RP (.leaflet-pane) gardent la palette de document de Cold War OTAN."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['fc', 'rp'])
    theme(pg, frs, th)
    fr = montre(pg, 'fc')
    fr.evaluate("() => document.querySelector('.fc-flight .fc-route .fc-see').click()")
    attendre(fr, "!!document.querySelector('#rt-paper')", 'la fiche de la route', delai=15000)
    v = fr.evaluate("() => { const c = getComputedStyle(document.querySelector('#rt-paper')); return ['--paper', '--paper-light', '--ink', '--amber'].map(k => c.getPropertyValue(k).trim().toLowerCase()); }")
    assert v == ['#d8c9a5', '#e3d6b5', '#1f1c16', '#c0892a'], v
    fr = montre(pg, 'rp')
    attendre(fr, "!!document.querySelector('.leaflet-pane')", 'la carte du RP', delai=30000)
    v = fr.evaluate("() => { const c = getComputedStyle(document.querySelector('.leaflet-pane')); return ['--paper', '--ink', '--olive', '--amber'].map(k => c.getPropertyValue(k).trim().toLowerCase()); }")
    assert v == ['#d8c9a5', '#1f1c16', '#4a5230', '#c0892a'], v


# Les valeurs de la fiche de navigation du RP (.sheet, dans le panneau) et de ses descendants dans la base du lot, sous les deux thèmes : des invariants de la règle « les cartes ne changent pas », pas un fait du lot
SHEET_JS = """() => { const f = (e) => { const c = getComputedStyle(e); return [c.color, c.fontFamily.split(',')[0], c.fontWeight, c.fontSize, c.textTransform, c.letterSpacing, c.backgroundColor, c.borderTopColor, c.borderTopLeftRadius]; };
  const q = (s) => document.querySelector(s); return { th: f(q('.sheet th')), top: f(q('.sheet .sheet-top')), diss: f(q('.sheet .sheet-diss')), sub: f(q('.sheet .sheet-top.sub')), tm: f(q('.sheet .tm-t')), sheet: f(q('.sheet')), inPanel: !!q('.sheet').closest('.panel') }; }"""
SHEET_BASE = {
    'th': ['rgb(31, 28, 22)', 'Oswald', '700', '10px', 'uppercase', '1.2px', 'rgba(0, 0, 0, 0)', 'rgb(31, 28, 22)', '0px'],
    'top': ['rgb(240, 232, 214)', 'B612', '700', '11px', 'none', '2px', 'rgb(31, 28, 22)', 'rgb(240, 232, 214)', '0px'],
}
FC_ZONES_JS = """() => { const f = (e) => { const c = getComputedStyle(e); return [c.color, c.fontFamily.split(',')[0], c.fontWeight, c.fontSize, c.textTransform, c.letterSpacing, c.backgroundColor]; };
  const out = {}; ['.rt-paper', '.rt-thumb', '.kb-mini', '.cmp-view', '.cmp-credit', '.cmp-strip', '.cmp-st'].forEach(s => { const e = document.querySelector(s); out[s] = e ? f(e) : null; }); return out; }"""
# couleur, police, graisse, taille, capitales, espacement, fond : les zones de document du FC dans la base du lot, sous chacun des deux thèmes
FC_ZONES_BASE = {
    'cartes-nuit': {
        '.rt-paper': ["rgb(233, 228, 214)", "B612", "400", "13px", "none", "normal", "rgb(227, 214, 181)"],
        '.rt-thumb': ["rgb(233, 228, 214)", "B612", "400", "12px", "none", "normal", "rgb(227, 214, 181)"],
        '.kb-mini': ["rgb(169, 180, 198)", "B612", "400", "12px", "none", "normal", "rgb(227, 214, 181)"],
        '.cmp-view': ["rgb(233, 228, 214)", "B612", "400", "13px", "none", "normal", "rgb(31, 31, 31)"],
        '.cmp-credit': ["rgb(168, 154, 114)", "\"Roboto Mono\"", "400", "12px", "none", "normal", "rgb(31, 31, 31)"],
        '.cmp-strip': ["rgb(233, 228, 214)", "B612", "400", "13px", "none", "normal", "rgb(21, 26, 31)"],
        '.cmp-st': ["rgb(233, 228, 214)", "B612", "400", "13px", "none", "normal", "rgb(31, 31, 31)"],
    },
    'cartes-jour': {
        '.rt-paper': ["rgb(20, 33, 61)", "B612", "400", "13px", "none", "normal", "rgb(227, 214, 181)"],
        '.rt-thumb': ["rgb(20, 33, 61)", "B612", "400", "12px", "none", "normal", "rgb(227, 214, 181)"],
        '.kb-mini': ["rgb(74, 86, 112)", "B612", "400", "12px", "none", "normal", "rgb(227, 214, 181)"],
        '.cmp-view': ["rgb(20, 33, 61)", "B612", "400", "13px", "none", "normal", "rgb(31, 31, 31)"],
        '.cmp-credit': ["rgb(168, 154, 114)", "\"Roboto Mono\"", "400", "12px", "none", "normal", "rgb(31, 31, 31)"],
        '.cmp-strip': ["rgb(20, 33, 61)", "B612", "400", "13px", "none", "normal", "rgb(21, 26, 31)"],
        '.cmp-st': ["rgb(20, 33, 61)", "B612", "400", "13px", "none", "normal", "rgb(31, 31, 31)"],
    },
}


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r5_la_fiche_de_navigation_du_rp_garde_les_valeurs_de_la_base(browser, th):
    """La fiche de navigation (.sheet) est dans le panneau du RP : sous les deux thèmes, ses titres (th, .sheet-top) et ses boutons de temps gardent les valeurs calculées de la base (papier de Cold War OTAN : B612 ou Oswald,
    capitales, espacement, couleur d'encre) ; la règle du panneau ne les atteint pas."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['rp'])
    theme(pg, frs, th)
    fr = montre(pg, 'rp')
    attendre(fr, "!!document.querySelector('.sheet th')", 'la fiche de navigation', delai=30000)
    v = fr.evaluate(SHEET_JS)
    assert v['inPanel'] is True
    for k, base in SHEET_BASE.items():
        assert v[k] == base, (k, v[k], base)
    assert v['diss'][:7] == v['top'][:7] and v['sub'][:7] == v['top'][:7]       # les trois bandes de titre : même encre, même police, même fond (le trait seul diffère)
    assert v['tm'][:2] == ['rgb(70, 63, 48)', '"Roboto Mono"'] and v['tm'][4] == 'none' and v['tm'][8] == '0px', v['tm']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r5_les_zones_de_document_du_fc_sont_hors_du_panneau(browser, th):
    """Les fiches, vignettes et comparaison du FC sont dans son éditeur : sous Salle des cartes (nuit, jour), leurs valeurs calculées (encre, police, fond de papier) sont celles de la base du lot."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['fc'])
    fr = frs['fc']
    fr.evaluate("() => document.querySelector('.fc-flight .fc-route .fc-see').click()")
    attendre(fr, "!!document.querySelector('#rt-paper')", 'la fiche de la route', delai=15000)
    theme(pg, frs, th)
    attendre_style_pose(fr)
    assert fr.evaluate("() => !!document.querySelector('#rt-paper').closest('.editor')")
    v = fr.evaluate(FC_ZONES_JS)
    assert v == {k: list(x) for k, x in FC_ZONES_BASE[th].items()}, v
    assert pg.errs == []


# ---------------------------------------------------------------- R6 : le contraste
@needs_pw
@pytest.mark.parametrize('th', NEUFS)
def test_r6_contraste_des_panneaux(browser, tmp_path, th):
    """4,5 : 1 au moins pour chaque texte visible du panneau des cinq outils (hors contrôles inactifs, documents et cartes : la fiche de navigation du RP se mesure sur son papier, le texte d'attente de l'image du RS sur son fond) ;
    le plus bas de chaque outil est consigné."""
    pg, frs = ouvre_cinq(browser, tmp_path)
    theme(pg, frs, th)
    echecs = []
    for tid in OUTILS5:
        fr = montre(pg, tid)
        fr.evaluate("() => { document.querySelectorAll('details').forEach(d => { d.open = true; }); document.querySelectorAll('.ed-section').forEach(d => d.setAttribute('data-open', 'true')); }")
        attendre_style_pose(fr)
        r = fr.evaluate(TEXTES_JS)
        MESURES.append({'ou': tid, 'theme': th, 'quoi': 'panneau, texte le plus faible', 'ratio': round(r['pire'], 2), 'qui': r['qui'], 'n': r['n']})
        if r['n'] == 0 or r['pire'] < 4.5:
            echecs.append('%s %s : %s : 1 (%s), %d textes' % (tid, th, round(r['pire'], 2), r['qui'], r['n']))
    assert not echecs, '\n'.join(echecs)


@needs_pw
@pytest.mark.parametrize('mode', ['night', 'day'])
@pytest.mark.parametrize('th', NEUFS)
def test_r6_contraste_de_la_datacard(browser, th, mode):
    """Les douze paires de la datacard (encre, texte secondaire, or, menace haute, moyenne, basse sur le fond de page et sur la bande), puis chaque texte rendu de la page."""
    pg, fr = ouvre_dg(browser, th, mode=mode)
    jet = JETONS[mode]
    v = fr.evaluate("(ks) => { const c = getComputedStyle(document.querySelector('#preview .dc-page')); return ks.map(k => c.getPropertyValue(k).trim().toLowerCase()); }", sorted({k for p in PAIRES for k in p}))
    lu = dict(zip(sorted({k for p in PAIRES for k in p}), v))
    bas = min((ratio(lu[a], lu[b]), a, b) for a, b in PAIRES)
    MESURES.append({'ou': 'dg', 'theme': th, 'mode': mode, 'quoi': 'datacard, paire la plus faible', 'ratio': round(bas[0], 2), 'paire': [bas[1], bas[2]]})
    assert all(lu[k] == jet[k] for k in lu), lu
    assert bas[0] >= 4.5, bas
    r = fr.evaluate(DC_TEXTES_JS)
    MESURES.append({'ou': 'dg', 'theme': th, 'mode': mode, 'quoi': 'datacard, texte rendu le plus faible', 'ratio': round(r['pire'], 2), 'qui': r['qui'], 'n': r['n']})
    assert r['n'] > 20 and r['pire'] >= 4.5, r


# ---------------------------------------------------------------- R7 : rien d'autre ne bouge
@needs_pw
def test_r7_cold_war_otan_l_apercu_est_celui_de_la_base(browser):
    """Sous Cold War OTAN, l'innerHTML de #preview du BG (exemple « mc », jour) et du DG est celui de la base, à l'octet."""
    pg, fr = ouvre_bg(browser)
    attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
    apercu_repos(fr)
    assert empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['bg_simple']
    ouvre(pg, ['dg'])
    dg = montre(pg, 'dg')
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1", 'DG', delai=30000)
    apercu_repos(dg)
    assert empreinte(dg.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['dg']
    assert dg.evaluate("() => document.querySelectorAll('#preview .dc-page').length") == BASE_JOUR['dg_pages']
