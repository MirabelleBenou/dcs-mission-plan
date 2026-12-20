"""Les bandeaux des vitesses en tête de l'onglet Route et de la Navigation, Décollage et RTB posés d'office sur le premier et le dernier point (Route Planner).
Sans navigateur (node, sur le bloc extrait de route_timing_block.build_block()) : rtmTlEnds.
Au navigateur (un seul lancement, deux fenêtres : 1 280 × 860 en français, 390 × 844 au doigt en anglais) : #pts-bans et ses bandeaux, #nav-red et #nav-amb en tête de la Navigation,
les étiquettes .pt-role et .tl-role, l'écriture qui retire un libellé du premier et du dernier point. Les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from test_route_heures import browser, nav_open, needs_node, needs_pw, node, open_rp, shell, tm_lock, tm_type  # noqa: E402,F401
from test_route_heures import route_open  # noqa: E402

STORED = "() => JSON.parse(localStorage.getItem('route_state_v1')).points"


# ---------------------------------------------------------------------------------------------------- le bloc, sans navigateur
@needs_node
def test_tl_ends_removes_the_label_of_the_first_and_last_points_only():
    r = node("""const p = [{ tl: 'A' }, { tl: 'B' }, {}, { tl: 'C' }];
      const a = rtmTlEnds(p), after = p.map(q => q.tl === undefined ? null : q.tl), b = rtmTlEnds(p);
      const one = [{ tl: 'X' }], c = rtmTlEnds(one), oneAfter = one[0].tl === undefined;
      out({ a, after, b, c, oneAfter, empty: rtmTlEnds([]) });""")
    assert r['a'] is True and r['after'] == [None, 'B', None, None] and r['b'] is False
    assert r['c'] is True and r['oneAfter'] is True and r['empty'] is False


# ---------------------------------------------------------------------------------------------------- le navigateur
@needs_pw
def test_banners_head_the_route_tab_and_the_navigation_and_take_off_and_rtb_are_set(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    # 2. un tronçon orange : le bandeau de l'onglet Route, sa place, son texte, son « Appliquer »
    tm_type(fr, pg, 0, '09:25'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '09:54'); tm_lock(fr, 4)
    attendre(fr, "!!document.querySelector('#nav-amb .amb-t') && !!document.querySelector('#pts-bans .ui-bandeau.amb .amb-t')", 'un bandeau orange au tableau et à l\'onglet Route')
    place = fr.evaluate("""() => { const b = document.getElementById('pts-bans'); return [b.previousElementSibling.classList.contains('gs-def-row'), b.nextElementSibling.matches('.pt-head.pts'), b.getAttribute('role'), b.className]; }""")
    assert place == [True, True, 'status', 'pts-bans']
    assert fr.evaluate("() => document.querySelector('#pts-bans .ui-bandeau.amb .amb-t').textContent") == fr.evaluate("() => document.querySelector('#nav-amb .amb-t').textContent")
    assert fr.evaluate("() => document.querySelector('#pts-bans .ui-bandeau.amb [data-apply]').dataset.apply === document.querySelector('#nav-amb [data-apply]').dataset.apply") is True
    route_open(fr)
    fr.locator('#pts-bans [data-apply]').first.click()
    attendre(fr, "document.getElementById('pts-bans').children.length === 0 && document.getElementById('nav-amb').children.length === 0", 'les bandeaux orange vides après Appliquer')
    assert fr.evaluate("() => { const b = document.getElementById('pts-bans'); return [b.innerHTML, getComputedStyle(b).display]; }") == ['', 'none']
    assert any(p.get('gs') for p in fr.evaluate("() => JSON.parse(localStorage.getItem('route_state_v1')).points"))
    # 3. un tronçon rouge : 09:30 verrouillé au point 4
    fr.evaluate("() => { S.points.forEach(p => { delete p.gs; delete p.gsLock; delete p.gsAuto; delete p.t; delete p.tLock; }); afterEdit(true); }")
    tm_type(fr, pg, 0, '09:25'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '09:30'); tm_lock(fr, 4)
    attendre(fr, "!!document.querySelector('#pts-bans .nav-red') && !document.getElementById('nav-red').hidden", 'un bandeau rouge')
    assert fr.evaluate("() => document.querySelector('#pts-bans .nav-red').textContent") == fr.evaluate("() => document.getElementById('nav-red').textContent")
    assert fr.evaluate("() => document.querySelector('#pts-bans .nav-red').classList.contains('ui-bandeau') && document.querySelector('#pts-bans .nav-red').classList.contains('err') && !document.querySelector('#pts-bans .nav-red').id") is True
    # 4. en tête de la Navigation, avant les réglages, hors de la feuille
    pos = fr.evaluate("""() => { const b = document.querySelector('.ed-section[data-section="nav"] > .ed-body'), k = [...b.children];
      return [b.children[0].id, b.children[1].id, k.indexOf(document.getElementById('nav-amb')) < k.indexOf(b.querySelector('.nav-set')), !!document.getElementById('nav-red').closest('.sheet'), document.getElementById('nav-red').parentElement === b]; }""")
    assert pos == ['nav-red', 'nav-amb', True, False, True]
    # 5. Décollage et RTB posés d'office
    nav_open(fr); route_open(fr)
    n = fr.evaluate("() => S.points.length")
    roles = fr.evaluate("() => [...document.querySelectorAll('#pts .pt-tm')].map(r => [r.dataset.i, [...r.querySelectorAll('.pt-role')].map(e => [e.textContent, e.title]), r.querySelectorAll('input.pt-tl').length])")
    tip_to = fr.evaluate("() => t('tip.tl.to')"); tip_rtb = fr.evaluate("() => t('tip.tl.rtb')")
    assert roles[0] == ['0', [['Décollage', tip_to]], 0] and roles[-1] == [str(n - 1), [['RTB', tip_rtb]], 0]
    assert all(r[1] == [] and r[2] == 1 for r in roles[1:-1])
    nav_open(fr)
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-body .tl-chip.tl-role')].map(e => e.textContent)") == ['Décollage', 'RTB']
    # 6. l'écriture retire le libellé du premier et du dernier point ; un point qui devient le dernier perd le sien
    fr.evaluate("() => { S.points[0].tl = 'IP'; S.points[S.points.length - 1].tl = 'X'; afterEdit(true); }")
    attendre(fr, "JSON.parse(localStorage.getItem('route_state_v1')).points.every(p => p.tl === undefined)", 'aucun libellé aux deux bouts')
    assert fr.evaluate(STORED)[0].get('tl') is None and fr.evaluate(STORED)[-1].get('tl') is None
    fr.evaluate("() => { S.points[4].tl = 'TGT'; afterEdit(true); }")
    attendre(fr, "JSON.parse(localStorage.getItem('route_state_v1')).points[4].tl === 'TGT'", 'TGT au point 4')
    fr.evaluate("() => { S.points.splice(5, 1); afterEdit(true); }")
    attendre(fr, "S.points.length === 5 && S.points[4].tl === undefined && JSON.parse(localStorage.getItem('route_state_v1')).points[4].tl === undefined", 'le point 4 devenu le dernier perd TGT')
    route_open(fr)
    assert fr.evaluate("() => document.querySelector('#pts .pt-tm[data-i=\"4\"] .pt-role').textContent") == 'RTB'
    assert pg.errs == []


@needs_pw
def test_banners_and_take_off_fit_a_narrow_touch_screen_in_english(browser):
    pg = shell(browser, 390, 844, touch=True, lang='en')
    fr = open_rp(pg)
    route_open(fr)
    tm_type(fr, pg, 0, '09:25'); tm_lock(fr, 0)
    tm_type(fr, pg, 4, '09:54'); tm_lock(fr, 4)
    route_open(fr)
    attendre(fr, "!!document.querySelector('#pts-bans .ui-bandeau')", 'un bandeau dans l\'onglet Route')
    r = fr.evaluate("""() => { const b = document.getElementById('pts-bans'), g = document.querySelector('.gs-def-row'), rb = b.getBoundingClientRect(), rg = g.getBoundingClientRect();
      return [rb.height > 0, rb.top >= rg.bottom - 1, document.querySelector('#pts .pt-tm[data-i="0"] .pt-role').textContent,
        [...document.querySelectorAll('#pts .pt-tm')].map(e => [e.scrollWidth, e.clientWidth, e.closest('.pt-blk').clientWidth]),
        [...document.querySelectorAll('#pts .pt-role')].map(e => [e.scrollWidth, e.clientWidth])]; }""")
    assert r[0] is True and r[1] is True and r[2] == 'Take-off'
    assert all(sw <= cw and cw <= bw for sw, cw, bw in r[3]), r[3]
    assert pg.errs == []
