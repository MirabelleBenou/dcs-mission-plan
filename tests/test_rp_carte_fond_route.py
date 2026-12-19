"""Le chapitre « Carte », lot ① du Route Planner (lot mp-carte-fond-route), joué sur le shell construit : ma route à l'encre noire sur un liseré crème (K5),
la Carte DCS par défaut (K10), la pastille de repli et ses raisons (K12), le trait de côte embarqué, l'intensité du fond (K17).
Aucun réseau (le banc de test_rp_papier) ; deux fenêtres au plus : 1 280 × 800 à la souris, 390 × 844 au doigt."""
import json
import re

import pytest

import test_rp_papier as P
from test_rp_papier import browser  # noqa: F401  (la fixture du module)
from banc_attente import attendre, attendre_lecture_stable

needs_pw = P.needs_pw
INK, CASING = 'rgb(26, 26, 26)', 'rgb(244, 236, 216)'
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour']
GEOM = """() => { const f = document.getElementById('fallback').getBoundingClientRect(), z = document.querySelector('#map .rp-search').getBoundingClientRect(),
  tm = document.getElementById('tapmode').getBoundingClientRect(), inter = !(f.right <= tm.left || f.left >= tm.right || f.bottom <= tm.top || f.top >= tm.bottom);
  return { gap: f.left - z.right, inter: inter, shown: document.getElementById('fallback').classList.contains('show') }; }"""


def offline(fr):
    fr.evaluate("() => { Object.defineProperty(navigator, 'onLine', { get: () => false, configurable: true }); }")


def online(fr):
    fr.evaluate("() => { delete navigator.onLine; }")


@needs_pw
def test_k5_k10_k12_k17_and_the_coast_at_1280(browser):
    pg, fr = P.open_rp(browser, 1280, 800, seed={'rp_seed_v1': '1'})                       # un profil neuf (sans l'exemple)
    P.set_theatre(fr, 'Syria')
    fr.evaluate("() => { S.points.push({ lat: 34.9, lon: 35.9, name: 'A', alt: 100 }, { lat: 35.2, lon: 36.3, name: 'B', alt: 100 }); persistState(); drawRoute(); }")
    # K5 : ma route à l'encre, sur les six thèmes ; plus de réglage Tracé ni Traits des minutes
    assert fr.evaluate("[document.querySelectorAll('[data-trc], [data-tck]').length, 'trace' in S.ui, 'ticks' in S.ui, routeColor()]") == [0, False, False, '#1a1a1a']
    for th in THEMES:
        fr.evaluate("(th) => { const s = document.getElementById('theme'); s.value = th; s.dispatchEvent(new Event('change', { bubbles: true })); }", th)
        r = fr.evaluate("""(th) => { const mk = (tag, cls, ns) => { const e = ns ? document.createElementNS(ns, tag) : document.createElement(tag); e.setAttribute('class', cls); document.body.appendChild(e); return e; };
          const dot = mk('div', 'wp-dot'), tick = mk('div', 'rp-tick'), i = document.createElement('i'), ln = mk('line', 'lb-ln', 'http://www.w3.org/2000/svg');
          tick.appendChild(i);
          const out = { theme: document.body.dataset.theme, dot: getComputedStyle(dot).borderTopColor, tick: getComputedStyle(i).backgroundColor, casing: getComputedStyle(tick).backgroundColor,
            ln: getComputedStyle(ln).stroke, pair: linePair ? [linePair[0].options.color, linePair[1].options.color] : null };
          dot.remove(); tick.remove(); ln.remove(); return out; }""", th)
        assert r['theme'] in THEMES and (r['dot'], r['tick'], r['ln']) == (INK, INK, INK) and r['casing'] == CASING, r
        if r['pair']:
            assert r['pair'] == ['#f4ecd8', '#1a1a1a'], r
    # un état d'avant le lot, avec trace et ticks, se lit sans erreur et s'écrit sans eux
    fr.evaluate("""() => { const o = JSON.parse(localStorage.getItem('route_state_v1')); o.ui = Object.assign(o.ui || {}, { trace: 'black', ticks: 'black' });
      localStorage.setItem('route_state_v1', JSON.stringify(o)); loadState(); persistState(); drawRoute(); drawDecor(); }""")
    ui = json.loads(fr.evaluate("localStorage.getItem('route_state_v1')"))['ui']
    assert 'trace' not in ui and 'ticks' not in ui and fr.evaluate("[S.ui.trace, S.ui.ticks]") == [None, None]
    assert fr.evaluate("linePair[1].options.color") == '#1a1a1a'

    # K10 : Carte DCS par défaut ; Kola n'en a pas : Topo
    assert fr.evaluate("[S.theatre, S.ui.layer, defaultState().ui.layer, dspChanged()]") == ['Syria', 'dcs', 'dcs', False]
    P.set_theatre(fr, 'Kola')
    assert fr.evaluate("[S.ui.layer, dspChanged()]") == ['topo', False]
    P.set_theatre(fr, 'Syria')
    assert fr.evaluate("[S.ui.layer, dspChanged()]") == ['topo', True]                  # un fond posé au changement de théâtre n'est pas remonté (hors du lot) ; le point du menu s'allume
    P.choose(fr, 'dcs')
    assert fr.evaluate("dspChanged()") is False

    # le trait de côte : grille seule seulement ; le fond montré le cache
    assert fr.evaluate("COAST.Syria.length > 0") is True
    assert fr.evaluate("document.querySelectorAll('.leaflet-coast-pane path').length") == 0
    P.choose(fr, 'grid')
    attendre(fr, "document.querySelectorAll('.leaflet-coast-pane path').length > 0", 'la côte de Syria en grille seule', lu="document.querySelectorAll('.leaflet-coast-pane path').length")
    z = fr.evaluate("[+document.querySelector('.leaflet-coast-pane').style.zIndex, +__RP.map.getPane('relief').style.zIndex, +__RP.map.getPane('mgrs').style.zIndex, +__RP.map.getPane('places').style.zIndex]")
    assert z[0] == 345 and z[1] < z[0] < z[2] and z[3] < z[0], z
    P.choose(fr, 'topo')
    attendre(fr, "document.querySelectorAll('.leaflet-coast-pane path').length === 0", 'la côte cachée sous un fond montré', lu="document.querySelectorAll('.leaflet-coast-pane path').length")
    P.choose(fr, 'grid')
    P.set_theatre(fr, 'MarianaIslandsWWII')
    attendre(fr, "document.querySelectorAll('.leaflet-coast-pane path').length > 0 && coastKey === 'MarianaIslands'", 'les Mariannes sous MarianaIslandsWWII', lu="[coastKey, document.querySelectorAll('.leaflet-coast-pane path').length]")
    P.set_theatre(fr, 'Syria')
    P.choose(fr, 'dcs')

    # K17 : la rangée sous les boutons de Fond ; 50 → .5 sur le fond et le relief, 1 ailleurs ; gardée ; le point du menu
    P.menu(fr, True)
    row = fr.evaluate("""() => { const i = document.getElementById('dsp-int'), r = i.closest('.dsp-urow'), b = document.querySelector('#dsp-panel .dsp-base');
      return { min: i.min, max: i.max, step: i.step, value: i.value, after: b.nextElementSibling === r, out: document.getElementById('dsp-int-v').textContent, h: i.getBoundingClientRect().height,
        lbl: r.querySelector('label').textContent, aria: i.getAttribute('aria-label'), dis: i.disabled }; }""")
    assert row['min'] == '20' and row['max'] == '100' and row['step'] == '5' and row['value'] == '100' and row['after'] and row['h'] >= 28 and not row['dis'], row
    assert (row['lbl'], row['aria'], row['out']) == ('Intensité', 'Intensité du fond', '100\u00a0%'), row
    fr.evaluate("() => { const i = document.getElementById('dsp-int'); i.value = '50'; i.dispatchEvent(new Event('input', { bubbles: true })); }")
    assert fr.evaluate("document.getElementById('dsp-int-v').textContent") == '50\u00a0%'
    op = fr.evaluate("""() => { const m = __RP.map, o = n => getComputedStyle(m.getPane(n)).opacity, bg = getComputedStyle(document.getElementById('map')).backgroundColor;
      return { tile: o('tilePane'), relief: o('relief'), mgrs: o('mgrs'), coast: o('coast'), overlay: o('overlayPane'), marker: o('markerPane'), places: o('places'), bg: bg, ch: dspChanged() }; }""")
    assert (op['tile'], op['relief'], op['mgrs'], op['coast'], op['overlay'], op['marker'], op['places']) == ('0.5', '0.5', '1', '1', '1', '1', '1'), op
    assert op['bg'] == 'rgb(230, 218, 187)' and op['ch'] is True, op
    assert json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))['bgInt'] == 50
    P.menu(fr, False)
    fr.evaluate("() => { localStorage.setItem('rp_display_v1', JSON.stringify({ bgInt: 47 })); loadDisplay(); }")
    assert fr.evaluate("DISP.bgInt") == 100                       # hors règle (pas un multiple de 5) : 100
    fr.evaluate("() => { localStorage.setItem('rp_display_v1', JSON.stringify({ bgInt: 35 })); loadDisplay(); bgIntApply(); }")
    assert fr.evaluate("[DISP.bgInt, getComputedStyle(__RP.map.getPane('tilePane')).opacity]") == [35, '0.35']
    fr.evaluate("() => { DISP.bgInt = 50; saveDisplay(); bgIntApply(); }")
    pg2, fr2 = pg, fr
    fr2.evaluate("() => { loadDisplay(); }")
    assert fr2.evaluate("DISP.bgInt") == 50                      # gardée dans rp_display_v1
    P.choose(fr, 'grid')
    P.menu(fr, True)
    assert fr.evaluate("document.getElementById('dsp-int').disabled") is True      # grisée en grille seule
    P.menu(fr, False)
    P.choose(fr, 'dcs')
    fr.evaluate("() => { DISP.bgInt = 100; saveDisplay(); bgIntApply(); }")

    # K12 : réseau coupé → la pastille, raison offline ; neutre (aucun rouge) ; sa place à 1 280
    offline(fr)
    P.choose(fr, 'topo')
    attendre(fr, "inFallback && fbReason === 'offline'", 'le repli hors connexion', lu="[inFallback, fbReason]")
    assert fr.evaluate("document.getElementById('fallback').textContent") == 'Fond indisponible\u202f: grille seule · hors connexion'
    col = fr.evaluate("""() => { const f = document.getElementById('fallback'), cs = getComputedStyle(f), d = getComputedStyle(f.querySelector('.fb-dot'));
      return [cs.backgroundColor, cs.color, cs.borderTopColor, cs.borderLeftColor, cs.borderRadius, d.backgroundColor, d.width]; }""")
    for c in col[:4] + col[5:6]:
        m = re.match(r'rgba?\((\d+), (\d+), (\d+)', c)
        assert m and not (int(m.group(1)) > int(m.group(2)) + 40 and int(m.group(1)) > int(m.group(3)) + 40), col      # jamais de rouge
    assert col[1] == 'rgb(232, 220, 184)' and col[5] == 'rgb(181, 171, 148)' and col[6] == '8px' and col[4] == '14px', col
    g = fr.evaluate(GEOM)
    assert g['shown'] and g['gap'] >= 7.5 and not g['inter'], g
    assert fr.evaluate("document.getElementById('fallback').title").startswith('hors connexion Le fond revient de lui-même')
    online(fr)

    # un fond muet : les tuiles ne sont jamais servies → le repli après FALLBACK_MS, raison timeout avec « Carte DCS »
    P.choose(fr, 'grid')
    attendre(fr, "!inFallback", 'hors du repli', lu='inFallback')
    pg.unroute('**/*')
    pg.route('**/*', lambda route: route.continue_() if route.request.url.startswith(('file:', 'data:', 'blob:')) else None)       # jamais répondu
    assert fr.evaluate("FALLBACK_MS") == 5000
    # un fond dont aucune tuile n'est demandée (rien ne lui demande de se dessiner) : le délai ne court pas, aucune pastille de délai
    fr.evaluate("() => { window.__upd = L.GridLayer.prototype._update; L.GridLayer.prototype._update = function () {}; }")
    P.choose(fr, 'dcs')
    pg.wait_for_timeout(5800)       # délai voulu : plus que FALLBACK_MS (5000) : le délai de repli ne court pas, aucune tuile n'étant demandée
    assert fr.evaluate("[inFallback, timerElapsed, tileTimer]") == [False, False, None]
    # la première demande de tuile arme le délai
    fr.evaluate("() => { L.GridLayer.prototype._update = window.__upd; __RP.baseLayers.forEach(l => l._update()); }")
    assert fr.evaluate("inFallback") is False
    attendre(fr, "inFallback && fbReason === 'timeout'", 'le repli du fond muet', lu="[inFallback, fbReason, tileOk, tileErr, timerElapsed]", delai=12000)
    assert fr.evaluate("[tileOk, tileErr]") == [0, 0]
    assert fr.evaluate("document.getElementById('fallback').textContent") == 'Fond indisponible\u202f: grille seule · Carte DCS sans réponse après 5\u202fs'
    fr.evaluate("(l) => setLang(l)", 'en')
    attendre(fr, "document.getElementById('fallback').textContent === arg", 'la pastille en anglais', lu="document.getElementById('fallback').textContent",
             arg='Base map unavailable: grid only · DCS map: no answer after 5 s')
    assert fr.evaluate("document.getElementById('fallback').title") == 'DCS map: no answer after 5 s The base map comes back by itself as soon as it answers. Display › Base map to pick another. In Chrome, on a local network: allow local network access for this page.'
    P.menu(fr, True)
    assert fr.evaluate("[document.querySelector('label[for=dsp-int]').textContent, document.getElementById('dsp-int').getAttribute('aria-label'), document.getElementById('dsp-int-v').textContent]") == ['Intensity', 'Base map intensity', '100%']
    P.menu(fr, False)
    fr.evaluate("(l) => setLang(l)", 'fr')
    # une tuile reçue lève le repli, comme aujourd'hui
    fr.evaluate("() => { tileOk++; setFallback(false); }")
    assert fr.evaluate("[inFallback, document.getElementById('fallback').classList.contains('show'), fbReason]") == [False, False, '']
    assert pg.errs == []
    P.close(pg)


@needs_pw
def test_k12_the_tag_on_a_phone_390(browser):
    pg, fr = P.open_rp(browser, 390, 844, True)
    offline(fr)
    P.choose(fr, 'sat')
    attendre(fr, "inFallback && fbReason === 'offline'", 'le repli hors connexion', lu="[inFallback, fbReason]")
    g = fr.evaluate(GEOM)
    assert g['shown'] and g['gap'] >= 7.5 and not g['inter'], g
    st = fr.evaluate("""() => { const f = document.getElementById('fallback'), r = f.querySelector('.fb-r'); return { short: f.classList.contains('short'), open: f.classList.contains('open'),
      reason: r.getClientRects().length > 0, text: f.innerText, title: f.title, w: f.getBoundingClientRect().width, vw: document.getElementById('map').getBoundingClientRect().width }; }""")
    assert st['short'] and not st['open'] and not st['reason'] and st['text'] == 'Fond indisponible\u202f: grille seule' and st['title'].startswith('hors connexion '), st
    fr.locator('#fallback').tap()
    attendre(fr, "document.getElementById('fallback').classList.contains('open') && document.querySelector('#fallback .fb-r').getClientRects().length > 0", 'la raison dépliée au toucher',
             lu="document.getElementById('fallback').className")
    assert fr.evaluate("document.getElementById('fallback').innerText") == 'Fond indisponible\u202f: grille seule · hors connexion'
    g = fr.evaluate(GEOM)
    assert g['gap'] >= 7.5 and not g['inter'], g
    fr.locator('#fallback').tap()
    attendre(fr, "!document.getElementById('fallback').classList.contains('open')", 'la raison repliée par un second toucher', lu="document.getElementById('fallback').className")
    # aux autres largeurs : ni le zoom ni #tapmode ne sont couverts ; sous 500 px de carte, la raison n'est que dans le title
    for w in (820, 760, 360):
        pg.set_viewport_size({'width': w, 'height': 844})
        attendre(fr, "document.getElementById('map').getBoundingClientRect().width > 0 && document.getElementById('fallback').classList.contains('show')", 'la pastille à %d' % w, lu="document.getElementById('fallback').className")
        attendre_lecture_stable(fr, GEOM, 'la pastille de repli au repos à %d px (position, écart, recouvrement)' % w)
        g = fr.evaluate(GEOM)
        assert g['shown'] and g['gap'] >= 7.5 and not g['inter'], (w, g)
        st = fr.evaluate("""() => { const f = document.getElementById('fallback'); return { mw: __RP.map.getSize().x, short: f.classList.contains('short'), open: f.classList.contains('open'),
          vis: f.querySelector('.fb-r').getClientRects().length > 0, text: f.innerText, title: f.title }; }""")
        if st['mw'] < 500:
            assert st['short'] and not st['vis'] and 'hors connexion' not in st['text'] and st['title'].startswith('hors connexion '), (w, st)
        else:
            assert not st['short'] and st['vis'] and st['text'].endswith('hors connexion'), (w, st)
    # le curseur d'intensité au doigt : 40 px de haut au moins
    P.menu(fr, True)
    assert fr.evaluate("document.getElementById('dsp-int').getBoundingClientRect().height") >= 40
    P.menu(fr, False)
    assert pg.errs == []
    P.close(pg)
