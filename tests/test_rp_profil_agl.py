"""Le choix ASL / AGL du Profil du sol du Route Planner (MP-V2.1.0+40), joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : le banc de test_rp_menaces sert le relief
(ici une colline fabriquée : le sol va de 300 à 1 600 m) et le SA-6 des tests de menaces. Les contrôles passent par le DOM, dans le shell ; les attentes sont des attentes d'état (banc_attente).
Les sections : le choix et son défaut, le bas du graphique, l'axe en AGL, les chiffres en AGL (sécurité, bulle, curseur du haut), le choix gardé, les tailles, les textes et le numéro."""
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import (Bench, SHELL, png, rgb, NBSP, browser, display, needs_pw, open_rp, setup, sym, tile_ll, TX, TY)  # noqa: E402,F401
from test_rp_profil import legs, pt, rects, route, tick  # noqa: E402
from banc_attente import attendre, attendre_profil, attendre_profil_repos, attendre_repos, attendre_rp, attendre_shell  # noqa: E402

FT_M = 0.3048
FIN = ' '                      # l'espace fine des milliers en français


def colline(x, y):
    """Le sol de la scène : 300 m de fond, une colline dont le sommet est plat à 1 600 m autour de la colonne 144, un relief à 600 m à l'ouest."""
    return min(1600, 300 + 1400 * math.exp(-((x - 144) / 26.0) ** 2) + 300 * math.exp(-((x - 60) / 25.0) ** 2))


def scene_pts():
    """Les points de la scène A/B : 1 100, 1 900 (au sommet de la colline) et 500 m MER."""
    return [pt('IP', 60 / 256, .5, 1100, 'MSL'), pt('CRETE', 144 / 256, .5, 1900, 'MSL'), pt('CIBLE', 250 / 256, .5, 500, 'MSL')]


def ouvre(browser, lang='fr', unit='m', menaces=True, pixel=colline, pts=None, w=1280, h=800):
    """Ouvre le RP avec la colline, le profil coché, la route de la scène (et le SA-6 si menaces), l'unité d'altitude demandée ; le profil est dessiné et au repos."""
    pg, fr = open_rp(browser, w, h, lang)
    pg.bench.elev = png(256, 256, lambda x, y: rgb(pixel(x, y)))
    tick(fr, pg)
    if unit == 'ft':
        fr.evaluate("unChoose('ft')")
        attendre(fr, "S.units.altitude === 'ft'", "l'altitude en pieds (S.units.altitude)", lu='S.units.altitude')
    route(fr, pts or scene_pts(), [sym(0, 'sa-6', name='SA-6', kind='sam')] if menaces else None)
    attendre_profil_repos(fr, zones=menaces)
    return pg, fr


def reouvre(browser, store, lang='fr'):
    """Ouvre le RP sur un stockage lu d'une page précédente (le même que l'ancienne page l'a laissé), sans poser l'exemple du banc : ce que fait un nouveau chargement."""
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
    ctx.add_init_script("try{localStorage.setItem('lang_v1','%s')}catch(e){}" % lang)
    ctx.add_init_script("try { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } } catch (e) {}" % json.dumps(store))
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.bench = Bench()
    pg.bench.elev = png(256, 256, lambda x, y: rgb(colline(x, y)))
    pg.route('**/*', pg.bench.handler)
    pg.goto('about:blank')
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg)
    pg.evaluate("openModule('rp')")
    return pg, attendre_rp(pg)


def choisit(fr, mode):
    """Clique le bouton ASL ou AGL et attend que le profil soit redessiné dans ce mode (clé gardée, vue posée, boutons à jour)."""
    fr.evaluate("(m) => document.querySelector('.prof-ref [data-ref=' + m + ']').click()", mode)
    attendre(fr, "S.units.profRef === arg && !!__RP.prof.view && __RP.prof.view.agl === (arg === 'agl') && document.querySelector('.prof-ref [data-ref=' + arg + ']').getAttribute('aria-pressed') === 'true'",
             'le profil redessiné en %s (S.units.profRef, vue, bouton enfoncé)' % mode.upper(), lu="[S.units.profRef, __RP.prof.view && __RP.prof.view.agl]", arg=mode)
    attendre_profil_repos(fr)


def num(s):
    """Le nombre d'un texte du profil : « 1 455 », « 1,455 », « -20 »."""
    return int(re.sub(r'[^0-9-]', '', s))


def jsround(x):
    return math.floor(x + 0.5)


def echelle(fr):
    """L'échelle dessinée : le bas, le haut, le sol le plus bas, les graduations (étiquettes et ordonnées) et les chiffres de sécurité par branche."""
    return fr.evaluate("""() => { const v = __RP.prof.view, svg = document.querySelector('#rp-prof svg.prof-svg');
      const ax = Array.from(svg.querySelectorAll('text.prof-ax')).filter(e => !e.classList.contains('prof-un') && e.getAttribute('text-anchor') === 'end').map(e => [e.textContent, parseFloat(e.getAttribute('y'))]);
      const gr = Array.from(svg.querySelectorAll('line.prof-grid')).map(e => parseFloat(e.getAttribute('y1')));
      const sv = Array.from(svg.querySelectorAll('text.prof-sv')).map(e => [parseInt(e.getAttribute('data-leg'), 10), e.textContent]);
      return { ulo: v.ulo, uhi: v.uhi, uf: v.uf, gm: v.gm, agl: v.agl, labels: ax.map(a => a[0]), ys: ax.map(a => a[1]), grid: gr, sv: sv, mt: v.mt, axisY: v.axisY, top: v.top,
               chip: document.querySelector('.prof-slv').textContent, topM: __RP.prof.topM }; }""")


def dessin(fr):
    """Le dessin à comparer entre les deux modes : le sol, la ligne de vol, ses points, les zones, les traits de branche (jaune et vert) et la barre « route vue »."""
    return fr.evaluate("""() => { const svg = document.querySelector('#rp-prof svg.prof-svg'), q = (s, a) => Array.from(svg.querySelectorAll(s)).map(e => a.map(k => e.getAttribute(k)).join('|'));
      return { fill: q('path.prof-fill', ['d']), edge: q('path.prof-edge', ['d']), zone: q('path.prof-zone', ['d', 'data-th', 'data-d0', 'data-d1']), line: q('polyline.prof-line', ['points']), pts: q('circle.prof-pt', ['cx', 'cy']),
        safe: q('line.prof-safe', ['x1', 'x2', 'y1', 'data-leg']), high: q('line.prof-high', ['x1', 'x2', 'y1', 'data-leg']), hdot: q('circle.prof-hdot', ['cx', 'cy']), seen: q('rect.prof-seen', ['x', 'width']),
        vert: q('line.prof-vert', ['x1']), names: q('text.prof-pn', ['x', 'y']), leg: document.querySelector('.prof-leg').textContent }; }""")


def curseur(fr, pg, frac):
    """Pose le curseur du profil à frac de la route (la souris sur le graphique) et rend la bulle, l'échantillon et ce que le profil en sait (sol, distance, plus bas « vu dès » en mètres ASL)."""
    r = fr.evaluate("""(f) => { const v = __RP.prof.view, b = document.querySelector('.prof-svg').getBoundingClientRect(); return [b.x + v.ml + f * v.pw, b.y + 90]; }""", frac)
    pg.mouse.move(r[0], r[1])
    attendre(fr, "!document.querySelector('.prof-bub').hidden && __RP.prof.cur !== null && !!document.querySelector('#prof-cur .prof-cl')", 'le curseur du profil posé (bulle, ligne)',
             lu="[document.querySelector('.prof-bub').hidden, __RP.prof.cur]")
    return fr.evaluate("""() => { const P = __RP.prof, k = P.cur, F = P.data.flat, g = F.g[k], seen = [];
      profGrids().forEach(x => { const c = profCell(F, k, x.a, x); if (c) seen.push(c.lo); });
      return { bub: document.querySelector('.prof-bub').textContent, k: k, d: F.d[k], g: g === g ? g : null, lo: seen.length ? Math.min(...seen) : null,
               cum: P.data.legs.slice(1).map(l => l.cum + l.m), alt: S.points.map(p => p.alt), ref: S.points.map(p => p.altRef), gp: P.data.gp }; }""")


def vol_attendu(c):
    """La hauteur de la ligne de vol (m, ASL) au curseur : la droite entre les deux points qui l'encadrent (écrite ici d'après les points de la route, pas d'après le dessin)."""
    el = [a + (gp if r == 'AGL' and gp == gp else 0) for a, r, gp in zip(c['alt'], c['ref'], c['gp'])]
    pd = [0] + c['cum']
    for i in range(1, len(pd)):
        if c['d'] <= pd[i]:
            return el[i - 1] + (el[i] - el[i - 1]) * ((c['d'] - pd[i - 1]) / (pd[i] - pd[i - 1]) if pd[i] > pd[i - 1] else 0)
    return el[-1]


def u(m, unit):
    """Mètres → nombre affiché dans l'unité d'altitude, arrondi comme l'application."""
    return jsround(m / FT_M if unit == 'ft' else m)


def fmt(n, lang):
    s = format(n, ',')
    return s.replace(',', FIN) if lang == 'fr' else s


# ---------- le choix et son défaut ----------
@needs_pw
def test_asl_is_the_default_and_the_two_buttons_sit_right_of_the_title(browser):
    pg, fr = ouvre(browser)
    assert fr.evaluate("S.units.profRef") == 'asl' and fr.evaluate("__RP.prof.view.agl") is False
    g = fr.evaluate("""() => { const h = document.querySelector('#rp-prof .prof-h'), grp = h.querySelector('.prof-ref'), t = h.querySelector('.prof-t').getBoundingClientRect(), r = grp.getBoundingClientRect(),
        fb = h.querySelector('.prof-fb').getBoundingClientRect(), hr = h.getBoundingClientRect(), leg = h.querySelector('.prof-leg').getBoundingClientRect();
      return { cls: grp.className, role: grp.getAttribute('role'), parent: grp.parentElement === h, btns: Array.from(grp.querySelectorAll('button')).map(b => [b.textContent, b.getAttribute('aria-pressed'), b.title, b.classList.contains('on'), b.className, b.type]),
        firstBtn: document.querySelector('#rp-prof button').className, right_of_title: r.left >= t.right, left_of_fold: r.right <= fb.left + 0.5, inside: r.top >= hr.top - 0.5 && r.bottom <= hr.bottom + 0.5, after_legend: r.left >= leg.right - 0.5, label: grp.getAttribute('aria-label') }; }""")
    assert g['cls'] == 'tb-group prof-ref' and g['role'] == 'group' and g['parent'] is True and g['label'] == 'Altitudes'
    assert g['btns'] == [['ASL', 'true', 'Au-dessus du niveau de la mer', True, 'tb-btn on', 'button'], ['AGL', 'false', 'Au-dessus du sol', False, 'tb-btn', 'button']]
    assert g['firstBtn'] == 'prof-fb'                                                               # le bouton de repli reste le premier bouton du bandeau
    assert g['right_of_title'] and g['left_of_fold'] and g['inside'] and g['after_legend'], g
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_buttons_in_english_and_a_click_switches_and_switches_back(browser):
    pg, fr = ouvre(browser, lang='en')
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => [b.textContent, b.title])") == [['ASL', 'Above sea level'], ['AGL', 'Above ground level']]
    choisit(fr, 'agl')
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => b.getAttribute('aria-pressed'))") == ['false', 'true']
    assert fr.evaluate("S.units.profRef") == 'agl'
    choisit(fr, 'asl')
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => b.getAttribute('aria-pressed'))") == ['true', 'false']
    assert fr.evaluate("S.units.profRef") == 'asl'
    assert pg.errs == []
    pg.context.close()


# ---------- le bas du graphique, le même dans les deux modes ----------
@needs_pw
@pytest.mark.parametrize('unit', ['m', 'ft'])
def test_the_bottom_is_the_lowest_drawn_minus_a_small_margin_in_both_modes_and_the_drawing_is_the_same(browser, unit):
    pg, fr = ouvre(browser, unit=unit)
    out = {}
    for mode in ('asl', 'agl'):
        choisit(fr, mode)
        out[mode] = (echelle(fr), dessin(fr))
    ea, da = out['asl']
    eg, dg = out['agl']
    # le plus bas de ce qui est dessiné : le sol connu, la ligne de vol, les chiffres de branche ; le plus haut aussi (mètres)
    b = fr.evaluate("""() => { const F = __RP.prof.data.flat, d = __RP.prof.data, v = __RP.prof.view; let lo = Infinity, hi = -Infinity; const see = x => { if (x === x && isFinite(x)) { lo = Math.min(lo, x); hi = Math.max(hi, x); } };
      for (let k = 0; k < F.N; k++) see(F.g[k]); v.el.forEach(see); d.legs.forEach(l => { if (!l) return; if (l.hi >= 0) see(l.g[l.hi]); const s = profSafeVal(l.safe); if (s != null) see(S.units.altitude === 'ft' ? s * FT_M : s); });
      return { lo: lo, hi: hi }; }""")
    bas = max(0, b['lo'] - max(20, (b['hi'] - b['lo']) * 0.04))
    uf = 1 / FT_M if unit == 'ft' else 1
    for e in (ea, eg):
        assert e['ulo'] == pytest.approx(bas * uf, abs=1e-6) and e['uhi'] == ea['uhi'], (e['ulo'], bas * uf)      # pas arrondi au pas : le bas est le plus bas moins la marge
    if unit == 'm':
        assert bas == pytest.approx(236, abs=1e-3) and b['lo'] == pytest.approx(300, abs=1e-3) and b['hi'] == pytest.approx(1900, abs=1e-3), (bas, b)        # la scène : sol 300 à 1 600, sécurité 1 900
    assert ea['ulo'] > 0 and ea['ulo'] == eg['ulo']
    # les mêmes ordonnées du bas et du haut ; le dessin est le même : seuls les chiffres changent
    assert da == dg
    # les graduations de l'ASL : les multiples du pas au-dessus du bas
    ticks = [num(x) for x in ea['labels']]
    step = ticks[1] - ticks[0]
    assert ticks[0] % step == 0 and ticks[0] >= ea['ulo'] and ticks[0] - step < ea['ulo'] and ticks[-1] <= ea['uhi'] and ticks[-1] + step > ea['uhi'], (ticks, ea['ulo'], ea['uhi'])
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_plain_at_100_m_starts_a_margin_below_it_never_below_zero_and_zero_ground_starts_at_zero(browser):
    pg, fr = ouvre(browser, pixel=lambda x, y: 100, menaces=False, pts=[pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    for mode in ('asl', 'agl'):
        choisit(fr, mode)
        e = echelle(fr)
        assert e['ulo'] == pytest.approx(100 - 20, abs=1e-6) and min(num(x) for x in e['labels']) >= 0, e         # 20 m sous le plus bas (marge minimale), les graduations jamais sous 0
    pg.context.close()
    pg, fr = ouvre(browser, pixel=lambda x, y: -300, menaces=False, pts=[pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    for mode in ('asl', 'agl'):
        choisit(fr, mode)
        e = echelle(fr)
        assert e['ulo'] == 0 and min(num(x) for x in e['labels']) >= 0, e                                          # un sol sous la mer vaut 0 : le bas est 0
    assert pg.errs == []
    pg.context.close()


# ---------- l'axe en AGL ----------
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_axis_counts_from_the_lowest_ground_in_agl_and_from_the_sea_in_asl(browser, lang):
    pg, fr = ouvre(browser, lang=lang)
    sep = FIN if lang == 'fr' else ','
    ea = echelle(fr)
    assert [x.replace(sep, '') for x in ea['labels']] == ['500', '1000', '1500', '2000', '2500'], ea['labels']                  # les multiples du pas au-dessus du bas (236 m)
    assert ea['gm'] == pytest.approx(300, abs=1e-3) and ea['agl'] is False
    choisit(fr, 'agl')
    eg = echelle(fr)
    assert eg['agl'] is True and eg['gm'] == pytest.approx(300, abs=1e-3)
    assert [x.replace(sep, '') for x in eg['labels']] == ['0', '500', '1000', '1500', '2000'], eg['labels']          # le sol le plus bas (300 m) plus des multiples du pas, étiquetés 0, un pas, deux pas…
    # le zéro est sur le sol le plus bas : la ligne de grille et l'étiquette sont à l'ordonnée de 300 m
    y300 = fr.evaluate("__RP.prof.view.Y(300)")
    assert eg['ys'][0] - 3.5 == pytest.approx(y300, abs=0.01) and min(abs(y - y300) for y in eg['grid']) < 0.01
    # le pas est le même, les graduations plus haut aussi sont des multiples du pas depuis ce sol
    pas = fr.evaluate("__RP.prof.view.Y(300) - __RP.prof.view.Y(800)")
    assert eg['ys'][0] - eg['ys'][1] == pytest.approx(pas, abs=0.01)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_axis_in_feet_counts_from_the_lowest_ground(browser):
    pg, fr = ouvre(browser, unit='ft')
    choisit(fr, 'agl')
    e = echelle(fr)
    lab = [num(x) for x in e['labels']]
    step = lab[1] - lab[0]
    assert lab[0] == 0 and lab == [i * step for i in range(len(lab))] and step > 0, lab
    y = fr.evaluate("__RP.prof.view.Y(%r)" % e['gm'])
    assert e['ys'][0] - 3.5 == pytest.approx(y, abs=0.01)
    assert e['uhi'] >= e['gm'] / FT_M + lab[-1] and e['uhi'] < e['gm'] / FT_M + lab[-1] + step
    assert pg.errs == []
    pg.context.close()


# ---------- les chiffres en AGL : la sécurité, le curseur du haut ----------
@needs_pw
@pytest.mark.parametrize('unit', ['m', 'ft'])
def test_the_safety_figure_reads_above_the_highest_point_of_its_leg_in_agl_only(browser, unit):
    pg, fr = ouvre(browser, unit=unit)
    ea = echelle(fr)
    lg = fr.evaluate("__RP.prof.data.legs.slice(1).map(l => ({ hi: l.g[l.hi] }))")
    rows = fr.evaluate("Array.from(document.querySelectorAll('table.nav tr.prof')).map(e => e.textContent)")
    choisit(fr, 'agl')
    eg = echelle(fr)
    assert [i for i, _ in ea['sv']] == [i for i, _ in eg['sv']] == [1, 2]
    for (i, a), (_, g) in zip(ea['sv'], eg['sv']):
        assert num(g) == num(a) - u(lg[i - 1]['hi'], unit), (a, g, lg)             # la valeur moins le point le plus haut de la branche, dans l'unité affichée
    if unit == 'm':
        assert num(ea['sv'][0][1]) == 1900 and num(eg['sv'][0][1]) == 300, (ea['sv'], eg['sv'])      # la scène : 1 900 m MER, soit 300 m au-dessus du sommet de la première branche
    # la feuille de Navigation garde ses deux chiffres en ASL
    assert fr.evaluate("Array.from(document.querySelectorAll('table.nav tr.prof')).map(e => e.textContent)") == rows
    assert all('/sol' not in r and 'AGL' not in r for r in rows)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_unknown_part_mark_stays_before_the_safety_figure_in_agl(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    route(fr, [{'name': 'A', 'lat': 33.60, 'lon': 35.20, 'alt': 30, 'altRef': 'AGL'}, {'name': 'B', 'lat': 33.80, 'lon': 35.20, 'alt': 30, 'altRef': 'AGL'}])
    attendre_profil_repos(fr)
    a = echelle(fr)['sv']
    assert a and a[0][1].startswith('≥ ')
    choisit(fr, 'agl')
    g = echelle(fr)['sv']
    hi = fr.evaluate("__RP.prof.data.legs[1].g[__RP.prof.data.legs[1].hi]")
    assert g[0][1].startswith('≥ ') and num(g[0][1]) == num(a[0][1]) - u(hi, 'm'), (a, g)
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('lang,unit', [('fr', 'm'), ('en', 'ft')])
def test_the_top_slider_figure_is_the_top_minus_the_lowest_ground_in_agl(browser, lang, unit):
    pg, fr = ouvre(browser, lang=lang, unit=unit)
    sl0 = fr.evaluate("(() => { const i = document.querySelector('.prof-sli'); return [i.min, i.max, i.step, i.value]; })()")
    ea = echelle(fr)
    choisit(fr, 'agl')
    eg = echelle(fr)
    # le curseur lui-même ne change pas, ni PROF.topM ; seul son chiffre s'écrit au-dessus du sol
    assert fr.evaluate("(() => { const i = document.querySelector('.prof-sli'); return [i.min, i.max, i.step, i.value]; })()") == sl0 and eg['topM'] is None and eg['top'] == ea['top']
    suffixe = '/sol' if lang == 'fr' else ' AGL'
    top_m = eg['top'] / eg['uf']
    attendu = '%s %s%s' % (fmt(u(top_m - eg['gm'], unit), lang), unit, suffixe)
    assert eg['chip'] == attendu, (eg['chip'], attendu)
    assert ea['chip'] == '%s %s' % (fmt(num(ea['chip']), lang), unit)
    # le chiffre tient dans sa colonne (deux lignes au plus), la poignée garde sa place
    ok = fr.evaluate("""() => { const v = document.querySelector('.prof-slv'), t = document.querySelector('.prof-slt').getBoundingClientRect(), s = document.querySelector('.prof-sl').getBoundingClientRect();
      return { sw: v.scrollWidth <= v.clientWidth, sh: v.scrollHeight <= v.clientHeight, h: v.getBoundingClientRect().height, track: t.height > 20, within: t.bottom <= s.bottom + 0.5 }; }""")
    assert ok == {'sw': True, 'sh': True, 'h': 28, 'track': True, 'within': True}, ok
    # on règle le haut : PROF.topM reste en mètres ASL, le chiffre suit
    fr.evaluate("""() => { const i = document.querySelector('.prof-sli'), v = %s; i.value = String(v); i.dispatchEvent(new Event('input', { bubbles: true })); }""" % ('1500' if unit == 'm' else '5000'))
    attendre(fr, "__RP.prof.topM !== null && __RP.prof.view.set === true", 'le haut réglé (PROF.topM, vue réglée)', lu='[__RP.prof.topM, __RP.prof.view.set]')
    attendre_profil_repos(fr)
    s = echelle(fr)
    assert s['topM'] == pytest.approx(1500 if unit == 'm' else 5000 * FT_M, abs=1e-6)                       # toujours en mètres ASL
    assert s['chip'] == '%s %s%s' % (fmt(u(s['top'] / s['uf'] - s['gm'], unit), lang), unit, suffixe), s['chip']
    assert s['ulo'] == pytest.approx(eg['ulo'], abs=1e-6) and s['gm'] == eg['gm']                          # le bas ne dépend pas du haut réglé
    choisit(fr, 'asl')
    assert echelle(fr)['chip'] == '%s %s' % (fmt(1500 if unit == 'm' else 5000, lang), unit)
    assert pg.errs == []
    pg.context.close()


# ---------- la bulle ----------
@needs_pw
@pytest.mark.parametrize('lang,unit', [('fr', 'm'), ('en', 'm'), ('fr', 'ft'), ('en', 'ft')])
def test_the_bubble_gives_flight_and_seen_from_heights_above_the_ground_in_agl(browser, lang, unit):
    pg, fr = ouvre(browser, lang=lang, unit=unit)
    ca = curseur(fr, pg, 0.53)
    # l'ASL est celui d'avant : distance · sol · vu dès
    assert ca['g'] is not None and ca['lo'] is not None
    sol = 'sol' if lang == 'fr' else 'ground'
    vu = 'vu dès' if lang == 'fr' else 'seen from'
    dist = ca['bub'].split(' · ')[0]
    assert ca['bub'] == '%s · %s %s %s · %s %s %s (SA-6)' % (dist, sol, fmt(u(ca['g'], unit), lang), unit, vu, fmt(u(ca['lo'], unit), lang), unit), ca['bub']
    choisit(fr, 'agl')
    cg = curseur(fr, pg, 0.53)
    assert cg['k'] == ca['k']
    h = lambda m: ('%s %s/sol' if lang == 'fr' else '%s %s AGL') % (fmt(u(m, unit), lang), unit)
    vol, voit = ('vol', 'vu dès') if lang == 'fr' else ('flight', 'seen from')
    attendu = '%s · %s %s · %s %s (SA-6)' % (dist, vol, h(vol_attendu(cg) - cg['g']), voit, h(cg['lo'] - cg['g']))
    assert cg['bub'] == attendu, (cg['bub'], attendu)
    if unit == 'm' and lang == 'fr':
        assert re.fullmatch(r'\d,\d km · vol \d{3} m/sol · vu dès \d+ m/sol \(SA-6\)', cg['bub'].replace(FIN, '')), cg['bub']                      # la forme : « vol 444 m/sol · vu dès 922 m/sol (SA-6) »
    if unit == 'ft' and lang == 'en':
        assert re.search(r'flight [\d,]+ ft AGL · seen from [\d,]+ ft AGL \(SA-6\)$', cg['bub']), cg['bub']
    # revenir à l'ASL rend la bulle d'avant
    choisit(fr, 'asl')
    assert curseur(fr, pg, 0.53)['bub'] == ca['bub']
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_bubble_without_threat_gives_the_flight_height_alone_and_without_ground_it_stays_asl(browser):
    pg, fr = ouvre(browser, menaces=False)
    choisit(fr, 'agl')
    c = curseur(fr, pg, 0.53)
    assert re.fullmatch(r'\d,\d km · vol [\d ]+ m/sol', c['bub']), c['bub']
    assert num(c['bub'].split('vol ')[1]) == u(vol_attendu(c) - c['g'], 'm')
    pg.context.close()
    # un sol inconnu au curseur (la tuile d'à côté manque) : la bulle d'ASL
    pg, fr = open_rp(browser)

    def manque(rt):
        if '/elevation/' in rt.request.url and rt.request.url.endswith('/%d/%d.png' % (TX + 1, TY)):
            return rt.fulfill(status=404, headers={'Access-Control-Allow-Origin': '*'}, body='')
        return rt.fallback()
    pg.route('**/elevation/**', manque)
    tick(fr, pg)
    route(fr, [pt('A', 200 / 256, .5), pt('B', 100 / 256, .5, tx=TX + 1)])
    attendre_profil_repos(fr)
    choisit(fr, 'agl')
    fin = curseur(fr, pg, 0.97)
    assert fin['g'] is None and re.fullmatch(r'\d,\d km · sol —', fin['bub']), fin['bub']
    deb = curseur(fr, pg, 0.03)
    assert deb['g'] is not None and ' · vol ' in deb['bub'] and '/sol' in deb['bub'], deb['bub']
    assert pg.errs == []
    pg.context.close()


# ---------- le choix gardé ----------
@needs_pw
def test_the_choice_is_kept_with_the_units_and_a_wrong_value_reads_asl(browser):
    pg, fr = ouvre(browser)
    assert fr.evaluate("JSON.parse(localStorage.getItem('route_state_v1')).units") == {'distance': 'km', 'altitude': 'm', 'profRef': 'asl'}       # le défaut, déjà écrit avec les unités
    choisit(fr, 'agl')
    attendre(fr, "JSON.parse(localStorage.getItem('route_state_v1')).units.profRef === 'agl'", 'le choix AGL écrit avec les unités (route_state_v1.units.profRef)', lu="JSON.parse(localStorage.getItem('route_state_v1')).units")
    st = fr.evaluate("JSON.parse(localStorage.getItem('route_state_v1')).units")
    assert st == {'distance': 'km', 'altitude': 'm', 'profRef': 'agl'}
    assert 'profRef' not in (fr.evaluate("localStorage.getItem('rp_display_v1')") or '') and 'profRef' not in (fr.evaluate("localStorage.getItem('mp_units_v1')") or '')
    # une unité qui change garde le choix ; une route lue ne le change pas
    fr.evaluate("unChoose('ft')")
    attendre(fr, "S.units.altitude === 'ft' && S.units.profRef === 'agl'", "l'altitude en pieds, le choix AGL gardé", lu='S.units')
    fr.evaluate("unChoose('m')")
    fr.evaluate("(pts) => setRoute(parseRoute({ format: 'dcs-route-v1', theatre: 'Syria', points: pts, units: { distance: 'nm', altitude: 'ft' } }).route)", scene_pts())
    assert fr.evaluate("S.units") == {'distance': 'nm', 'altitude': 'ft', 'profRef': 'agl'}
    fr.evaluate("unChoose('km'); unChoose('m')")
    attendre(fr, "S.units.altitude === 'm' && S.units.distance === 'km'", 'les unités remises (km, m)', lu='S.units')
    # le rechargement garde le choix : le stockage de cette page, relu par une page neuve (sans l'exemple du banc, qui l'écraserait)
    store = fr.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    assert json.loads(store['route_state_v1'])['units'] == {'distance': 'km', 'altitude': 'm', 'profRef': 'agl'}
    pg.context.close()
    pg, fr = reouvre(browser, store)
    attendre_profil(fr)
    assert fr.evaluate("S.units.profRef") == 'agl' and fr.evaluate("__RP.prof.view.agl") is True
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => b.getAttribute('aria-pressed'))") == ['false', 'true']
    # une autre valeur lue vaut asl
    for bad in ('"AGL"', '"sol"', '1', 'null', '[]'):
        assert fr.evaluate("(bad) => { const o = JSON.parse(localStorage.getItem('route_state_v1')); o.units.profRef = JSON.parse(bad); return parseRoute(o).route.units.profRef; }", bad) == 'asl', bad
    assert fr.evaluate("(() => { const o = JSON.parse(localStorage.getItem('route_state_v1')); delete o.units.profRef; return parseRoute(o).route.units.profRef; })()") == 'asl'
    assert fr.evaluate("(() => { const o = JSON.parse(localStorage.getItem('route_state_v1')); delete o.units; return parseRoute(o).route.units.profRef; })()") == 'asl'
    assert fr.evaluate("(() => { const o = JSON.parse(localStorage.getItem('route_state_v1')); o.units.profRef = 'agl'; return parseRoute(o).route.units.profRef; })()") == 'agl'
    choisit(fr, 'asl')
    attendre(fr, "JSON.parse(localStorage.getItem('route_state_v1')).units.profRef === 'asl'", 'le choix ASL écrit', lu="JSON.parse(localStorage.getItem('route_state_v1')).units")
    assert pg.errs == []
    store = fr.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    pg.context.close()
    # un stockage où le choix est écrit autrement (« AGL » en majuscules) : la page neuve lit asl
    o = json.loads(store['route_state_v1'])
    o['units']['profRef'] = 'AGL'
    pg, fr = reouvre(browser, dict(store, route_state_v1=json.dumps(o)))
    attendre_profil(fr)
    assert fr.evaluate("S.units.profRef") == 'asl' and fr.evaluate("__RP.prof.view.agl") is False
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => b.getAttribute('aria-pressed'))") == ['true', 'false']
    assert pg.errs == []
    pg.context.close()


# ---------- les tailles ----------
@needs_pw
@pytest.mark.parametrize('w,h,lang', [(412, 915, 'fr'), (345, 590, 'en')])
def test_on_a_phone_the_buttons_fit_the_header_and_the_chip_fits_its_column(browser, w, h, lang):
    pg, fr = ouvre(browser, lang=lang, w=w, h=h)
    for mode in ('asl', 'agl'):
        choisit(fr, mode)
        g = fr.evaluate("""() => { const hd = document.querySelector('#rp-prof').getBoundingClientRect(), gp = document.querySelector('.prof-ref').getBoundingClientRect(), fb = document.querySelector('.prof-fb').getBoundingClientRect(),
            t = document.querySelector('.prof-t').getBoundingClientRect(), bs = Array.from(document.querySelectorAll('.prof-ref .tb-btn')).map(b => { const r = b.getBoundingClientRect(); return [r.width, r.height]; }), v = document.querySelector('.prof-slv'),
            leg = document.querySelector('.prof-leg');
          return { inside: gp.top >= hd.top - 0.5 && gp.bottom <= hd.top + 44 + 0.5 && gp.right <= fb.left + 0.5 && gp.left >= t.right, bs: bs, head: hd.height, chip: v ? [v.scrollWidth <= v.clientWidth, v.scrollHeight <= v.clientHeight] : null, legHidden: leg.hidden,
            page: document.documentElement.scrollWidth <= document.documentElement.clientWidth }; }""")
        assert g['inside'] and g['page'] and all(b[0] >= 44 and b[1] == 44 for b in g['bs']), g          # au doigt : deux boutons de 44 px sur 44, dans les 44 px de l'en-tête (le bord compris, comme le bouton de repli)
        assert g['chip'] is None or g['chip'] == [True, True], g
    assert pg.errs == []
    pg.context.close()


# ---------- les textes et le numéro ----------
def test_the_field_manual_dictionaries_and_changelog_say_it():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    rp = fm[fm.index('<section id="page-rp"'):fm.index('<!-- /page-rp -->')].replace(' ', ' ').replace('\xa0', ' ')
    fr = ('<strong>ASL</strong> et <strong>AGL</strong>, à droite du titre du bandeau, choisissent les altitudes lues : au-dessus de la mer (ASL, par défaut) ou au-dessus du sol (AGL). '
          'Le dessin ne change pas ; en AGL, l’axe compte depuis le sol le plus bas de la route, le chiffre de sécurité d’une branche se lit au-dessus de son point le plus haut, '
          'et la bulle et le curseur du haut donnent des hauteurs au-dessus du sol. Le choix est gardé.')
    en = ('<strong>ASL</strong> and <strong>AGL</strong>, right of the strip’s title, choose how altitudes read: above sea level (ASL, the default) or above the ground (AGL). '
          'The drawing does not change; in AGL, the axis counts from the route’s lowest ground, a leg’s safety figure reads above its highest point, '
          'and the bubble and the top slider give heights above the ground. The choice is kept.')
    assert fr in rp and en in rp
    assert rp.index('Il manque quand le graphique est trop bas.') < rp.index(fr) < rp.index('La fiche d’un aérodrome')            # un paragraphe neuf, après ceux de la section
    assert rp.index('It is absent when the graph is too low.') < rp.index(en) < rp.index('An airfield sheet')
    src = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert src.count('**ASL** et **AGL**, à droite du titre du bandeau') == 1 and src.count('**ASL** and **AGL**, right of the strip’s title') == 1
    rpd = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
    for k in ('prof.ref', 'prof.asl.tip', 'prof.agl.tip', 'prof.agl.h', 'prof.flight'):
        assert rpd.count("    '%s': '" % k) == 2, k
    assert "'prof.asl.tip': 'Au-dessus du niveau de la mer'," in rpd and "'prof.asl.tip': 'Above sea level'," in rpd
    assert "'prof.agl.tip': 'Au-dessus du sol'," in rpd and "'prof.agl.tip': 'Above ground level'," in rpd
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert '- ASL and AGL, next to the strip’s title, choose how altitudes read: above sea level (the default) or above the ground.' in log


@needs_pw
def test_the_home_foot_reads_the_build_number(browser):
    version = (ROOT / 'version_block.py').read_text(encoding='utf-8')
    suite = re.search(r'^SUITE_VERSION = [\'"]([^\'"]+)[\'"]', version, re.M).group(1)
    build = re.search(r'^DEV_BUILD = (\d+)$', version, re.M).group(1)
    pg, fr = open_rp(browser)
    attendre(pg, "!!document.getElementById('foot-version') && document.getElementById('foot-version').textContent.length > 0", 'le pied de l\'accueil écrit', lu="document.getElementById('foot-version') && document.getElementById('foot-version').textContent")
    assert pg.evaluate("document.getElementById('foot-version').textContent") == 'MP-V%s+%s' % (suite, build)
    assert int(build) >= 40
    pg.context.close()
