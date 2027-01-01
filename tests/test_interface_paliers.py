"""Les paliers de largeur : les mêmes dans les sept outils et à l'accueil ; trois cartes par rangée sur une tablette tenue droite ; la recherche du Route Planner sous la barre des modes ; les contrastes repris.
① se lit dans les sources et dans dist/ (sans navigateur) ; le reste se joue sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), par le DOM et le calcul."""
import re
import statistics
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_accueil_stable, attendre_fenetre, attendre_images, attendre_mise_en_page  # noqa: E402
from test_lisibilite import browser, montre, needs_pw, ouvre, shell, theme  # noqa: E402,F401
from test_onglets_rp import ROW  # noqa: E402
from test_v3_charte import png_pixels, ratio  # noqa: E402

THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit')
OUTILS = ('hq', 'bg', 'rs', 'rp', 'dg', 'fc', 'fm')

# ---------------------------------------------------------------- ① les seules conditions de largeur
PALIERS = {'(max-width: 479.98px)', '(min-width: 480px)', '(max-width: 719.98px)', '(min-width: 720px)',
           '(max-width: 1023.98px)', '(min-width: 1024px)', '(max-width: 1599.98px)', '(min-width: 1600px)'}
SOURCES = sorted(ROOT.glob('*.py')) + sorted((ROOT / 'dist').glob('*.html'))


def test_les_seules_conditions_de_largeur_sont_les_quatre_paliers():
    assert len(list((ROOT / 'dist').glob('*.html'))) == 8
    fautes, vues = [], set()
    for f in SOURCES:
        texte = re.sub(r'@container[^{;\n]*\{', '{', f.read_text(encoding='utf-8'))        # les seuils de conteneur se mesurent : hors des paliers
        for c in re.findall(r'\(\s*(?:min|max)-(?:device-)?width\s*:[^()]*\)', texte):
            vues.add(c)
            if c not in PALIERS:
                fautes.append((f.name, c))
        fautes += [(f.name, c) for c in re.findall(r'@media[^{;\n]*\bwidth\s*[<>]=?[^{;\n]*', texte)]                  # la syntaxe par intervalle aussi
        n = r'(?:window\.)?innerWidth'
        fautes += [(f.name, c) for c in re.findall(n + r'\s*(?:<=?|>=?|===?|!==?)\s*\d+|\b\d+\s*(?:<=?|>=?|===?|!==?)\s*' + n + r'\b', texte)]
        fautes += [(f.name, c) for c in re.findall(n + r'\s*(?:<=?|>=?)\s*[A-Za-z_$][\w$.]*', texte)]                        # ni à un nom qui porterait le nombre
    assert not fautes, sorted(set(fautes))[:20]
    assert {'(max-width: 479.98px)', '(max-width: 719.98px)', '(max-width: 1023.98px)', '(min-width: 1024px)', '(max-width: 1599.98px)'} <= vues


# ---------------------------------------------------------------- ② l'accueil d'une tablette tenue droite
# les cartes du mur à plat (leur penché et leur entrée ne changent pas la place qu'elles prennent)
A_PLAT = '.print { transform: none !important; } .reveal { opacity: 1 !important; translate: none !important; }'
ACCUEIL = r"""() => {
  const vu = e => e.checkVisibility(), boite = e => { const g = document.createRange(); g.selectNodeContents(e); return [e.getBoundingClientRect(), ...[...g.getClientRects()].filter(r => r.width > 0)]; };
  const lignes = e => { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), y = []; let n; while (n = w.nextNode()) { if (!n.textContent.trim()) continue; const g = document.createRange(); g.selectNodeContents(n); for (const r of g.getClientRects()) if (r.width > 0) y.push((r.top + r.bottom) / 2); }
    y.sort((a, b) => a - b); return y.filter((v, i) => i === 0 || v - y[i - 1] > 8).length; };
  const hors = [], boutons = [];
  let textes = 0;
  for (const c of [...document.querySelectorAll('.active-row .print, .soon-row .print, .tr-band')].filter(vu)) {
    const b = c.getBoundingClientRect();
    for (const e of [...c.querySelectorAll('.ptitle, .pstatus, .tr-etat, .cta, .tr-quoi, .pdesc')].filter(vu)) {
      textes++;
      const q = boite(e);
      if (Math.min(...q.map(r => r.left)) < b.left - .5 || Math.max(...q.map(r => r.right)) > b.right + .5) hors.push([c.id, e.className]);
    }
  }
  for (const e of [...document.querySelectorAll('.print .cta, .tr-band button')].filter(vu)) if (lignes(e) > 1 || e.scrollWidth > e.clientWidth + 1) boutons.push(e.textContent.trim());
  const rangees = [];
  for (const row of [...document.querySelectorAll('.active-row')].filter(vu)) {
    const y = [...row.children].filter(vu).map(k => k.offsetTop).sort((a, b) => a - b), n = [];
    y.forEach((v, i) => { if (i === 0 || v - y[i - 1] > 40) n.push(1); else n[n.length - 1]++; });
    rangees.push(n);
  }
  // le tracé de la route (Salle des cartes) ne passe pas sur le titre
  let surTitre = 0;
  const route = document.querySelector('.ct-route'), h1 = document.querySelector('.wall-head .tab h1');
  if (route && vu(route) && h1) {
    const q = boite(h1).slice(1), dedans = (x, y) => q.some(r => x > r.left && x < r.right && y > r.top + r.height * .12 && y < r.bottom - r.height * .12);
    for (const p of route.querySelectorAll('path')) { const m = p.getScreenCTM(), L = p.getTotalLength(); for (let s = 0; s <= L; s += 4) { const a = p.getPointAtLength(s).matrixTransform(m); if (dedans(a.x, a.y)) surTitre++; } }
    for (const c of route.querySelectorAll('circle, text')) { const r = c.getBoundingClientRect(); if (dedans(r.left + r.width / 2, r.top + r.height / 2)) surTitre++; }
  }
  // Salle des cartes, carte serrée : la pastille du numéro ne recouvre pas le pictogramme, et le titre à côté de lui est à 8 px
  const pastilles = [];
  for (const c of [...document.querySelectorAll('.active-row .print')].filter(vu)) {
    const n = c.querySelector('.tr-num'), s = c.querySelector('.ct-sym'), h = c.querySelector('.ptitle');
    if (!s || !vu(s) || !n || !vu(n)) continue;
    const a = n.getBoundingClientRect(), b = s.getBoundingClientRect(), q = h.getBoundingClientRect();
    if (Math.hypot(a.left + a.width / 2 - b.left - b.width / 2, a.top + a.height / 2 - b.top - b.height / 2) < (a.width + b.width) / 2 - .5) pastilles.push([c.id, 'recouvert']);
    if (q.top < b.bottom - 1 && Math.abs(q.left - b.right - 8) > .5) pastilles.push([c.id, 'écart', q.left - b.right]);
  }
  const t = document.getElementById('bigstamp');
  return { pastilles, hors, boutons, rangees, textes, surTitre, titre: h1 ? getComputedStyle(h1).fontSize : null, tampon: !!t && vu(t), defile: document.documentElement.scrollWidth - innerWidth };
}"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_l_accueil_d_une_tablette_droite(browser, lang):
    pg = shell(browser, 720, 1133, lang=lang, touch=True)
    pg.add_style_tag(content=A_PLAT)
    fautes = []
    for th in THEMES:
        theme(pg, {}, th)
        for w in (720, 744, 820, 1023):
            pg.set_viewport_size({'width': w, 'height': 1133})
            attendre_fenetre(pg, w, 1133)
            attendre_accueil_stable(pg)
            m = pg.evaluate(ACCUEIL)
            assert m['textes'] >= 12, (th, w, m)
            if m['hors'] or m['boutons'] or m['defile'] > 0 or m['tampon'] or m['surTitre']:
                fautes.append((th, w, m))
            if not th.startswith('archives') and not (m['rangees'] and all(n == 3 for r in m['rangees'] for n in r)):
                fautes.append((th, w, 'cartes par rangée', m['rangees']))
            if th.startswith('cartes') and m['pastilles']:
                fautes.append((th, w, 'pastille', m['pastilles']))
            if th.startswith('cartes') and m['titre'] != '64px':
                fautes.append((th, w, 'titre', m['titre']))
    theme(pg, {}, 'cw-nato')
    pg.set_viewport_size({'width': 1024, 'height': 1133})
    attendre_fenetre(pg, 1024, 1133)
    attendre_accueil_stable(pg)
    assert pg.evaluate(ACCUEIL)['tampon']                                   # « Declassified » revient à partir de 1 024 px
    assert not fautes, fautes[:8]
    assert pg.errs == []
    pg.context.close()


# ---------------------------------------------------------------- ③ les sept outils aux bords des paliers
DEUX_ZONES = {'rp': ('#panel', '.mapwrap'), 'dg': ('#editor', '#preview-wrap'), 'bg': ('#editor', '#preview-wrap')}
ZONES = """([l, r]) => { const a = document.querySelector(l), b = document.querySelector(r), t = document.getElementById('tab-bar'), vu = e => !!e && e.checkVisibility() && e.getBoundingClientRect().width > 0;
  return { cote: vu(a) && vu(b) && a.getBoundingClientRect().right <= b.getBoundingClientRect().left + 1, onglets: vu(t) }; }"""
DEFILE = "() => document.documentElement.scrollWidth - innerWidth"


@needs_pw
def test_les_sept_outils_ne_defilent_pas_en_largeur(browser):
    pg = shell(browser, 479, 900, touch=True)
    frs = ouvre(pg, list(OUTILS))
    fautes = []
    for w, h in ((479, 900), (480, 900), (719, 1024), (720, 1024), (1023, 768), (1024, 768), (1024, 1366)):
        pg.set_viewport_size({'width': w, 'height': h})
        attendre_fenetre(pg, w, h)
        for tid in OUTILS:
            fr = montre(pg, tid)
            attendre_fenetre(fr, w, fr.evaluate('innerHeight'))
            d = (fr.evaluate(DEFILE), pg.evaluate(DEFILE))
            if max(d) > 0:
                fautes.append((tid, w, h, 'défile', d))
            if tid in DEUX_ZONES and (w, h) in ((1023, 768), (1024, 1366)):
                z = fr.evaluate(ZONES, list(DEUX_ZONES[tid]))
                if (w == 1024 and not (z['cote'] and not z['onglets'])) or (w == 1023 and not (z['onglets'] and not z['cote'])):
                    fautes.append((tid, w, h, 'zones', z))
    assert frs and not fautes, fautes
    assert pg.errs == []
    pg.context.close()


# ---------------------------------------------------------------- ④ la ligne d'un point du Route Planner à l'appoint
ENTIERS = """() => ['#pts .pt-row.pts [data-k=name]', '#pts .pt-pos [data-pk=coord]'].flatMap(s => { const l = [...document.querySelectorAll(s)];
  return l.length ? l.filter(e => !e.value || e.scrollWidth > e.clientWidth + 1).map(e => [s, e.value, e.scrollWidth, e.clientWidth]) : [[s, 'absent']]; })"""


@needs_pw
def test_la_ligne_d_un_point_tient_sur_une_rangee_des_480_px(browser):
    pg = shell(browser, 480, 900, touch=True)
    fr = ouvre(pg, ['rp'])['rp']
    attendre_mise_en_page(fr)
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"route\"]').click()")      # au téléphone, l'outil s'ouvre sur Carte : la ligne d'un point se lit dans l'onglet Route
    attendre_mise_en_page(fr)
    m = fr.evaluate(ROW)
    assert abs(m['name']['t'] - m['alt']['t']) <= 1 and abs(m['alt']['t'] - m['ref']['t']) <= 1 and abs(m['num']['t'] - m['del']['t']) <= 1 and m['row']['h'] <= 46, m
    assert fr.evaluate(ENTIERS) == []
    pg.set_viewport_size({'width': 479, 'height': 900})
    attendre_fenetre(pg, 479, 900)
    attendre(fr, 'innerWidth === 479', 'le cadre à 479 px', lu='innerWidth')
    attendre_images(fr, 3)
    m = fr.evaluate(ROW)
    assert m['name']['t'] < m['alt']['t'] - 20 and abs(m['alt']['t'] - m['gs']['t']) <= 1 and abs(m['alt']['t'] - m['ref']['t']) <= 1, m
    assert pg.errs == []
    pg.context.close()


# ---------------------------------------------------------------- ⑤ la recherche du Route Planner
CROISE = """() => { const r = e => e.getBoundingClientRect(), p = r(document.getElementById('sr-panel')), t = r(document.querySelector('.tapmode')), b = r(document.querySelector('.rp-search-btn'));
  return { liste: document.getElementById('sr-list').checkVisibility(), rangees: document.querySelectorAll('#sr-list .sr-row[data-i]').length, sousCarte: p.bottom - r(__RP.map.getContainer()).bottom,
           barre: t.width > 0 && p.left < t.right && p.right > t.left && p.top < t.bottom && p.bottom > t.top, bord: p.left < 0 || p.top < 0 || p.right > innerWidth + .5 || p.bottom > innerHeight + .5,
           haut: p.top - b.top, sous: p.top - t.bottom, large: p.width }; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(360, 740), (412, 915), (600, 960), (720, 1024), (1280, 800)])
def test_le_champ_de_recherche_s_ouvre_sous_la_barre_des_modes(browser, w, h):
    pg = shell(browser, w, h, touch=w < 1280)
    fr = ouvre(pg, ['rp'])['rp']
    attendre_mise_en_page(fr)
    fr.locator('.rp-search-btn').click()
    attendre(fr, "!document.getElementById('sr-panel').hidden && document.getElementById('sr-panel').getBoundingClientRect().width > 0", 'le panneau de recherche ouvert')
    attendre_images(fr, 3)
    for saisie in ('', 'an'):                                   # le champ seul, puis avec sa liste de résultats (deux lettres au moins : SR_MIN)
        fr.locator('#sr-in').fill(saisie)
        attendre_images(fr, 3)
        m = fr.evaluate(CROISE)
        assert m['large'] > 200 and not m['barre'] and not m['bord'], (saisie, m)
        assert (m['liste'] and m['rangees'] > 0) if saisie else not m['liste'], (saisie, m)
        if w in (412, 600):
            assert m['sousCarte'] <= .5, (saisie, m)                   # le bas du panneau reste dans la carte
        if w == 1280:
            assert abs(m['haut']) <= 1, m
    assert pg.errs == []
    pg.context.close()


# ---------------------------------------------------------------- ⑥ les quatre contrastes, sous les huit thèmes
CHOISI = """() => [...document.querySelectorAll('.dsp-seg .tb-btn.on')].filter(e => e.checkVisibility()).map(e => window.__contraste(e))"""
SOUS_TITRES = """() => [...document.querySelectorAll('.dsp-sub')].filter(e => e.checkVisibility()).map(e => window.__contraste(e))"""
# les cartes du mur écrivent leur papier en color(srgb …), que __contraste ne lit pas : ces couleurs-là sont récrites en rgb(…), à l'identique, sur les fonds de l'élément et de ses parents
CONTOUR = """(e) => { const rgb = s => s.replace(/color\\(srgb ([\\d.]+) ([\\d.]+) ([\\d.]+)(?: \\/ ([\\d.]+))?\\)/g, (m, r, g, b, a) => 'rgba(' + [r, g, b].map(v => Math.round(v * 255)).join(', ') + ', ' + (a === undefined ? 1 : a) + ')');
  const avant = [];
  for (let p = e; p; p = p.parentElement) for (const k of ['background-color', 'background-image']) { const v = getComputedStyle(p).getPropertyValue(k); if (v.includes('color(srgb')) { avant.push([p, k, p.style.getPropertyValue(k), p.style.getPropertyPriority(k)]); p.style.setProperty(k, rgb(v), 'important'); } }
  const c = getComputedStyle(e), out = { vu: e.matches(':focus-visible'), style: c.outlineStyle, large: parseFloat(c.outlineWidth), retrait: parseFloat(c.outlineOffset), couleur: c.outlineColor, r: window.__contraste(e, c.outlineColor) };
  for (const [p, k, v, q] of avant.reverse()) p.style.setProperty(k, v, q);
  return out; }"""
AFFICHAGE = "() => document.getElementById('btn-display').click()"


@needs_pw
def test_le_menu_affichage_se_lit_sous_les_huit_themes(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg', 'fc', 'rp'])
    fautes = []
    for th in THEMES:
        theme(pg, frs, th)
        for tid in frs:
            fr = montre(pg, tid)
            fr.evaluate(AFFICHAGE)
            attendre(fr, "[...document.querySelectorAll('.dsp-seg .tb-btn.on')].some(e => e.checkVisibility())", 'le menu Affichage ouvert')
            attendre_images(fr, 3)
            on, sub = fr.evaluate(CHOISI), fr.evaluate(SOUS_TITRES)
            assert on and (sub or tid != 'rp'), (th, tid, on, sub)
            fautes += [(th, tid, 'choix en cours', c) for c in on if c['ratio'] < 4.5]
            fautes += [(th, tid, 'sous-titre', c) for c in sub if c['ratio'] < 4.5]
            fr.evaluate(AFFICHAGE)
            attendre(fr, "![...document.querySelectorAll('.dsp-seg .tb-btn.on')].some(e => e.checkVisibility())", 'le menu Affichage fermé')
    assert not fautes, fautes[:8]
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_le_focus_d_un_etat_a_l_accueil_se_voit_sous_les_huit_themes(browser):
    pg = shell(browser, 1366, 820)
    pg.add_style_tag(content=A_PLAT)
    fautes = []
    for th in THEMES:
        theme(pg, {}, th)
        attendre_accueil_stable(pg)
        pg.keyboard.press('Tab')
        boutons = [b for b in pg.query_selector_all('button.tr-etat') if b.is_visible()]
        assert boutons, th
        for b in boutons:
            b.focus()
            c = b.evaluate(CONTOUR)
            if not c['vu'] or c['style'] == 'none' or c['large'] < 2 or c['r']['ratio'] < 3:
                fautes.append((th, c))
    assert not fautes, fautes[:8]
    assert pg.errs == []
    pg.context.close()


COUVERTURE = """(e) => { const v = s => [s.outlineStyle, parseFloat(s.outlineWidth), parseFloat(s.outlineOffset), s.outlineColor], x = document.createElement('i');
  x.style.color = 'var(--amber)'; document.body.appendChild(x); const ambre = getComputedStyle(x).color; x.remove();
  return { vu: e.matches(':focus-visible'), boite: v(getComputedStyle(e)), voile: v(getComputedStyle(e, '::after')), ambre: ambre, clair: window.__contraste(e, getComputedStyle(e, '::after').outlineColor).ratio }; }"""


def contraste_du_bord_bas(boite):
    """Sur la capture de la couverture : le contour (à 1 et 2 px du bord bas) contre la photo sous son dégradé (à 5 px), la médiane des colonnes."""
    png = boite.screenshot()
    w, h = struct.unpack('>II', png[16:24])
    px = png_pixels(png)
    ligne = lambda y: px[y * w:(y + 1) * w]
    a, b, photo = ligne(h - 2), ligne(h - 3), ligne(h - 6)
    return statistics.median(ratio(max(a[x], b[x], key=sum), photo[x]) for x in range(8, w - 8))


@needs_pw
@pytest.mark.parametrize('w,h', [(360, 740), (1280, 800)])
def test_le_focus_de_la_couverture_du_field_manual_se_voit_au_dessus_du_degrade(browser, w, h):
    pg = shell(browser, w, h, touch=w < 1280)
    frs = ouvre(pg, ['fm'])
    fr = frs['fm']
    for th in THEMES:
        theme(pg, frs, th)
        pg.keyboard.press('Tab')
        b = fr.wait_for_selector('.cover-img-box[data-zoomable]')
        b.focus()
        attendre_images(fr, 3)
        c = b.evaluate(COUVERTURE)
        assert c['vu'], (th, c)
        if th.startswith(('cartes', 'archives')):                  # Salle des cartes et Archives : le contour clair est celui du voile (::after), la boîte n'en a plus
            assert c['boite'][0] == 'none' and c['voile'] == ['solid', 2, -3, 'rgb(246, 239, 220)'] and c['clair'] >= 3, (th, c)
            m = contraste_du_bord_bas(b)
            assert m >= 3, (th, w, round(m, 2))
        else:                                                      # les quatre autres gardent leur contour ambre, sur la boîte
            assert c['boite'] == ['solid', 2, -3, c['ambre']] and c['voile'][0] == 'none', (th, c)
    assert pg.errs == []
    pg.context.close()
