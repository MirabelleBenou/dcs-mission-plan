"""L'heure et son libellé sous chaque point de la Route, la vitesse par défaut en tête, les valeurs déduites marquées (Route Planner, Datacard Generator).
Sans navigateur (node, sur le bloc extrait de route_timing_block.build_block()) : la lecture, la pose et l'unicité du libellé d'un point (rtmRead, rtmSetTl, rtmTlTag, rtmTlFromTag), le message regroupé des branches en erreur (rtmGapList).
Au navigateur (un seul lancement, deux fenêtres au plus ; le shell construit, chromium, aucun réseau) : au Route Planner la vitesse par défaut en tête, les trois classes des champs VIT., la ligne d'heure sous chaque point
(champ, cadenas, libellé et ses suggestions), l'étiquette de la Navigation, le temps de la carte, le toucher d'un temps de la Navigation, le bandeau regroupé ; au Datacard Generator la ligne d'Horaires qui suit le point libellé,
le choix d'un point qui libelle, le champ vide d'un point sans heure. Les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from test_route_heures import (  # noqa: E402,F401
    browser, dg_label, dg_pick, dg_show, eq_points, nav_open, needs_node, needs_pw, node, open_dg, open_rp, shell, tm_lock, tm_type)

STORED = "() => JSON.parse(localStorage.getItem('route_state_v1')).points.map(p => [p.t || null, p.tLock === true, p.tl || null])"
TL_OPTS = {'t': lambda k, v=None: k}


# ---------------------------------------------------------------------------------------------------- le bloc, sans navigateur
@needs_node
def test_a_label_is_read_with_or_without_a_time_and_a_bad_one_is_dropped():
    r = node("""const rd = s => { const d = {}; rtmRead(s, d); return d; };
      out([rd({ tl: 'TOT' }), rd({ tl: '' }), rd({ tl: '   ' }), rd({ tl: 'abcdefghijkl' }), rd({ tl: 'abcdefghijklm' }), rd({ tl: 5 }), rd({ tl: null }), rd({ tl: '  IP ' }),
        rd({ t: '10:00:00', tLock: true, tl: 'PUSH' }), rd({ t: 'xx', tl: 'IP' }), rd({ tl: '\\u{1F600}'.repeat(12) }), rd({ tl: '\\u{1F600}'.repeat(13) }), rd(null)]);""")
    assert r == [{'tl': 'TOT'}, {}, {}, {'tl': 'abcdefghijkl'}, {}, {}, {}, {'tl': 'IP'}, {'t': '10:00:00', 'tLock': True, 'tl': 'PUSH'}, {'tl': 'IP'}, {'tl': '\U0001F600' * 12}, {}, {}]


@needs_node
def test_a_label_is_set_unique_in_the_route_and_a_tgt_time_reads_tot():
    r = node("""const p = [{ lat: 0, lon: 0 }, { lat: 0, lon: 1, tl: 'tot' }, { lat: 0, lon: 2 }, { lat: 0, lon: 3 }];
      const a = rtmSetTl(p, 3, ' TOT ');                                                    /* « TOT » sur le point 3 : « tot » du point 1 part */
      const afterA = p.map(q => q.tl === undefined ? null : q.tl);
      const b = rtmSetTl(p, 3, '');                                                        /* vide : retiré */
      const afterB = p.map(q => q.tl === undefined ? null : q.tl);
      const c = rtmSetTl(p, 3, 'x'.repeat(13));                                            /* invalide : retiré, rien à retirer */
      p[1].tl = 'TOT'; p[2].tl = 'ip';
      const d = rtmSetTl(p, 0, 'TGT');                                                     /* TGT retire TOT d'un autre point */
      const afterD = p.map(q => q.tl === undefined ? null : q.tl);
      const e = rtmSetTl(p, 2, 'IP');                                                      /* même libellé, autre casse, sur le même point : une écriture */
      const f = rtmSetTl(p, 2, 'IP');                                                      /* inchangé */
      out({ a, afterA, b, afterB, c, d, afterD, e, afterE: p.map(q => q.tl === undefined ? null : q.tl), f,
        tags: [rtmTlTag('tgt'), rtmTlTag(' TGT '), rtmTlTag('IP'), rtmTlTag(' push '), rtmTlTag('TOT')], keys: [rtmTlTagKey('TGT'), rtmTlTagKey('TOT'), rtmTlTagKey('tot'), rtmTlTagKey('IP')],
        from: [rtmTlFromTag(' tot '), rtmTlFromTag('TOT'), rtmTlFromTag('IP'), rtmTlFromTag(' push '), rtmTlFromTag('TGT')], rtmTlMax: RTM_TL_MAX, bad: rtmSetTl([{}], 4, 'x') });""")
    assert r['a'] is True and r['afterA'] == [None, None, None, 'TOT']
    assert r['b'] is True and r['afterB'] == [None] * 4 and r['c'] is False
    assert r['d'] is True and r['afterD'] == ['TGT', None, 'ip', None]
    assert r['e'] is True and r['afterE'] == ['TGT', None, 'IP', None] and r['f'] is False
    assert r['tags'] == ['TOT', 'TOT', 'IP', 'push', 'TOT'] and r['keys'] == ['tot', 'tot', 'tot', 'ip']
    assert r['from'] == ['TGT', 'TGT', 'IP', 'push', 'TGT'] and r['rtmTlMax'] == 12 and r['bad'] is False


@needs_node
def test_branches_in_error_give_their_own_message_or_one_grouped_message():
    prog = """const o = { t: (k, v) => ({ 't.red.gap': 'Leg {a} → {b} has no speed.', 't.red.gaps': '{n} legs without a speed.' }[k]).replace(/\\{(\\w+)\\}/g, (m, x) => v[x]), fr: false, name: k => 'P' + k, speedText: v => String(v), margin: 15 };
      const go = p => { const T = rtmCompute(p, 0, 15); return rtmGapList(p, T, o).map(m => [m.text, m.n]); };
      const one = [{ lat: 0, lon: 0, t: '09:00:00' }, { lat: 0, lon: 1, t: '09:10:00', tLock: true }, { lat: 0, lon: 2 }];
      const three = [{ lat: 0, lon: 0 }, { lat: 0, lon: 1 }, { lat: 0, lon: 2 }, { lat: 0, lon: 3 }];
      const none = [{ lat: 0, lon: 0, t: '09:00:00' }, { lat: 0, lon: 1 }];
      out({ one: go(one), three: go(three), two: go(three.slice(0, 3)), none: rtmGapList(none, rtmCompute(none, 220, 15), o) });"""
    r = node(prog)
    assert r['one'] == [['Leg P1 → P2 has no speed.', '']]
    assert r['three'] == [['3 legs without a speed.', '']] and r['two'] == [['2 legs without a speed.', '']]
    assert r['none'] == []


# ---------------------------------------------------------------------------------------------------- le navigateur
GSF = "() => [...document.querySelectorAll('#pts .pt-row.pts')].slice(1).map(r => { const e = r.querySelector('input[data-k=\"gs\"]'); return [e.value, ['gs-dflt', 'gs-own', 'gs-auto', 'gs-err'].filter(c => e.classList.contains(c)), e.placeholder]; })"


def keep3(fr):
    """une route de trois points (les trois premiers de l'exemple), toute vitesse, heure et libellé retirés"""
    fr.evaluate("() => { S.points.splice(3); S.points.forEach(p => { delete p.gs; delete p.gsLock; delete p.gsAuto; delete p.t; delete p.tLock; delete p.tl; }); afterEdit(true); }")
    attendre(fr, 'S.points.length === 3', 'une route de trois points')


def keep4(fr):
    """une route de quatre points (les quatre premiers de l'exemple) : les points 1 et 2 sont du milieu, ils peuvent porter un libellé ; le premier et le dernier ont Décollage et RTB posés d'office"""
    fr.evaluate("() => { S.points.splice(4); S.points.forEach(p => { delete p.gs; delete p.gsLock; delete p.gsAuto; delete p.t; delete p.tLock; delete p.tl; }); afterEdit(true); }")
    attendre(fr, 'S.points.length === 4', 'une route de quatre points')


def pt_time(fr, pg, i, text):
    """taper une heure dans la ligne d'heure du point i (onglet Route) et la valider par Entrée"""
    f = fr.locator('#pts input.pt-t[data-tmi="%d"]' % i)
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text) if text else pg.keyboard.press('Backspace')
    pg.keyboard.press('Enter')
    attendre(fr, 'PTT.i === -1', 'la saisie validée')


def pt_label(fr, pg, i, text, how='Enter'):
    """taper le libellé du point i et le valider (Entrée, ou Tab : la sortie du champ)"""
    f = fr.locator('#pts input.pt-tl[data-tli="%d"]' % i)
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text) if text else pg.keyboard.press('Backspace')
    pg.keyboard.press(how)


@needs_pw
def test_route_planner_default_speed_heads_the_points_and_the_speed_fields_are_dflt_own_auto_or_err(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    keep3(fr)
    # la vitesse par défaut : dans l'onglet Route, au-dessus de l'en-tête du tableau, avec son libellé et son unité
    pos = fr.evaluate("""() => { const g = document.getElementById('gs-def'), h = document.querySelector('.pt-head.pts'), sec = g.closest('.ed-section');
      return [sec.dataset.section, !!(g.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING), document.querySelector('label[for="gs-def"]').textContent, document.getElementById('gs-unit').textContent,
              !!document.querySelector('.nav-set #gs-def'), !!document.getElementById('mg-def').closest('.nav-set'), typeof I18N.fr['f.gs'], g.value]; }""")
    assert pos[:6] == ['route', True, 'Vitesse par défaut', 'km/h', False, True] and pos[6] == 'undefined'
    dflt = pos[7]
    assert dflt != ''
    g = fr.evaluate(GSF)
    assert g == [[dflt, ['gs-dflt'], ''], [dflt, ['gs-dflt'], '']]                      # elles suivent la vitesse par défaut : sa valeur, plus d'exemple
    assert fr.evaluate("() => JSON.parse(localStorage.getItem('route_state_v1')).points.map(p => p.gs === undefined)") == [True, True, True]       # rien ne s'écrit
    # y taper une valeur : une saisie, même égale à la vitesse par défaut
    f = fr.locator('#pts .pt-row.pts').nth(1).locator('input[data-k="gs"]')
    f.fill('180')
    attendre(fr, 'S.points[1].gs === 180', 'une saisie à 180')
    assert fr.evaluate(GSF)[0][:2] == ['180', ['gs-own']] and fr.evaluate("() => getComputedStyle(document.querySelector('#pts .gs-own')).fontWeight") == '700'
    f.fill(dflt)
    attendre(fr, 'S.points[1].gs === arg', 'la valeur par défaut tapée est une saisie', arg=int(dflt))
    assert fr.evaluate(GSF)[0][1] == ['gs-own']
    f.fill('')                                                                         # vider rend la vitesse par défaut
    attendre(fr, 'S.points[1].gs === undefined', 'la saisie retirée')
    f.press('Tab')
    assert fr.evaluate(GSF)[0][:2] == [dflt, ['gs-dflt']]
    # quitter un champ gs-dflt sans l'avoir changé n'écrit rien
    f2 = fr.locator('#pts .pt-row.pts').nth(2).locator('input[data-k="gs"]')
    f2.click(); f2.press('Tab')
    assert fr.evaluate("() => S.points.map(p => p.gs === undefined)") == [True, True, True]
    # la vitesse par défaut vide : deux heures donnent la vitesse de la branche du milieu, en italique ambre
    fr.locator('#gs-def').fill('')
    attendre(fr, 'S.groundSpeed === 0', 'la vitesse par défaut vide')
    assert fr.evaluate(GSF)[0] == ['', ['gs-err'], '\u2014']                            # sans heure : une branche en erreur, son exemple « — »
    nav_open(fr)
    pt_time(fr, pg, 0, '09:00')
    tm_lock(fr, 0)
    pt_time(fr, pg, 2, '09:30')
    attendre(fr, "S.points[1].gsAuto === true", 'la vitesse déduite de la branche du milieu')
    g = fr.evaluate(GSF)
    assert g[0][1] == ['gs-auto'] and g[1][1] == ['gs-auto'] and g[0][0] == str(fr.evaluate('() => S.points[1].gs'))
    css = fr.evaluate("""() => { const e = document.querySelector('#pts input.gs-auto'), c = getComputedStyle(e); return [c.fontStyle, c.color, getComputedStyle(document.querySelector('.tm-t.amb') || document.body).color]; }""")
    assert css[0] == 'italic' and css[1] == 'rgb(224, 122, 18)'                          # var(--mp-sig-orange)
    # retirer l'heure du point 2 : les deux branches repassent en erreur, contour et texte rouges, le fond du champ ne change pas
    pt_time(fr, pg, 2, '')
    attendre(fr, "!!document.querySelector('#pts input.gs-err')", 'une branche en erreur')
    e = fr.evaluate("""() => { const x = document.querySelector('#pts input.gs-err'), n = document.querySelector('#pts input[data-k="alt"]'), c = getComputedStyle(x);
      return [c.backgroundColor === getComputedStyle(n).backgroundColor, c.color, c.borderTopColor, x.placeholder, x.value]; }""")
    assert e == [True, 'rgb(192, 57, 43)', 'rgb(192, 57, 43)', '\u2014', '']
    assert pg.errs == []


@needs_pw
def test_route_planner_each_point_has_a_time_line_a_padlock_and_a_label_block_and_navigation_touch_leads_there(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    keep4(fr)
    # un bloc par point : la rangée et la ligne d'heure, la sélection couvre le bloc
    blk = fr.evaluate("""() => [...document.querySelectorAll('#pts > .pt-blk')].map(b => [b.dataset.i, [...b.children].map(c => c.className.split(' ')[0]).join(','), b.querySelectorAll('.pt-tm input.pt-t, .pt-tm button.tm-lock, .pt-tm input.pt-tl').length]);""")
    assert blk == [['0', 'pt-head,pt-row,pt-pos,pt-tm', 2], ['1', 'pt-head,pt-row,pt-pos,pt-tm', 3], ['2', 'pt-head,pt-row,pt-pos,pt-tm', 3], ['3', 'pt-head,pt-row,pt-pos,pt-tm', 2]]       # le premier et le dernier n'ont pas de champ de libellé (.pt-role)
    fr.evaluate("() => document.querySelector('#pts .pt-blk[data-i=\"1\"] .pt-num').click()")
    attendre(fr, "document.querySelector('#pts .pt-blk[data-i=\"1\"]').classList.contains('sel') && document.querySelector('#pts .pt-row[data-i=\"1\"]').classList.contains('sel') && document.querySelectorAll('#pts .pt-blk.sel').length === 1", 'le bloc 1 sélectionné')
    f = fr.evaluate("""() => { const t = document.querySelector('#pts .pt-tm input.pt-t'), l = document.querySelector('#pts .pt-tm input.pt-tl'), k = document.querySelector('#pts .pt-tm .tm-lock');
      return [t.getAttribute('aria-label'), t.placeholder, k.disabled, l.getAttribute('maxlength'), l.getAttribute('list'), l.placeholder, l.title, l.type]; }""")
    assert f[0].startswith('Heure de ') and f[1] == 'hh:mm:ss' and f[2] is True and f[3:] == ['12', 'tl-sugg', 'facultatif', 'Le rôle du point (IP, TGT…)\u202f; l’heure d’un TGT se lit TOT, et le Datacard Generator la reprend dans ses Horaires.', 'text']
    assert fr.evaluate("() => [...document.querySelectorAll('#tl-sugg option')].map(o => o.value)") == ['IP', 'TGT']
    nav_open(fr)
    # une heure dans le point 0 (Entrée) : route_state_v1 la porte, le champ est en gras ; le cadenas du point 2
    pt_time(fr, pg, 0, '09:00')
    attendre(fr, "S.points[0].t === '09:00:00'", 'le point 0 porte 09:00:00')
    assert fr.evaluate(STORED)[0] == ['09:00:00', False, None]
    assert fr.evaluate("() => { const e = document.querySelector('#pts input.pt-t[data-tmi=\"0\"]'); return [e.classList.contains('typed'), getComputedStyle(e).fontWeight, e.value, document.querySelector('#pts input.pt-t[data-tmi=\"2\"]').classList.contains('typed')]; }") == [True, '700', '09:00:00', False]
    assert fr.evaluate("() => [...document.querySelectorAll('#pts .tm-lock')].map(b => b.disabled)") == [False] * 4
    fr.locator('#pts .tm-lock[data-tl="2"]').click()
    attendre(fr, 'S.points[2].tLock === true', 'le point 2 verrouillé')
    assert fr.evaluate(STORED)[2][1] is True and fr.evaluate("() => document.querySelector('#pts input.pt-t[data-tmi=\"2\"]').classList.contains('typed')") is True
    # Échap rend l'heure affichée sans rien écrire ; une saisie illisible ne s'écrit pas ; l'écriture n'a lieu qu'à la validation
    g = fr.locator('#pts input.pt-t[data-tmi="0"]')
    g.click(); pg.keyboard.press('Control+A'); pg.keyboard.type('11:11:11')
    assert fr.evaluate("() => S.points[0].t") == '09:00:00'                              # jamais à la frappe
    pg.keyboard.press('Escape')
    assert g.input_value() == '09:00:00' and fr.evaluate("() => S.points[0].t") == '09:00:00'
    g.click(); pg.keyboard.press('Control+A'); pg.keyboard.type('25:99'); pg.keyboard.press('Enter')
    assert g.input_value() == '09:00:00' and fr.evaluate("() => S.points[0].t") == '09:00:00'
    # la Navigation : l'étiquette du libellé (TGT : « TOT »), puis le toucher de son temps ramène au champ du point
    pt_label(fr, pg, 2, 'TGT')
    attendre(fr, "S.points[2].tl === 'TGT'", 'le point 2 porte TGT')
    assert fr.evaluate(STORED)[2][2] == 'TGT'
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-body .tl-chip')].map(e => e.textContent)") == ['Décollage', 'TOT', 'RTB']       # le premier et le dernier point : étiquettes posées d'office
    assert fr.evaluate("() => { const e = document.querySelector('#nav-body .tl-chip:not(.tl-role)'), c = getComputedStyle(e); return [c.color === getComputedStyle(e.parentElement).color, c.fontWeight, c.borderTopColor === c.color]; }") == [True, '700', True]       # lisible sur le fond du tableau : la couleur de sa cellule, en gras
    assert fr.evaluate("() => document.querySelector('#nav-body .tl-chip:not(.tl-role)').nextElementSibling.classList.contains('tm-t')") is True
    assert fr.evaluate("() => document.querySelector('#nav-body .tm-in')") is None
    assert fr.evaluate("() => document.querySelectorAll('.wp-time')[2].textContent.trim()").startswith('TOT 09:')
    nav_open(fr)
    fr.locator('#nav-body [data-tm="1"]').click()
    attendre(fr, "document.body.dataset.activeTab !== 'nav' && document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === '1'", 'le champ du point 1 a le focus', lu='[document.body.dataset.activeTab, document.activeElement.className]')
    assert fr.evaluate("() => document.querySelector('#panel > .ed-section[data-section=\"route\"]').dataset.open") == 'true'
    assert pg.errs == []


@needs_pw
def test_route_planner_a_label_is_typed_and_unique_and_the_map_and_navigation_show_it(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    keep4(fr)
    nav_open(fr)
    pt_label(fr, pg, 2, 'TGT')                                                         # Entrée
    attendre(fr, "S.points[2].tl === 'TGT'", 'TGT au point 2')
    assert fr.evaluate(STORED) == [[None, False, None], [None, False, None], [None, False, 'TGT'], [None, False, None]]
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-body .tl-chip:not(.tl-role)')].map(e => e.textContent)") == ['TOT']
    wt = fr.evaluate("() => [...document.querySelectorAll('.wp-time')].map(e => e.textContent.trim())")
    assert wt[2].startswith('TOT ') and not wt[0].startswith(('TOT', 'IP')) and not wt[1].startswith(('TOT', 'IP'))       # sans heures : « TOT » devant le temps écoulé
    pt_time(fr, pg, 0, '09:00')
    attendre(fr, "S.points[0].t === '09:00:00'", 'une heure au point 0')
    assert fr.evaluate("() => document.querySelectorAll('.wp-time')[2].textContent.trim()").startswith('TOT 09:')
    # un libellé sans heure : permis ; la sortie du champ (Tab) le valide
    pt_label(fr, pg, 1, 'PUSH', how='Tab')
    attendre(fr, "S.points[1].tl === 'PUSH'", 'PUSH au point 1')
    assert fr.evaluate(STORED)[1][2] == 'PUSH' and fr.evaluate(STORED)[2][2] == 'TGT'
    assert fr.evaluate("() => [...document.querySelectorAll('#nav-body .tl-chip:not(.tl-role)')].map(e => e.textContent)") == ['PUSH', 'TOT']
    # « tot » au point 1 : le point 1 le porte, le point 2 n'en a plus ; le champ du point 2 se vide
    pt_label(fr, pg, 1, 'tot')
    attendre(fr, "S.points[1].tl === 'tot' && S.points[2].tl === undefined", 'tot au point 1, plus rien au point 2')
    assert fr.evaluate("() => [...document.querySelectorAll('#pts input.pt-tl')].map(e => e.value)") == ['tot', '']       # les points 1 et 2 : le premier et le dernier n'ont pas de champ
    assert fr.evaluate("() => document.querySelectorAll('.wp-time')[1].textContent.trim()").startswith('tot ')        # un libellé autre que TGT se lit tel qu'il est tapé
    # Échap rend le libellé du point sans rien écrire ; vider le retire ; 12 caractères au plus
    f = fr.locator('#pts input.pt-tl[data-tli="1"]')
    f.click(); pg.keyboard.press('Control+A'); pg.keyboard.type('ABC'); pg.keyboard.press('Escape')
    assert f.input_value() == 'tot' and fr.evaluate("() => S.points[1].tl") == 'tot'
    f.press('Control+A'); f.press_sequentially('ABCDEFGHIJKLMNOP')
    assert f.input_value() == 'ABCDEFGHIJKL'
    pg.keyboard.press('Escape')
    pt_label(fr, pg, 1, '')
    attendre(fr, "S.points[1].tl === undefined", 'libellé retiré')
    assert fr.evaluate(STORED)[1][2] is None and fr.evaluate("() => document.querySelectorAll('#nav-body .tl-chip:not(.tl-role)').length") == 0
    assert pg.errs == []


@needs_pw
def test_route_planner_several_legs_in_error_share_one_line_and_the_error_is_outline_only(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    fr.locator('#gs-def').fill('')
    attendre(fr, 'S.groundSpeed === 0', 'la vitesse par défaut vide')
    fr.evaluate("() => { S.points.forEach(p => { delete p.gs; delete p.gsLock; delete p.gsAuto; delete p.t; delete p.tLock; }); afterEdit(true); }")
    nav_open(fr)
    pt_time(fr, pg, 0, '09:00')                                                        # une heure : toutes les branches après elle sont en erreur
    attendre(fr, "timing().h.gap === true", 'des branches en erreur')
    n = fr.evaluate("() => timing().h.err.filter(Boolean).length")
    assert n >= 2
    lines = fr.evaluate("() => [...document.querySelectorAll('#nav-red > div')].map(e => e.textContent)")
    assert lines == ['%d branches sans vitesse ont un point sans heure. Saisissez une vitesse ou une heure.' % n]
    # la ligne de branche de la Navigation : « — » en rouge ; la boîte complète : rouge, sans fond
    assert fr.evaluate("() => document.querySelectorAll('#nav-body tr.leg .v-err').length") == n
    fr.evaluate("() => { S.legBoxes = 'full'; persistState(); drawDecor(); }")
    attendre(fr, "document.querySelectorAll('.lb-r.lb-err').length > 0", 'une ligne de vitesse rouge dans les boîtes')
    assert fr.evaluate("() => getComputedStyle(document.querySelector('.lb-r.lb-err')).backgroundColor") == 'rgba(0, 0, 0, 0)'
    # une seule branche en erreur : son message
    fr.evaluate("() => { S.points.splice(2); afterEdit(true); }")
    attendre(fr, "timing().h.err.filter(Boolean).length === 1", 'une seule branche en erreur')
    assert fr.evaluate("() => document.querySelectorAll('#nav-red > div').length") == 1 and 'sans vitesse' in fr.evaluate("() => document.querySelector('#nav-red').textContent")
    assert fr.evaluate("() => document.querySelector('#nav-red').textContent.startsWith('Branche ')") is True
    assert pg.errs == []


@needs_pw
def test_datacard_a_times_line_follows_the_labelled_point_a_pick_labels_it_and_a_point_without_time_says_so(browser):
    pg = shell(browser, 1280, 860)
    fr = open_rp(pg)
    keep4(fr)
    fr.locator('#gs-def').fill('')
    attendre(fr, 'S.groundSpeed === 0', 'la vitesse par défaut vide')
    nav_open(fr)
    pt_label(fr, pg, 2, 'TGT')
    attendre(fr, "S.points[2].tl === 'TGT'", 'TGT au point 2')
    pt_time(fr, pg, 0, '09:00')
    tm_lock(fr, 0)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()) !== null && dgRTcalc(curCard()).tm.has === true", 'la route liée a une heure')
    # la ligne d'Horaires « TOT » suit le point TGT (le point 2) ; « IP » ne suit rien
    got = dg.evaluate("() => { const rt = dgRTcalc(curCard()); return curCard().times.map(x => [x.label, x.role || null, x.pid === undefined || x.pid === '' ? null : rt.pts.findIndex(p => p.pid === x.pid)]); }")
    assert [g for g in got if g[0] == 'TOT'] == [['TOT', None, 2]] and [g for g in got if g[0] == 'IP'] == [['IP', None, None]]
    # le point 2 n'a pas d'heure (branche sans vitesse après la seule heure fixe) : le champ de sa ligne est vide, son exemple et son infobulle le disent
    dg_show(dg, 'nav')
    i = [k for k, g in enumerate(got) if g[0] == 'TOT'][0]
    fld = dg.evaluate("(i) => { const e = document.querySelector('#editor input[data-path=\"nav.' + curCard().nav.findIndex(l => l.pid === curCard().times[i].pid) + '.tos\"]'); return [e.value, e.placeholder, e.title]; }", i)
    assert fld == ['', 'point sans heure', 'Ce point n’a pas d’heure : une branche sans vitesse le sépare des heures de la route.']
    assert dg.evaluate("(i) => { const r = [...document.querySelectorAll('#preview section[data-block=\"times\"] .dc-trow')].find(x => x.textContent.startsWith('TOT')); return r ? r.textContent : null; }", i) in (None, 'TOT\u2014')       # l'aperçu garde « — »
    # choisir le point 1 pour la ligne « IP » le libelle au Route Planner
    j = [k for k, g in enumerate(got) if g[0] == 'IP'][0]
    dg_pick(dg, j, 2)
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[1].tl === 'IP'", 'le point 1 porte IP', lu="rwReadSet().routes[rwReadSet().active].points.map(p => p.tl)")
    assert dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points.map(p => p.tl || null)") == [None, 'IP', 'TGT', None]
    # le libellé vidé dans la Navigation retire IP du point 1 ; la ligne IP se détache
    dg_label(dg, 1, '')
    assert dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points.map(p => p.tl || null)") == [None, None, 'TGT', None]
    assert dg.evaluate("() => curCard().times.find(x => x.label === 'IP').pid") in (None, '')
    # un point libellé qu'aucune ligne ne suit (le point 0 a la ligne Décollage) reçoit sa ligne, avant la ligne RTB
    fr2 = dg.evaluate("() => { rwUpdateRoute(rwReadSet().routes[rwReadSet().active].rid, r => { rtmSetTl(r.points, 1, 'PUSH'); }); dgAfterRouteWrite(true); const rt = dgRTcalc(curCard()); return curCard().times.map(x => [x.label, x.pid === undefined || x.pid === '' ? null : rt.pts.findIndex(p => p.pid === x.pid), x.role || null]); }")
    assert ['PUSH', 1, None] in fr2 and fr2.index(['PUSH', 1, None]) == len(fr2) - 2 and fr2[-1][2] == 'rtb'
    # la migration : une ligne sans rôle reliée à un point sans libellé lui donne le sien, une écriture
    mig = dg.evaluate("""() => { const rid = rwReadSet().routes[rwReadSet().active].rid; rwUpdateRoute(rid, r => { r.points.forEach(p => { delete p.tl; }); });
      const c = curCard(), rt = dgRTcalc(c); const x = c.times.find(l => l.label === 'IP'); x.pid = rt.pts[1].pid; dgSyncRoutes();
      return rwReadSet().routes[rwReadSet().active].points.map(p => p.tl || null); }""")
    assert mig[1] == 'IP'
    assert pg.errs == []
