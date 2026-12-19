"""Signes, icônes, cibles et carte : « ░ » retiré partout, icônes au trait de la barre du bas, 44 px au doigt, « Minimal » et liseré crème sur la carte du Route Planner, villes sans nom sur Papier,
ouvrir un outil ne fait pas « Jamais sauvegardé », derniers textes pâles à 4,5 : 1, l'état de la sauvegarde annoncé.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), à la souris (1 366 x 820) et au toucher (390 x 844) ; les contrôles passent par le DOM et le calcul
(contraste WCAG 2 sur les couleurs calculées), jamais par une capture comparée au pixel."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tab_icons_block import ICONS, MAP  # noqa: E402
from banc_attente import attendre, attendre_details_ouverts, attendre_images, attendre_onglet, attendre_rp, attendre_vue_stable, exemple  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, mesure, SEUIL, CSS_FIGE, CONTRASTE_JS, needs_pw, note  # noqa: E402,F401

SOURCES = ['build_briefing_generator.py', 'build_datacard_generator.py', 'build_field_manual.py', 'build_flight_configurator.py', 'build_hq.py', 'build_mission_plan.py',
           'build_recon_station.py', 'build_route_planner.py', 'ui_block.py', 'suite_file_block.py', 'fm_planches_block.py', 'tab_icons_block.py']
TOOLS = ('bg', 'dg', 'rp', 'fc', 'rs', 'hq')

# tout le texte lisible d'un document : les nœuds texte (hors script et style) et les attributs lus par un lecteur d'écran ; l'aperçu du BG, caché ou non, en est
TEXTE = """() => { const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) { const p = n.parentElement; if (p && !/^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT)$/.test(p.tagName) && n.nodeValue.indexOf('░') >= 0) out.push(n.nodeValue.trim().slice(0, 60)); }
  document.querySelectorAll('[title],[aria-label],[placeholder],[data-tip]').forEach(e => ['title', 'aria-label', 'placeholder', 'data-tip'].forEach(a => { const v = e.getAttribute(a); if (v && v.indexOf('░') >= 0) out.push(a + ':' + v.slice(0, 60)); }));
  return out; }"""
TITRES = """() => [...document.querySelectorAll('.ui-fold-head:not(.ui-impbox > .ui-fold-head)')].map(e => { let n = e.firstChild; while (n && n.nodeType === 3 && !n.nodeValue.trim()) n = n.nextSibling; if (!n) return '';
  if (n.nodeType === 3) return n.nodeValue.trim(); const b = getComputedStyle(n, '::before').content; return ((b && b !== 'none' && b !== 'normal') ? '[' + b + ']' : '') + n.textContent.trim(); })"""


def rp_ouvert(pg):
    """Ouvre le Route Planner et rend son cadre, la carte créée."""
    pg.evaluate("(t) => MP_OPEN_MODULE(t)", 'rp')
    return attendre_rp(pg, 60000)


RECT = "(e) => { const r = e.getBoundingClientRect(); return [Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10]; }"


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Les sources (sans navigateur)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_les_sources_ne_portent_plus_le_signe_et_les_icones_sont_un_seul_jeu():
    ancien = ('HQ ░ MY WING', 'HQ \\u2591 MY WING')
    for n in SOURCES:
        s = (ROOT / n).read_text(encoding='utf-8')
        for a in ancien:
            s = s.replace(a, '')
        assert '░' not in s and '\\u2591' not in s.lower() and '\\2591' not in s, n                 # commentaires compris ; l'ancien tampon par défaut, reconnu à la lecture, est la seule trace
    assert len(ICONS) == 14 and set(v for t in MAP.values() for v in t.values()) <= set(ICONS)
    for outil, nb in (('bg', 11), ('dg', 7), ('rp', 4)):
        assert len(MAP[outil]) == nb
    for n in ('build_briefing_generator.py', 'build_hq.py'):
        s = (ROOT / n).read_text(encoding='utf-8').replace('\\u00b7', '·')
        assert '"hqStamp": "HQ · MY WING"' in s, n
    # les trois outils : un SVG dans chaque pictogramme de la barre du bas, plus aucun signe ni emoji
    for n, nb in (('dcs_briefing_generator', 11), ('dcs_datacard_generator', 7), ('dcs_route_planner', 4)):
        h = (ROOT / 'dist' / (n + '.html')).read_text(encoding='utf-8')
        ico = re.findall(r'class="tab-ico"[^>]*>(.{0,5})', h)
        assert len(ico) == nb and all(x.startswith('<svg') for x in ico), (n, ico)
    # les planches du Field Manual dessinent les mêmes tracés
    fm = (ROOT / 'fm_planches_block.py').read_text(encoding='utf-8')
    for g in ('▣', '✈', '⌖', '☎', '☁', '⚙', '◈', '▨', '▤', '⟿', '▧'):
        assert "('%s', 'tab." % g not in fm, g
    assert fm.count('tab_icon_group(g, cx, TT + 4, 14)') == 3
    rp = (ROOT / 'build_route_planner.py').read_text(encoding='utf-8')
    assert "legBoxes: 'min', turnBank: 0" in rp and "LEGBOX_IDS.indexOf(src.legBoxes) !== -1 ? src.legBoxes : 'full'" in rp
    # Les nouvelles couleurs sont dans le bloc des contrastes, pour Soviet et Modern Eastern Bloc seulement (les deux thèmes OTAN ne changent pas)
    ui = (ROOT / 'ui_block.py').read_text(encoding='utf-8')
    bloc = ui[ui.index('les derniers textes pâles'):ui.index('/* Cold War NATO et Modern NATO : le même tampon')]
    lignes = [x for x in bloc.split('\n') if x.startswith('body[')]
    assert len(lignes) == 8 and all(x.startswith(('body[data-theme="cw-soviet"]', 'body[data-theme="modern-east"]')) for x in lignes), lignes
    assert '/* MP-20 begin */' in ui and ui.index('/* MP-20 begin */') < ui.index('les derniers textes pâles') < ui.index('/* MP-20 end */')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# À la souris, 1 366 x 820
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_souris_plus_de_signe_dans_les_sept_outils_et_les_titres_sans_tete(browser, lang):
    """aucun « ░ » dans le texte lisible des sept outils (HQ, BG, RS, RP, DG, FC, Field Manual) ni de l'accueil, en français et en anglais ; les titres de section n'ont plus que « NN TITRE » ; le bandeau de l'aperçu : « · »."""
    pg = shell(browser, 1366, 820, lang=lang)
    echecs = []
    note(echecs, pg.evaluate(TEXTE) == [], 'accueil : %s' % pg.evaluate(TEXTE))
    for tid in TOOLS + ('fm',):
        fr = montre(pg, tid)
        reste = fr.evaluate(TEXTE)
        note(echecs, reste == [], '%s : « ░ » dans %s' % (tid, reste[:4]))
        if tid in ('bg', 'dg', 'rp'):
            titres = fr.evaluate(TITRES)
            if tid == 'rp':                          # le numéro est un compteur CSS : « 01 » et une espace, rien d'autre
                note(echecs, titres and all(x.startswith('[counter(sec, decimal-leading-zero) " "]') for x in titres), '%s : titres %s' % (tid, titres[:5]))
            else:
                note(echecs, len(titres) > 3 and all(re.match(r'^\d\d [^\s░·]', x) for x in titres), '%s : titres %s' % (tid, titres[:5]))
        if tid != 'fm':
            sub = fr.evaluate("() => { const e = document.querySelector('.tb-brand-sub'); return e ? e.textContent.trim() : null; }")
            note(echecs, bool(sub) and sub[0].isalpha(), '%s : sous-titre %r' % (tid, sub))
    # l'aperçu du BG : « · » entre les éléments, jamais « ░ »
    fr = montre(pg, 'bg')
    for fmt in ('simple', 'full'):
        fr.evaluate("(f) => { state.meta.format = f; state.meta.operation = 'STEPPE WIND'; state.meta.mission = 'M3'; state.meta.date = '1989-03-22'; state.meta.time = '08:00'; applyFormatUi(); renderPreview(); }", fmt)
        attendre(fr, "!previewTimer && !!document.querySelector('.p-section')", "l'aperçu à jour", delai=15000, polling=100)
        pv = fr.evaluate("() => document.getElementById('preview').textContent")
        note(echecs, '░' not in pv, '%s : aperçu avec « ░ »' % fmt)
        if fmt == 'simple':
            ban = fr.evaluate("() => simpleBannerText().replace(/<[^>]*>/g, '')")
            note(echecs, re.search(r'^\S.* · \S.* · \S', ban) is not None and '░' not in ban, 'bandeau simple %r' % ban)
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
def test_souris_un_ancien_tampon_se_lit_comme_le_defaut_et_le_texte_saisi_garde_son_signe(browser):
    """un wing.hqStamp égal à l'octet à l'ancien défaut se lit comme le nouveau (BG et HQ), en mémoire seulement ; un tampon saisi garde son « ░ »."""
    pg = shell(browser, 1366, 820, exemples=False)
    for tid in ('bg', 'hq'):
        fr = montre(pg, tid)
        r = fr.evaluate("""() => {
          const d = DEFAULT_WING_CONFIG.wing.hqStamp, c = structuredClone(DEFAULT_WING_CONFIG); c.wing.hqStamp = LEGACY_HQ_STAMP;
          const lu = wingLegacyLogo(c);
          const o = structuredClone(DEFAULT_WING_CONFIG); o.wing.hqStamp = 'HQ ░ ALPHA-1';
          const garde = wingLegacyLogo(o);
          localStorage.setItem(KEY_WING, JSON.stringify(Object.assign(structuredClone(DEFAULT_WING_CONFIG), { wing: Object.assign({}, DEFAULT_WING_CONFIG.wing, { hqStamp: LEGACY_HQ_STAMP }) })));
          const rel = loadWingConfig();
          const stocke = JSON.parse(localStorage.getItem(KEY_WING)).wing.hqStamp;
          localStorage.removeItem(KEY_WING);
          return { defaut: d, lu: lu.wing.hqStamp, garde: garde.wing.hqStamp, rel: rel.wing.hqStamp, stocke: stocke, ancien: LEGACY_HQ_STAMP }; }""")
        assert r['defaut'] == 'HQ · MY WING' and r['lu'] == 'HQ · MY WING' and r['rel'] == 'HQ · MY WING', (tid, r)
        assert r['garde'] == 'HQ ░ ALPHA-1' and r['stocke'] == 'HQ ░ MY WING' and r['ancien'] == 'HQ ░ MY WING', (tid, r)         # rien n'est réécrit dans le stockage
        if tid == 'bg':
            ok = fr.evaluate("() => { const c = structuredClone(DEFAULT_WING_CONFIG); c.wing.hqStamp = LEGACY_HQ_STAMP; wingConfig = wingLegacyLogo(c); return wingIsSet(); }")
            assert ok is False                                        # un Wing jamais réglé ne paraît pas réglé
    assert pg.errs == []


@needs_pw
def test_souris_route_neuve_minimal_lisere_creme_et_villes_sur_papier(browser):
    """une route neuve est en « min », une route lue sans réglage en « full » ; le tracé est toujours à l'encre #1a1a1a (4 px) sur un liseré crème #f4ecd8 (8 px) ;
    sous Papier, Papier sombre et Topo affichés, la couche des villes ne dessine que le point ; sur les autres fonds, le point et le nom."""
    pg = shell(browser, 1366, 820, exemples=False)
    fr = rp_ouvert(pg)
    r = fr.evaluate("() => [S.legBoxes, defaultState().legBoxes, parseRoute({ format: FORMAT_ID, points: [] }).route.legBoxes, parseRoute({ format: FORMAT_ID, points: [], legBoxes: 'xx' }).route.legBoxes, parseRoute({ format: FORMAT_ID, points: [], legBoxes: 'none' }).route.legBoxes]")
    assert r == ['min', 'min', 'full', 'full', 'none'], r
    fr.evaluate("() => { S.points.push({ lat: 41.9, lon: 42.0, name: 'A', alt: 100 }, { lat: 42.1, lon: 42.3, name: 'B', alt: 100 }); drawRoute(); }")
    trace = fr.evaluate("() => { const o = linePair[0].options, d = linePair[1].options; return [o.color, o.weight, o.opacity, d.color, d.weight, d.opacity]; }")
    assert trace == ['#f4ecd8', 8, 1, '#1a1a1a', 4, 1], trace                                  # l'encre sur un liseré crème, sans réglage
    # les repères des minutes : toujours à l'encre sur un liseré crème, sans cerne par filtre
    cerne = fr.evaluate("() => { const e = document.createElement('div'); e.className = 'rp-tick'; document.body.appendChild(e); const f = getComputedStyle(e).filter, b = getComputedStyle(e).backgroundColor; e.remove(); return [f, b]; }")
    assert cerne == ['none', 'rgb(244, 236, 216)'], cerne
    # les villes
    town = fr.evaluate("() => { const l = twList(S.theatre).find(c => c.n === 'TEMRYUK') || twList(S.theatre)[0]; return [l.lat, l.lon]; }")
    fr.evaluate("(t) => { S.ui.towns = true; __RP.map.setView(t, 11, { animate: false }); }", town)
    for fond, sans_nom in (('topo', True), ('papier', True), ('papier-sombre', True), ('dcs', False), ('topo', True)):
        fr.evaluate("(f) => { S.ui.layer = f; twSig = ''; syncTowns(); }", fond)
        attendre(fr, "document.querySelectorAll('.tw-dot').length > 0", 'des villes sur %s' % fond, delai=15000, polling=100)
        n = fr.evaluate("() => [document.querySelectorAll('.tw-dot').length, document.querySelectorAll('.tw-nm').length, townsNameless(), townsReport().candidates.filter(x => x.side).length]")
        assert n[2] is sans_nom and n[0] == n[3], (fond, n)
        assert (n[1] == 0) if sans_nom else (n[1] == n[0]), (fond, n)
    # sans les noms (Papier), la place est celle du point seul : au moins autant de villes posées qu'avec les noms (la Carte DCS : l'appli nomme)
    fr.evaluate("() => { S.ui.layer = 'dcs'; twSig = ''; syncTowns(); }")
    avec = fr.evaluate("() => document.querySelectorAll('.tw-dot').length")
    fr.evaluate("() => { S.ui.layer = 'papier'; twSig = ''; syncTowns(); }")
    sans = fr.evaluate("() => document.querySelectorAll('.tw-dot').length")
    assert sans >= avec, (sans, avec)
    # l'interrupteur « Villes » marche comme avant
    fr.evaluate("() => { S.ui.towns = false; syncTowns(); }")
    assert fr.evaluate("() => document.querySelectorAll('.tw-dot').length") == 0
    # le repli (grille seule) n'est pas un fond Papier affiché
    fr.evaluate("() => { S.ui.towns = true; inFallback = true; twSig = ''; syncTowns(); }")
    assert fr.evaluate("() => townsNameless()") is False
    fr.evaluate("() => { inFallback = false; }")
    assert pg.errs == []


@needs_pw
def test_souris_ouvrir_un_outil_laisse_l_etat_vide_et_une_saisie_le_change(browser):
    """session neuve, DG puis RP ouverts, sans saisie : l'état reste « vide » (les outils écrivent leurs clés comme avant) ; un champ saisi, un Exemple : « n » ; le test par clé lit le contenu."""
    pg = shell(browser, 1366, 820, exemples=False)
    assert pg.evaluate("() => suiteSaveState()") == 'vide'
    fr = montre(pg, 'dg')
    clefs = pg.evaluate("() => ['flight_set_v1', 'datacard_state_v1'].map(k => localStorage.getItem(k) !== null)")
    assert clefs == [True, True]                                              # ce que l'outil écrit ne change pas
    assert pg.evaluate("() => [suiteSaveState(), SUITE.sv.st]") == ['vide', 'vide']
    rp_ouvert(pg)
    assert pg.evaluate("() => ['flight_set_v1', 'route_set_v1', 'route_state_v1', 'mp_theatre_v1'].map(k => localStorage.getItem(k) !== null)") == [True] * 4
    assert pg.evaluate("() => [suiteSaveState(), SUITE.sv.st]") == ['vide', 'vide']
    pg.evaluate("(t) => MP_OPEN_MODULE(t)", 'fc')
    attendre(pg, "(() => { const f = document.getElementById('iframe-fc'); return !!f && f.style.display !== 'none' && activeModule === 'fc' && !!localStorage.getItem('fc_state_v1'); })()", 'FC ouvert, son état écrit', delai=60000, polling=100)
    assert pg.evaluate("() => [suiteSaveState(), SUITE.sv.st]") == ['vide', 'vide']
    # le test par clé : un contenu le change, la forme inattendue compte comme du contenu
    r = pg.evaluate("""() => { const k = (key, v) => { const was = localStorage.getItem(key); localStorage.setItem(key, typeof v === 'string' ? v : JSON.stringify(v)); const e = suiteKeyEmpty(key); if (was === null) localStorage.removeItem(key); else localStorage.setItem(key, was); return e; };
      const carte = () => JSON.parse(localStorage.getItem('datacard_state_v1')).cards[0];
      const dg = (f) => { const d = JSON.parse(localStorage.getItem('datacard_state_v1')); f(d.cards[0], d); return k('datacard_state_v1', d); };
      return {
        flightsVide: k('flight_set_v1', { format: 'x', flights: [] }), flightsPlein: k('flight_set_v1', { format: 'x', flights: [{}] }),
        routeVide: k('route_state_v1', { name: '', points: [], refs: [] }), routeNom: k('route_state_v1', { name: 'A', points: [], refs: [] }), routePoint: k('route_state_v1', { name: '', points: [{}], refs: [] }), routeRef: k('route_state_v1', { name: '', points: [], refs: [{}] }),
        jeuVide: k('route_set_v1', { routes: [{ rid: 'a1', name: '', points: [] }, { rid: 'b2', name: '  ', points: [] }] }), jeuPlein: k('route_set_v1', { routes: [{ rid: 'a1', name: '', points: [] }, { rid: 'b2', name: 'X', points: [] }] }),
        fcSel: k('fc_state_v1', { v: 2, sel: { f: 3, u: 1 } }), fcAutre: k('fc_state_v1', { v: 2, sel: { f: 0, u: 0 }, open: ['a'] }),
        theatre: k('mp_theatre_v1', { theatre: 'Syria' }), inconnue: k('briefing_state_v2', { meta: {} }), illisible: k('flight_set_v1', '{pas du json'),
        dgIntact: dg(() => {}), dgIndicatif: dg(c => { c.flight.callsign = 'ALPHA'; }), dgNotes: dg(c => { c.notes = 'x'; }), dgNombre: dg(c => { c.flight.count = 2; }), dgHeure: dg(c => { c.times[0].value = '08:00'; }),
        dgClasse: dg(c => { c.meta.classification = 'secret'; }), dgUnites: dg(c => { c.units.mass = 'lb'; }), dgMode: dg((c, d) => { d.mode = 'night'; }), dgDeux: dg((c, d) => { d.cards.push(structuredClone(c)); }), dgCle: dg(c => { c.autre = 1; }) }; }""")
    assert r['flightsVide'] and not r['flightsPlein'] and not r['illisible'] and not r['inconnue']
    assert r['routeVide'] and not r['routeNom'] and not r['routePoint'] and not r['routeRef'] and r['jeuVide'] and not r['jeuPlein']
    assert r['fcSel'] and not r['fcAutre'] and r['theatre']
    assert r['dgIntact'] and r['dgUnites'] and r['dgMode']                       # un réglage (unités, jour / nuit) n'est pas un contenu
    assert not any(r[x] for x in ('dgIndicatif', 'dgNotes', 'dgNombre', 'dgHeure', 'dgClasse', 'dgDeux', 'dgCle')), r
    # une première saisie : « n »
    fr = montre(pg, 'dg')
    assert fr.evaluate("""() => { const i = [...document.querySelectorAll('input')].find(x => x.placeholder === 'Nom de l’opération' || x.placeholder === "Nom de l'opération"); if (!i) return false; i.value = 'STEPPE WIND'; i.dispatchEvent(new Event('input', { bubbles: true })); return true; }""")
    attendre(pg, "SUITE.sv.st === 'n'", 'une saisie : jamais sauvegardé', lu="SUITE.sv.st", delai=15000, polling=100)
    # un Exemple, sur une session neuve : « n » comme avant
    pg2 = shell(browser, 1366, 820, exemples=False)
    exemple(pg2, 'mc')
    attendre(pg2, "SUITE.sv.st === 'n'", 'un Exemple : jamais sauvegardé', lu="SUITE.sv.st", delai=15000, polling=100)
    # un fichier ouvert : « s » (la référence est prise), même vide
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_souris_la_region_annoncee_dit_la_phrase_une_seule_fois_dans_le_shell(browser):
    """Une région role="status" aria-live="polite", masquée à l'œil (pas display:none), sur l'accueil ; elle reçoit la phrase quand l'état change, jamais à chaque recalcul ; vide pour « vide » ;
    dans le shell, l'outil affiché ne crée pas la sienne : une seule région non vide entre l'accueil et l'outil ; le mot et la ligne gardent leur aria-hidden."""
    pg = shell(browser, 1366, 820, exemples=False)
    region = "() => { const r = document.getElementById('mp-sv-live'); if (!r) return null; const cs = getComputedStyle(r), b = r.getBoundingClientRect(); return { role: r.getAttribute('role'), live: r.getAttribute('aria-live'), disp: cs.display, vis: cs.visibility, w: b.width, h: b.height, texte: r.textContent }; }"
    statuts = "() => [...document.querySelectorAll('[role=status]')].filter(e => /sauvegard/i.test(e.textContent)).length"
    h = pg.evaluate(region)
    assert h and h['role'] == 'status' and h['live'] == 'polite' and h['disp'] != 'none' and h['vis'] != 'none' and h['w'] <= 1 and h['h'] <= 1 and h['texte'] == '', h
    fr = montre(pg, 'dg')
    assert fr.evaluate("() => document.documentElement.classList.contains('mp-in-shell')") is True
    assert fr.evaluate(region) is None                                           # dans le shell, l'outil ne crée pas de région
    for sel in ('#btn-save .mp-sv-word', '.mp-sv-line'):
        assert fr.evaluate("(s) => { const e = document.querySelector(s); return !e || e.getAttribute('aria-hidden') === 'true'; }", sel)
    assert pg.evaluate("() => document.getElementById('mp-sv-hub').getAttribute('aria-hidden')") == 'true'
    exemple(pg, 'mc')
    attendre(pg, "SUITE.sv.st === 'n'", 'un Exemple : jamais sauvegardé', lu="SUITE.sv.st", delai=15000, polling=100)
    attendre(pg, "document.getElementById('mp-sv-live').textContent === 'Jamais sauvegardé'", 'la phrase à l\'accueil', lu="document.getElementById('mp-sv-live').textContent", delai=15000, polling=100)
    attendre(fr, "(() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'), w = b && b.querySelector('.mp-sv-word'); return !!w && w.textContent === 'Jamais sauvegardé'; })()", 'la phrase dans l\'outil', delai=15000, polling=100)
    assert pg.evaluate(statuts) + fr.evaluate(statuts) == 1 and fr.evaluate("() => !document.getElementById('mp-sv-live')")
    # jamais à chaque recalcul : cinq recalculs sans changement, aucune écriture dans la région
    pg.evaluate("() => { window.__muts = 0; new MutationObserver(m => { window.__muts += m.length; }).observe(document.getElementById('mp-sv-live'), { childList: true, characterData: true, subtree: true }); }")
    for _ in range(5):
        pg.evaluate("() => suiteSaveRecalc()")
        attendre_images(pg, 2)       # le recalcul est synchrone : aucune écriture ne doit suivre
    assert pg.evaluate("() => window.__muts") == 0
    # un changement d'état : la nouvelle phrase, et toujours une seule région qui parle
    pg.evaluate("() => { localStorage.setItem('mp_work_saved_v1', JSON.stringify({ sig: '00000000:0', at: 1, dirtyAt: null })); suiteSaveRecalc(); }")
    attendre(pg, "SUITE.sv.st === 'u'", 'non sauvegardé', lu="SUITE.sv.st", delai=15000, polling=100)
    attendre(pg, "document.getElementById('mp-sv-live').textContent.indexOf('Non sauvegardé') === 0", 'la phrase « Non sauvegardé… »', lu="document.getElementById('mp-sv-live').textContent", delai=15000, polling=100)
    assert pg.evaluate("() => window.__muts") >= 1
    assert pg.evaluate(statuts) + fr.evaluate(statuts) == 1
    # « vide » : la région est vide
    pg.evaluate("() => { SUITE_KEYS.forEach(k => localStorage.removeItem(k)); localStorage.removeItem('mp_work_saved_v1'); suiteSaveRecalc(); }")
    attendre(pg, "SUITE.sv.st === 'vide'", 'vide', lu="SUITE.sv.st", delai=15000, polling=100)
    attendre(pg, "document.getElementById('mp-sv-live').textContent === ''", 'la région est vide', lu="document.getElementById('mp-sv-live').textContent", delai=15000, polling=100)
    assert pg.errs == []


@needs_pw
def test_souris_un_outil_hors_du_shell_garde_sa_region(browser):
    """Hors du shell (la classe mp-in-shell absente), l'outil crée sa région role="status" et y écrit la phrase une seule fois par changement."""
    pg = shell(browser, 1366, 820, exemples=False)
    fr = montre(pg, 'dg')
    exemple(pg, 'mc')
    attendre(pg, "SUITE.sv.st === 'n'", 'un Exemple : jamais sauvegardé', lu="SUITE.sv.st", delai=15000, polling=100)      # l'état que le shell pousse à l'outil est celui qu'on lui donne ensuite
    fr.evaluate("() => document.documentElement.classList.remove('mp-in-shell')")
    fr.evaluate("() => MP_SAVE_STATE('n', 'Jamais sauvegardé')")
    assert fr.evaluate("() => { const r = document.getElementById('mp-sv-live'); return [r.getAttribute('role'), r.getAttribute('aria-live'), r.textContent]; }") == ['status', 'polite', 'Jamais sauvegardé']
    fr.evaluate("() => { window.__m = 0; new MutationObserver(m => { window.__m += m.length; }).observe(document.getElementById('mp-sv-live'), { childList: true, characterData: true, subtree: true }); MP_SAVE_STATE('n', 'Jamais sauvegardé'); }")
    assert fr.evaluate("() => window.__m") == 0
    fr.evaluate("() => MP_SAVE_STATE('vide', '')")
    assert fr.evaluate("() => document.getElementById('mp-sv-live').textContent") == ''
    fr.evaluate("() => document.documentElement.classList.add('mp-in-shell')")


@needs_pw
@pytest.mark.parametrize('th,couleur', [('cw-soviet', '#809766'), ('modern-east', '#86906c')])
def test_souris_les_derniers_textes_pales_tiennent_4_5(browser, th, couleur):
    """Soviet et Modern Eastern Bloc, DG (.snap-tag, .rt-u, l'en-tête du tableau d'emport), FC (.rt-sub), 4,5 : 1 au moins contre chaque arrêt du fond réel ; la teinte et la saturation ne bougent pas (luminosité seule)."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ('dg', 'fc'))
    theme(pg, frs, th)
    echecs = []
    ancien = {'cw-soviet': '#5a6a48', 'modern-east': '#6a7256'}[th]
    for tid, sel, nom in (('dg', '.snap-tag', 'étiquette'), ('dg', '.rt-u', "nombre d'unités"), ('dg', '.lo-tab th', "en-tête d'emport"), ('fc', '.rt-sub', 'sous-titre de poste')):
        fr = montre(pg, tid)
        if tid == 'dg' and sel == '.rt-u':
            fr.evaluate("() => { const b = document.querySelector('.ui-tabbar [data-tab=\"radio\"]'); if (b && b.offsetWidth) b.click(); }")
        r = mesure(echecs, fr, tid, th, nom, sel, attendu=couleur)
        if r:
            hs = lambda x: __import__('colorsys').rgb_to_hls(*[int(x[i:i + 2], 16) / 255 for i in (1, 3, 5)])      # noqa: E731
            a, b = hs(ancien), hs(couleur)
            note(echecs, abs(a[0] - b[0]) < .02 and abs(a[2] - b[2]) < .05 and b[1] > a[1], '%s %s : teinte ou saturation changées (%s -> %s)' % (tid, th, ancien, couleur))
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Au toucher, 390 x 844
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
LABELS = """() => { const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ checkVisibilityCSS: true, contentVisibilityAuto: true }); };
  const items = [];
  document.querySelectorAll('input[type=checkbox], input[type=radio]').forEach(c => { if (!vis(c)) return; const l = c.closest('label'); const ir = R(c), lr = R(l || c);
    items.push({ nom: (c.id || c.className || c.name || '?') + '', label: !!l, case: [Math.round(ir.w), Math.round(ir.h)], zone: [Math.round(lr.w * 10) / 10, Math.round(lr.h * 10) / 10], rect: lr, el: l || c }); });
  const chev = [];
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) { if (items[i].el === items[j].el) continue; const a = items[i].rect, b = items[j].rect;
    if (a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5) chev.push(items[i].nom + ' x ' + items[j].nom); }
  return { n: items.length, courtes: items.filter(x => !x.label || x.zone[0] < 43.5 || x.zone[1] < 43.5).map(x => x.nom + ' ' + x.zone.join('x')), chev: chev,
    cases: [...new Set(items.map(x => x.case.join('x')))], debord: document.documentElement.scrollWidth > innerWidth + 1 }; }"""


def ouvre_tout(fr):
    fr.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = true; })")
    attendre_details_ouverts(fr)


@needs_pw
def test_toucher_les_cases_et_les_reperes_repondent_sur_44_px(browser):
    """au toucher, la zone de toucher de chaque case et de chaque radio (le libellé) mesure 44 x 44 au moins, la case garde sa taille, deux zones ne se chevauchent jamais, aucun défilement horizontal neuf ;
    les repères du RP (30 et 24 px) ont une zone invisible de 44 x 44 centrée, le dessin inchangé ; les repères d'aérodrome n'en ont pas."""
    pg = shell(browser, 390, 844, touch=True)
    echecs = []
    tailles = {}
    for tid, cases in (('fc', {'18x18'}), ('rs', {'14x14'}), ('dg', {'22x22'}), ('bg', {'15x15'})):
        fr = montre(pg, tid)
        onglets = fr.evaluate("() => [...document.querySelectorAll('.ui-tabbar [role=tab]')].filter(b => b.offsetWidth).map(b => b.dataset.tab)") or [None]
        for onglet in onglets:
            if onglet:
                fr.evaluate("(t) => document.querySelector('.ui-tabbar [data-tab=\"' + t + '\"]').click()", onglet)
                attendre_onglet(fr, onglet)
            ouvre_tout(fr)
            r = fr.evaluate(LABELS)
            note(echecs, not r['courtes'], '%s %s : zones trop petites %s' % (tid, onglet, r['courtes'][:4]))
            note(echecs, not r['chev'], '%s %s : zones qui se chevauchent %s' % (tid, onglet, r['chev'][:4]))
            note(echecs, not r['debord'], '%s %s : défilement horizontal' % (tid, onglet))
            note(echecs, set(r['cases']) <= cases, '%s %s : la case a changé de taille %s' % (tid, onglet, r['cases']))
            if r['n']:
                tailles.setdefault(tid, set()).update(r['cases'])
    assert set(tailles) == {'fc', 'rs', 'dg', 'bg'}, tailles                       # chaque outil a montré au moins une case
    assert tailles['fc'] == {'18x18'} and tailles['rs'] == {'14x14'} and tailles['dg'] == {'22x22'} and tailles['bg'] == {'15x15'}, tailles
    # le BG au format Avancé : les cases de la table radio (16 px) et celles des aérodromes
    fr = montre(pg, 'bg')
    fr.evaluate("() => setFormat('full')")
    attendre(fr, "state.meta.format === 'full' && !previewTimer", 'le format complet posé', lu="[state.meta.format, !!previewTimer]"); attendre_images(fr, 2)
    for onglet in ('mission', 'radio'):
        fr.evaluate("(t) => document.querySelector('.ui-tabbar [data-tab=\"' + t + '\"]').click()", onglet)
        attendre_onglet(fr, onglet)
        ouvre_tout(fr)
        r = fr.evaluate(LABELS)
        note(echecs, not r['courtes'] and not r['chev'] and not r['debord'], 'bg avancé %s : %s' % (onglet, r))
    # les repères du RP
    rp = rp_ouvert(pg)
    rp.evaluate("() => { document.querySelector('.ui-tabbar [data-tab=\"refs\"]').click(); }")
    rp.evaluate("() => { S.refs.length = 0; S.refs.push({ lat: S.points.length ? S.points[0].lat : 41.9, lon: S.points.length ? S.points[0].lon + 0.2 : 42.2, name: 'REF1' }); __RP.map.fitBounds(L.latLngBounds(S.points.map(p => [p.lat, p.lon]).concat([[S.refs[0].lat, S.refs[0].lon]])).pad(0.3), { animate: false }); }")
    attendre(rp, "!!document.querySelector('.wp-icon') && !!document.querySelector('.rf-icon')", 'les repères et les références dessinés sur la carte', lu="[document.querySelectorAll('.wp-icon').length, document.querySelectorAll('.rf-icon').length]"); attendre_vue_stable(rp)
    m = rp.evaluate("""() => { const o = {}; document.querySelectorAll('.leaflet-marker-icon').forEach(m => { const k = ['wp-icon', 'rf-icon', 'af-icon'].find(c => m.classList.contains(c)); if (!k) return; const r = m.getBoundingClientRect(); if (!r.width) return;
      const p = getComputedStyle(m, '::before'); o[k] = o[k] || { n: 0, w: Math.round(r.width), h: Math.round(r.height), pw: p.width, ph: p.height, pc: p.content, pos: p.position }; o[k].n++; }); return o; }""")
    note(echecs, 'wp-icon' in m and 'rf-icon' in m, 'repères du RP absents : %s' % m)
    for k, (w, h) in (('wp-icon', (30, 30)), ('rf-icon', (24, 24))):
        if k in m:
            note(echecs, (m[k]['w'], m[k]['h']) == (w, h) and m[k]['pw'] == '44px' and m[k]['ph'] == '44px' and m[k]['pos'] == 'absolute', '%s : %s' % (k, m[k]))
    if 'af-icon' in m:
        note(echecs, m['af-icon']['w'] <= 14 and m['af-icon']['pw'] != '44px', 'af-icon : %s' % m['af-icon'])
    # le centre de la zone est le centre du repère, et un toucher sur un coin de la zone atteint le repère
    cible = rp.evaluate("""() => { const m = [...document.querySelectorAll('.wp-icon')].find(e => e.getBoundingClientRect().width); if (!m) return null; const r = m.getBoundingClientRect(), c = [r.left + r.width / 2, r.top + r.height / 2];
      const hit = (dx, dy) => { const e = document.elementFromPoint(c[0] + dx, c[1] + dy); return !!e && (e === m || m.contains(e)); };
      return { centre: hit(0, 0), coin: hit(20, 20), hors: hit(30, 30) }; }""")
    note(echecs, cible is not None and cible['centre'] and cible['coin'] and not cible['hors'], 'la zone de toucher du point de route : %s' % cible)
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
def test_toucher_la_barre_du_bas_porte_un_trace_par_onglet_et_sa_hauteur_ne_bouge_pas(browser):
    """un SVG au trait dans chaque .tab-ico du BG (11), du DG (7) et du RP (4), les tracés de la table, rien d'autre dans le pictogramme ; la barre fait 68 px, chaque onglet au moins 44 px,
    le pictogramme 20 px de haut ; la couleur suit l'onglet."""
    pg = shell(browser, 390, 844, touch=True)
    echecs = []
    mesures = {}
    for tid, nb in (('bg', 11), ('dg', 7), ('rp', 4)):
        fr = montre(pg, tid) if tid != 'rp' else rp_ouvert(pg)
        r = fr.evaluate("""() => { const bar = document.querySelector('.ui-tabbar'), bs = [...bar.querySelectorAll('[role=tab]')].filter(b => b.offsetWidth);
          return { h: bar.getBoundingClientRect().height, tabs: bs.map(b => { const i = b.querySelector('.tab-ico'), s = i.querySelector('svg'), cs = getComputedStyle(s), ci = getComputedStyle(i);
            return { id: b.dataset.tab, nodes: i.childNodes.length, svg: !!s, vb: s && s.getAttribute('viewBox'), w: s && s.getAttribute('width'), sw: s && s.getAttribute('stroke-width'), stroke: s && cs.stroke, color: getComputedStyle(b).color,
              inner: s && s.innerHTML.replace(/><\\/(path|circle|rect)>/g, '/>'), boite: i.getBoundingClientRect().height, flex: ci.display, th: b.getBoundingClientRect().height, texte: i.textContent, cur: b.classList.contains('current') }; }) }; }""")
        mesures[tid] = (r['h'], sorted(set(round(t['th'], 1) for t in r['tabs'])), sorted(set(t['boite'] for t in r['tabs'])))
        note(echecs, abs(r['h'] - 68) < 0.01, '%s : barre de %s px' % (tid, r['h']))
        note(echecs, len(r['tabs']) == (7 if tid == 'bg' else nb), '%s : %d onglets' % (tid, len(r['tabs'])))
        for t in r['tabs']:
            exp = ICONS[MAP[tid][t['id']]]
            note(echecs, t['svg'] and t['nodes'] == 1 and t['texte'] == '' and t['vb'] == '0 0 24 24' and t['w'] == '20' and t['sw'] == '1.75' and t['inner'] == exp, '%s %s : le tracé' % (tid, t['id']))
            note(echecs, t['boite'] == 20 and t['flex'] == 'flex' and t['th'] >= 44, '%s %s : boîte %s, onglet %s' % (tid, t['id'], t['boite'], t['th']))
            note(echecs, t['stroke'] == t['color'], '%s %s : le trait suit la couleur de l\'onglet (%s / %s)' % (tid, t['id'], t['stroke'], t['color']))
    # le BG compte onze onglets, dont sept visibles par format
    fr = montre(pg, 'bg')
    assert fr.evaluate("() => document.querySelectorAll('.ui-tabbar .tab-ico svg').length") == 11
    assert pg.errs == []
    assert not echecs, '\n'.join(echecs) + '\n' + repr(mesures)


@needs_pw
@pytest.mark.parametrize('th,couleur', [('cw-soviet', '#809766'), ('modern-east', '#86906c')])
def test_toucher_les_onglets_du_bas_et_ceux_de_recon_station_tiennent_4_5(browser, th, couleur):
    """à 390 px, l'onglet inactif de la barre du bas (BG, DG, RP) et celui de la barre de Recon Station : 4,5 : 1 au moins contre chaque arrêt du fond ; l'onglet actif (encre sur ambre) ne change pas."""
    pg = shell(browser, 390, 844, touch=True)
    frs = ouvre(pg, ('bg', 'dg', 'rp', 'rs'))
    theme(pg, frs, th)
    echecs = []
    for tid in ('bg', 'dg', 'rp'):
        fr = montre(pg, tid)
        fr.add_style_tag(content=CSS_FIGE)
        mesure(echecs, fr, tid, th, 'onglet inactif', '.ui-tabbar > [role=tab]:not(.current)', attendu=couleur)
        mesure(echecs, fr, tid, th, 'libellé inactif', '.ui-tabbar > [role=tab]:not(.current) > span:last-child', attendu=couleur)
    fr = montre(pg, 'rs')
    mesure(echecs, fr, 'rs', th, 'onglet inactif', '.tab-btn:not(.active)', attendu=couleur)
    mesure(echecs, fr, 'rs', th, 'onglet actif', '.tab-btn.active', attendu=None)
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
def test_souris_rien_ne_bouge_a_la_souris(browser):
    """à la souris, les zones des cases gardent leur taille d'avant (aucune n'atteint 44 px par la règle du toucher) et les repères du RP n'ont pas de zone élargie."""
    pg = shell(browser, 1366, 820)
    fr = montre(pg, 'fc')
    ouvre_tout(fr)
    r = fr.evaluate(LABELS)
    assert r['n'] > 0 and r['cases'] == ['18x18'] and any(x for x in r['courtes']), r
    assert fr.evaluate("() => { const l = document.querySelector('input[data-k=prn]').closest('label'); return getComputedStyle(l).display; }") != ''
    fr = montre(pg, 'rs')
    ouvre_tout(fr)
    r = fr.evaluate(LABELS)
    assert r['cases'] == ['14x14'] and r['courtes'], r                                  # le libellé de la case, 17 px de haut, comme avant
    rp = rp_ouvert(pg)
    rp.evaluate("() => { S.points.push({ lat: 41.9, lon: 42.0, name: 'A', alt: 100 }, { lat: 42.1, lon: 42.3, name: 'B', alt: 100 }); drawRoute(); __RP.map.setView([42, 42.15], 9, { animate: false }); }")
    attendre(rp, "!!document.querySelector('.wp-icon')", 'les repères dessinés sur la carte', lu="document.querySelectorAll('.wp-icon').length"); attendre_vue_stable(rp)
    m = rp.evaluate("() => { const m = document.querySelector('.wp-icon'); if (!m) return null; const p = getComputedStyle(m, '::before'); return [Math.round(m.getBoundingClientRect().width), p.content, p.width]; }")
    assert m is not None and m[0] == 30 and m[1] in ('none', 'normal') and m[2] != '44px', m
    assert pg.errs == []


AUTRES = """() => { const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ checkVisibilityCSS: true, contentVisibilityAuto: true }); };
  const zones = [];
  document.querySelectorAll('input[type=checkbox], input[type=radio]').forEach(c => { const l = c.closest('label'); if (l && vis(l) && !zones.some(z => z.l === l)) zones.push({ l: l, c: c }); });      /* le libellé, même quand la case elle-même est invisible (la case « point » de Recon Station) */
  const autres = [...document.querySelectorAll('button, a[href], input, select, textarea, summary, [role=button], [role=tab], label')].filter(vis);
  const mal = [];
  zones.forEach(z => { const a = R(z.l);
    autres.forEach(o => { if (o === z.l || z.l.contains(o) || o.contains(z.l) || o.closest('.ui-tabbar, .tab-bar, .toolbar')) return;       /* les barres fixes passent sur le contenu qui défile : pas une mise en page */ if (o.tagName === 'LABEL' && !o.querySelector('input[type=checkbox], input[type=radio]')) return;
      const b = R(o); if (a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5) mal.push((z.c.id || z.c.className || z.c.name) + ' x ' + o.tagName.toLowerCase() + '.' + (o.id || o.className)); }); });
  return { n: zones.length, mal: [...new Set(mal)] }; }"""


@needs_pw
def test_toucher_aucune_zone_de_case_ne_recouvre_un_autre_controle(browser):
    """Au toucher (390 x 844, Exemples chargés), dans chaque outil qui a des cases : la zone de chaque case ou radio (son libellé) ne recouvre aucun autre contrôle (bouton, lien, champ, liste, résumé, onglet, autre libellé de case) ;
    Recon Station : la case « point » et le bouton « ✕ » ont chacun leur zone de 44 px, la case et le bouton gardent leur taille, un toucher au bord droit de la zone prend la case."""
    pg = shell(browser, 390, 844, touch=True)
    echecs = []
    vus = {}
    for tid in ('bg', 'dg', 'fc', 'rs', 'hq'):
        fr = montre(pg, tid)
        onglets = fr.evaluate("() => [...document.querySelectorAll('.ui-tabbar [role=tab]')].filter(b => b.offsetWidth).map(b => b.dataset.tab)") or [None]
        for onglet in onglets:
            if onglet:
                fr.evaluate("(t) => document.querySelector('.ui-tabbar [data-tab=\"' + t + '\"]').click()", onglet)
                attendre_onglet(fr, onglet)
            ouvre_tout(fr)
            if tid == 'rs':                                                   # les lignes du cartouche : de quoi mesurer la ligne case + ✕
                fr.evaluate("() => { if (typeof STATE !== 'undefined' && STATE.cartouche && !STATE.cartouche.length) { STATE.cartouche.push({ label: 'A', point: true }, { label: 'B', point: false }); } if (typeof renderCartoucheEditor === 'function') renderCartoucheEditor(); }")
                attendre_images(fr, 2)       # renderCartoucheEditor est synchrone : les lignes du cartouche sont dessinées
            r = fr.evaluate(AUTRES)
            vus[tid] = vus.get(tid, 0) + r['n']
            note(echecs, not r['mal'], '%s %s : zones qui recouvrent un autre contrôle %s' % (tid, onglet, r['mal'][:5]))
    rp = rp_ouvert(pg)
    for onglet in ('route', 'refs', 'layers', 'nav'):
        rp.evaluate("(t) => document.querySelector('.ui-tabbar [data-tab=\"' + t + '\"]').click()", onglet)
        attendre_onglet(rp, onglet)
        ouvre_tout(rp)
        r = rp.evaluate(AUTRES)
        vus['rp'] = vus.get('rp', 0) + r['n']
        note(echecs, not r['mal'], 'rp %s : %s' % (onglet, r['mal'][:5]))
    assert vus.get('bg') and vus.get('dg') and vus.get('fc') and vus.get('rs'), vus                         # chaque outil a montré au moins une case (HQ : %s, RP : %s)
    # Recon Station : la ligne du cartouche
    fr = montre(pg, 'rs')
    ligne = fr.evaluate("""() => { const row = document.querySelector('.cartouche-row'); if (!row) return null; row.scrollIntoView({ block: 'center' }); const l = row.querySelector('.cartouche-point-toggle'), b = row.querySelector('.btn-remove-row'), m = row.querySelector('.point-marker');
      const a = l.getBoundingClientRect(), c = b.getBoundingClientRect(), mk = m.getBoundingClientRect(), rr = row.getBoundingClientRect();
      const e = document.elementFromPoint(a.right - 2, a.top + a.height / 2), f = document.elementFromPoint(c.left + 2, c.top + c.height / 2);
      return { zone: [Math.round(a.width), Math.round(a.height)], bouton: [Math.round(c.width), Math.round(c.height)], marque: [Math.round(mk.width), Math.round(mk.height)], ecart: c.left - a.right, bord: !!e && l.contains(e), boutonBord: !!f && (f === b || b.contains(f)),
        dans: c.right <= rr.right + 0.5, defile: document.documentElement.scrollWidth > innerWidth + 1 }; }""")
    assert ligne is not None, 'aucune ligne de cartouche'
    assert ligne['zone'] == [44, 44] and ligne['bouton'] == [44, 44] and ligne['marque'] == [28, 28] and ligne['ecart'] >= 0 and ligne['bord'] and ligne['boutonBord'] and ligne['dans'] and not ligne['defile'], ligne
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


@needs_pw
def test_toucher_la_zone_d_un_repere_passe_sous_l_heure_des_autres_et_reste_de_44_px_ailleurs(browser):
    """Au toucher (412 x 915, Exemples chargés, carte du Route Planner) : au centre de chaque heure visible (.wp-time), le toucher n'atteint jamais la zone élargie d'un AUTRE repère
    (l'heure, ou le point d'un autre repère, la reçoit) ; un repère que rien n'approche garde sa zone entière de 44 x 44 (ses quatre coins), un repère rogné par un voisin garde son dessin entier dans sa zone,
    et le dessin (point de 30 px, 24 px pour une référence) ne change pas."""
    pg = shell(browser, 412, 915, touch=True)
    rp = rp_ouvert(pg)
    rp.evaluate("() => { document.querySelector('.ui-tabbar [data-tab=\"route\"]').click(); }")
    attendre_onglet(rp, 'route')
    # quelques références, serrées contre les points : de quoi rogner d'autres zones
    rp.evaluate("""() => { const p = S.points; S.refs.length = 0; for (let k = 0; k < Math.min(3, p.length); k++) S.refs.push({ lat: p[k].lat + 0.01, lon: p[k].lon + 0.012, name: 'R' + k });
      if (typeof drawRefs === 'function') drawRefs(); }""")
    attendre(rp, "document.querySelectorAll('.rf-icon').length > 0", 'les références dessinées sur la carte', lu="document.querySelectorAll('.rf-icon').length"); attendre_vue_stable(rp)
    r = rp.evaluate("""() => {
      const marks = [...document.querySelectorAll('.wp-icon, .rf-icon')].filter(m => m.getClientRects().length);
      const mk = e => e && e.closest('.wp-icon, .rf-icon');
      const temps = [...document.querySelectorAll('.wp-time')].filter(e => e.getClientRects().length).map(e => {
        const b = e.getBoundingClientRect(), t = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2), own = e.closest('.wp-icon');
        const m = mk(t);
        return { texte: e.textContent.trim(), zoneAutre: !!m && m !== own && !t.closest('.wp-dot, .rf-dot, .wp-name, .wp-time') };
      });
      const mal = temps.filter(x => x.zoneAutre).map(x => x.texte);
      const coins = (m) => { const q = m.getBoundingClientRect(), cx = q.left + q.width / 2, cy = q.top + q.height / 2;
        return [[-20, -20], [20, -20], [-20, 20], [20, 20]].map(d => { const e = document.elementFromPoint(cx + d[0], cy + d[1]); return !!e && (e === m || m.contains(e)); }); };
      const lignes = marks.map(m => { const q = m.getBoundingClientRect(), cx = q.left + q.width / 2, cy = q.top + q.height / 2, e = document.elementFromPoint(cx, cy), d = m.querySelector('.wp-dot, .rf-dot');
        return { classe: m.classList.contains('wp-icon') ? 'wp' : 'rf', taille: [Math.round(q.width), Math.round(q.height)], rogne: !!m.style.getPropertyValue('--zone-clip'), coins: coins(m),
          marge: (m.style.getPropertyValue('--zone-clip').match(/[0-9.]+(?=px)/g) || []).map(Number), dessin: d && Math.round(d.offsetWidth) }; });
      return { n: temps.length, mal: mal, lignes: lignes };
    }""")
    assert r['n'] >= 4, r
    assert not r['mal'], 'une heure dont le centre est la zone d\'un autre repère : %s' % r['mal']
    entiers = [x for x in r['lignes'] if not x['rogne']]
    assert entiers, r
    assert all(x['taille'] in ([30, 30], [24, 24]) for x in r['lignes']), r['lignes']                                  # le dessin ne change pas
    assert all(x['dessin'] in (30, 24) for x in r['lignes']), r['lignes']
    pleins = [x for x in entiers if all(x['coins'])]
    assert pleins, 'aucun repère n\'a gardé sa zone entière de 44 x 44 : %s' % r['lignes']
    # un repère rogné par un voisin garde son dessin entier : chaque coupe tient dans la marge de 7 px (point de 30) ou de 10 px (référence de 24) entre la zone et le dessin
    assert any(x['rogne'] for x in r['lignes']), r['lignes']
    assert all(len(x['marge']) == 4 and max(x['marge']) <= (7 if x['classe'] == 'wp' else 10) + 0.01 for x in r['lignes'] if x['rogne']), r['lignes']
    assert pg.errs == []
