"""Les Horaires du Datacard Generator dans sa Navigation (lot mp-dg-horaires-navigation) : la ligne Position et la ligne d'heure du bloc commun (point_entry_block.py) sous chaque point de la route,
le cadenas qui ne perd plus son clic, le libellé horaire, « Appliquer », « Autres horaires ».
Node : pePosHtml et peTimeHtml rendent le HTML de la base (posLineHtml et ptTmHtml de 06d1eae, au mot du libellé et à la classe pt-tm-2l près).
Navigateur (un seul lancement, deux fenêtres au plus, jamais une capture) : 1 280 × 900 à la souris, 390 × 844 au doigt."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from point_entry_block import build_block  # noqa: E402
from test_route_heures import (  # noqa: E402,F401
    DGT_, SETROUTE, browser, dg_label, dg_show, dg_type, geom, needs_node, needs_pw, nav_open, open_dg, open_rp, route_open, shell, tm_lock, tm_type)

EXP = {
 "pos": "<div class=\"pt-pos\" data-i=\"2\"><span class=\"pt-tm-n\" aria-hidden=\"true\"></span><input class=\"in\" type=\"text\" inputmode=\"text\" autocomplete=\"off\" autocapitalize=\"off\" spellcheck=\"false\" data-pk=\"coord\" value=\"36S VD 47735 77185\" title=\"MGRS, DMS, DDM ou décimal\" aria-label=\"Coordonnées\"><span class=\"pt-tm-w\">Cap</span><input class=\"in\" type=\"text\" inputmode=\"decimal\" autocomplete=\"off\" spellcheck=\"false\" data-pk=\"cap\" aria-label=\"Cap (°)\" title=\"Cap (°)\" value=\"336\"><span class=\"pt-tm-w\">Dist.</span><input class=\"in\" type=\"text\" inputmode=\"decimal\" autocomplete=\"off\" spellcheck=\"false\" data-pk=\"dist\" aria-label=\"Distance (km)\" title=\"Distance (km)\" value=\"47,1\"></div>",
 "pos0": "<div class=\"pt-pos\" data-i=\"0\"><span class=\"pt-tm-n\" aria-hidden=\"true\"></span><input class=\"in\" type=\"text\" inputmode=\"text\" autocomplete=\"off\" autocapitalize=\"off\" spellcheck=\"false\" data-pk=\"coord\" value=\"36S VD 98881 27621\" title=\"MGRS, DMS, DDM ou décimal\" aria-label=\"Coordonnées\"><span class=\"pt-tm-w\">Cap</span><input class=\"in\" type=\"text\" inputmode=\"decimal\" autocomplete=\"off\" spellcheck=\"false\" data-pk=\"cap\" aria-label=\"Cap (°)\" title=\"Cap (°)\" value=\"\" disabled tabindex=\"-1\" placeholder=\"—\"><span class=\"pt-tm-w\">Dist.</span><input class=\"in\" type=\"text\" inputmode=\"decimal\" autocomplete=\"off\" spellcheck=\"false\" data-pk=\"dist\" aria-label=\"Distance (km)\" title=\"Distance (km)\" value=\"\" disabled tabindex=\"-1\" placeholder=\"—\"></div>",
 "tm": "<div class=\"pt-tm\" data-i=\"2\"><span class=\"pt-tm-n\" aria-hidden=\"true\"></span><span class=\"pt-tm-w\">Heure</span><input class=\"in pt-t typed\" type=\"text\" autocomplete=\"off\" spellcheck=\"false\" data-tmi=\"2\" data-init=\"10:11:35\" value=\"10:11:35\" placeholder=\"hh:mm:ss\" title=\"\" aria-label=\"Heure de POLIS\"><button type=\"button\" class=\"tm-lock\" data-tl=\"2\" aria-pressed=\"false\" aria-label=\"Verrouiller l’heure\" title=\"Verrouiller l’heure\"><svg class=\"tm-ico\" viewBox=\"0 0 16 16\" aria-hidden=\"true\" focusable=\"false\"><rect x=\"3\" y=\"7\" width=\"10\" height=\"7\" rx=\"1\" fill=\"currentColor\"/><path d=\"M5 7V5a3 3 0 0 1 5.8-1\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\"/></svg></button><span class=\"pt-tm-w pt-tm-2l\">Libellé horaire</span><input class=\"in pt-tl\" type=\"text\" maxlength=\"12\" autocomplete=\"off\" spellcheck=\"false\" list=\"tl-sugg\" data-tli=\"2\" value=\"\" placeholder=\"—\" title=\"Le rôle du point (IP, TGT…)\u202f; l’heure d’un TGT se lit TOT, et le Datacard Generator la reprend dans ses Horaires.\" aria-label=\"Libellé horaire\"></div>",
 "tm0": "<div class=\"pt-tm\" data-i=\"0\"><span class=\"pt-tm-n\" aria-hidden=\"true\"></span><span class=\"pt-tm-w\">Heure</span><input class=\"in pt-t\" type=\"text\" autocomplete=\"off\" spellcheck=\"false\" data-tmi=\"0\" data-init=\"09:50:30\" value=\"09:50:30\" placeholder=\"hh:mm:ss\" title=\"\" aria-label=\"Heure de AKROTIRI\"><button type=\"button\" class=\"tm-lock\" data-tl=\"0\" aria-pressed=\"false\" aria-label=\"Verrouiller l’heure\" title=\"Verrouiller l’heure\"><svg class=\"tm-ico\" viewBox=\"0 0 16 16\" aria-hidden=\"true\" focusable=\"false\"><rect x=\"3\" y=\"7\" width=\"10\" height=\"7\" rx=\"1\" fill=\"currentColor\"/><path d=\"M5 7V5a3 3 0 0 1 5.8-1\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\"/></svg></button><span class=\"pt-tm-w pt-tm-2l\">Libellé horaire</span><span class=\"pt-role\" title=\"Le premier point de la route\u202f: Décollage, posé d’office.\">Décollage</span></div>"
}

ESC = "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');"
LOCK = ('<button type="button" class="tm-lock" data-tl="%d" aria-pressed="false" aria-label="Verrouiller l’heure" title="Verrouiller l’heure"><svg class="tm-ico" viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
        '<rect x="3" y="7" width="10" height="7" rx="1" fill="currentColor"/><path d="M5 7V5a3 3 0 0 1 5.8-1" fill="none" stroke="currentColor" stroke-width="1.7"/></svg></button>')
MGRS_TITLE = 'MGRS, DMS, DDM ou décimal'
ROUTE = "() => rwReadSet().routes[rwReadSet().active].points"


def node_html(js):
    prog = build_block() + '\n' + ESC + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_the_shared_position_and_time_lines_render_the_base_html_of_the_route_planner():
    pos = lambda i, first, coord, cap, dist: ('{ i: %d, first: %s, nul: false, capWord: "Cap", distWord: "Dist.", attr: k => "data-pk=\\"" + k + "\\"", coord: { value: %s, title: %s, label: "Coordonnées" }, '
                                            'cap: { value: %s, label: "Cap (°)" }, dist: { value: %s, label: "Distance (km)" } }') % (i, 'true' if first else 'false', json.dumps(coord), json.dumps(MGRS_TITLE), json.dumps(cap), json.dumps(dist))
    r = node_html('out([pePosHtml(%s), pePosHtml(%s)]);' % (pos(2, False, '36S VD 47735 77185', '336', '47,1'), pos(0, True, '36S VD 98881 27621', '', '')))
    assert r == [EXP['pos'], EXP['pos0']]
    tip = 'Le rôle du point (IP, TGT…)\u202f; l’heure d’un TGT se lit TOT, et le Datacard Generator la reprend dans ses Horaires.'
    lock = lambda i: json.dumps(LOCK % i)
    t2 = ('{ i: 2, word: "Heure", time: { value: "10:11:35", cls: " typed", ph: "hh:mm:ss", title: "", label: "Heure de POLIS", attr: \'data-tmi="2" data-init="10:11:35"\' }, lockHtml: %s, lblWord: "Libellé horaire", role: null, '
          'label: { value: "", ph: "—", title: %s, label: "Libellé horaire", attr: \'data-tli="2"\', max: 12 } }') % (lock(2), json.dumps(tip))
    t0 = ('{ i: 0, word: "Heure", time: { value: "09:50:30", cls: "", ph: "hh:mm:ss", title: "", label: "Heure de AKROTIRI", attr: \'data-tmi="0" data-init="09:50:30"\' }, lockHtml: %s, lblWord: "Libellé horaire", '
          'role: { text: "Décollage", title: "Le premier point de la route\u202f: Décollage, posé d’office." } }') % lock(0)
    r = node_html('out([peTimeHtml(%s), peTimeHtml(%s)]);' % (t2, t0))
    assert r == [EXP['tm'], EXP['tm0']]
    assert 'pt-tm-2l' in r[0] and 'Libellé horaire' in r[0]


def route_rp(fr):
    """La route d'exemple, comme dans maquette/LISEZ_MOI.md : Décollage 09:25 verrouillé au Route Planner"""
    nav_open(fr)
    tm_type(fr, pg_of(fr), 0, '09:25')
    tm_lock(fr, 0)


PG = {}


def pg_of(fr):
    return PG['pg']


def start(browser, w, h, touch=False):
    pg = shell(browser, w, h, touch=touch)
    PG['pg'] = pg
    fr = open_rp(pg)
    route_rp(fr)
    return pg, fr


@needs_pw
def test_the_navigation_holds_the_times_under_each_point_the_padlock_keeps_its_click_labels_apply_and_other_times(browser):
    pg, fr = start(browser, 1280, 900)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()) !== null && dgRTcalc(curCard()).tm.has === true", 'la route liée a des heures')
    dg_show(dg, 'nav')
    # 2. plus de section Horaires ; le titre ; la Mise en route seule, avant les réglages
    assert dg.evaluate("() => document.querySelectorAll('#ed-sections details[data-section=\"times\"]').length") == 0
    assert dg.evaluate("() => document.querySelector('#ed-sections details[data-section=\"nav\"] > summary > span').textContent") == '04 Navigation et horaires'
    su = dg.evaluate("""() => { const n = document.querySelector('#ed-sections details[data-section="nav"]'), s = n.querySelector('.nav-su'), nx = s ? s.nextElementSibling : null;
      return [!!s, s ? s.querySelector('.nav-su-k').textContent : null, s ? !!s.querySelector('input[data-path^="times."][data-path$=".value"]') : false, !!nx && nx.classList.contains('ed-navset'), !!nx && !!nx.querySelector('[data-path="navDisplay.mode"]')]; }""")
    assert su == [True, 'Mise en route', True, True, True]
    # 3. l'ordre sous chaque point
    seq = dg.evaluate("""() => [...document.querySelectorAll('#editor .li[data-list="nav"]')].map(li => [...li.children].map(c => c.classList.contains('pt-head') ? 'head' : c.classList.contains('pt-row') ? 'row' + (c.querySelector('[data-nref]') ? '+ref' : '') : c.classList.contains('pt-pos') ? 'pos' : c.classList.contains('pt-tm') ? 'tm' : c.className))""")
    assert len(seq) == 6 and all(x == ['head', 'row+ref', 'pos', 'tm'] for x in seq), seq
    first = dg.evaluate("""() => { const li = document.querySelector('#editor .li[data-list="nav"][data-i="0"]'), p = [...li.querySelectorAll('.pt-pos input')];
      return [p.map(e => e.disabled), li.querySelector('.pt-role').textContent]; }""")
    assert first == [[False, True, True], 'Décollage']
    assert dg.evaluate("() => document.querySelector('#editor .li[data-list=\"nav\"][data-i=\"5\"] .pt-role').textContent") == 'RTB'
    assert dg.evaluate("() => document.querySelectorAll('#editor .li[data-list=\"nav\"] .pt-role').length") == 2
    # 4. l'heure tapée puis le cadenas, sans Tab : l'heure s'écrit, puis le cadenas se ferme
    f = dg.locator('#editor [data-path="nav.2.tos"]')
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type('09:40')
    dg.locator('#editor [data-tnl="2"]').click()
    attendre(dg, "(p => p.t === '09:40:00' && p.tLock === true)(rwReadSet().routes[rwReadSet().active].points[2])", 'le point 2 à 09:40:00, verrouillé', lu="rwReadSet().routes[rwReadSet().active].points[2]")
    assert dg.evaluate("() => [document.querySelector('#editor [data-tnl=\"2\"]').getAttribute('aria-pressed'), document.querySelector('#editor [data-path=\"nav.2.tos\"]').value]") == ['true', '09:40:00']
    # 5. le libellé horaire : posé au point 3, la ligne d'horaire IP le suit ; repris par le point 4, le point 3 le perd
    dg_label(dg, 3, 'IP')
    assert dg.evaluate("() => { const rt = dgRTcalc(curCard()); return curCard().times.some(x => x.label === 'IP' && x.pid === rt.pts[3].pid); }") is True
    assert dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points[3].tl") == 'IP'
    dg_label(dg, 4, 'IP')
    assert dg.evaluate(ROUTE.replace('() =>', '() => (') + ").map(p => p.tl || '')") == ['', '', '', '', 'IP', '']
    # un horaire suit son libellé : une seule ligne IP, liée au point 4
    assert dg.evaluate("() => { const rt = dgRTcalc(curCard()); return curCard().times.filter(x => x.label === 'IP').map(x => rt.pts.findIndex(q => q.pid === x.pid)); }") == [4]
    t4 = dg.evaluate("() => rtmClock(dgRTcalc(curCard()).tm.t[4])")
    dg_label(dg, 4, '')                                                                  # IP vidé : plus aucun libellé, la ligne IP passe sous « Autres horaires » avec l'heure du point 4
    assert dg.evaluate(ROUTE.replace('() =>', '() => (') + ").every(p => !p.tl)") is True
    ip = "() => curCard().times.filter(x => x.label === 'IP').map(x => [x.pid === undefined || x.pid === '' ? null : x.pid, x.value])"
    assert dg.evaluate(ip) == [[None, t4]]
    dg.evaluate("() => { renderEditor(); renderPreview(); }")                           # un nouveau rendu : elle y reste
    dg_label_after = dg.evaluate(ip)
    assert dg_label_after == [[None, t4]] and dg.evaluate("() => [...document.querySelectorAll('#editor .li[data-list=\"times\"] input[data-path$=\".label\"]')].some(e => e.value === 'IP')") is True
    # 6. un horaire sans point : sous « Autres horaires », pas sous un point
    dg.locator('#editor button[data-act="add"][data-list="times"]').click()
    k = dg.evaluate("() => curCard().times.length - 1")
    dg_type(dg, pg, 'times.%d.label' % k, 'Briefing')
    dg_type(dg, pg, 'times.%d.value' % k, '08:30')
    attendre(dg, "curCard().times[arg].label === 'Briefing' && curCard().times[arg].value === '08:30'", 'l\'horaire Briefing saisi', arg=k, lu='curCard().times[arg]')
    oth = dg.evaluate("""(k) => { const li = document.querySelector('#editor .li[data-list="times"][data-i="' + k + '"]'), h = document.querySelector('#editor .nav-oth-h');
      return [h.textContent, li.closest('.ed-list') !== document.querySelector('#editor .ed-list'), !li.closest('.li[data-list="nav"]'), !!(h.compareDocumentPosition(li) & 4)]; }""", k)
    assert oth == ['Autres horaires', True, True, True]
    # 7. un tronçon orange : « Appliquer » le résout, le Route Planner relit les mêmes heures
    dg.locator('#editor [data-tnl="2"]').click()                                       # le cadenas du point 2 s'ouvre : la route reprend ses heures libres
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[2].tLock !== true", 'le point 2 déverrouillé')
    fr = open_rp(pg)
    tm_type(fr, pg, 4, '09:54')
    tm_lock(fr, 4)
    dg = open_dg(pg)
    attendre(dg, "dgRTcalc(curCard()).tm.amb.some(x => !!x)", 'un tronçon orange au Datacard Generator')
    dg_show(dg, 'nav')
    assert dg.evaluate("() => [document.querySelectorAll('#editor [data-nav-amb] .amb-apply').length, document.querySelectorAll('#editor [data-nav-amb] .ui-bandeau.amb').length]")[0] >= 1
    dg.locator('#editor [data-nav-amb] .amb-apply').first.click()
    attendre(dg, "!dgRTcalc(curCard()).tm.amb.some(x => !!x) && document.querySelectorAll('#editor [data-nav-amb] .ui-bandeau.amb').length === 0", 'plus de bandeau orange')
    dg_times = dg.evaluate(DGT_)
    fr = open_rp(pg)
    attendre(fr, "!timing().h.amb.some(x => !!x)", 'le Route Planner relit la route : plus d\'orange')
    assert fr.evaluate("() => timing().h.t.map(x => rtmClock(x))") == dg_times
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_route_without_a_time_takes_the_first_typed_time_and_the_phone_lines_fit(browser):
    pg = shell(browser, 1280, 900)
    PG['pg'] = pg
    dg = open_dg(pg)
    assert dg.evaluate("() => dgRTcalc(curCard()).tm.has") is False
    dg_show(dg, 'nav')
    # 8. une heure tapée au point 1 va à la route : la route a des heures
    dg_type(dg, pg, 'nav.1.tos', '10:00')
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[1].t === '10:00:00' && dgRTcalc(curCard()).tm.has === true", 'la route a des heures', lu=SETROUTE.replace('() => ', ''))
    assert dg.evaluate("() => curCard().nav.map(l => l.tos)") == [''] * 6
    pg.context.close()
    # 9. au doigt, 390 puis 360 puis 412 px (la même fenêtre redimensionnée) : aucune ligne ne déborde, le mot du libellé tient sur deux lignes, le champ du libellé garde sa place
    pg = shell(browser, 390, 844, touch=True)
    PG['pg'] = pg
    dg = open_dg(pg)
    dg_show(dg, 'nav')
    dg.locator('#editor button[data-act="add"][data-list="times"]').click()
    k = dg.evaluate("() => curCard().times.length - 1")
    dg_type(dg, pg, 'times.%d.label' % k, 'Briefing')
    dg_type(dg, pg, 'times.%d.value' % k, '08:30')
    MES = "(sel) => { const pr = [...document.querySelectorAll(sel)].filter(e => e.getClientRects().length), w = document.querySelector('.pt-tm-2l');\n" \
          "  const fl = [...document.querySelectorAll(sel.split(',').map(x => x.trim() + ' input, ' + x.trim() + ' button').join(','))].filter(e => e.getClientRects().length);\n" \
          "  const lbl = fl.filter(e => e.classList.contains('pt-tl')).map(e => e.getBoundingClientRect()); const lh = parseFloat(getComputedStyle(w).lineHeight);\n" \
          "  const wide = fl.filter(e => { const r = e.getBoundingClientRect(), p = e.parentElement; return r.width > p.clientWidth + 0.5 || r.right > p.getBoundingClientRect().right + 0.5 || r.left < p.getBoundingClientRect().left - 0.5; }).length;\n" \
          "  const tm = [...document.querySelectorAll(sel.split(',').map(x => x.trim()).filter(x => /pt-tm$/.test(x))[0])].filter(e => e.getClientRects().length), rowbad = tm.filter(e => { const t = e.querySelector('input.pt-t').getBoundingClientRect(), k = e.querySelector('.tm-lock').getBoundingClientRect(), l = e.querySelector('.pt-tl, .pt-role').getBoundingClientRect(); return Math.abs((t.top + t.bottom) / 2 - (k.top + k.bottom) / 2) > 1 || l.top < t.bottom - 1; }).length;\n" \
          "  return { rowbad: rowbad, n: pr.length, over: pr.filter(e => e.scrollWidth > e.clientWidth).length, wide: wide, content: Math.max(...pr.map(e => e.scrollWidth)), box: Math.min(...pr.map(e => e.clientWidth)), lines: w.getBoundingClientRect().height / lh, label: Math.min(...lbl.map(r => r.width)), labelH: Math.min(...lbl.map(r => r.height)) }; }"
    OTH = "() => { const rows = [...document.querySelectorAll('#editor .li[data-list=\"times\"]')].filter(e => e.getClientRects().length); return { n: rows.length, over: rows.filter(e => e.scrollWidth > e.clientWidth).length, wide: rows.filter(e => [...e.querySelectorAll('input, button, select')].some(x => x.getBoundingClientRect().right > e.getBoundingClientRect().right + 0.5)).length }; }"
    mes = {}
    for w in (390, 360, 412):
        pg.set_viewport_size({'width': w, 'height': 844})
        dg = open_dg(pg)
        dg_show(dg, 'nav')
        m = dg.evaluate(MES, '#editor .pt-pos, #editor .pt-tm')
        o = dg.evaluate(OTH)
        fr = open_rp(pg)
        route_open(fr)
        r = fr.evaluate(MES, '#pts .pt-pos, #pts .pt-tm')
        mes[w] = {'dg': m, 'dg_autres': o, 'rp': r}
    Path('/tmp/mesures_dg_horaires.json').write_text(json.dumps(mes, indent=1))
    for w, v in mes.items():
        m, o, r = v['dg'], v['dg_autres'], v['rp']
        assert m['rowbad'] == 0 and r['rowbad'] == 0 and m['n'] == 12 and m['over'] == 0 and m['wide'] == 0 and m['label'] >= 48 and m['labelH'] >= 43.9, (w, mes)
        assert o['n'] >= 1 and o['over'] == 0 and o['wide'] == 0, (w, mes)
        assert r['n'] > 0 and r['over'] == 0 and r['wide'] == 0 and r['label'] >= 48 and r['labelH'] >= 43.9, (w, mes)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_touch_on_the_crew_navigation_references_radio_and_fields_boxes_of_the_preview_still_opens_their_section(browser):
    pg = shell(browser, 390, 844, touch=True)
    PG['pg'] = pg
    dg = open_dg(pg)
    got = dg.evaluate("""() => { const out = {}; ['crew', 'nav', 'refs', 'radio', 'fields'].forEach(b => {
        const z = document.querySelector('#preview section.dc-block[data-block="' + b + '"]');
        if (!z) { out[b] = null; return; }
        const el = z.querySelector('tbody td, .rc-row, .rc, .dc-bh') || z.querySelector('.dc-bh'), r = dgeTargetBase(el, z);
        out[b] = r ? r.sec : false; }); return out; }""")
    assert got == {'crew': 'group', 'nav': 'nav', 'refs': 'refs', 'radio': 'radio', 'fields': 'fields'}, got
    assert pg.errs == []
    pg.context.close()
