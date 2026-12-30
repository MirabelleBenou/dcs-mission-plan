"""Contrastes des textes. ① Dans les sources : aucun texte d'interface en --khaki / --khaki-light (couleurs de filet), hors une liste fermée. ② À l'écran (shell construit, chromium, aucun réseau) : aucun texte visible et actif sous
4,5 : 1 (3 : 1 à partir de 24 px, ou de 18,66 px en gras), opacité comptée, sous les huit thèmes : à 1 440 x 1 000, les sept outils remplis par leur Exemple, sections ouvertes, menus Exporter et Affichage, l'accueil, l'index du
Field Manual et ses pages ; à 390 x 844 au doigt, chaque onglet de la barre du bas du BG, du RP, du DG et de la RS. Les contrôles passent par le DOM et le calcul.
Les textes pâles d'avant le lot sont dans la liste fermée CONNUS ; le volet fermé du sommaire (hors de la fenêtre) et deux signes de décor de l'accueil ne sont pas lus."""
import re

import pytest

from test_lisibilite import CONTRASTE_JS, ROOT, browser, montre, needs_pw, ouvre, shell  # noqa: F401
from banc_attente import attendre, attendre_images, attendre_navigation_stable

THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit')

# ---- ① les sources ----
KHAKI = re.compile(r"(?:(?<![-\w])(?:-webkit-text-fill-)?color\s*:\s*(?:color-mix\([^;}\n]*?)?|\.style\.color\s*=\s*['\"])var\(--khaki(?:-light)?\b")
# Gardent le khaki : les commandes grisées (sélecteur [aria-disabled="true"]), les deux chevrons de la barre, et ce qui est dessiné dans un document ou sur une image
GARDENT = {
    'ui_block.py': {'.tb-more-chev', '.toolbar .tb-brand.tb-switch::after'},
    'build_briefing_generator.py': {'.p-imgframe.empty::after'},
    'build_recon_station.py': {'.img-credit', '.point-marker', '.preview-placeholder'},
    'build_flight_configurator.py': {'.cmp-credit'},
    'build_field_manual.py': {'.cover-title-sub', '.fm-callout-key-icon', '.fm-stub-placeholder small'},
}
CASE_BG = '— non assigné —'                        # la case d'un tableau du briefing (un document), écrite en style sur la balise


def membres(s, i):
    """Les membres (séparés par une virgule hors parenthèses) du sélecteur entier, sur toutes ses lignes, de la règle qui porte la déclaration à la position i."""
    bloc = s.rfind('{', 0, i)
    while bloc > 0 and s[bloc - 1] == '{':          # les accolades doublées des f-strings
        bloc -= 1
    debut = max(s.rfind('}', 0, bloc) + 1, s.rfind('{', 0, bloc) + 1, s.rfind('"""', 0, bloc) + 3, 0)
    tete = re.sub(r'/\*.*?\*/', '', s[debut:bloc], flags=re.S).split('*/')[-1]       # « */ » seul : une accolade dans un commentaire a coupé celui-ci
    liste, niveau, courant = [], 0, ''
    for c in tete:
        niveau += (c == '(') - (c == ')')
        if c == ',' and not niveau:
            liste.append(courant)
            courant = ''
        else:
            courant += c
    return [' '.join(m.split()) for m in liste + [courant]]


def grise(membre):
    """Le membre vise une commande grisée : [aria-disabled="true"] ailleurs que dans un :not(…)."""
    reste, avant = membre, None
    while reste != avant:                           # les :not(…), de l'intérieur vers l'extérieur
        avant, reste = reste, re.sub(r':not\((?:[^()]|\([^()]*\))*\)', '', reste)
    return '[aria-disabled="true"]' in reste


def test_aucun_texte_d_interface_en_khaki():
    fautifs, vus = [], {}
    for f in sorted(ROOT.glob('build_*.py')) + sorted(ROOT.glob('*_block.py')):
        s = f.read_text(encoding='utf-8')
        for m in KHAKI.finditer(s):
            ligne = s[s.rfind('\n', 0, m.start()) + 1:s.find('\n', m.start())]
            if f.name == 'build_briefing_generator.py' and CASE_BG in ligne:
                continue
            liste = membres(s, m.start())
            gardes = GARDENT.get(f.name, set())
            if all(grise(x) or x in gardes for x in liste):         # la règle n'est exemptée que si tous ses membres le sont
                for x in liste:
                    if x in gardes:
                        vus.setdefault(f.name, set()).add(x)
                continue
            fautifs.append('%s:%d %s' % (f.name, s.count('\n', 0, m.start()) + 1, ', '.join(liste)[:120]))
    assert not fautifs, 'textes en khaki :\n' + '\n'.join(fautifs)
    assert vus == GARDENT, 'la liste fermée ne correspond plus aux sources : %r' % vus


# ---- ② l'écran ----
BALAYAGE = """() => {
  const fautes = {}; let n = 0;
  const hex = (x) => [1, 3, 5].map(i => parseInt(x.slice(i, i + 2), 16));
  const nom = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + [...e.classList].join('.') + (e.id || e.classList.length ? '' : ' < ' + (e.parentElement.classList[0] || e.parentElement.tagName.toLowerCase()));
  const note = (k, ratio, m) => { if (!fautes[k] || ratio < fautes[k][0]) fautes[k] = [ratio, m]; };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const t = walk.currentNode; if (!t.textContent.trim()) continue;
    const e = t.parentElement;
    if (!e || e.closest('svg,script,style,canvas,#preview,#preview-wrap,.preview,.dc-page,.page,.leaflet-container,[disabled],[aria-disabled=true],[hidden],.off')) continue;
    if (!e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const r = e.getBoundingClientRect(); if (r.width <= 1 || r.height <= 1) continue;          // rien à l'écran : le texte réservé aux lecteurs d'écran (1 px)
    if (e.closest('#fmnav-panel') && (r.left >= window.innerWidth || r.right <= 0)) continue;     // le volet fermé du sommaire du manuel : hors de la fenêtre
    if (e.matches('.tr-ico[aria-hidden="true"]')) continue;                                        // décor : le signe d'état de l'accueil, caché aux lecteurs d'écran, l'état est écrit à côté
    if (e.matches('.foot .dot') && t.textContent.trim() === '·') continue;                          // décor : le point entre deux mentions du pied
    let c, op = 1;
    try { c = window.__contraste(e); } catch (x) { const g = getComputedStyle(e); note('illisible ' + nom(e), 0, g.color + ' / ' + g.backgroundColor + ' / ' + g.backgroundImage.slice(0, 120) + ' ' + String(x).slice(0, 60)); continue; }
    n++;
    for (let q = e; q && q.nodeType === 1; q = q.parentElement) op *= parseFloat(getComputedStyle(q).opacity);
    if (op < 0.995 && op > 0.05) {
      const a = hex(c.fg), b = hex(c.fond), m = a.map((v, i) => Math.round(v * op + b[i] * (1 - op)));
      const z = window.__contraste(e, 'rgb(' + m.join(',') + ')'); c = { ratio: z.ratio, fg: z.fg + ' opacité ' + op.toFixed(2), fond: z.fond };
    }
    const cs = getComputedStyle(e), px = parseFloat(cs.fontSize), seuil = px >= 24 || (px >= 18.66 && +cs.fontWeight >= 700) ? 3 : 4.5;
    if (c.ratio < seuil) note(nom(e), c.ratio, c.fg + ' sur ' + c.fond + ' = ' + c.ratio + ' « ' + t.textContent.trim().slice(0, 30) + ' »');
  }
  for (const e of document.querySelectorAll('input,textarea')) {
    if (!e.placeholder || e.disabled || !e.checkVisibility()) continue;
    const c = window.__contraste(e, getComputedStyle(e, '::placeholder').color);
    if (c.ratio < 4.5) note('indice ' + nom(e), c.ratio, c.fg + ' sur ' + c.fond + ' = ' + c.ratio + ' « ' + e.placeholder.slice(0, 30) + ' »');
  }
  return { n: n, fautes: fautes };
}"""
OUVRE_TOUT = "() => { for (const d of document.querySelectorAll('details')) d.open = true; }"
OUTILS = ('rp', 'rs', 'dg', 'bg', 'fc', 'hq', 'fm')
# Les menus d'export et d'affichage qu'un outil doit au moins montrer ; tout bouton à menu de sa barre est ouvert
ATTENDUS = {('rp', 'btn-export-menu'), ('rp', 'btn-display'), ('rs', 'btn-export'), ('dg', 'btn-display'), ('bg', 'btn-display'), ('fc', 'btn-display')}
A_MENU = "() => [...document.querySelectorAll('.toolbar button[aria-haspopup]')].filter(b => b.id && !b.disabled && b.checkVisibility()).map(b => b.id)"
PAGES_FM = ('rs', 'hq', 'bg', 'dg', 'rp', 'fc', 'start', 'minimum')


# Textes pâles d'avant ce lot (pages du manuel dans l'accent d'un chapitre, accueil), que le balayage tolère. Cette liste se vide, elle ne s'allonge pas.
# (l'outil ou l'accueil, le sélecteur — après « < », le parent d'un élément sans id ni classe —, les thèmes, le pire contraste relevé)
ORIGINE = ('cw-nato', 'cw-soviet', 'modern-east')
CONNUS = (
    ('accueil', 'a. < mp-signature', ('cartes-jour',), 3.15),
    ('accueil', 'div.tr-quoi', ('cw-nato',), 4.44),
    ('accueil', 'span.tr-quoi-n', ('cw-nato',), 4.44),
    ('fm', 'a.fm-lnk', ORIGINE + ('cartes-jour',), 3.61),
    ('fm', 'a.fm-xl', ORIGINE + ('modern-nato', 'cartes-jour', 'archives-jour'), 3.53),
    ('fm', 'h3.lang-block', ORIGINE, 4.23),
    ('fm', 'h4. < fm-rd-col', ORIGINE, 3.73),
    ('fm', 'h4.lang-block', ORIGINE, 4.23),
    ('fm', 'span. < fmnav-n', ORIGINE, 4.23),
    ('fm', 'span.fmnav-n', ORIGINE, 4.23),
)


def connu(th, ou, quoi, ratio):
    return any(ou.split()[0] == o and quoi == q and th in themes and ratio >= pire - 0.05 for o, q, themes, pire in CONNUS)


class Releve:
    def __init__(self):
        self.fautes, self.textes, self.menus = {}, {}, set()

    def lit(self, cadre, th, ou):
        attendre_images(cadre, 2)
        r = cadre.evaluate(BALAYAGE)
        self.textes[ou] = max(self.textes.get(ou, 0), r['n'])
        for k, (ratio, m) in r['fautes'].items():
            if not connu(th, ou, k, ratio):
                self.fautes.setdefault((th, ou, k), m)

    def menus_de(self, fr, th, tid):
        for b in fr.evaluate(A_MENU):
            fr.locator('#' + b).click()
            attendre(fr, "document.getElementById(arg).getAttribute('aria-expanded') === 'true'", 'le menu ' + b, arg=b, delai=15000, polling=100)
            self.menus.add((tid, b))
            self.lit(fr, th, tid)
            fr.page.keyboard.press('Escape')

    def bilan(self):
        assert not self.fautes, '%d texte(s) sous le seuil :\n%s' % (len(self.fautes), '\n'.join('%s : %s' % (' | '.join(k), v) for k, v in sorted(self.fautes.items())))


# Le même calcul que test_lisibilite, qui lit aussi les couleurs « color(srgb r g b / a) » que rendent les color-mix() des thèmes Salle des cartes et Archives, textes et fonds
CONTRASTE_SRGB_JS = CONTRASTE_JS.replace(
    "const parse = (s) => { const m = s.match(",
    "const parse = (s) => { const k = s.match(/color\\(srgb ([^)]+)\\)/); if (k) { const q = k[1].split(/[ \\/]+/).filter(Boolean).map(Number); return { r: q[0] * 255, g: q[1] * 255, b: q[2] * 255, a: q.length > 3 ? q[3] : 1 }; } const m = s.match(").replace(
    "bi.match(/rgba?\\([^)]+\\)/g)", "bi.match(/(?:rgba?|color)\\([^)]+\\)/g)")


def pose_theme(pg, frs, th):
    pg.evaluate('(t) => setTheme(t)', th)
    for fr in frs.values():
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + th, arg=th, delai=15000, polling=100)


@needs_pw
def test_aucun_texte_pale_au_bureau(browser):
    pg = shell(browser, 1440, 1000)
    frs = ouvre(pg, list(OUTILS))
    for cadre in (pg, *frs.values()):
        cadre.evaluate(CONTRASTE_SRGB_JS)
    rel = Releve()
    for th in THEMES:
        pose_theme(pg, frs, th)
        for tid in OUTILS:
            fr = montre(pg, tid)
            fr.evaluate(OUVRE_TOUT)
            rel.lit(fr, th, tid)
            rel.menus_de(fr, th, tid)
        fm = montre(pg, 'fm')
        for q in PAGES_FM:
            assert fm.evaluate("(q) => { if (!document.getElementById('page-' + q)) return false; showPage(q); return true; }", q), 'page du manuel absente : ' + q
            rel.lit(fm, th, 'fm page ' + q)
        fm.evaluate("() => showPage('index')")
        fm.evaluate("() => document.querySelector('.mp-back-injected').click()")
        attendre(pg, 'activeModule === null', "l'accueil (aucun outil actif)", lu='activeModule')
        attendre_navigation_stable(pg)
        rel.lit(pg, th, 'accueil')
    assert all(n > 5 for n in rel.textes.values()), rel.textes
    assert ATTENDUS <= rel.menus, rel.menus
    rel.bilan()
    assert pg.errs == []


@needs_pw
def test_aucun_texte_pale_au_telephone(browser):
    pg = shell(browser, 390, 844, touch=True)
    frs = ouvre(pg, ['bg', 'rp', 'dg', 'rs'])
    for cadre in frs.values():
        cadre.evaluate(CONTRASTE_SRGB_JS)
    rel = Releve()
    for th in THEMES:
        pose_theme(pg, frs, th)
        for tid in frs:
            fr = montre(pg, tid)
            onglets = fr.locator('.ui-tabbar > [role="tab"], .tab-btn').locator('visible=true')
            assert onglets.count() >= 2, (tid, onglets.count())
            for i in range(onglets.count()):
                onglets.nth(i).click()
                fr.evaluate(OUVRE_TOUT)
                rel.lit(fr, th, '%s onglet %d' % (tid, i))
    assert all(n > 3 for n in rel.textes.values()), rel.textes
    rel.bilan()
    assert pg.errs == []
