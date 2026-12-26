"""Une seule échelle de tailles pour l'interface : 12, 13, 14, 16, 18, 24 et 40 px, rien sous 12 px.
① Les tailles écrites : les feuilles de style de chaque fichier de dist/ (CSSOM) et les tailles posées dans les gabarits (attributs style, scripts). Ce qui reste hors échelle est un document, la carte,
un dessin ou un décor, nommé ci-dessous avec sa raison.
② Les tailles calculées, au navigateur, à 1 366 x 820 et à 390 x 844 au doigt, les exemples chargés, sous trois thèmes : tout texte visible hors des documents est à l'échelle ; la barre fait 60 px ;
quand la ligne de l'étape s'affiche, le sous-titre de l'outil s'efface. Les contrôles passent par le DOM, jamais par une capture."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
from banc_attente import attendre_barre_stable, attendre_images  # noqa: E402
from test_lisibilite import CSS_FIGE, browser, needs_pw, montre, shell, theme  # noqa: E402,F401

ECHELLE = (12, 13, 14, 16, 18, 24, 40)
FICHIERS = dict(banc_outil.FICHIER, shell='dcs_mission_plan.html')

# (fichiers, motif cherché dans le sélecteur, raison) : les tailles qui restent hors échelle
EXCEPTIONS = [
    ('bg', r'^(body\[data-theme[^\]]*\] )?\.page ', "l'aperçu et le PNG du briefing sont un document"),
    ('bg', r'\.p-(bullets|flights|footer|header|img|overflow|section|subtasks|targets)', "l'aperçu et le PNG du briefing sont un document"),
    ('bg', r'\.(phase-block-label|phase-title|threat-chip|txt-small|menace-cell|doc-meta)\b', "l'aperçu et le PNG du briefing sont un document"),
    ('bg', r'\.(radio-channel-table|radio-summary|rmt-|roster-|squadron-)', "les tableaux et les pastilles de la feuille du briefing"),
    ('bg', r'\.stamp-', 'un tampon imprimé sur le briefing'),
    ('dg', r'\.dc-', 'la datacard est un document'),
    ('dg', r'^\.tm-warn$', 'la mention posée sur la datacard, à la taille de sa case'),
    ('rp', r'^#rp-prof svg text', 'le texte du profil est un dessin SVG'),
    ('rp', r'^\.(wp-time|af-name|af-h|rp-tickn|leg-label|amb-lab|tw-nm|cf-pt-nm|cf-name)\b', 'une étiquette de la carte'),
    ('rp', r'^\.leaflet-touch \.leaflet-control-zoom', "les boutons de zoom de la bibliothèque, jamais posés (zoomControl: false)"),
    ('rp', r'^\.leaflet-container$', 'la bibliothèque : 0,75 rem, soit 12 px'),
    ('rp', r'^\.leaflet-(control-layers label|popup-content)$', "la bibliothèque : 13 px sur une base de 12 ; le sélecteur de couches n'est jamais posé, les fiches fixent leur taille"),
    ('rp', r'^(table\.nav|\.sheet-top|\.tl-chip)', 'la feuille de navigation est un document'),
    ('fc', r'^\.rt-(hd|num text)', 'le texte du schéma est un dessin SVG'),
    ('fm', r'^\.pl-n$', "le numéro d'une planche, posé sur son dessin"),
    ('fm', r'\.fm-schema-legend$', 'la légende suit la taille du schéma'),
    ('fm', r'\.(cover-stamp|fm-soon-stamp)$', 'un tampon'),
    ('fm', r'^\.cover-title-main$', 'un titre de décor de plus de 40 px'),
    ('shell', r'\.tab h1$', 'le titre de décor de la page de garde (40 px et plus ; 24 px sur un écran étroit)'),
    ('shell', r'^\.tr-tampon$', 'un tampon'),
    ('shell', r'\.tr-ico$', 'une icône effacée (0 px), pas un texte'),
]
# les tailles des bibliothèques tierces (assets.json) ne sont pas les nôtres : elles sont ôtées avant de lire les gabarits
REGLES_JS = r"""(echelle) => {
  const hors = [];
  const lire = (liste) => { for (const r of liste) {
    if (r.style && r.selectorText) {
      let v = r.style.getPropertyValue('font-size');
      const f = r.style.getPropertyValue('font');
      if (!v && f) { const m = f.split('/')[0].match(/(?<![\w.#-])(\d*\.?\d+)(px|r?em\b|%)|\b(smaller|larger)\b/); v = m ? m[0] : ''; }
      const m = v.match(/^(\d*\.?\d+)px$/);
      if (/px|\dr?em\b|%|smaller|larger|small\b|large\b/.test(v) && !(m && echelle.includes(+m[1]))) hors.push([r.selectorText.replace(/\s+/g, ' ').trim(), v]);
    }
    if (r.cssRules) lire(r.cssRules);
  } };
  for (const s of document.styleSheets) lire(s.cssRules);
  return hors;
}"""
GABARIT = re.compile(r"""(?<![-\w$.])(font-size|font)\s*:\s*([^;"'{}<>`\n]*?\d*\.?\d+px[^;"'}<`\n]*)|\.style\.(fontSize|font)\s*=\s*(['"`])([^'"`]*)\4""")


def tailles_des_gabarits(texte):
    """Les tailles hors échelle posées hors des feuilles : attributs style du balisage et tout ce que les scripts écrivent."""
    for cle, lib in json.loads((ROOT / 'assets.json').read_text(encoding='utf-8')).items():
        if cle.startswith('lib_'):
            texte = texte.replace(lib, '')
    scripts = re.findall(r'<script\b[^>]*>(.*?)</script>', texte, flags=re.S)
    balisage = re.sub(r'<style\b[^>]*>.*?</style>', '', re.sub(r'<script\b[^>]*>.*?</script>', '', texte, flags=re.S), flags=re.S)
    hors = []
    for bloc in [balisage] + scripts:
        for m in GABARIT.finditer(bloc):
            valeur = m.group(2) or m.group(5)
            if m.group(1) == 'font':
                valeur = valeur.split('/')[0]
            if any(float(n) not in ECHELLE + (0,) for n in re.findall(r'(?<![\w.#-])(\d*\.?\d+)px', valeur)):
                hors.append(bloc[max(0, m.start() - 60):m.end() + 10])
    return hors


@needs_pw
@pytest.mark.parametrize('nom', sorted(FICHIERS))
def test_les_tailles_ecrites_sont_a_l_echelle(browser, nom):
    if nom == 'shell':
        pg = shell(browser, 1366, 820, exemples=False)
        cible = pg
    else:
        pg, cible = banc_outil.ouvert(browser, nom, 1366, 820, groupe=None)
    hors = cible.evaluate(REGLES_JS, list(ECHELLE))
    motifs = [(m, raison) for f, m, raison in EXCEPTIONS if f == nom]
    sans_raison = sorted({'%s : %s' % (s, v) for s, v in hors if not any(re.search(m, s) for m, _ in motifs)})
    assert not sans_raison, sans_raison
    inutiles = [m for m, _ in motifs if not any(re.search(m, s) for s, _ in hors)]
    assert not inutiles, 'exceptions qui ne servent plus : %s' % inutiles
    gabarits = tailles_des_gabarits((ROOT / 'dist' / FICHIERS[nom]).read_text(encoding='utf-8'))
    assert not gabarits, gabarits


# ---- ② les tailles calculées -------------------------------------------------------------------------------------------------------------------------------------------------------------
ETIQUETTES = '.wp-time, .af-name, .af-h, .rp-tickn, .leg-label, .amb-lab, .tw-nm, .cf-pt-nm, .cf-name'       # les seules tailles de la carte qui restent : ses étiquettes
HORS_INTERFACE = '#preview, .dc-page, .page, .sheet, .kb-page, ' + ETIQUETTES + ', svg, .fm-plate, .fm-schema, .fm-schema-legend, .pl-legend, .tr-tampon, [class*="stamp"]'
TEXTES_JS = r"""([echelle, hors]) => {
  const faux = [];
  const vu = (e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getBoundingClientRect().width > 0;
  const nom = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].map(c => '.' + c).join('');
  const juger = (e, style, quoi) => {
    const px = Math.round(parseFloat(style.fontSize) * 100) / 100;
    const decor = px > 40 && !!e.closest('h1');
    if (!echelle.includes(px) && !decor) faux.push(nom(e.parentElement || e) + ' > ' + nom(e) + ' : ' + px + ' px « ' + quoi.slice(0, 30) + ' »');
  };
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest(hors) || !vu(e)) continue;
    const champ = e.matches('input:not([type=checkbox], [type=radio], [type=range], [type=color], [type=file], [type=hidden]), textarea, select');
    const texte = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(' ').trim();
    if (champ) juger(e, getComputedStyle(e), e.value || e.placeholder || e.type || '');
    else if (/[\p{L}\p{N}]/u.test(texte) && !e.closest('option, select')) juger(e, getComputedStyle(e), texte);
    for (const pseudo of ['::before', '::after']) {
      const s = getComputedStyle(e, pseudo);
      if (/^"[^"]*[\p{L}\p{N}][^"]*"$/u.test(s.content) && s.display !== 'none') juger(e, s, pseudo + ' ' + s.content);
    }
  }
  return [...new Set(faux)];
}"""
BARRE_JS = r"""() => {
  const barre = document.querySelector('.toolbar');
  if (!barre || !barre.checkVisibility()) return null;
  const vu = (e) => !!e && e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().height > 0;
  return { hauteur: barre.getBoundingClientRect().height, etape: vu(barre.querySelector('.mp-trame-role')), sousTitre: vu(barre.querySelector('.tb-brand-sub:not(.mp-trame-role)')) };
}"""
ONGLETS_JS = "() => [...document.querySelectorAll('.ui-tabbar [role=tab], .tab-bar .tab-btn')].filter(e => e.checkVisibility()).length"
ONGLET_JS = "(i) => { [...document.querySelectorAll('.ui-tabbar [role=tab], .tab-bar .tab-btn')].filter(e => e.checkVisibility())[i].click(); }"
OUVRIR_TOUT_JS = """() => {
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  for (const t of document.querySelectorAll('.ui-fold-head')) {          // les sections repliables fermées (hors <details>)
    if (t.closest('summary') || t.tagName === 'SUMMARY') continue;
    const s = t.closest('[data-open]');
    if (t.getAttribute('aria-expanded') === 'false' || (s && s.getAttribute('data-open') === 'false')) t.click();
  }
}"""
FERMEES_JS = "() => [...document.querySelectorAll('.ui-fold-head')].filter(t => t.checkVisibility() && (t.getAttribute('aria-expanded') === 'false' || (t.closest('[data-open]') && t.closest('[data-open]').getAttribute('data-open') === 'false'))).map(t => t.textContent.trim().slice(0, 30))"
# le nom accessible de la marque : son aria-label s'il est posé, sinon son contenu lu (ni caché, ni aria-hidden)
NOM_MARQUE_JS = """() => {
  const b = document.querySelector('.toolbar .tb-brand'), l = document.querySelector('.toolbar .mp-trame-role');
  if (!b || !l || !l.checkVisibility({ visibilityProperty: true })) return null;
  const sub = [...b.querySelectorAll('.tb-brand-sub:not(.mp-trame-gauge)')].map(e => e.textContent.trim()).filter(Boolean);
  const lu = b.getAttribute('aria-label') || [...b.children].filter(c => c.getAttribute('aria-hidden') !== 'true' && c.checkVisibility({ visibilityProperty: true })).map(c => c.textContent.trim()).join(' ');
  return { nom: lu, sub: sub };
}"""
THEMES_VUS = ('cw-nato', 'cartes-jour', 'archives-jour')


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1366, 820, False), (390, 844, True)], ids=['bureau', 'telephone'])
def test_les_tailles_calculees_la_barre_et_le_sous_titre(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    echecs, lignes_vues = [], 0
    arguments = [list(ECHELLE), HORS_INTERFACE]

    def textes(cible, ou):
        cible.evaluate(OUVRIR_TOUT_JS)
        cible.evaluate("() => document.fonts.ready.then(() => true)")
        attendre_images(cible, 2)
        echecs.extend('%s : %s' % (ou, f) for f in cible.evaluate(TEXTES_JS, arguments))

    for th in THEMES_VUS:                      # l'accueil d'abord, aucun outil ouvert
        theme(pg, {}, th)
        textes(pg, 'accueil %s' % th)
    frs = {}
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc', 'fm', 'hq'):
        frs[tid] = montre(pg, tid)
        frs[tid].add_style_tag(content=CSS_FIGE)       # aucune transition : une taille se lit à son arrivée
        for th in THEMES_VUS:
            theme(pg, {tid: frs[tid]}, th)
            fr = frs[tid]
            attendre_barre_stable(fr)
            etat = fr.evaluate(BARRE_JS)
            if etat:
                if etat['hauteur'] != 60:
                    echecs.append('%s %s : barre de %s px' % (tid, th, etat['hauteur']))
                if etat['etape']:
                    lignes_vues += 1
                    marque = fr.evaluate(NOM_MARQUE_JS)
                    if not marque or not marque['nom'] or any(x.lower() in marque['nom'].lower() for x in marque['sub']):
                        echecs.append('%s %s : nom accessible de la marque %r' % (tid, th, marque))
                    if etat['sousTitre']:
                        echecs.append('%s %s : le sous-titre reste sous la ligne de l\'étape' % (tid, th))
            n = fr.evaluate(ONGLETS_JS)
            for i in range(max(n, 1)):
                if n:
                    fr.evaluate(ONGLET_JS, i)
                textes(fr, '%s %s onglet %d' % (tid, th, i))
                restent = fr.evaluate(FERMEES_JS)
                if restent:
                    echecs.append('%s %s onglet %d : sections restées fermées %s' % (tid, th, i, restent))
    assert not echecs, sorted(set(echecs))[:60]
    if not touch:
        assert lignes_vues, "la ligne de l'étape n'a été vue dans aucune barre"
