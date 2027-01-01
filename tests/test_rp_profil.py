"""Le profil du sol du Route Planner (MP-V2.1.0+18), joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : le banc de test_rp_menaces sert le relief
(une plaine à 100 m et, dans chaque tuile, une crête nord-sud à 300 m sur les colonnes 150 à 159 ; Syria, tuiles du niveau 11, un pixel vaut environ 64 m). Les contrôles passent par le DOM, dans le shell.
Les sections suivent celles du cadrage : la case, le bandeau, les deux chiffres de la branche, le tableau, la zone des menaces, la barre « route vue », le curseur, les tailles, le Field Manual."""
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import (png, rgb, CREST_M, NBSP, PLAIN_M, TCOL, TX, TY, browser, display, needs_pw, open_rp, ready, setup, sym, tile_ll)  # noqa: E402,F401
from banc_attente import (attendre, attendre_etat, attendre_fenetre, attendre_images, attendre_profil, attendre_profil_repos, attendre_repos, attendre_theatre,  # noqa: E402
                          PROFIL_LU)

PROF_READY = "(() => { const P = __RP.prof; return !!P.data && !P.data.fail && P.data.key === profKey() && !!P.view; })()"
FAILED = "() => { const P = __RP.prof; return !!P.data && P.data.fail === true; }"


def pt(name, fx, fy, alt=30, ref='AGL', tx=TX, ty=TY):
    lat, lon = tile_ll(tx, ty, fx, fy)
    return {'name': name, 'lat': lat, 'lon': lon, 'alt': alt, 'altRef': ref}


def tick(fr, pg, key='profile', on=True):
    display(fr, pg, True)
    if bool(fr.evaluate("DISP.%s" % key)) != on:
        fr.evaluate("document.querySelector('#dsp-panel [data-k=%s]').click()" % key)
        attendre(fr, '!!DISP[arg[0]] === arg[1]', 'la case %s %s (DISP.%s)' % (key, 'cochée' if on else 'décochée', key), lu='DISP[arg[0]]', arg=[key, on])
        attendre_images(fr, 2)
    display(fr, pg, False)


def route(fr, pts, items=None):
    setup(fr, items or [], pts, wait=bool(items))


def wait_prof(fr, timeout=60000):
    attendre_profil(fr, timeout)


def choisir_theatre(fr, th):
    """Choisit le théâtre dans la liste de la barre et attend qu'il soit celui de l'application, la page au repos."""
    fr.evaluate("(id) => { const s = document.getElementById('theatre'); s.value = id; s.dispatchEvent(new Event('change', { bubbles: true })); }", th)
    attendre_theatre(fr, th)
    attendre_images(fr, 2)


def ligne_profil(fr, desactivee):
    """La ligne « Profil du sol » du menu Affichage est grisée (ou non) : l'état que le théâtre pose."""
    attendre(fr, "document.querySelector('#dsp-panel [data-k=profile]').getAttribute('aria-disabled') === (arg ? 'true' : null)", 'la ligne Profil du sol %s' % ('grisée' if desactivee else 'active'),
             lu="document.querySelector('#dsp-panel [data-k=profile]').getAttribute('aria-disabled')", arg=desactivee)


def rects(fr):
    return fr.evaluate("""() => { const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.x * 10) / 10, Math.round(b.y * 10) / 10, Math.round(b.width * 10) / 10, Math.round(b.height * 10) / 10]; };
      return { map: r('#map'), prof: r('#rp-prof'), wrap: r('.mapwrap'), btn: r('#rp-prof button'), svg: r('.prof-svg') }; }""")


def prof_rows(fr):
    return fr.evaluate("Array.from(document.querySelectorAll('table.nav tr.prof')).map(e => e.textContent)")


def legs(fr):
    return fr.evaluate("""() => __RP.prof.data.legs.slice(1).map(l => ({ n: l.n, m: l.m, hi: l.hi >= 0 ? l.g[l.hi] : null, safe: l.safe.h, unk: l.safe.unk }))""")


# ---------- la case ----------
@needs_pw
def test_the_display_row_order_default_storage_theatres_and_dot(browser):
    pg, fr = open_rp(browser)
    assert fr.evaluate("DISP.profile") is False and fr.evaluate("DISP.profFold") is False and fr.evaluate("document.getElementById('dsp-dot').hidden") is True
    display(fr, pg, True)
    row = fr.evaluate("""(() => { const r = document.querySelector('#dsp-panel [data-k=profile]'); return { role: r.getAttribute('role'), checked: r.getAttribute('aria-checked'), cls: r.className,
        prev: r.previousElementSibling.getAttribute('data-k'), next: r.nextElementSibling.textContent.trim(), disabled: r.getAttribute('aria-disabled'), title: r.title, txt: r.textContent.trim() }; })()""")
    assert row == {'role': 'menuitemcheckbox', 'checked': 'false', 'cls': 'tbm-opt dsp-opt', 'prev': 'threats', 'next': 'Mission', 'disabled': None,
                   'title': 'Le sol sous la route, relevé dans DCS', 'txt': 'Profil du sol'}
    assert fr.evaluate("Array.from(document.querySelectorAll('#dsp-panel .dsp-opt')).slice(0, 3).map(e => e.getAttribute('data-k'))") == ['relief', 'threats', 'profile']
    fr.evaluate("document.querySelector('#dsp-panel [data-k=profile]').click()")
    attendre(fr, "DISP.profile === true && document.getElementById('dsp-dot').hidden === false", 'la case Profil du sol cochée et le point du menu allumé', lu='[DISP.profile, document.getElementById("dsp-dot").hidden]')
    assert fr.evaluate("DISP.profile") is True and fr.evaluate("document.getElementById('dsp-dot').hidden") is False
    st = json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))
    assert st['profile'] is True and st['profFold'] is False and st['threats'] is True and st['thrStep'] == 2
    fr.evaluate("persistLayers()")
    assert 'profile' not in fr.evaluate("localStorage.getItem('route_state_v1')") and 'profile' not in (fr.evaluate("localStorage.getItem('route_layers_v1')") or '')
    display(fr, pg, False)
    # hors des trois théâtres : grisée, infobulle, aucun bandeau
    choisir_theatre(fr, 'Nevada')
    display(fr, pg, True)
    ligne_profil(fr, True)
    off = fr.evaluate("(() => { const r = document.querySelector('#dsp-panel [data-k=profile]'); return [r.getAttribute('aria-disabled'), r.title, r.getAttribute('aria-checked')]; })()")
    assert off == ['true', 'Profil du sol — absent de ce théâtre', 'false']
    fr.evaluate("document.querySelector('#dsp-panel [data-k=profile]').click()")
    attendre_images(fr, 3)                                                                                          # le clic sur une ligne grisée ne change rien : on laisse passer le rendu avant de le constater
    assert fr.evaluate("DISP.profile") is True and fr.evaluate("document.getElementById('rp-prof')") is None       # le clic sur une ligne grisée ne change rien
    for th in ('Caucasus', 'GermanyCW', 'Syria'):
        choisir_theatre(fr, th)
        ligne_profil(fr, False)
        assert fr.evaluate("document.querySelector('#dsp-panel [data-k=profile]').getAttribute('aria-disabled')") is None, th
        assert fr.evaluate("document.querySelector('#dsp-panel [data-k=profile]').title") == 'Le sol sous la route, relevé dans DCS'
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_display_row_in_english(browser):
    pg, fr = open_rp(browser, lang='en')
    display(fr, pg, True)
    assert fr.evaluate("(() => { const r = document.querySelector('#dsp-panel [data-k=profile]'); return [r.textContent.trim(), r.title]; })()") == ['Ground profile', 'The ground under the route, read in DCS']
    choisir_theatre(fr, 'Nevada')
    ligne_profil(fr, True)
    assert fr.evaluate("document.querySelector('#dsp-panel [data-k=profile]').title") == 'Ground profile — not available for this theatre'
    pg.context.close()


# ---------- le bandeau ----------
@needs_pw
def test_the_strip_shrinks_the_map_folds_and_is_kept_on_reload(browser):
    pg, fr = open_rp(browser)
    route(fr, [pt('A', 100 / 256, .5, ref='MSL', alt=500), pt('B', 200 / 256, .5, ref='MSL', alt=500)])
    base = rects(fr)
    assert base['prof'] is None and fr.evaluate("document.getElementById('rp-prof')") is None                         # décoché : rien dans la page
    kids = fr.evaluate("Array.from(document.querySelector('.mapwrap').children).map(e => e.id || e.className)")
    style0 = fr.evaluate("document.querySelector('.mapwrap').getAttribute('style')")
    assert fr.evaluate("getComputedStyle(document.querySelector('.mapwrap')).getPropertyValue('--prof-h')") == ''
    tick(fr, pg)
    attendre_profil_repos(fr)
    on = rects(fr)
    cs = fr.evaluate("(() => { const c = getComputedStyle(document.getElementById('rp-prof')); return [c.backgroundColor, c.borderTopWidth, c.borderTopStyle, c.fontFamily.split(',')[0]]; })()")
    assert cs == ['rgb(26, 28, 20)', '2px', 'solid', 'Oswald']
    assert on['prof'][3] == 26 + 190 and on['prof'][2] == on['map'][2]                                   # 26 px d'en-tête, 190 px de graphique : carte large
    assert on['map'][3] == base['map'][3] - on['prof'][3] and on['map'][0] == base['map'][0] and on['map'][2] == base['map'][2]       # la carte rétrécit d'autant
    assert on['map'][1] + on['map'][3] <= on['prof'][1] + 0.5 and on['prof'][1] + on['prof'][3] == on['wrap'][1] + on['wrap'][3]       # jamais recouverte
    assert fr.evaluate("__RP.map.getSize().y") == on['map'][3]                                              # invalidateSize a été appelé
    assert fr.evaluate("document.querySelector('.prof-t').textContent") == 'PROFIL DU SOL'
    assert fr.evaluate("document.querySelector('.prof-leg').textContent").endswith('━ point le plus haut · ╍╍ sécurité') and 'menaces' not in fr.evaluate("document.querySelector('.prof-leg').textContent")
    fb = fr.evaluate("(() => { const b = document.querySelector('#rp-prof button'); return [b.textContent, b.getAttribute('aria-label'), b.getAttribute('aria-expanded')]; })()")
    assert fb == ['▾', 'Replier le profil', 'true']
    fr.evaluate("document.querySelector('#rp-prof button').click()")
    attendre(fr, 'DISP.profFold === true', 'le bandeau replié (DISP.profFold)', lu='DISP.profFold')
    attendre_repos(fr)
    fold = rects(fr)
    assert fold['prof'][3] == 26 and fold['map'][3] == base['map'][3] - 26                                  # la carte reprend la place : 26 px restent
    assert fr.evaluate("document.querySelector('.prof-g').hidden") is True
    fb = fr.evaluate("(() => { const b = document.querySelector('#rp-prof button'); return [b.textContent, b.getAttribute('aria-label'), b.getAttribute('aria-expanded')]; })()")
    assert fb == ['▴', 'Déplier le profil', 'false']
    assert fr.evaluate("DISP.profFold") is True and json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))['profFold'] is True
    # le rechargement garde la case et le repli
    store = fr.evaluate("localStorage.getItem('rp_display_v1')")
    pg.context.close()
    pg, fr = open_rp(browser, seed={'rp_display_v1': store})
    assert fr.evaluate("DISP.profile") is True and fr.evaluate("DISP.profFold") is True
    route(fr, [pt('A', 100 / 256, .5, ref='MSL', alt=500), pt('B', 200 / 256, .5, ref='MSL', alt=500)])
    attendre_repos(fr)
    assert rects(fr)['prof'][3] == 26
    fr.evaluate("document.querySelector('#rp-prof button').click()")
    attendre(fr, 'DISP.profFold === false', 'le bandeau déplié (DISP.profFold)', lu='DISP.profFold')
    attendre_repos(fr)
    assert rects(fr)['prof'][3] == 216
    # décoché : le bandeau part, la carte a sa taille d'avant
    tick(fr, pg, on=False)
    gone = rects(fr)
    assert fr.evaluate("document.getElementById('rp-prof')") is None and gone['map'][3] == base['map'][3] and gone['wrap'] == base['wrap']
    assert fr.evaluate("Array.from(document.querySelector('.mapwrap').children).map(e => e.id || e.className)") == kids and fr.evaluate("document.querySelector('.mapwrap').getAttribute('style')") == style0
    assert [e for e in pg.errs if 'sessionStorage' not in e] == []       # le banc de rechargement pose ses valeurs par sessionStorage : sa garde proteste sur la page vide
    pg.context.close()


@needs_pw
def test_fewer_than_two_points_say_so_and_a_theatre_without_relief_has_no_strip(browser):
    pg, fr = open_rp(browser)
    route(fr, [pt('A', .4, .5)])
    tick(fr, pg)
    attendre(fr, "document.getElementById('rp-prof') !== null && !!document.querySelector('.prof-svg')", 'le bandeau du profil posé, son SVG dessiné', lu='[!!document.getElementById("rp-prof"), !!document.querySelector(".prof-svg")]')
    attendre_repos(fr)
    assert fr.evaluate("document.getElementById('rp-prof') !== null") is True
    assert fr.evaluate("document.querySelector('.prof-svg').textContent") == 'Tracez au moins deux points.'
    choisir_theatre(fr, 'Nevada')
    attendre(fr, "document.getElementById('rp-prof') === null", 'plus de bandeau hors des théâtres à relief', lu='!!document.getElementById("rp-prof")')
    attendre_repos(fr)
    assert fr.evaluate("document.getElementById('rp-prof')") is None and rects(fr)['map'][3] == rects(fr)['wrap'][3]
    assert pg.errs == []
    pg.context.close()


# ---------- les deux chiffres de la branche ----------
@needs_pw
def test_a_leg_across_the_crest_and_a_leg_that_runs_beside_it(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    # une branche qui coupe la crête : point le plus haut 300 m, sécurité 600 m et 2 000 ft
    route(fr, [pt('A', 100 / 256, .5), pt('B', 200 / 256, .5)])
    attendre_profil_repos(fr)
    g = legs(fr)[0]
    assert g['hi'] == pytest.approx(CREST_M, abs=0.01) and g['safe'] == pytest.approx(CREST_M, abs=0.01) and g['unk'] is False
    assert prof_rows(fr) == ['▲ Point le plus haut 300 m · sécurité 600 m']
    fr.evaluate("unChoose('ft')")
    attendre(fr, "S.units.altitude === 'ft'", "l'altitude en pieds (S.units.altitude)", lu='S.units.altitude')
    attendre_profil_repos(fr)
    assert prof_rows(fr) == ['▲ Point le plus haut 984 ft · sécurité 2' + NBSP + '000 ft']
    fr.evaluate("unChoose('m')")
    attendre(fr, "S.units.altitude === 'm'", "l'altitude en mètres (S.units.altitude)", lu='S.units.altitude')
    attendre_repos(fr)
    # une branche à moins de 5 NM de la crête sans la couper : 100 m, 600 m
    route(fr, [pt('A', 100 / 256, .3), pt('B', 100 / 256, .7)])
    attendre_profil_repos(fr)
    g = legs(fr)[0]
    assert g['hi'] == pytest.approx(PLAIN_M, abs=0.01) and g['safe'] == pytest.approx(CREST_M, abs=0.01)
    assert prof_rows(fr) == ['▲ Point le plus haut 100 m · sécurité 600 m']
    # le texte est en gras aux valeurs, sur le fond ambré, sous la ligne de branche
    d = fr.evaluate("""() => { const r = document.querySelector('table.nav tr.prof'), p = r.previousElementSibling; return { prev: p.className, bold: Array.from(r.querySelectorAll('b')).map(b => b.textContent), bg: getComputedStyle(r.cells[1]).backgroundColor }; }""")
    assert d == {'prev': 'leg', 'bold': ['100 m', '600 m'], 'bg': 'rgba(192, 137, 42, 0.16)'}
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_corridor_that_leaves_the_relief_is_marked_with_at_least(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    # à 0,05° du bord ouest du relief (35,15° E) : le couloir de 5 NM en sort
    route(fr, [{'name': 'A', 'lat': 33.60, 'lon': 35.20, 'alt': 30, 'altRef': 'AGL'}, {'name': 'B', 'lat': 33.80, 'lon': 35.20, 'alt': 30, 'altRef': 'AGL'}])
    attendre_profil_repos(fr)
    g = legs(fr)[0]
    assert g['unk'] is True and g['safe'] == pytest.approx(CREST_M, abs=0.01)
    assert prof_rows(fr) == ['▲ Point le plus haut 100 m · sécurité ≥ 600 m'] or prof_rows(fr) == ['▲ Point le plus haut 300 m · sécurité ≥ 600 m']
    fr.evaluate("unChoose('ft')")
    attendre(fr, "S.units.altitude === 'ft'", "l'altitude en pieds (S.units.altitude)", lu='S.units.altitude')
    attendre_profil_repos(fr)
    assert prof_rows(fr)[0].endswith('sécurité ≥ 2' + NBSP + '000 ft')
    # tout le couloir dans le relief : pas de « ≥ »
    route(fr, [pt('A', 100 / 256, .3), pt('B', 100 / 256, .7)])
    attendre_profil_repos(fr)
    assert '≥' not in prof_rows(fr)[0]
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_ground_is_read_without_the_relief_box_and_a_missing_tile_leaves_a_gap(browser):
    pg, fr = open_rp(browser)
    assert fr.evaluate("DISP.relief") is False and fr.evaluate("RE.layer") is None
    tick(fr, pg)
    route(fr, [pt('A', 100 / 256, .5), pt('B', 200 / 256, .5)])
    wait_prof(fr)
    assert fr.evaluate("RE.layer") is None and fr.evaluate("__RP.prof.data.flat.g.every(v => v === v)") is True
    # la tuile d'altitude d'à côté manque : le sol y est inconnu (un trou)
    pg.context.close()
    pg, fr = open_rp(browser)

    def missing(rt):
        if '/elevation/' in rt.request.url and rt.request.url.endswith('/%d/%d.png' % (TX + 1, TY)):
            return rt.fulfill(status=404, headers={'Access-Control-Allow-Origin': '*'}, body='')
        return rt.fallback()
    pg.route('**/elevation/**', missing)
    tick(fr, pg)
    route(fr, [pt('A', 200 / 256, .5), pt('B', 100 / 256, .5, tx=TX + 1)])
    attendre_profil_repos(fr)
    r = fr.evaluate("""() => { const g = __RP.prof.data.flat.g; let nan = 0, ok = 0; for (let i = 0; i < g.length; i++) { if (g[i] !== g[i]) nan++; else ok++; } return { nan: nan, ok: ok, total: g.length }; }""")
    assert r['nan'] > 0 and r['ok'] > 0
    # un trou au graphique : plus d'une suite de sol dans le bord
    assert fr.evaluate("document.querySelector('.prof-edge').getAttribute('d').split('M').length") >= 2
    # la valeur de la sécurité est précédée de « ≥ » : un pixel du couloir est inconnu
    assert prof_rows(fr)[0].count('≥') == 1
    assert pg.errs == []
    pg.context.close()


# ---------- les menaces sur le profil ----------
def east_route(alt=30, ref='AGL'):
    return [pt('A', 60 / 256, .5, alt, ref), pt('B', 250 / 256, .5, alt, ref)]


@needs_pw
def test_the_zone_starts_at_the_larger_of_the_ground_and_the_visibility_height_and_ends_at_the_ceiling(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    route(fr, east_route(), [sym(0, 'sa-8', name='S8')])
    attendre_profil_repos(fr, zones=True)
    z = fr.evaluate("__RP.prof.zones.map(z => ({ id: z.id, name: z.name, top: z.top, n: z.runs.length }))")
    assert len(z) == 1 and z[0]['id'] == 'sa-8' and z[0]['name'] == 'S8' and z[0]['n'] >= 1
    chk = fr.evaluate("""() => {
      const P = __RP.prof, F = P.data.flat, a = thrRouteActs()[0], gr = THR.grids.get(a.key), out = [], want = [170, 190, 210];
      const nn = 256 * Math.pow(2, gr.z);
      for (const col of want) {
        // l'échantillon le plus proche de la colonne col de la tuile de la menace
        let best = -1, bd = 1e9;
        for (let k = 0; k < F.N; k++) { const px = (F.lon[k] + 180) / 360 * nn - 1229 * 256; if (Math.abs(px - col) < bd) { bd = Math.abs(px - col); best = k; } }
        const k = best, gx = Math.floor((F.lon[k] + 180) / 360 * nn) - gr.px0, gy = Math.floor(thrMercV(F.lat[k]) * nn) - gr.py0, idx = gy * gr.side + gx;
        const run = P.zones[0].runs.find(r => r.s.some(q => q.k === k)), q = run && run.s.find(q => q.k === k);
        out.push({ col: col, k: k, ground: F.g[k], gridG: gr.g[idx], hv: gr.hv[idx], lo: q ? q.lo : null, top: P.zones[0].top, gs: gr.gs, ceil: gr.ceil });
      }
      return out; }""")
    for c in chk:
        assert c['lo'] is not None, c
        assert abs(c['lo'] - max(c['ground'], c['gridG'] + c['hv'])) <= 1, c                         # le bas : max(sol, g + hv), à 1 m près
        assert abs(c['top'] - (c['gs'] + c['ceil'])) <= 1, c                                          # le haut : gs + plafond
        assert c['lo'] > c['ground'] + 5, c                                                           # derrière la crête : au-dessus du sol
    # une seule teinte : un groupe à l'opacité 0,55
    g = fr.evaluate("""() => { const p = document.querySelector('path.prof-zone'), grp = p.parentNode; return [grp.getAttribute('opacity'), grp.getAttribute('fill'), p.getAttribute('data-th'), document.querySelectorAll('path.prof-zone').length]; }""")
    assert g[0] == '0.55' and g[1] == '#c8102e' and g[2] == 'sa-8'
    assert fr.evaluate("document.querySelector('.prof-zname').textContent") == 'S8'
    assert 'vu et à portée de tir des menaces' in fr.evaluate("document.querySelector('.prof-leg').textContent")
    # « Menaces » décochée : ni zone, ni barre, la légende de base
    tick(fr, pg, 'threats', False)
    attendre(fr, "document.querySelectorAll('path.prof-zone, rect.prof-seen').length === 0", 'plus de zone ni de barre dans le profil', lu='document.querySelectorAll("path.prof-zone, rect.prof-seen").length')
    attendre_repos(fr)
    assert fr.evaluate("document.querySelectorAll('path.prof-zone, rect.prof-seen').length") == 0
    assert fr.evaluate("document.querySelector('.prof-leg').textContent") == '━ point le plus haut · ╍╍ sécurité'
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_route_seen_bar_is_the_set_the_map_halo_is_drawn_from(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    fr.evaluate("window.__runs = []; const o = thrRouteSet; thrRouteSet = function (s, r) { window.__runs.push(r); return o.apply(this, arguments); }; 0")
    route(fr, east_route(), [sym(0, 'sa-8', name='S8')])
    attendre_profil_repos(fr, zones=True)
    runs = fr.evaluate("window.__runs[window.__runs.length - 1]")
    bars = fr.evaluate("Array.from(document.querySelectorAll('rect.prof-seen')).map(e => [parseFloat(e.getAttribute('data-d0')), parseFloat(e.getAttribute('data-d1')), e.getAttribute('height'), e.getAttribute('y')])")
    assert runs and len(bars) == len(runs)
    # la distance, le long de la route, du premier et du dernier point de chaque suite de thrRouteSet
    along = fr.evaluate("""(runs) => {
      const pts = S.points, out = [];
      const at = p => { let cum = 0; for (let i = 1; i < pts.length; i++) { const a = pts[i - 1], b = pts[i], ab = legCalc(a, b).km * 1000, ap = legCalc(a, p).km * 1000, pb = legCalc(p, b).km * 1000;
        if (Math.abs(ap + pb - ab) < 1) return cum + ap; cum += ab; } return null; };
      runs.forEach(r => out.push([at(r[0]) / 1000, at(r[r.length - 1]) / 1000]));
      return out; }""", runs)
    for b, a in zip(bars, along):
        assert abs(b[0] - a[0]) < 0.002 and abs(b[1] - a[1]) < 0.002, (b, a)
    assert all(b[2] == '5' for b in bars)
    axis = fr.evaluate("__RP.prof.view.axisY")
    assert all(float(b[3]) == axis + 1 for b in bars)                                                # sous l'axe horizontal
    # la zone et la barre disparaissent avec la menace
    fr.evaluate("CF_LAYERS.length = 0; renderAll();")
    attendre(fr, "document.querySelectorAll('path.prof-zone, rect.prof-seen').length === 0", 'plus de zone ni de barre dans le profil', lu='document.querySelectorAll("path.prof-zone, rect.prof-seen").length')
    attendre_repos(fr)
    assert fr.evaluate("document.querySelectorAll('path.prof-zone, rect.prof-seen').length") == 0
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_navigation_rows_come_before_the_threat_row_and_the_table_is_the_base_when_unticked(browser):
    pg, fr = open_rp(browser)
    route(fr, east_route(), [sym(0, 'sa-8', name='S8')])
    attendre_repos(fr)
    base = fr.evaluate("document.getElementById('nav-body').innerHTML")
    assert 'class="thr"' in base and 'class="prof"' not in base
    tick(fr, pg)
    attendre_profil_repos(fr)
    order = fr.evaluate("Array.from(document.querySelectorAll('#nav-body tr')).map(e => e.className)")
    assert order == ['', 'leg', 'prof', 'thr', '']
    assert fr.evaluate("document.querySelector('#nav-body tr.prof').nextElementSibling.className") == 'thr'
    thr_text = fr.evaluate("document.querySelector('#nav-body tr.thr').textContent")
    tick(fr, pg, on=False)
    attendre(fr, "document.getElementById('rp-prof') === null && !document.querySelector('#nav-body tr.prof')", 'plus de bandeau ni de ligne de profil', lu='[!!document.getElementById("rp-prof"), !!document.querySelector("#nav-body tr.prof")]')
    attendre_repos(fr)
    assert fr.evaluate("document.getElementById('nav-body').innerHTML") == base                           # case décochée : le tableau de la base
    assert fr.evaluate("document.querySelector('#nav-body tr.thr').textContent") == thr_text               # les lignes « Vu par … » ne changent pas
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_unticked_the_map_is_the_base(browser):
    pg, fr = open_rp(browser)
    route(fr, east_route())
    attendre_repos(fr)
    a = fr.evaluate("""() => { const q = s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; };
      return { map: q('#map'), wrap: q('.mapwrap'), nav: q('#nav-body'), size: [__RP.map.getSize().x, __RP.map.getSize().y], prof: document.getElementById('rp-prof') }; }""")
    assert a['prof'] is None and a['map'][3] == a['wrap'][3] and a['size'] == [a['map'][2], a['map'][3]]
    assert pg.errs == []
    pg.context.close()


# ---------- le curseur ----------
@needs_pw
def test_the_cursor_bubble_stays_in_the_frame_and_the_map_gets_a_yellow_dot(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    route(fr, east_route(), [sym(0, 'sa-8', name='S8')])
    attendre_profil_repos(fr, zones=True)
    sv = fr.evaluate("(() => { const b = document.querySelector('.prof-svg').getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })()")
    seen_txt = None
    vw = fr.evaluate("(() => { const v = __RP.prof.view; return [v.ml, v.pw]; })()")                       # la colonne du curseur du haut prend la droite du SVG : « au bord droit » se prend à 98 % de la largeur tracée, puis au bord droit du tracé (ml + pw)
    for fx in (0.0, 0.02, 0.35, 0.5, 0.98, 1.0):
        pg.mouse.move(sv[0] + (vw[0] + 0.98 * vw[1] if fx == 0.98 else vw[0] + vw[1] if fx == 1.0 else fx * (sv[2] - 1) + (0.5 if fx == 0 else 0)), sv[1] + 90)
        attendre(fr, "!document.querySelector('.prof-bub').hidden && !!document.querySelector('#prof-cur .prof-cl') && document.querySelectorAll('.rp-prof-dot').length === 1", 'le curseur du profil posé (bulle, ligne, rond jaune)',
                 lu="[document.querySelector('.prof-bub').hidden, !!document.querySelector('#prof-cur .prof-cl'), document.querySelectorAll('.rp-prof-dot').length]")
        r = fr.evaluate("""() => { const b = document.querySelector('.prof-bub').getBoundingClientRect(), g = document.querySelector('.prof-g').getBoundingClientRect();
          return { hidden: document.querySelector('.prof-bub').hidden, l: b.left - g.left, r: g.right - b.right, txt: document.querySelector('.prof-bub').textContent,
                   line: !!document.querySelector('#prof-cur .prof-cl'), dot: !!document.querySelector('#prof-cur .prof-cd'), mark: document.querySelectorAll('.rp-prof-dot').length }; }""")
        assert r['hidden'] is False and r['l'] >= -0.01 and r['r'] >= -0.01 and r['line'] and r['mark'] == 1, (fx, r)
        assert r['txt'].startswith(('0,0 km', '0,1 km', '0,2 km', '2', '1', '3', '4', '5', '6', '7', '8', '9')) and ' · sol ' in r['txt'], r
        if 'vu dès' in r['txt']:
            seen_txt = r['txt']
    assert seen_txt is not None and seen_txt.endswith('(S8)'), seen_txt
    # le rond jaune est à l'échantillon de la route
    p = fr.evaluate("""() => { const P = __RP.prof, k = P.cur, F = P.data.flat; const m = P.mark.getLatLng(); return [m.lat - F.lat[k], m.lng - F.lon[k]]; }""")
    assert p == [0, 0]
    pg.mouse.move(5, 5)
    attendre(fr, "document.querySelector('.prof-bub').hidden === true && document.querySelectorAll('.rp-prof-dot').length === 0", 'le curseur du profil effacé', lu="[document.querySelector('.prof-bub').hidden, document.querySelectorAll('.rp-prof-dot').length]")
    assert fr.evaluate("document.querySelector('.prof-bub').hidden") is True and fr.evaluate("document.querySelectorAll('.rp-prof-dot').length") == 0
    assert pg.errs == []
    pg.context.close()


# ---------- les tailles ----------
@needs_pw
@pytest.mark.parametrize('w,h,lang', [(412, 915, 'fr'), (345, 590, 'en')])
def test_the_strip_on_a_phone_fits_the_touch_button_and_the_bubble(browser, w, h, lang):
    pg, fr = open_rp(browser, w, h, lang)
    route(fr, [pt('DÉPART', 60 / 256, .5), pt('COL', 150 / 256, .5, 1900, 'MSL'), pt('RETOUR', 250 / 256, .5)])
    before = rects(fr)
    tick(fr, pg)
    attendre_profil_repos(fr)
    on = rects(fr)
    gh = max(60, min(130, before['wrap'][3] - 44 - 140))                                                    # sous 760 px : la carte garde 140 px, le graphique entre 60 et 130 px
    assert on['prof'][3] == 44 + gh and on['prof'][2] == on['map'][2]                                       # au doigt : l'en-tête fait 44 px ; la légende, qui tient à droite du titre, n'ajoute pas de ligne
    assert abs(on['map'][3] - (before['map'][3] - (44 + gh))) < 0.1 and on['map'][3] > 0
    assert on['prof'][1] + on['prof'][3] == on['wrap'][1] + on['wrap'][3]                                  # au-dessus de la poignée, dans la carte
    assert on['btn'][2] == 44 and on['btn'][3] == 44
    sw = fr.evaluate("(() => { const e = document.getElementById('rp-prof'); return [e.scrollWidth, e.clientWidth, document.querySelector('.prof-svg').scrollWidth]; })()")
    assert sw[0] == sw[1]
    assert fr.evaluate("document.querySelector('.prof-leg').hidden") is False and not fr.evaluate("document.getElementById('rp-prof').classList.contains('prof-leg2')")   # la légende est à droite du titre, quand elle y tient
    # les noms sont coupés à 4 lettres, sauf le premier et le dernier
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-pn')).map(e => e.textContent)") == ['0 DÉPART', '1 COL', '2 RETOUR']
    sv = fr.evaluate("(() => { const b = document.querySelector('.prof-svg').getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })()")
    for fx in (0.0, 1.0):
        pg.touchscreen.tap(sv[0] + fx * (sv[2] - 1) + (1 if fx == 0 else 0), sv[1] + sv[3] / 2)
        attendre(fr, "document.querySelector('.prof-bub').hidden === false", 'la bulle du profil posée au toucher', lu="document.querySelector('.prof-bub').hidden")
        r = fr.evaluate("""() => { const b = document.querySelector('.prof-bub').getBoundingClientRect(), g = document.querySelector('.prof-g').getBoundingClientRect(); return { hidden: document.querySelector('.prof-bub').hidden, l: b.left - g.left, r: g.right - b.right }; }""")
        assert r['hidden'] is False and r['l'] >= -0.01 and r['r'] >= -0.01, (fx, r)
    # le toucher reste jusqu'au toucher suivant hors du graphique
    pg.touchscreen.tap(w / 2, 100)
    attendre(fr, "document.querySelector('.prof-bub').hidden === true", 'la bulle du profil effacée par un toucher hors du graphique', lu="document.querySelector('.prof-bub').hidden")
    assert fr.evaluate("document.querySelector('.prof-bub').hidden") is True
    # repli au doigt : 26 px restent
    fr.evaluate("document.querySelector('#rp-prof button').click()")
    attendre(fr, 'DISP.profFold === true', 'le bandeau replié (DISP.profFold)', lu='DISP.profFold')
    attendre_repos(fr)
    assert rects(fr)['prof'][3] == 44 and abs(rects(fr)['map'][3] - (before['map'][3] - 44)) < 0.1
    assert pg.errs == []
    pg.context.close()


# ---------- le Field Manual et les textes ----------
def test_the_field_manual_and_the_texts_say_it():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    rp = fm[fm.index('<section id="page-rp"'):fm.index('<!-- /page-rp -->')].replace('\u202f', ' ').replace('\xa0', ' ')
    assert 'Profil du sol ouvre, sous la carte, le profil de la route.' in rp and 'Ground profile opens the route’s profile under the map.' in rp
    assert rp.index('Les systèmes de défense aérienne') < rp.index('Cochez <strong>Profil du sol</strong>') < rp.index('La fiche d’un aérodrome')
    assert 'Tick <strong>Ground profile</strong> in <strong>Display ▾</strong>' in rp and 'on a phone as on a computer. It shows the <strong>ground under the chosen route</strong>' in rp
    assert 'arrondi au-dessus à 50 m ou à 100 ft (tirets verts) ; « ≥ » la précède quand une part de ce couloir sort du relief.' in rp
    assert 'Le profil est un réglage d’écran, hors du fichier de travail.' in rp and 'The profile is a screen setting, outside the work file.' in rp
    rpd = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
    for k in ('dsp.profile', 'dsp.profile.tip', 'dsp.profile.off', 'prof.title', 'prof.empty', 'prof.err', 'prof.ground', 'prof.seen', 'prof.leg', 'prof.fold', 'prof.unfold', 'prof.legend', 'prof.legend.base'):
        assert rpd.count("    '%s': '" % k) == 2, k
    assert "'prof.legend': '▇ vu et à portée de tir des menaces (jusqu\\'au plafond) · ▬ route vue (sous l\\'axe) · ━ point le plus haut · ╍╍ sécurité'," in rpd
    assert "'prof.legend': '▇ seen and within firing range of threats (up to ceiling) · ▬ route seen (below the axis) · ━ highest point · ╍╍ safety'," in rpd
    assert "'prof.leg': '▲ Point le plus haut **{h}** · sécurité **{s}**'," in rpd and "'prof.leg': '▲ Highest point **{h}** · safety **{s}**'," in rpd
    assert "{ g: '', k: 'profile', l: 'dsp.profile' }," in rpd and rpd.index("k: 'threats'") < rpd.index("k: 'profile'") < rpd.index("k: 'routes'")


# ---------- l'addendum 1 : les écarts de la réception ----------
@needs_pw
def test_a1_the_leg_row_is_still_there_after_a_tiny_move_of_a_point(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    attendre_profil_repos(fr)
    assert len(prof_rows(fr)) == 1
    for _ in range(2):
        # la clé change, le relevé rend les mêmes chiffres ; le relevé est périmé : pas de ligne en attendant. Le changement et la lecture se font dans le même appel : le recalcul est asynchrone et,
        # sous charge, il peut finir entre deux appels du banc (la ligne est alors déjà revenue)
        assert fr.evaluate("() => { S.points[1].lat += 1e-6; renderAll(); return Array.from(document.querySelectorAll('table.nav tr.prof')).map(e => e.textContent); }") == []
        attendre_profil_repos(fr)                                                                 # le recalcul rend la clé courante, le profil est redessiné
        assert len(prof_rows(fr)) == 1, 'la ligne tr.prof manque après le recalcul'
    assert fr.evaluate("PROF.nsig") == fr.evaluate("profNavSig()")
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1280, 800, False), (412, 915, True)])
def test_a2_the_fold_button_stays_in_the_header_open_or_folded(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    tick(fr, pg)
    attendre_profil_repos(fr)
    head = 26 if not touch else 44                                                                         # au doigt : 44 px (la légende tient à droite du titre)
    btn = 44 if touch else 26
    for fold in (False, True):
        if fold:
            fr.evaluate("document.querySelector('#rp-prof button').click()")
            attendre(fr, 'DISP.profFold === true', 'le bandeau replié (DISP.profFold)', lu='DISP.profFold')
            attendre_repos(fr)
        r = rects(fr)
        assert r['prof'][3] == head + (0 if fold else (130 if touch else 190))                               # l'en-tête : 26 px à la souris, 44 px au doigt
        assert r['btn'][2] == 44 and r['btn'][3] == btn, r                                                   # le bouton : 44 de large, 44 × 44 au doigt, 26 à la souris
        assert r['btn'][1] >= r['prof'][1] - 0.01 and r['btn'][1] + r['btn'][3] <= r['prof'][1] + head + 0.01 # dans l'en-tête
        assert r['prof'][1] >= r['map'][1] + r['map'][3] - 0.01                                              # le bandeau ne mord pas sur la carte
        bx = r['btn'][0] + 22
        probe = fr.evaluate("""([x, mb, ph, head]) => {
          const inProf = e => !!(e && e.closest('#rp-prof')), inMap = e => !!(e && e.closest('#map')), out = { map: [], band: [], below: [] };
          for (let dy = 1; dy <= 18; dy += 3) {
            if (dy > 1) out.map.push(inProf(document.elementFromPoint(x, mb - dy)));                  // les 17 px du bas de #map, sauf le premier : rien du bandeau (le haut du bouton est à 1 px de la coupe quand la carte a une hauteur fractionnaire : le toucher le prend au pixel)
            out.below.push(!!document.elementFromPoint(x, ph + head + dy) && document.elementFromPoint(x, ph + head + dy).classList.contains('prof-fb'));   // les 18 px sous l'en-tête : pas le bouton
          }
          for (let dy = 1; dy <= 18; dy += 3) out.band.push(inMap(document.elementFromPoint(x, mb + dy)));
          return out; }""", [bx, r['map'][1] + r['map'][3], r['prof'][1], head])
        assert not any(probe['map']) and not any(probe['below']) and not any(probe['band']), probe
    assert fr.evaluate("document.querySelector('#rp-prof button').getBoundingClientRect().height") == btn
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a3_the_graph_gives_way_so_that_the_map_keeps_its_room_on_a_small_phone(browser):
    pg, fr = open_rp(browser, 412, 915)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    base = rects(fr)
    tick(fr, pg)
    attendre_profil_repos(fr)
    on = rects(fr)
    assert on['svg'][3] == 130 and on['map'][3] >= 140 and abs(on["map"][3] - (base["map"][3] - 174)) < 0.1
    # le téléphone rétréci : le graphique cède, jamais sous 60 px (la carte a toute la place : à 348 px de haut elle mesure les 220 px qu'elle avait à 590)
    pg.set_viewport_size({'width': 345, 'height': 348})
    attendre_fenetre(pg, 345, 348)
    attendre_profil_repos(fr)
    small = rects(fr)
    gh = max(60, min(130, small['wrap'][3] - 44 - 140))
    assert small['svg'][3] == gh == 60 and small['prof'][3] == 44 + gh and small['map'][3] == small['wrap'][3] - 44 - gh
    z = fr.evaluate("""() => { const m = document.getElementById('map').getBoundingClientRect(), a = document.querySelector('.rp-full-btn').getBoundingClientRect();
      return [a.top - m.top, m.bottom - a.bottom, a.left - m.left, m.right - a.right]; }""")
    assert min(z) >= 0, z                                                                                  # le bas de la carte en grand (le dernier bouton de la colonne) est entier dans la carte
    # le calcul se refait quand .mapwrap change de taille
    pg.set_viewport_size({'width': 412, 'height': 915})
    attendre_fenetre(pg, 412, 915)
    attendre_profil_repos(fr)
    assert rects(fr)['svg'][3] == 130
    pg.set_viewport_size({'width': 390, 'height': 700})
    attendre_fenetre(pg, 390, 700)
    attendre_profil_repos(fr)
    r = rects(fr)
    assert abs(r['svg'][3] - max(60, min(130, r['wrap'][3] - 44 - 140))) <= 1 and 60 <= r['svg'][3] <= 130          # clientHeight arrondit la hauteur de .mapwrap
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a4_the_route_seen_bar_is_never_drawn_for_the_altitude_before(browser):
    pg, fr = open_rp(browser)
    tick(fr, pg)
    route(fr, east_route(), [sym(0, 'sa-8', name='S8')])
    attendre_profil_repos(fr, zones=True)
    attendre(fr, "document.querySelectorAll('rect.prof-seen').length >= 1", 'la barre « route vue » dessinée', lu='document.querySelectorAll("rect.prof-seen").length')
    assert fr.evaluate("document.querySelectorAll('rect.prof-seen').length") >= 1
    n = fr.evaluate("""() => { S.points[0].alt = 400; S.points[1].alt = 400; renderAll(); return document.querySelectorAll('rect.prof-seen').length; }""")
    assert n == 0, 'la barre de l\'altitude d\'avant est encore dessinée'
    attendre(fr, "THR.spans.pk.split('400').length > 2 && document.querySelectorAll('rect.prof-seen').length === THR.spans.list.length", "les étendues vues recalculées à 400 m et la barre redessinée", lu='[THR.spans.pk, THR.spans.list.length, document.querySelectorAll("rect.prof-seen").length]')
    attendre_repos(fr)
    k = fr.evaluate("document.querySelectorAll('rect.prof-seen').length")
    assert k == fr.evaluate("THR.spans.list.length") and fr.evaluate("THR.spans.pk").count('400') >= 2
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('what', ['tile', 'desc'])
def test_a5_a_failed_reading_is_shown_and_read_again(browser, what):
    pg, fr = open_rp(browser)
    state = {'fail': True}

    def refuse(rt):
        if state['fail']:
            return rt.abort() if what == 'tile' else rt.fulfill(status=500, headers={'Access-Control-Allow-Origin': '*'}, body='')
        return rt.fallback()
    pg.route('**/elevation/**' if what == 'tile' else '**/relief.json', refuse)
    tick(fr, pg)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    attendre_etat(fr, FAILED, 'le relevé du profil en échec (P.data.fail)', lecture=PROFIL_LU, delai=30000)
    attendre_repos(fr)

    txt = fr.evaluate("Array.from(document.querySelectorAll('.prof-err')).map(e => e.textContent)")
    assert txt == ['⚠ Profil indisponible :', 'relief illisible ou absent du réseau.'], txt
    assert fr.evaluate("PROF.key") == '' and prof_rows(fr) == []
    state['fail'] = False
    fr.evaluate("renderAll()")                                                                      # un redessin relance le relevé
    attendre_profil_repos(fr)
    assert len(prof_rows(fr)) == 1 and fr.evaluate("document.querySelectorAll('.prof-err').length") == 0
    assert fr.evaluate("PROF_TILES") == 96
    pg.context.close()
    pg, fr = open_rp(browser, lang='en')
    pg.route('**/elevation/**', lambda rt: rt.abort())
    tick(fr, pg)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    attendre_etat(fr, FAILED, 'le relevé du profil en échec (P.data.fail)', lecture=PROFIL_LU, delai=30000)
    attendre_repos(fr)
    assert fr.evaluate("Array.from(document.querySelectorAll('.prof-err')).map(e => e.textContent)") == ['⚠ Profile unavailable:', 'relief unreadable or not reachable.']
    pg.context.close()


@needs_pw
def test_a7_the_last_label_is_checked_against_the_last_label_kept(browser):
    pg, fr = open_rp(browser, 412, 915)
    tick(fr, pg)
    route(fr, [pt('A', 20 / 256, .5), pt('BBBBBBBB', 170 / 256, .5), pt('CCCCCCCC', 205 / 256, .5), pt('DDDDDDDDDDDDDDDDDD', 250 / 256, .5)])       # 170 et 205 (150 et 200 avant) : la colonne du curseur du haut, marge droite de 52 px à 412 px, rétrécit le tracé
    attendre_profil_repos(fr)
    shown = fr.evaluate("Array.from(document.querySelectorAll('.prof-pn')).map(e => e.getAttribute('data-i'))")
    assert shown[0] == '0' and shown[-1] == '3', shown                                              # la première et la dernière restent toujours
    # aucune étiquette gardée, hors la première, n'en recouvre une autre (largeur estimée comme le dessin : 6,2 px par lettre)
    box = fr.evaluate("""() => Array.from(document.querySelectorAll('.prof-pn')).map(e => ({ i: e.getAttribute('data-i'), l: parseFloat(e.getAttribute('x')), r: parseFloat(e.getAttribute('x')) + e.textContent.length * 6.2 }))""")
    for a, b in zip(box, box[1:]):
        if a['i'] != '0':
            assert b['l'] >= a['r'] + 3 - 0.01, (a, b)
    assert shown == ['0', '3'], shown
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a3_a_wide_but_low_map_gives_the_graph_the_same_way(browser):
    pg, fr = open_rp(browser, 1280, 800)
    route(fr, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    tick(fr, pg)
    attendre_profil_repos(fr)
    assert rects(fr)['svg'][3] == 190                                                              # 1 280 × 800 : rien ne change
    pg.set_viewport_size({'width': 1280, 'height': 360})                                           # la fenêtre basse : .mapwrap ne laisse plus 190 + 140 px
    attendre_fenetre(pg, 1280, 360)
    attendre_profil_repos(fr)
    r = rects(fr)
    gh = max(60, min(190, r['wrap'][3] - 26 - 140))
    assert abs(r['svg'][3] - gh) <= 1 and gh < 190 and r['prof'][1] >= r['wrap'][1] and r['map'][3] >= 140 - 1, r
    assert pg.errs == []
    pg.context.close()


# ---------- l'échelle verticale (lot mp-route-profil-2) ----------
def scale_of(browser, pixel, pts, lang='fr'):
    """Ouvre le RP avec une tuile d'altitude fabriquée, trace la route, rend l'échelle du dessin : ulo, uhi, le sol échantillonné, les graduations."""
    pg, fr = open_rp(browser, lang=lang)
    pg.bench.elev = png(256, 256, pixel)
    tick(fr, pg)
    route(fr, pts)
    attendre_profil_repos(fr)
    out = {}
    for unit in ('m', 'ft'):
        fr.evaluate("S.units.altitude = '%s'; renderAll();" % unit)
        attendre(fr, 'S.units.altitude === arg', "l'altitude en %s (S.units.altitude)" % unit, lu='S.units.altitude', arg=unit)
        attendre_profil_repos(fr)
        out[unit] = fr.evaluate("""() => { const v = __RP.prof.view, F = __RP.prof.data.flat; let nan = 0, lo = Infinity, hi = -Infinity;
          for (let k = 0; k < F.N; k++) { const g = F.g[k]; if (g !== g) nan++; else { if (g < lo) lo = g; if (g > hi) hi = g; } }
          const ticks = Array.from(document.querySelectorAll('text.prof-ax')).filter(e => !e.classList.contains('prof-un') && e.getAttribute('text-anchor') === 'end').map(e => parseFloat(e.textContent.replace(/[^0-9.-]/g, '').replace('\u2212', '-')));
          return { ulo: v.ulo, uhi: v.uhi, uf: v.uf, nan: nan, glo: lo, ghi: hi, ticks: ticks, rows: Array.from(document.querySelectorAll('table.nav tr.prof')).map(e => e.textContent) }; }""")
        out[unit]['step'] = out[unit]['ticks'] and None
    out['errs'] = pg.errs
    pg.context.close()
    return out


@needs_pw
def test_s1_an_impossible_ground_reads_as_the_sea_without_a_gap_and_the_scale_starts_at_zero(browser):
    zero = lambda x, y: (0, 0, 0, 255) if (y in (127, 128, 129) and 100 <= x < 140) else rgb(500)
    r = scale_of(browser, zero, [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    for u in ('m', 'ft'):
        o = r[u]
        assert o['nan'] == 0 and o['glo'] == 0 and o['ghi'] == 500, o                                      # ces pixels (-10 000 m) valent 0 m : pas de trou
        assert o['ulo'] == 0 and min(o['ticks']) == 0, o                                                   # le bas de l'échelle est 0
        assert all('≥' not in x for x in o['rows']), o
    assert r['errs'] == []


@needs_pw
def test_s2_a_plain_at_1000_m_starts_a_small_margin_below_it(browser):
    # le bas (MP-V2.1.0+40) : le plus bas de ce qui est dessiné (le sol à 1 000 m) moins max(20 m, 4 % de l'étendue jusqu'au plus haut, la ligne de vol à 1 500 m), sans arrondi au pas : 980 m (avant : 500 m, arrondi au pas)
    r = scale_of(browser, lambda x, y: rgb(1000), [pt('A', 60 / 256, .5, 1500, 'MSL'), pt('B', 250 / 256, .5, 1500, 'MSL')])
    m, ft = r['m'], r['ft']
    bas = 1000 - max(20, 0.04 * (1500 - 1000))
    assert m['ulo'] == pytest.approx(bas, abs=1e-6) and m['ulo'] > 0, m
    assert ft['ulo'] == pytest.approx(bas / 0.3048, abs=1e-6), ft
    for o in (m, ft):                                                                                      # les graduations : les multiples du pas au-dessus du bas
        step = abs(o['ticks'][0] - o['ticks'][1])
        assert o['ticks'][0] % step == 0 and o['ticks'][0] >= o['ulo'] and o['ticks'][0] - step < o['ulo'] and o['ticks'][-1] <= o['uhi'], o
    assert r['errs'] == []


@needs_pw
def test_s3_a_plain_at_100_m_starts_a_small_margin_below_it_with_no_negative_graduation(browser):
    # le bas : 100 m (le sol) moins max(20 m, 4 % de l'étendue jusqu'à la sécurité : 400 m, ou 1 400 ft = 426,7 m) = 20 m ; avant : 0 (500 m sous le plus bas, jamais sous 0)
    r = scale_of(browser, lambda x, y: rgb(100), [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    assert r['m']['ulo'] == pytest.approx(100 - max(20, 0.04 * (400 - 100)), abs=1e-6) and min(r['m']['ticks']) >= 0, r['m']
    assert r['ft']['ulo'] == pytest.approx((100 - max(20, 0.04 * (1400 * 0.3048 - 100))) / 0.3048, abs=1e-6) and min(r['ft']['ticks']) >= 0, r['ft']
    assert r['errs'] == []


@needs_pw
def test_s4_a_ground_at_minus_300_m_reads_as_the_sea_and_the_scale_never_goes_below_zero(browser):
    r = scale_of(browser, lambda x, y: rgb(-300), [pt('A', 60 / 256, .5), pt('B', 250 / 256, .5)])
    for u in ('m', 'ft'):
        o = r[u]
        assert o['nan'] == 0 and o['glo'] == 0 and o['ghi'] == 0, o                                        # aucun sol sous 0 m : le sol à -300 m vaut 0 m, ni trou ni valeur négative
        assert o['ulo'] == 0 and min(o['ticks']) >= 0, o                                                   # le bas de l'échelle est 0 : plus bas des 500 m sous le plus bas, jamais sous 0
        assert all('≥' not in x for x in o['rows']), o
    assert r['errs'] == []
