"""La charte de l'interface : le seuil de la vue de bureau à 1 024 px, l'accueil allégé, l'ambre réservé à l'action, une police de moins, le sélecteur d'outil encadré, le Soviet recoloré, les textes du Field Manual.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), à la souris en 1 366 x 820, au toucher en 390 x 844, et en 1 024 x 768 / 1 023 x 768 pour le seuil seul ; les contrôles passent par le DOM et le calcul,
jamais par une capture comparée au pixel."""
import re
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))
from banc_attente import (attendre, attendre_accueil_stable, attendre_barre_stable, attendre_element_stable, attendre_images, attendre_outil, attendre_style_pose, attendre_suite_a_jour,  # noqa: E402
                          attendre_theme)
import test_zones_redim as zr  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, THEMES, SEUIL, needs_pw  # noqa: E402,F401

SIX = ('hq', 'bg', 'rs', 'rp', 'dg', 'fc')
OUTILS = SIX + ('fm',)
ENCRES = {'hq': '#275a42', 'bg': '#6e460b', 'rs': '#6b3263', 'rp': '#2a5561', 'dg': '#34475f', 'fc': '#7d3818'}
SHORT = {'fr': {'bg': 'B·G', 'rp': 'R·P', 'dg': 'D·G', 'fc': 'F·C', 'rs': 'R·S', 'hq': 'H·Q', 'fm': 'F·M'},
         'en': {'bg': 'B·G', 'rp': 'R·P', 'dg': 'D·G', 'fc': 'F·C', 'rs': 'R·S', 'hq': 'H·Q', 'fm': 'F·M'}}
CTA = {'fr': '▶ Ouvrir l’outil', 'en': '▶ Open the tool'}
LARGEURS = (1366, 1280, 1024, 1023, 820, 760, 390, 360)
AMBRE = 'rgb(208, 160, 70)'
SUR_AMBRE = 'rgb(23, 20, 13)'
TEXTE = 'rgb(230, 220, 196)'
TEXTE_2 = 'rgb(179, 167, 137)'
FILTRE_TUILE = 'sepia(0.32) saturate(0.62) contrast(1.06) brightness(0.94)'


def lit(nom):
    return (ROOT / nom).read_text(encoding='utf-8')


def rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(c):
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def png_pixels(data):
    """Les pixels (r, g, b) d'un PNG 8 bits, RGB ou RGBA, sans entrelacement (ce que rend une capture de chromium) ; sans Pillow."""
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    pos, idat, w = 8, b'', None
    while pos < len(data):
        n, t = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if t == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body)
            assert depth == 8 and ctype in (2, 6) and inter == 0, (depth, ctype, inter)
        elif t == b'IDAT':
            idat += body
        pos += 12 + n
    bpp = 3 if ctype == 2 else 4
    raw, stride, rows, prev = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else (b if pb <= pc else c))) & 255
        rows.append(line)
        prev = line
    return [(r[x * bpp] / 255, r[x * bpp + 1] / 255, r[x * bpp + 2] / 255) for r in rows for x in range(w)]


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Les sources (sans navigateur)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_les_sources():
    """Plus de seuil à 1 100 px ; les cinq jetons ; les noms courts ; les couleurs du Soviet ; le numéro."""
    larg = re.compile(r'(?:max|min)-width:\s*11(?:00|01)px|max-width:\s*1099px|MOBILE_BREAKPOINT\s*=\s*1100|innerWidth\s*<=?\s*1100')
    for n in ('build_briefing_generator.py', 'build_datacard_generator.py', 'build_field_manual.py', 'build_flight_configurator.py', 'build_hq.py', 'build_recon_station.py',
              'build_route_planner.py', 'build_mission_plan.py', 'ui_block.py', 'cols_block.py'):
        reste = larg.findall('\n'.join(l for l in lit(n).splitlines() if 'grep_absent(' not in l))
        assert not reste, (n, reste)
    ui = lit('ui_block.py')
    for tok, val in (('--mp-action', '#d0a046'), ('--mp-on-action', '#17140d'), ('--mp-text', '#e6dcc4'), ('--mp-text-2', '#b3a789')):
        assert re.search(r'%s:\s*%s' % (re.escape(tok), val), ui, re.I), tok
    assert re.search(r'--mp-line:\s*var\(--khaki', ui)
    for n, sig in (('build_briefing_generator.py', 'B·G'), ('build_route_planner.py', 'R·P'), ('build_datacard_generator.py', 'D·G'), ('build_flight_configurator.py', 'F·C'),
                   ('build_recon_station.py', 'R·S'), ('build_hq.py', 'H·Q'), ('build_field_manual.py', 'F·M')):
        vals = re.findall(r"'app\.short':\s*'([^']*)'", lit(n))
        assert vals == [sig, sig], (n, vals)                                                  # le sigle, le même en français et en anglais, porté par le dictionnaire
        assert not re.search(r'class="tb-brand-short"[^>]*>\s*[A-Z]·[A-Z]\s*<', lit(n)), n   # rien en dur dans la marque
    for n in ('build_briefing_generator.py', 'build_datacard_generator.py', 'build_field_manual.py', 'build_flight_configurator.py', 'build_hq.py', 'build_mission_plan.py',
              'build_recon_station.py', 'build_route_planner.py', 'suite_file_block.py', 'ui_block.py'):
        s = lit(n).lower()
        for c in ('#d8c479', '#e8d690', '#b8a64a', '#2a3a5a', '#1a2540', '#0e1830', '#0c1222', '#4a2a85', '#6e5296'):
            assert c not in s, (n, c)
    assert re.search(r'^DEV_BUILD = \d+$', lit('version_block.py'), re.M)
    assert re.search(r'#module-loading\[data-err\] button\{[^}]*color:var\(--mp-action\)[^}]*border:1px solid var\(--mp-action\)', lit('build_mission_plan.py'))       # le bouton d'erreur de chargement est une action


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# La vue de bureau commence à 1 024 px
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
ONGLETS = {'bg': '#tab-bar', 'dg': '#tab-bar', 'rp': '#tab-bar'}


def vue(fr, tid):
    t = zr.TOOLS[tid]
    return fr.evaluate("""([l, r, tb]) => { const q = s => document.querySelector(s), vis = e => !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0;
        const h = q('.ui-vsplit'), a = q(l), b = q(r), ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect(), t = tb ? q(tb) : null;
        return { handle: !!h && vis(h), left: vis(a), right: vis(b), sideBySide: vis(a) && vis(b) && ra.right <= rb.left + 1, tabs: !!t && vis(t), over: document.documentElement.scrollWidth > innerWidth + 1 }; }""",
                       [t['left'], t['right'], ONGLETS.get(tid)])


@needs_pw
def test_desktop_layout_starts_at_1024(browser):
    pg = zr.shell(browser, 1024, 768)
    for tid in ('bg', 'dg', 'rs', 'rp'):
        fr = zr.open_tool(pg, tid)
        v = vue(fr, tid)
        assert v['handle'] and v['sideBySide'] and not v['tabs'] and not v['over'], (tid, 1024, v)
        zr.back(pg)
    fr = zr.open_tool(pg, 'bg')
    b = fr.evaluate("() => { const e = document.getElementById('bg-full-btn'); return { vis: getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0, inPreview: !!e.closest('#preview'), inEditor: !!e.closest('#editor') }; }")
    assert b['vis'] and not b['inPreview'] and not b['inEditor'], b
    fr.evaluate("() => bgFullSet(true)")
    attendre(fr, "BG_FULL === true", 'plein écran')
    assert fr.evaluate("() => getComputedStyle(document.getElementById('editor')).display === 'none'")
    fr.evaluate("() => bgFullSet(false)")
    attendre(fr, "BG_FULL === false", 'plein écran fermé')
    assert not pg.errs, pg.errs
    pg.context.close()
    pg = zr.shell(browser, 1023, 768)
    for tid in ('bg', 'dg', 'rp'):
        fr = zr.open_tool(pg, tid)
        v = vue(fr, tid)
        assert not v['handle'] and v['tabs'] and not v['sideBySide'] and not v['over'], (tid, 1023, v)
        zr.back(pg)
    assert not pg.errs, pg.errs
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# L'accueil
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
ACCUEIL_JS = """() => { const q = s => [...document.querySelectorAll(s)], cs = e => getComputedStyle(e);
  const cartes = ['hq', 'bg', 'rs', 'rp', 'dg', 'fc'].map(k => document.getElementById('card-' + k));
  const grp = document.querySelector('.mp-grp'), g = grp ? cs(grp) : null, big = document.getElementById('bigstamp'), tuile = document.querySelector('.print .shot');
  return {
    pins: cartes.map(c => c.querySelectorAll('.pin').length), pinsCentre: cartes.map(c => { const p = c.querySelector('.pin').getBoundingClientRect(), r = c.getBoundingClientRect(); return Math.abs((p.left + p.width / 2) - (r.left + r.width / 2)); }),
    tape: q('.tape').length, props: q('.props').length, classif: q('.classif, #classif').length, pinTr: q('.pin.tr').length,
    grp: g && { border: g.borderTopStyle, bg: g.backgroundColor, bgi: g.backgroundImage },
    big: big && { inHead: !!big.closest('.wall-head'), right: Math.round(big.getBoundingClientRect().right), top: Math.round(big.getBoundingClientRect().top) },
    headRight: Math.round(document.querySelector('.wall-head').getBoundingClientRect().right),
    filtre: tuile ? cs(tuile).filter : null,
    logos: cartes.map(c => { const l = c.querySelector('.logo'), s = cs(l); return { color: s.color, bord: s.borderTopColor, bg: s.backgroundColor, rad: s.borderTopLeftRadius, ink: cs(c).getPropertyValue('--tool-ink').trim().toLowerCase(), paper: cs(c).getPropertyValue('--paper').trim() }; }),
    ctas: cartes.map(c => { const b = c.querySelector('.cta'), s = cs(b), r = b.getBoundingClientRect(); return { id: c.id, next: c.dataset.etat === 'suivante', text: b.textContent.trim(), bg: s.backgroundColor, color: s.color, rad: s.borderTopLeftRadius, h: r.height, font: s.fontFamily.split(',')[0], size: s.fontSize }; }),
    save: (() => { const b = document.getElementById('btn-work-save'), s = cs(b); return { bg: s.backgroundColor, color: s.color }; })(),
    autres: q('.rail .ctrl .tb-btn, .rail button').filter(b => b.id !== 'btn-work-save' && b.getClientRects().length).map(b => cs(b).backgroundColor).filter(c => c === 'rgb(208, 160, 70)').length,
    brand: (() => { const m = document.querySelector('.plate .mark'); if (!m) return null; const s = cs(m); return { font: s.fontFamily.split(',')[0], weight: s.fontWeight, color: s.color }; })()
  }; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_home_screen(browser, lang):
    pg = shell(browser, 1366, 820, lang=lang)
    for th in THEMES:
        pg.evaluate("(t) => setTheme(t)", th)
        attendre_theme(pg, th)
        a = pg.evaluate(ACCUEIL_JS)
        assert a['pins'] == [1] * 6 and all(d < 8 for d in a["pinsCentre"]), (th, a['pins'], a['pinsCentre'])
        assert a['tape'] == 0 and a['props'] == 0 and a['classif'] == 0 and a['pinTr'] == 0, a
        assert a['grp']['border'] == 'none' and a['grp']['bg'] == 'rgba(0, 0, 0, 0)' and a['grp']['bgi'] == 'none', a['grp']
        assert a['big']['inHead'] and a['big']['right'] <= a['headRight'] + 1, (a['big'], a['headRight'])
        assert a['filtre'] == FILTRE_TUILE, a['filtre']
        for k, l in zip(SIX, a['logos']):
            assert l['ink'] == ENCRES[k] and l['color'] == 'rgb(%d, %d, %d)' % tuple(round(v * 255) for v in rgb(ENCRES[k])), (k, l)
            assert l['bg'] != 'rgba(0, 0, 0, 0)' and l['rad'] == '0px', (k, l)           # un fond plein (le papier) : le sigle ne lit pas sous les voiles de la fiche
        # la trame : la fiche de l'étape suivante de chaque rôle (les deux exemples posés : HQ pour le Mission Commander ; pour le Flight Leader c'est la remise du vol, sans fiche, le DG étant « si besoin ») porte « ▶ Commencer l'étape N » ; les cinq autres, le même appel
        assert sorted(c['id'] for c in a['ctas'] if c['next']) == ['card-hq'], a['ctas']
        debut = {'fr': '▶ Commencer l’étape %d', 'en': '▶ Start step %d'}[lang]
        assert {c['id']: c['text'] for c in a['ctas'] if c['next']} == {'card-hq': debut % 3}, a['ctas']
        ctas = [c for c in a['ctas'] if c['id'] != 'card-hq']
        assert len(ctas) == 5 and all(c['text'] == CTA[lang] for c in ctas), ctas
        assert len({(c['bg'], c['color'], c['rad'], c['font'], c['size']) for c in ctas}) == 1 and ctas[0]['rad'] == '0px' and all(c['h'] >= 40 for c in ctas), ctas
        assert a['save']['bg'] == AMBRE and a['save']['color'] == SUR_AMBRE, a['save']
        assert a['autres'] == 0
        assert a['brand'] and a['brand']['font'] == 'Oswald' and a['brand']['weight'] == '500', a['brand']
    assert not pg.errs, pg.errs
    pg.context.close()


@needs_pw
def test_tool_inks_read_on_the_card_paper(browser):
    """Les six encres contre le papier (--paper) de la fiche, dans les quatre thèmes."""
    pg = shell(browser, 1366, 820)
    pires = {}
    for th in THEMES:
        pg.evaluate("(t) => setTheme(t)", th)
        attendre_theme(pg, th)
        papier = pg.evaluate("() => getComputedStyle(document.getElementById('card-hq')).getPropertyValue('--paper').trim()")
        for k, ink in ENCRES.items():
            r = ratio(rgb(ink), rgb(papier))
            pires[(th, k)] = round(r, 2)
            assert r >= SEUIL, (th, k, ink, papier, r)
    print('encres sur --paper, le plus bas :', min(pires.items(), key=lambda kv: kv[1]))
    pg.context.close()


@needs_pw
def test_tool_abbreviation_reads_on_the_rendered_pixels(browser):
    """Le sigle (.logo) contre ce que l'œil voit sous lui : les pixels de sa boîte, texte et trait masqués, au pire pixel ; les six encres, les quatre thèmes.
    (La fiche est mise à plat le temps de la capture : la boîte d'un élément tourné est plus large que l'élément.)"""
    pg = shell(browser, 1366, 820)
    pg.add_style_tag(content='.reveal { opacity: 1 !important; translate: none !important; animation: none !important; } .print { transform: none !important; transition: none !important; }')
    attendre_suite_a_jour(pg)       # la barre de l'accueil bouge tant que l'indicateur de sauvegarde n'est pas posé : la capture tomberait à côté du sigle
    attendre_accueil_stable(pg)
    pires = {}
    for th in THEMES:
        pg.evaluate("(t) => setTheme(t)", th)
        attendre_theme(pg, th)
        for k, ink in ENCRES.items():
            pg.add_style_tag(content='.logo { color: transparent !important; border-color: transparent !important; }')
            pg.evaluate("(k) => document.querySelector('#card-' + k + ' .logo').scrollIntoView({ block: 'center' })", k)
            attendre_element_stable(pg, '#card-%s .logo' % k)
            r = pg.evaluate("(k) => { const b = document.querySelector('#card-' + k + ' .logo').getBoundingClientRect(); return { x: b.left, y: b.top, width: b.width, height: b.height }; }", k)
            px = png_pixels(pg.screenshot(clip=r))
            pg.evaluate("() => { const s = [...document.querySelectorAll('style')].pop(); if (s.textContent.indexOf('color: transparent') >= 0) s.remove(); }")
            pire = min(ratio(rgb(ink), p) for p in px)
            pires[(th, k)] = round(pire, 2)
            assert pire >= SEUIL, (th, k, ink, pire)
    print('sigles sur les pixels rendus, au pire pixel :', {'%s/%s' % k: v for k, v in sorted(pires.items())})
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# L'ambre est réservé à l'action
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
SONDE = r"""() => { const amb = c => { const m = c.match(/\d+/g); if (!m) return false; const [r, g, b] = m.map(Number); return r > 150 && g > 100 && g < 180 && b < 110 && r - b > 90; };
  const CHOISI = 'input:checked, .on, .active, .sel, .current, [aria-pressed="true"], [aria-checked="true"], [aria-selected="true"], [aria-expanded="true"]';
  /* l'élément lui-même, jamais ses descendants : l'état choisi, la puce d'état, les marques sur un objet du document, l'alerte, le triangle de repli du FC (un span) */
  const SOI = [CHOISI, '.cr-tag', '.cartouche-num', '.amorce-marker', '.shape-badge', '.cmp-over', '.fc-chev'];
  /* avec leur contenu : le bouton Sauvegarder (son icône et ses mots), le toast (son bouton), le bouton d'action hors de la barre au trait (ses mots, dans un span à HQ) */
  const AVEC = ['#btn-save', '#btn-json-export', '#btn-work-save', '.toast', '.miz-btn.primary'];
  const bad = {};
  for (const e of document.querySelectorAll('body *')) { const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
    if (e.closest('#preview, .page, .dc-page, svg, .leaflet-container, [data-mp-off]')) continue;
    const cs = getComputedStyle(e); const hit = [];
    if (amb(cs.color) && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) hit.push('texte');
    if (cs.borderTopStyle !== 'none' && parseFloat(cs.borderTopWidth) > 0 && amb(cs.borderTopColor)) hit.push('bord');
    if (cs.borderLeftStyle !== 'none' && parseFloat(cs.borderLeftWidth) > 0 && amb(cs.borderLeftColor)) hit.push('liseré');
    if (amb(cs.backgroundColor)) hit.push('fond');
    if (!hit.length) continue;
    if (SOI.some(q => e.matches(q)) || AVEC.some(q => e.closest(q))) continue;
    const k = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '') + ' [' + hit.join(',') + ']';
    bad[k] = (bad[k] || 0) + 1; }
  const save = document.getElementById('btn-save') || document.getElementById('btn-json-export');
  const tri = [...document.querySelectorAll('.ui-fold-head')].filter(h => h.getClientRects().length).slice(0, 3).map(h => getComputedStyle(h, '::before').borderLeftColor);
  return { triangles: tri, bad: Object.entries(bad).map(([k, v]) => k + ' x' + v), save: save ? { bg: getComputedStyle(save).backgroundColor, color: getComputedStyle(save).color } : null,
           autres: [...document.querySelectorAll('.toolbar .tb-btn')].filter(b => b !== save && b.getClientRects().length && getComputedStyle(b).backgroundColor === 'rgb(208, 160, 70)').length }; }"""


@needs_pw
def test_amber_is_for_actions(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    for tid, fr in frs.items():
        fr = montre(pg, tid)
        fr.evaluate("() => { document.querySelectorAll('details').forEach(d => { d.open = true; }); document.querySelectorAll('.ed-section[data-open=\"false\"]').forEach(s => s.setAttribute('data-open', 'true')); }")
        attendre_style_pose(fr)
        r = fr.evaluate(SONDE)
        assert r['bad'] == [], (tid, r['bad'])
        assert r['save'] and r['save']['bg'] == AMBRE and r['save']['color'] == SUR_AMBRE, (tid, r['save'])           # HQ aussi : son bouton est plein même désactivé
        assert r['autres'] == 0, tid
        assert (tid == 'hq' or r['triangles']) and all(c == AMBRE for c in r['triangles']), (tid, r['triangles'])      # le triangle de repli (HQ n'a pas de titre de section repliable)
        if tid == 'hq':
            assert fr.evaluate("() => document.getElementById('btn-save').disabled")                                    # rien d'ouvert : le bouton est désactivé
            fr.locator('#btn-save').hover(force=True)
            attendre_style_pose(fr)
            assert fr.evaluate("() => getComputedStyle(document.getElementById('btn-save')).backgroundColor") == AMBRE   # désactivé, il ne s'éclaircit pas au survol
            pg.mouse.move(5, 5)
        if tid in ('fc', 'hq'):
            b = fr.evaluate("""() => { const e = [...document.querySelectorAll('.miz-btn.primary')].find(x => x.getClientRects().length); if (!e) return null; const cs = getComputedStyle(e); return { color: cs.color, bord: cs.borderTopColor, bg: cs.backgroundColor }; }""")
            assert b == {'color': AMBRE, 'bord': AMBRE, 'bg': 'rgba(0, 0, 0, 0)'}, (tid, b)                            # l'action hors de la barre : l'ambre d'action, au trait
    assert not pg.errs, pg.errs
    pg.context.close()


@needs_pw
def test_interface_contrasts_in_the_four_themes(browser):
    """--mp-text et --mp-text-2 sur la barre et le panneau, --mp-on-action sur --mp-action : 4,5 : 1 au moins."""
    sur_action = ratio(rgb('#17140d'), rgb('#d0a046'))
    assert sur_action >= SEUIL
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    bas = {}
    for th in THEMES:
        theme(pg, frs, th)
        for tid, fr in frs.items():
            for sel, attendu in (('.tb-brand-main', '#e6dcc4'), ('.tb-brand-sub', '#b3a789')):
                r = fr.evaluate("(s) => { const e = document.querySelector(s); return e ? window.__contraste(e) : null; }", sel)
                assert r and r['fg'] == attendu and r['ratio'] >= SEUIL, (th, tid, sel, r)
                bas[(tid, th)] = min(bas.get((tid, th), 99), r['ratio'])
            for sel in ('.ui-lbl', '.ed-field label', '.lbl', 'summary.ui-fold-head > span:first-child'):
                r = fr.evaluate("(s) => { const e = [...document.querySelectorAll(s)].find(x => x.getClientRects().length); return e ? window.__contraste(e) : null; }", sel)
                if r is not None:
                    assert r['fg'] in ('#b3a789', '#e6dcc4') and r['ratio'] >= SEUIL, (th, tid, sel, r)
                    bas[(tid, th)] = min(bas.get((tid, th), 99), r['ratio'])
    print('--mp-on-action sur --mp-action :', round(sur_action, 2), '; texte et texte 2, le plus bas par outil et thème :', {'%s/%s' % k: v for k, v in sorted(bas.items())})
    pg.context.close()


@needs_pw
def test_focus_keeps_its_shadow(browser):
    """Au focus d'un champ (BG, RP) : la bordure --mp-action et une ombre calculée non vide, comme à la base."""
    pg = shell(browser, 1366, 820)
    for tid, sel in (('bg', '.ed-field input[type=text]'), ('rp', '.in')):
        fr = montre(pg, tid)
        fr.evaluate("() => { document.querySelectorAll('details').forEach(d => { d.open = true; }); }")
        attendre_style_pose(fr)
        fr.locator(sel).first.click()                          # un vrai focus : la page doit l'avoir, un .focus() de script ne suffit pas
        attendre(fr, "['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)", 'le champ a le focus', lu='document.activeElement.tagName'); attendre_style_pose(fr)
        r = fr.evaluate("() => { const cs = getComputedStyle(document.activeElement); return { sh: cs.boxShadow, bord: cs.borderTopColor, tag: document.activeElement.tagName }; }")
        assert r['tag'] in ('INPUT', 'TEXTAREA', 'SELECT') and r['sh'] not in ('none', '') and AMBRE in r['sh'] and r['bord'] == AMBRE, (tid, r)
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Une police de moins
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
POLICES = r"""() => { const out = {}; const doc = '#preview, .page, .dc-page, .kb-page, .fm-page, .fm-sheet, svg, .leaflet-container';
  for (const e of document.body.querySelectorAll('*')) { if (!e.getClientRects().length || !e.checkVisibility()) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    if (e.closest(doc)) continue; const cs = getComputedStyle(e), ff = cs.fontFamily.split(',')[0].replace(/['"]/g, '').trim(), px = parseFloat(cs.fontSize);
    let bad = null; if (ff === 'Special Elite') bad = 'SE'; else if (ff === 'Stardos Stencil' && px < 22) bad = 'ST' + px;
    if (!bad) continue; const k = bad + ' ' + e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : ''); out[k] = (out[k] || 0) + 1; }
  return Object.entries(out).map(([k, v]) => k + ' x' + v); }"""
LIBELLES = r"""() => { const one = s => [...document.querySelectorAll(s)].find(e => e.getClientRects().length && e.checkVisibility());
  const f = (e, p) => { if (!e) return null; const cs = getComputedStyle(e); return { font: cs.fontFamily.split(',')[0].replace(/['"]/g, ''), size: cs.fontSize, weight: cs.fontWeight, tt: cs.textTransform, ls: cs.letterSpacing, color: cs.color,
      before: p ? (getComputedStyle(e, '::before').display === 'none' ? 'none' : getComputedStyle(e, '::before').content) : null, text: e.textContent.trim().slice(0, 30) }; };
  return { label: f(one('.ed-field label, .ui-lbl, .lbl'), true), titre: f(one('.ed-section > summary.ui-fold-head > span:first-child, button.ed-head > span.ed-title'), false), main: f(one('.tb-brand-main'), false), short: f(document.querySelector('.tb-brand-short'), false) }; }"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1366, 820, False), (390, 844, True)])
def test_typefaces(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq', 'fm'])
    for tid in frs:
        fr = montre(pg, tid)
        fr.evaluate("() => { document.querySelectorAll('details').forEach(d => { d.open = true; }); }")
        attendre_style_pose(fr)
        assert fr.evaluate(POLICES) == [], tid
        if tid == 'fm':
            continue
        r = fr.evaluate(LIBELLES)
        if r['label']:
            lb = r['label']
            assert lb['font'] == 'Oswald' and lb['size'] == '13px' and lb['weight'] == '500' and lb['tt'] == 'none' and lb['color'] == TEXTE_2 and lb['before'] in ('none', 'normal'), (tid, lb)
        if r['titre']:
            t = r['titre']
            assert t['font'] == 'Oswald' and t['size'] == '16px' and t['weight'] == '500' and t['color'] == TEXTE, (tid, t)
        if not touch and r['main']:
            m = r['main']
            assert m['font'] == 'Oswald' and m['size'] == '16px' and m['weight'] == '500' and m['color'] == TEXTE, (tid, m)
    # l'accueil : la barre latérale et le chargement sans Special Elite
    pg.evaluate("() => { const f = document.querySelector('iframe:not([style*=\"display: none\"])'); f.contentDocument.querySelector('.mp-back-injected').click(); }")
    attendre(pg, "document.getElementById('landing').style.display !== 'none' && activeModule === null", 'accueil')
    assert pg.evaluate("""() => [...document.querySelectorAll('.rail *')].filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && getComputedStyle(e).fontFamily.indexOf('Special Elite') === 0).length""") == 0
    assert not pg.errs, pg.errs
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Le sélecteur d'outil encadré, le nom court, la barre aux huit largeurs
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
BOITE = """() => { const b = document.querySelector('.toolbar .tb-brand.tb-switch'), a = getComputedStyle(b, '::after');
  return { w: a.width, h: a.height, bord: a.borderTopWidth, style: a.borderTopStyle, rad: a.borderTopLeftRadius, size: a.fontSize, color: a.color, borderColor: a.borderTopColor, content: a.content }; }"""
BARRE = """() => { const bar = document.querySelector('.toolbar'), has = c => bar.classList.contains(c); const st = [...bar.classList].filter(c => /^tb-st\\d$/.test(c)).map(c => +c.slice(5)); const b = bar.querySelector('.tb-brand');
  /* le rang suit l'ordre des états essayés : 4, puis a (4,5), b (4,6) et c (4,7) de l'étape 5, puis 5, 6, 7 ; a, b et c ne portent pas tb-st5, mais b et c portent tb-st6 */
  const temps = has('tb-st5p') ? 4.7 : has('tb-st5a') ? (has('tb-st6') ? 4.6 : 4.5) : 0;
  const cs = e => getComputedStyle(e), vis = e => e && cs(e).display !== 'none' && e.getClientRects().length > 0;
  return { st: temps || (st.length ? Math.max(...st) : 0), over: bar.classList.contains('tb-over') || bar.scrollWidth > bar.clientWidth + 0.5, page: document.documentElement.scrollWidth > innerWidth + 1,
           main: vis(b.querySelector('.tb-brand-main')), short: vis(b.querySelector('.tb-brand-short')) ? b.querySelector('.tb-brand-short').textContent.trim() : null }; }"""


@needs_pw
def test_tool_switcher_box(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    for tid in frs:
        fr = montre(pg, tid)
        pg.mouse.move(700, 600)                                 # le pointeur hors de la marque : au survol la case passe à l'ambre
        fr.locator('.toolbar .tb-brand').blur()
        b = fr.evaluate(BOITE)
        assert b['content'] != 'none' and b['w'] == '24px' and b['h'] == '24px' and b['bord'] == '1px' and b['style'] == 'solid' and b['rad'] == '3px' and b['size'] == '12px' and b['color'] == TEXTE, (tid, b)
        fr.locator('.toolbar .tb-brand').click()
        attendre(fr, "!!document.querySelector('.tb-sw-panel')", 'la liste')
        o = fr.evaluate(BOITE)
        assert o['color'] == AMBRE and o['borderColor'] == AMBRE, (tid, o)
        fr.locator('.toolbar .tb-brand').press('Escape')
        attendre(fr, "!document.querySelector('.tb-sw-panel')", 'la liste fermée')
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_initials_on_a_phone(browser, lang):
    """À 390 px les barres des six outils portent le sigle (B·G…), le même en français et en anglais, à la taille et à l'espacement de la base ; celle du Field Manual, plus courte, tient avec son nom (resserrée à 360 px)."""
    pg = shell(browser, 390, 844, lang=lang, touch=True)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq', 'fm'])
    SIGLE = r"""() => { const br = document.querySelector('.toolbar .tb-brand'), s = br.querySelector('.tb-brand-short'), g = document.createRange(), cs = getComputedStyle(s); g.selectNodeContents(s);
        return { text: g.getBoundingClientRect().right, box: br.getBoundingClientRect().right - 24, f: [cs.fontFamily.split(',')[0].replace(/['"]/g, ''), cs.fontWeight, cs.textTransform, cs.color, cs.letterSpacing, cs.fontSize] }; }"""
    def controle(fr, tid):
        b = fr.evaluate(BARRE)
        assert b['short'] == SHORT[lang][tid] and not b['main'], (tid, lang, b)
        e = fr.evaluate(SIGLE)
        assert e['text'] <= e['box'] + 0.01, (tid, lang, e)                        # le sigle ne mord pas sur la case du ▾
        f = e['f']
        assert f[0] == 'Oswald' and f[1] == '500' and f[2] == 'none' and f[3] == TEXTE and f[4] == '3px', (tid, lang, f)      # l'espacement des lettres du sigle de la base
        assert f[5] == '16px', (tid, lang, f)                                     # il tient à sa taille, à toutes les étapes
        return b
    for tid in frs:
        fr = montre(pg, tid)
        if tid == 'fm':
            b = fr.evaluate(BARRE)
            assert b['main'] and b['short'] is None and not b['over'], (lang, b)       # le nom tient : il reste
            pg.set_viewport_size({'width': 360, 'height': 844})
            attendre_barre_stable(fr)
            b = fr.evaluate(BARRE)
            assert not b['over'] and not b['page'] and (b['main'] is True) != (b['short'] is not None), (lang, b)       # à 360 px, la barre resserrée (filets partis) garde le nom : le sigle n'est pris que s'il manque de place
            if b['short'] is not None:
                controle(fr, tid)
            continue
        controle(fr, tid)
    pg.context.close()


@needs_pw
def test_long_title_stays_while_it_fits_below_760(browser):
    """Sous 760 px, le titre long reste tant que la barre tient avec lui (lu au rendu, non figé) ; à 390 px, le sigle."""
    pg = shell(browser, 1366, 820, lang='fr')
    ouvre(pg, ['bg'])
    fr = montre(pg, 'bg')
    vus = {}
    for w in (759, 740, 720, 700, 680, 660, 640, 620, 600, 560, 520, 480, 440, 390):
        pg.set_viewport_size({'width': w, 'height': 844})
        attendre_barre_stable(fr)
        b = fr.evaluate(BARRE)
        assert not b['over'] and not b['page'], (w, b)
        assert (b['main'] is True) != (b['short'] is not None), (w, b)                # l'un ou l'autre, jamais les deux ni aucun
        assert b['st'] >= 5, (w, b)                                                      # les cinq premières étapes sont forcées sous 760 px
        vus[w] = b
    assert any(b['main'] for w, b in vus.items() if w < 760), vus                      # au moins une largeur sous 760 px où le titre long tient
    assert vus[390]['short'] == 'B·G' and not vus[390]['main'], vus[390]
    # les largeurs où le titre long est affiché sont les plus hautes : dès que le sigle paraît, il reste vers le bas
    lst = [vus[w]['main'] for w in sorted(vus, reverse=True)]
    assert lst == sorted(lst, reverse=True), vus
    pg.context.close()


CAUCASE = """() => { const s = document.querySelector('.tb-sel'); s.click(); return 1; }"""


def choisit_caucase(fr):
    fr.evaluate(CAUCASE)
    attendre(fr, "[...document.querySelectorAll('[role=option], .tbm-opt, li')].some(e => /Caucase|Caucasus/i.test(e.textContent) && e.getClientRects().length)", 'la liste des théâtres ouverte, Caucase présent', lu="document.querySelectorAll('.tbm-opt').length")
    ok = fr.evaluate("""() => { const o = [...document.querySelectorAll('[role=option], .tbm-opt, li')].find(e => /Caucase|Caucasus/i.test(e.textContent) && e.getClientRects().length); if (!o) return false; o.click(); return true; }""")
    assert ok
    attendre(fr, "!document.querySelector('.tbm-panel')", 'la liste des théâtres fermée', lu="!!document.querySelector('.tbm-panel')"); attendre_style_pose(fr)


RESSERRE = """() => { const bar = document.querySelector('.toolbar'), cs = getComputedStyle(bar), vis = e => getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0;
  const m = bar.querySelector('.tb-more-btn');
  const back = bar.querySelector('.mp-back-injected'), br = bar.querySelector('.tb-brand');
  return { backGap: back && br ? br.getBoundingClientRect().left - back.getBoundingClientRect().right : null, gap: cs.columnGap, seps: [...bar.querySelectorAll('.tb-sep')].filter(vis).length, more: !!m && vis(m) && !m.hasAttribute('data-mp-off'), theatre: (bar.querySelector('.tb-sel .tbm-lbl') || {}).textContent || '' }; }"""


FIGE = {(718, 'rp'): 'long', (718, 'dg'): 'sigle', (718, 'fc'): 'sigle', (783, 'rp'): 'long', (783, 'dg'): 'sigle', (783, 'fc'): 'sigle'}


@needs_pw
def test_bar_title_or_initials_are_frozen_per_tool_and_width_on_a_tablet(browser):
    """Au toucher, en français, le théâtre Caucase choisi, à 718 et 783 px : le Route Planner garde son titre long ; le Datacard Generator et le Flight Configurator prennent le sigle (le bouton « N ▶ » de 44 px, admis par l'addendum 3 D1 e, coûte une étape C5) ; filets partis, écart de 4 px, sans « ⋯ » ni débordement ; à 390 px, le sigle."""
    for w in (718, 783, 390):
        pg = shell(browser, w, 700 if w > 500 else 844, touch=True)
        frs = ouvre(pg, ['rp', 'dg', 'fc'])
        for tid in frs:
            fr = montre(pg, tid)
            choisit_caucase(fr)
            fr.evaluate("() => window.dispatchEvent(new Event('resize'))")
            attendre_barre_stable(fr)
            b = fr.evaluate(BARRE)
            r = fr.evaluate(RESSERRE)
            assert not b['over'] and not b['page'], (w, tid, b, r)
            if w > 500:
                assert not r['more'], (w, tid, b, r)
                # D1 e (addendum 3) : au toucher, le bouton « N ▶ » (44 px) est dans la barre dès le premier palier : une barre de tablette prend une étape C5 de plus (admis) ;
                # figé par outil et par largeur (mesuré, étape 6 -> 7 pour DG et FC) : le Route Planner garde son titre long, le Datacard Generator et le Flight Configurator passent au sigle
                if FIGE[(w, tid)] == 'long':
                    assert b['main'] and b['short'] is None, (w, tid, b, r)
                else:
                    assert b['short'] == SHORT['fr'][tid] and not b['main'], (w, tid, b, r)
                assert r['seps'] == 0 and r['gap'] == '4px', (w, tid, b, r)
                assert r['backGap'] is not None and r['backGap'] >= 11, (w, tid, r)             # « ◄ » garde sa marge de droite : la marque ne colle pas au bouton (12 px à l'état complet, à 1 px près)
            else:
                assert b['short'] == SHORT['fr'][tid] and not b['main'], (w, tid, b, r)
        pg.context.close()


@needs_pw
def test_bar_steps_never_go_back_when_the_window_narrows(browser):
    """L'étape de la barre ne recule pas quand la fenêtre se resserre, de 1 023 à 390 px par pas de 30, dans les six outils (français) : au-dessus de 720 px et en dessous, séparément (le retour « ◄ Mission Plan » du shell passe de 114 à 44 px à 720 px)."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    for tid in frs:
        fr = montre(pg, tid)
        pas = []
        for w in range(1023, 389, -30):
            pg.set_viewport_size({'width': w, 'height': 820 if w >= 820 else 844})
            attendre_barre_stable(fr)
            b = fr.evaluate(BARRE)
            assert not b['over'] and not b['page'], (tid, w, b)
            pas.append((w, b['st']))
        for zone in ([p for p in pas if p[0] >= 720], [p for p in pas if p[0] < 720]):
            sts = [st for _w, st in zone]
            assert sts == sorted(sts), (tid, pas)
        pg.set_viewport_size({'width': 1366, 'height': 820})
        attendre_barre_stable(fr)
    pg.context.close()


TITRE_JS = r"""() => { const out = [], f = e => { const cs = getComputedStyle(e); return [cs.fontFamily.split(',')[0].replace(/['"]/g, ''), cs.fontWeight, cs.fontSize, cs.letterSpacing, cs.textTransform, cs.color]; };
  const vis = e => e.getClientRects().length > 0 && e.checkVisibility();
  document.querySelectorAll('.ed-section > summary.ui-fold-head, button.ed-head.ui-fold-head, summary.fc-bh').forEach(e => { if (!vis(e)) return;
    out.push({ txt: (e.textContent || '').trim().slice(0, 24), part: 'summary', f: f(e) });
    for (const n of e.childNodes) {
      if (n.nodeType === 1 && vis(n) && !n.matches('.ui-sum, small, .fc-count, .fc-sum, .ui-foldic') && n.textContent.trim()) out.push({ txt: n.textContent.trim().slice(0, 24), part: n.className || n.tagName, f: f(n) }); }
  });
  return out; }"""
TITRE = ['Oswald', '500', '16px', '0.96px', 'uppercase', TEXTE]


def verifie_titres(fr, tid, ou):
    vus = fr.evaluate(TITRE_JS)
    assert vus, (tid, ou)
    for v in vus:
        assert v['f'] == TITRE, (tid, ou, v)                  # un seul style : le texte du titre, quel que soit l'élément qui le porte
    return len(vus)


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1366, 820, False), (390, 844, True)])
def test_section_titles_one_style(browser, w, h, touch):
    """Les titres de section de premier niveau des six outils (BG dans ses deux formats, DG compris) : même famille, taille, graisse, espacement, capitales par la feuille, en vue double comme en onglets."""
    pg = shell(browser, w, h, touch=touch)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    n = 0
    for tid in frs:
        fr = montre(pg, tid)
        for fmt in (('simple', 'full') if tid == 'bg' else (None,)):
            if fmt:
                fr.evaluate("(f) => setFormat(f)", fmt)
                attendre(fr, "state.meta.format === arg && !previewTimer", 'le format %s posé' % fmt, lu="[state.meta.format, !!previewTimer]", arg=fmt); attendre_images(fr, 2)
            fr.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
            if tid == 'hq':
                fr.evaluate("() => { document.getElementById('hq-page').hidden = false; }")
            onglets = fr.evaluate("() => [...document.querySelectorAll('#tab-bar [role=tab], .ui-tabbar [role=tab], .tab-bar .tab-btn')].filter(e => e.getClientRects().length).length") if touch else 0
            for i in (range(onglets) if onglets else [None]):
                if i is not None:
                    fr.evaluate("(i) => { [...document.querySelectorAll('#tab-bar [role=tab], .ui-tabbar [role=tab], .tab-bar .tab-btn')].filter(e => e.getClientRects().length)[i].click(); document.querySelectorAll('details').forEach(d => { d.open = true; }); }", i)
                    attendre_images(fr, 2)
                n += verifie_titres(fr, tid, (fmt, i)) if fr.evaluate(TITRE_JS) else 0
    assert n >= 20, n
    # le second niveau du FC garde son rang : plus petit que le premier niveau, et le résumé et le compte gardent leur casse
    fc = montre(pg, 'fc')
    fc.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
    r = fc.evaluate(r"""() => { const o = e => e ? [getComputedStyle(e).fontSize, getComputedStyle(e).textTransform] : null;
        return { sub: o(document.querySelector('.fc-sub > summary')), post: o(document.querySelector('.fc-post > summary')), count: o(document.querySelector('.fc-bh .fc-count')), sum: o(document.querySelector('.fc-sub .fc-sum')) }; }""")
    if r['sub']:
        assert float(r['sub'][0][:-2]) < 15 and (not r['post'] or float(r['post'][0][:-2]) < 15), r
    if r['count']:
        assert r['count'][1] == 'none', r
    if r['sum']:
        assert r['sum'][1] == 'none' and float(r['sum'][0][:-2]) < 15, r
    pg.context.close()


@needs_pw
def test_toolbar_at_eight_widths(browser):
    """Aucun débordement de la barre ni de la page, à chacune des huit largeurs, dans les six outils ; le titre cède au sigle à l'étape 7 (la 6 resserre les filets et les écarts)."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    pas = {}
    for tid in frs:
        fr = montre(pg, tid)
        for w in LARGEURS:
            pg.set_viewport_size({'width': w, 'height': 820 if w >= 820 else 844})
            attendre_barre_stable(fr)
            b = fr.evaluate(BARRE)
            pas[(tid, w)] = b['st']
            assert not b['over'] and not b['page'], (tid, w, b)
            assert (b['short'] is not None) == (b['st'] >= 7), (tid, w, b)
        pg.set_viewport_size({'width': 1366, 'height': 820})
        attendre_barre_stable(fr)
    print('étapes de la barre :', {t: [pas[(t, w)] for w in LARGEURS] for t in frs})
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Le Soviet
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
def test_soviet_theme(browser):
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'dg'])
    theme(pg, frs, 'cw-soviet')
    fr = montre(pg, 'bg')
    fr.evaluate("() => { document.querySelectorAll('details').forEach(d => { d.open = true; }); renderPreview(); }")
    attendre(fr, "!previewTimer && !!document.querySelector('#preview .p-subsection')", "l'aperçu", delai=15000, polling=100)
    r = fr.evaluate("""() => { const c = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).backgroundColor : null; };
        const v = n => getComputedStyle(document.querySelector('#preview')).getPropertyValue(n).trim();
        return { page: c('#preview .page'), pageImg: getComputedStyle(document.querySelector('#preview .page')).backgroundImage, section: c('#preview .p-section'), sub: c('#preview .p-subsection'), champ: c('.ed-field input'),
                 olive: v('--olive'), dark: v('--olive-dark'), deep: v('--olive-deep'), paper: getComputedStyle(document.body).getPropertyValue('--paper').trim(), rust: getComputedStyle(document.body).getPropertyValue('--rust').trim(),
                 ui: getComputedStyle(document.body).getPropertyValue('--olive').trim() }; }""")
    assert r['page'] == 'rgb(213, 203, 171)' or 'url(' in r['pageImg'], r
    assert r['paper'].lower() == '#d9cfb0', r
    assert (r['olive'], r['dark'], r['deep']) == ('#6b2a20', '#4e1d16', '#33130e'), r              # la brique, dans le document seulement
    assert r['section'] == 'rgb(78, 29, 22)', r                                                       # le grand bandeau : --olive-dark, la brique foncée
    assert r['sub'] == 'rgb(58, 74, 46)', r                                                           # le bandeau de section : --khaki
    assert r['champ'] == 'rgb(20, 21, 15)', r
    assert r['ui'].lower() == '#2f3a26' and r['rust'].lower() == '#6b2a20', r                         # hors du document : le vert armée sombre
    # hors du document, le bleu nuit n'existe plus nulle part dans l'interface
    dg = montre(pg, 'dg')
    assert dg.evaluate("() => getComputedStyle(document.body).getPropertyValue('--olive').trim().toLowerCase()") == '#2f3a26'
    assert dg.evaluate("() => getComputedStyle(document.querySelector('.ed-field input')).backgroundColor") == 'rgb(20, 21, 15)'
    # les tampons du Soviet sont rouges, comme avant la charte : l'accueil, et les jetons des outils lus par la couleur calculée
    assert pg.evaluate("() => getComputedStyle(document.body).getPropertyValue('--stamp').trim().toLowerCase()") == '#841e1e'
    for f in (fr, dg):
        assert f.evaluate("() => { const e = document.createElement('i'); e.style.color = 'var(--red-stamp)'; document.body.appendChild(e); const c = getComputedStyle(e).color; e.remove(); return c; }") == 'rgb(132, 30, 30)'
        assert f.evaluate("() => { const e = document.createElement('i'); e.style.color = 'var(--red-faded)'; document.body.appendChild(e); const c = getComputedStyle(e).color; e.remove(); return c; }") == 'rgb(160, 64, 64)'
    assert not pg.errs, pg.errs
    pg.context.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Le Field Manual
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_field_manual_texts_and_plates():
    fm = lit('build_field_manual.py')
    for t in ('juste après le nom de l’outil', 'sous 1 024 px (téléphone, tablette en portrait), l’éditeur du BG et du DG passe en onglets', 'right after the tool’s name',
              'below 1,024 px (phone, tablet held upright), the BG and DG editor switches to tabs',
              'Le nom de l’outil, ou son sigle quand la barre manque de place, au début de la barre, ouvre la liste des outils par son ▾ encadré',
              'The tool’s name, or its initials when the bar runs short of space, at the start of the bar opens the list of tools with its framed ▾'):
        assert t in fm, t[:50]
    for t in ('juste après le sigle', 'ou son sigle, au début', 'right after the abbreviation', 'or its abbreviation, at the start', 'nom court au téléphone', 'short name on a phone'):
        assert t not in fm, t
    html = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    for nom in ('B·G', 'D·G', 'R·S', 'R·P', 'H·Q'):
        assert html.count('>%s<' % nom) >= 1, nom                           # les planches du téléphone portent le sigle
    pl = lit('fm_planches_block.py')
    for sigle in ('B·G', 'R·S', 'H·Q'):
        assert "D('%s')" % sigle not in pl, sigle                           # plus de sigle écrit en dur dans la marque
    assert "('hq', 'H·Q')" not in pl
    i = html.index('id="page-start"')
    accueil = html[i:html.index('id="page-hq"', i)]
    assert 'stroke-dasharray="5 3"' not in accueil              # la planche de l'accueil : plus de cadre de groupe en pointillé
    assert accueil.count('Mission Commander') >= 2 and accueil.count('Flight Leader') >= 2        # l'étiquette du groupe reste


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Rien d'autre ne bouge : l'aperçu du BG et du DG, à l'octet
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
def test_preview_is_unchanged_to_the_byte(browser):
    """L'innerHTML de #preview du BG (exemple « mc », jour, deux formats) et du DG est celui de la base : empreintes de test_v3_nuit."""
    import test_v3_nuit as N
    pg, fr = N.ouvre_bg(browser)
    ouvre(pg, ['dg'])
    for fmt in ('simple', 'full'):
        fr = montre(pg, 'bg')
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre(fr, N.APERCU_PRET, "l'aperçu affiché", delai=30000)
        N.apercu_repos(fr)
        assert N.empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML")) == N.BASE_JOUR['bg_' + fmt], fmt
    dg = montre(pg, 'dg')
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1", 'DG', delai=30000)
    N.apercu_repos(dg)
    assert N.empreinte(dg.evaluate("() => document.getElementById('preview').innerHTML")) == N.BASE_JOUR['dg']
    pg.context.close()
