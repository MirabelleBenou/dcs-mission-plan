"""Le Profil du sol du Route Planner lit toujours en ASL (MP-V2.1.0+41), joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau : le choix ASL / AGL du +40 est retiré,
le bas du graphique à petite marge reste. Mêmes scène et banc que le test du +40 retiré (colline de 300 à 1 600 m ; points 1 100, 1 900 et 500 m MER ; SA-6)."""
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import (Bench, SHELL, png, rgb, NBSP, browser, display, needs_pw, open_rp, setup, sym, tile_ll, TX, TY)  # noqa: E402,F401
from test_rp_profil import pt, route, tick  # noqa: E402
from banc_attente import attendre, attendre_profil, attendre_profil_repos, attendre_rp, attendre_shell  # noqa: E402

FIN = ' '


def colline(x, y):
    return min(1600, 300 + 1400 * math.exp(-((x - 144) / 26.0) ** 2) + 300 * math.exp(-((x - 60) / 25.0) ** 2))


def scene_pts():
    return [pt('IP', 60 / 256, .5, 1100, 'MSL'), pt('CRETE', 144 / 256, .5, 1900, 'MSL'), pt('CIBLE', 250 / 256, .5, 500, 'MSL')]


def ouvre(browser, lang='fr', w=1280, h=800):
    pg, fr = open_rp(browser, w, h, lang)
    pg.bench.elev = png(256, 256, lambda x, y: rgb(colline(x, y)))
    tick(fr, pg)
    route(fr, scene_pts(), [sym(0, 'sa-6', name='SA-6', kind='sam')])
    attendre_profil_repos(fr, zones=True)
    return pg, fr


@needs_pw
def test_no_choice_in_the_header_and_the_scale_reads_in_asl(browser):
    pg, fr = ouvre(browser)
    assert fr.evaluate("document.querySelectorAll('.prof-ref').length") == 0 and fr.evaluate("document.querySelectorAll('#rp-prof .prof-h button').length") == 1
    assert fr.evaluate("S.units") == {'distance': 'km', 'altitude': 'm'} and fr.evaluate("'agl' in __RP.prof.view") is False
    e = fr.evaluate("""() => { const v = __RP.prof.view, svg = document.querySelector('#rp-prof svg.prof-svg');
      return { ulo: v.ulo, uhi: v.uhi, labels: Array.from(svg.querySelectorAll('text.prof-ax')).filter(t => !t.classList.contains('prof-un') && t.getAttribute('text-anchor') === 'end').map(t => t.textContent),
               sv: Array.from(svg.querySelectorAll('text.prof-sv')).map(t => t.textContent), chip: document.querySelector('.prof-slv').textContent, chipCls: document.querySelector('.prof-slv').className,
               chipH: document.querySelector('.prof-slv').getBoundingClientRect().height }; }""")
    assert e['ulo'] == pytest.approx(236, abs=1e-3), e                                  # sol 300, sécurité 1 900 : 300 - max(20, 1 600 * 0,04)
    ticks = [int(re.sub(r'[^0-9-]', '', x)) for x in e['labels']]
    step = ticks[1] - ticks[0]
    assert ticks[0] % step == 0 and ticks[0] >= e['ulo'] and ticks[0] - step < e['ulo'] and ticks[-1] <= e['uhi'] and ticks[-1] + step > e['uhi'], (ticks, e)
    assert [re.sub(r'\D', '', x) for x in e['sv']] == ['1900', '1900'], e['sv']        # la sécurité des deux branches : 1 900 m ASL
    assert re.sub(r'\D', '', e['chip']) == str(round(e['uhi'])) and e['chip'].endswith(' m') and e['chipCls'] == 'prof-slv' and e['chipH'] == 16, e
    r = fr.evaluate("""() => { const P = __RP.prof, b = document.querySelector('.prof-svg').getBoundingClientRect(), v = P.view; return [b.x + v.ml + 0.53 * v.pw, b.y + 90]; }""")
    pg.mouse.move(r[0], r[1])
    attendre(fr, "!document.querySelector('.prof-bub').hidden && __RP.prof.cur !== null", 'le curseur du profil posé', lu="[document.querySelector('.prof-bub').hidden, __RP.prof.cur]")
    bub = re.sub(r'[\u202f\u00a0]', '', fr.evaluate("document.querySelector('.prof-bub').textContent"))
    assert re.fullmatch(r'\d,\d km · sol \d+ m · vu dès \d+ m \(SA-6\)', bub), bub
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_kept_prof_ref_from_the_previous_build_is_dropped_without_error(browser):
    pg, fr = ouvre(browser)
    store = fr.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    pg.context.close()
    o = json.loads(store['route_state_v1'])
    o['units']['profRef'] = 'agl'
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
    ctx.add_init_script("try{localStorage.setItem('lang_v1','fr')}catch(e){}")
    ctx.add_init_script("try { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } } catch (e) {}" % json.dumps(dict(store, route_state_v1=json.dumps(o))))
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
    fr = attendre_rp(pg)
    attendre_profil(fr)
    assert fr.evaluate("S.units") == {'distance': 'km', 'altitude': 'm'} and fr.evaluate("document.querySelectorAll('.prof-ref').length") == 0
    assert fr.evaluate("(() => { const o = JSON.parse(localStorage.getItem('route_state_v1')); o.units.profRef = 'agl'; return JSON.stringify(parseRoute(o).route.units); })()") == '{"distance":"km","altitude":"m"}'
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_home_foot_reads_the_build_number(browser):
    version = (ROOT / 'version_block.py').read_text(encoding='utf-8')
    suite = re.search(r'^SUITE_VERSION = [\'"]([^\'"]+)[\'"]', version, re.M).group(1)
    build = re.search(r'^DEV_BUILD = (\d+)$', version, re.M).group(1)
    pg, fr = open_rp(browser)
    attendre(pg, "!!document.getElementById('foot-version') && document.getElementById('foot-version').textContent.length > 0", "le pied de l'accueil écrit", lu="document.getElementById('foot-version') && document.getElementById('foot-version').textContent")
    assert pg.evaluate("document.getElementById('foot-version').textContent") == 'MP-V%s+%s' % (suite, build) and int(build) >= 41
    pg.context.close()


def test_the_choice_is_gone_from_the_built_files_and_the_texts_are_those_of_before():
    rpd = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
    for k in ('profRef', 'prof.agl', 'prof.flight', 'profFlightAt', 'profAglText', 'prof-ref', 'prof.asl.tip', 'PROF_SL_VAL2'):
        assert k not in rpd, k
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    assert 'ASL</strong> et <strong>AGL' not in fm and 'ASL</strong> and <strong>AGL' not in fm
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert 'ASL and AGL' not in log
