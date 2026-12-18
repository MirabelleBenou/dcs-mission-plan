"""Lot mp-lde-fichiers : « Ouvrir… » de la barre ne fait plus que le travail entier (un bouton simple, sans menu, sans chevron, le même texte et la même info-bulle qu'à l'accueil) ;
le fichier d'un outil et les imports d'un autre outil sont dans la boîte « Importer » de la section qui s'en sert (Route Planner : Route et Calques ; Flight Configurator : Groupes ; Datacard Generator : Datacards ;
Briefing Generator : 01 EN-TÊTE, avec la rangée Gabarits ; Recon Station : rien, l'image est dans « Image source »). La boîte est dépliée quand la section est vide, repliée sinon, sans mémoire.
Chaque bouton ouvre le bon sélecteur ou la bonne fenêtre. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau ; des règles, pas des faits du lot."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
OUVRIR = {'rp': '#btn-open', 'fc': '#btn-open', 'dg': '#btn-json-import', 'bg': '#btn-load', 'rs': '#btn-open'}
TIP = {'fr': 'Ouvrir un travail de Mission Plan (JSON)', 'en': 'Open a Mission Plan work file (JSON)'}
TXT = {'fr': 'Ouvrir…', 'en': 'Open…'}
SAUVER = {'rp': '#btn-save', 'fc': '#btn-save', 'dg': '#btn-json-export', 'bg': '#btn-save', 'rs': '#btn-save'}
# la boîte « Importer », son critère « section vide », ses boutons : (id, sélecteur de l'entrée de fichier ou None, fenêtre ouverte ou None)
BOITE = {
    'rp': ('#imp-route', "() => !S.points.length", [('#imp-route-file', '#file-open', None), ('#imp-route-multi', None, '#imp-modal')]),
    'fc': ('#fc-imp', "() => !S.flights.length", [('[data-act="imp-groups"]', None, '#imp-modal'), ('[data-act="imp-config"]', '#fc-in-open', None)]),
    'dg': ('#pk-imp', "() => isBlankDoc(doc)", [('[data-pack="imp-window"]', None, '#import-modal'), ('[data-pack="imp-file"]', '#file-load', None)]),
    'bg': ('#bg-imp', "() => !(state.meta.operation || '').trim() && !(state.meta.mission || '').trim() && !(state.meta.date || '').trim()", [('#bg-imp-brief', '#file-load', None)]),
}


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


CONTEXTS = []


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def ouvrir(br, outil, w=1280, h=800, lang='fr', touch=False, travail=False):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    c = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    CONTEXTS.append(c)
    c.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '%s'); } catch (e) {} })();" % lang)
    c.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(SHELL)
    attendre_shell(pg, 60000)
    if travail:
        exemple(pg, 'fl')
        exemple(pg, 'mc')
    pg.evaluate('(t) => openModule(t)', outil)
    fr = attendre_rp(pg) if outil == 'rp' else attendre_outil(pg, outil)
    pg.errs = errs
    return pg, fr


def visible(fr, sel):
    return fr.evaluate("(s) => { const e = document.querySelector(s); return !!e && !e.hidden && e.getClientRects().length > 0; }", sel)


@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg', 'bg', 'rs'])
def test_ouvrir_est_un_bouton_simple_pour_le_travail_entier(browser, outil, lang):
    """« Ouvrir… » : pas de menu, pas de chevron, le texte et l'info-bulle de l'accueil ; un clic demande au shell d'ouvrir le travail entier, et rien d'autre ne s'ouvre."""
    pg, fr = ouvrir(browser, outil, lang=lang)
    pg.evaluate("() => { window.__ouvertures = 0; window.MP_WORK_OPEN = () => { window.__ouvertures++; }; }")
    sel = OUVRIR[outil]
    lu = fr.evaluate("""(s) => { const b = document.querySelector(s); return { haspopup: b.getAttribute('aria-haspopup'), expanded: b.getAttribute('aria-expanded'), chev: !!b.querySelector('.dsp-chev'),
      texte: b.textContent.trim(), titre: b.title, aria: b.getAttribute('aria-label') }; }""", sel)
    assert lu['haspopup'] is None and lu['expanded'] is None and lu['chev'] is False, lu
    assert lu['texte'] == TXT[lang] and lu['titre'] == TIP[lang], lu
    fr.click(sel)
    attendre(pg, 'window.__ouvertures === 1', 'le shell a reçu la demande d\'ouvrir le travail entier', lu='window.__ouvertures')
    assert not fr.evaluate("() => !!document.querySelector('.tbm-panel, #op-panel')")
    assert pg.errs == []


@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg', 'bg', 'rs'])
def test_sauvegarder_reste_un_bouton_simple(browser, outil):
    pg, fr = ouvrir(browser, outil)
    lu = fr.evaluate("(s) => { const b = document.querySelector(s); return [b.getAttribute('aria-haspopup'), !!b.querySelector('.dsp-chev'), b.title]; }", SAUVER[outil])
    assert lu[0] is None and lu[1] is False and lu[2] == 'Sauvegarder tout le travail de Mission Plan (JSON)', lu


@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg', 'bg'])
@pytest.mark.parametrize('travail', [False, True])
def test_la_boite_importer_suit_le_contenu_de_la_section(browser, outil, travail):
    """Dépliée quand la section est vide, repliée sinon ; l'état de pliage ne se garde pas d'une page à l'autre."""
    pg, fr = ouvrir(browser, outil, travail=travail)
    boite, vide, _ = BOITE[outil]
    attendre(fr, "!!document.querySelector('%s')" % boite, 'la boîte Importer posée')
    vide_ = fr.evaluate(vide)
    if not travail:
        assert vide_ is True
    assert fr.evaluate("(s) => document.querySelector(s).open", boite) == vide_
    # le titre de la boîte et le nombre de boutons
    assert fr.evaluate("(s) => document.querySelector(s + ' > summary').textContent.trim()", boite) == 'Importer'
    assert fr.evaluate("(s) => document.querySelectorAll(s + ' .ui-impbtn').length", boite) == len(BOITE[outil][2])
    assert pg.errs == []


@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg', 'bg'])
def test_chaque_import_ouvre_le_bon_selecteur_ou_la_bonne_fenetre(browser, outil):
    pg, fr = ouvrir(browser, outil)
    boite, _, boutons = BOITE[outil]
    attendre(fr, "!!document.querySelector('%s')" % boite, 'la boîte Importer posée')
    fr.evaluate("(s) => { document.querySelector(s).open = true; if (document.querySelector('#editor > details.ed-section[data-section=\"header\"]')) document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open = true; }", boite)
    for bouton, entree, fenetre in boutons:
        sel = boite + ' ' + bouton if bouton.startswith('[') or bouton.startswith('#') is False else bouton
        if entree:
            with pg.expect_file_chooser() as fc:
                fr.click(sel)
            assert fc.value.element.evaluate('e => e.id') == entree[1:]
        else:
            fr.click(sel)
            attendre(fr, "(() => { const m = document.querySelector('%s'); return !!m && !m.hidden; })()" % fenetre, 'la fenêtre %s ouverte' % fenetre)
            fr.keyboard.press('Escape') if hasattr(fr, 'keyboard') else pg.keyboard.press('Escape')
            attendre(fr, "(() => { const m = document.querySelector('%s'); return !m || m.hidden; })()" % fenetre, 'la fenêtre %s fermée' % fenetre)
    assert pg.errs == []


def test_rp_la_section_calques_porte_son_import_toujours_visible(browser):
    pg, fr = ouvrir(browser, 'rp')
    assert fr.evaluate("() => !document.getElementById('sec-layers').hidden")
    fr.evaluate("() => { const d = document.getElementById('sec-layers'); if (d.getAttribute('data-open') !== 'true') d.querySelector('.ed-head').click(); }")
    with pg.expect_file_chooser() as fc:
        fr.click('#imp-layers-file')
    assert fc.value.element.evaluate('e => e.id') == 'file-open'
    assert pg.errs == []


def test_bg_un_briefing_importe_remplace_le_briefing(browser, tmp_path):
    """« Importer un briefing… » fait ce que « Ouvrir un briefing… » faisait : le fichier remplace le briefing en cours."""
    pg, fr = ouvrir(browser, 'bg')
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open = true; }")
    corps = fr.evaluate("() => { const s = structuredClone(state); s.meta.operation = 'OPERATION ESSAI'; return JSON.stringify(s); }")
    f = tmp_path / 'brief.json'
    f.write_text(corps, encoding='utf-8')
    with pg.expect_file_chooser() as fc:
        fr.click('#bg-imp-brief')
    fc.value.set_files(str(f))
    attendre(fr, "state.meta.operation === 'OPERATION ESSAI'", 'le briefing du fichier remplace le briefing', lu='state.meta.operation', delai=15000)
    assert pg.errs == []


def test_rs_plus_de_menu_et_l_image_se_prend_dans_image_source(browser):
    pg, fr = ouvrir(browser, 'rs')
    assert fr.evaluate("() => !!document.getElementById('file-source')")
    assert fr.evaluate("() => !document.querySelector('[data-k=\"image\"]')")
    assert pg.errs == []


@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg'])
def test_aux_deux_largeurs_la_boite_ne_deborde_pas(browser, outil):
    for w, h, touch in ((1280, 800, False), (390, 844, True)):
        pg, fr = ouvrir(browser, outil, w, h, touch=touch)
        boite = BOITE[outil][0]
        attendre(fr, "!!document.querySelector('%s')" % boite, 'la boîte posée')
        fr.evaluate("(s) => { document.querySelector(s).open = true; }", boite)
        r = fr.evaluate("""(s) => { const b = document.querySelector(s), q = b.getBoundingClientRect(), p = b.parentElement.getBoundingClientRect();
          return { gauche: q.left - p.left, droite: p.right - q.right, deborde: [...b.querySelectorAll('.ui-impbtn')].some(x => x.scrollWidth > x.clientWidth + 1), h: [...b.querySelectorAll('.ui-impbtn')].map(x => x.getBoundingClientRect().height) }; }""", boite)
        assert r['gauche'] >= -1 and r['droite'] >= -1 and r['deborde'] is False and min(r['h']) >= 44, r


# ---------------------------------------------------------------------------------------------------------------------------
# Le Field Manual dit le nouveau chemin, et chaque libellé qu'il cite existe dans l'outil (les légendes se vérifient au geste : le libellé est celui du bouton).
CHEMINS = [('route_planner', ['Importer une route…', 'Importer des routes du briefing, de HQ ou d’un paquet…', 'Importer des calques…', 'Import a route…', 'Import layers…']),
           ('flight_configurator', ['Importer des groupes du briefing, de HQ ou d’un paquet…', 'Importer une configuration…']),
           ('datacard_generator', ['Importer des datacards…', 'Importer d’un briefing, d’une route, de HQ ou d’un paquet…']),
           ('briefing_generator', ['Importer un briefing…', 'Nouveau depuis un gabarit…', 'Enregistrer comme gabarit…'])]


def test_le_field_manual_dit_les_nouveaux_chemins():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    for outil, libelles in CHEMINS:
        html = (ROOT / 'dist' / ('dcs_%s.html' % outil)).read_text(encoding='utf-8')
        for lib in libelles:
            assert lib in html, (outil, lib)
    for vieux in ('Ouvrir ▾', 'Open ▾', 'Ouvrir une route ou des calques', 'Open a route or layers', 'Ouvrir une configuration…', 'Ouvrir une datacard…', 'Ouvrir un briefing…', 'Ouvrir une image…'):
        assert vieux not in fm, vieux
    for neuf in ('Importer des calques…', 'Importer une route…', 'Importer des datacards…', 'Importer une configuration…', 'Importer des groupes du briefing, de HQ ou d’un paquet…', 'Importer un briefing…'):
        assert neuf in fm, neuf


# ---------------------------------------------------------------------------------------------------------------------------
# Addendum 2 : le profil Mission Map (sans shell), l'effet de chaque import, la vacuité (et non chaque rendu), le focus, un thème Cartes, le toucher.
FIXTURES = ROOT / 'tests' / 'fixtures'
ROUTE = {'format': 'dcs-route-v1', 'name': 'ESSAI', 'theatre': 'Caucasus', 'groundSpeed': 220,
         'points': [{'name': 'A', 'lat': 43.0, 'lon': 41.0, 'alt': 100, 'altRef': 'AGL'}, {'name': 'B', 'lat': 43.2, 'lon': 41.4, 'alt': 100, 'altRef': 'AGL'}]}


def fichier_route(dossier):
    f = dossier / 'route_essai.json'
    f.write_text(json.dumps(ROUTE), encoding='utf-8')
    return f


def paquet_fc(browser, dossier):
    """Un paquet de vol écrit par le Flight Configurator lui-même (l'exemple du Flight Leader), enregistré sous dossier/paquet.json ; rend le chemin et le nombre de groupes."""
    pg, fr = ouvrir(browser, 'fc', travail=True)
    n = fr.evaluate('() => S.flights.length')
    assert n >= 1
    fr.click('#btn-export')
    with pg.expect_download(timeout=30000) as dl:
        fr.click('#fn-go')
    f = dossier / 'paquet.json'
    dl.value.save_as(str(f))
    return f, n


def test_profil_mission_map_ouvrir_retrouve_le_geste_d_avant(browser, tmp_path):
    """Sans shell, « Ouvrir » ouvre le sélecteur d'une route ou de calques (.json, .lua, .cf), avec le libellé et l'infobulle d'avant le lot ; une route .json se charge, des calques s'ajoutent. Hors profil, rien ne change."""
    out = tmp_path / 'mission_map.html'
    r = subprocess.run([sys.executable, '-B', str(ROOT / 'build_route_planner.py'), '--profile', 'mission-map', '--out', str(out)], cwd=str(tmp_path), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]
    for lang, txt in (('fr', 'Ouvrir'), ('en', 'Open')):
        c = browser.new_context(viewport={'width': 1280, 'height': 800}, locale=lang + '-' + lang.upper())
        CONTEXTS.append(c)
        c.add_init_script("try{localStorage.setItem('lang_v1','%s')}catch(e){}" % lang)
        pg = c.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.route('**/*', lambda rq: rq.continue_() if rq.request.url.startswith(('file:', 'data:', 'blob:')) else rq.abort())
        pg.goto('file://' + str(out))
        pg.wait_for_function('!!window.RPMM && !!window.__RP', timeout=30000)
        lu = pg.evaluate("() => { const b = document.getElementById('btn-open'); return [b.textContent.trim(), b.title, b.getAttribute('aria-label'), b.getAttribute('aria-haspopup'), document.getElementById('file-open').accept]; }")
        assert lu[0] == txt and 'CombatFlite' in lu[1] and lu[2] == lu[1] and lu[3] is None, lu
        with pg.expect_file_chooser() as fc:
            pg.click('#btn-open')
        assert fc.value.element.evaluate('e => e.id') == 'file-open'
        fc.value.set_files(str(fichier_route(tmp_path)))
        attendre(pg, '__RP.S.points.length > 0', 'la route du fichier chargée', lu='__RP.S.points.length', delai=15000)
        with pg.expect_file_chooser() as fc:
            pg.click('#btn-open')
        fc.value.set_files(str(FIXTURES / 'calque_battleground.json'))
        attendre(pg, '__RP.layers.length > 0', 'des calques ajoutés', lu='__RP.layers.length', delai=15000)
        assert errs == []
    # hors profil : « Ouvrir… » reste le travail entier (test_ouvrir_est_un_bouton_simple_pour_le_travail_entier)


def test_ouvrir_par_le_vrai_chemin_du_shell(browser):
    """Sans doublure de MP_WORK_OPEN : le clic sur « Ouvrir… » arrive au shell, qui ouvre son sélecteur de fichier du travail."""
    pg, fr = ouvrir(browser, 'rp')
    with pg.expect_file_chooser(timeout=10000) as fc:
        fr.click('#btn-open')
    assert fc.value.element.evaluate('e => e.tagName') == 'INPUT'
    assert pg.errs == []


def test_rp_chaque_import_fait_son_effet(browser, tmp_path):
    pg, fr = ouvrir(browser, 'rp')
    with pg.expect_file_chooser() as fc:
        fr.click('#imp-route-file')
    fc.value.set_files(str(fichier_route(tmp_path)))
    attendre(fr, '__RP.S.points.length > 0', 'la route chargée', lu='__RP.S.points.length', delai=15000)
    attendre(fr, "document.getElementById('imp-route').open === false", 'la boîte repliée : la route n\'est plus vide')
    with pg.expect_file_chooser() as fc:
        fr.evaluate("() => { const d = document.getElementById('sec-layers'); if (d.getAttribute('data-open') !== 'true') d.querySelector('.ed-head').click(); }")
        fr.click('#imp-layers-file')
    fc.value.set_files(str(FIXTURES / 'calque_battleground.json'))
    attendre(fr, '__RP.layers.length > 0', 'des calques ajoutés', lu='__RP.layers.length', delai=15000)
    # des routes d'un autre outil : la fenêtre commune, un paquet du Flight Configurator en fichier
    f, n = paquet_fc(browser, tmp_path)
    pg2, fr2 = ouvrir(browser, 'rp')
    fr2.click('#imp-route-multi')
    attendre(fr2, "!document.getElementById('imp-modal').hidden", 'la fenêtre d\'import ouverte')
    fr2.set_input_files('#imp-file-in', str(f))
    attendre(fr2, "!document.getElementById('imp-go').disabled", 'un groupe coché, « Importer » actif', delai=15000)
    fr2.click('#imp-go')
    attendre(fr2, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée')
    attendre(fr2, 'RSET.routes.length >= 1 && __RP.S.points.length >= 0', 'des routes entrées', lu='RSET.routes.length', delai=15000)
    assert pg.errs == [] and pg2.errs == []


def test_fc_chaque_import_fait_son_effet(browser, tmp_path):
    f, n = paquet_fc(browser, tmp_path)
    # une configuration (le paquet lui-même) : elle remplit les groupes d'un FC vide
    pg, fr = ouvrir(browser, 'fc')
    assert fr.evaluate('() => S.flights.length') == 0
    with pg.expect_file_chooser() as fc:
        fr.click('#fc-imp-config')
    fc.value.set_files(str(f))
    attendre(fr, 'S.flights.length >= 1', 'les groupes du fichier', lu='S.flights.length', delai=15000)
    # des groupes par la fenêtre commune, dans un autre FC vide : le focus revient dans la boîte (ou « + Ajouter »), jamais perdu
    pg2, fr2 = ouvrir(browser, 'fc')
    fr2.click('#fc-imp-groups')
    attendre(fr2, "!document.getElementById('imp-modal').hidden", 'la fenêtre ouverte')
    fr2.set_input_files('#imp-file-in', str(f))
    attendre(fr2, "!document.getElementById('imp-go').disabled", 'un groupe coché', delai=15000)
    fr2.click('#imp-go')
    attendre(fr2, "document.getElementById('imp-modal').hidden && S.flights.length >= 1", 'des groupes ajoutés et la fenêtre fermée', lu='S.flights.length', delai=15000)
    foc = fr2.evaluate("() => { const a = document.activeElement; return a ? [a.tagName, !!a.closest('#fc-imp'), a.id] : null; }")
    assert foc and foc[0] == 'SUMMARY' and foc[1], foc               # le focus n'est pas perdu : il est au résumé de la boîte, repliée
    assert pg.errs == [] and pg2.errs == []


def test_dg_chaque_import_fait_son_effet(browser, tmp_path):
    pg, fr = ouvrir(browser, 'dg')
    doc = fr.evaluate("() => { const d = JSON.parse(JSON.stringify(doc)); d.cards[0].flight.callsign = 'ZZ1'; return d; }")
    f = tmp_path / 'cartes.json'
    f.write_text(json.dumps(doc), encoding='utf-8')
    with pg.expect_file_chooser() as fc:
        fr.click('#pk-imp-file')
    fc.value.set_files(str(f))
    attendre(fr, "doc.cards.some(c => c.flight.callsign === 'ZZ1')", 'la datacard du fichier ouverte', lu='doc.cards.map(c => c.flight.callsign)', delai=15000)
    # la fenêtre d'import du DG s'ouvre sur un briefing, une route, HQ ou un paquet
    fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
    fr.click('#pk-imp-window')
    attendre(fr, "!document.getElementById('import-modal').hidden", 'la fenêtre d\'import du DG ouverte')
    assert pg.errs == []


@pytest.mark.parametrize('outil', ['rp', 'fc', 'dg', 'bg'])
def test_la_boite_suit_la_vacuite_et_non_chaque_rendu(browser, outil):
    """Chargement : l'ajout de contenu replie, tout effacer déplie ; un pliage à la main tient tant que la vacuité ne change pas, même après des rendus ; le focus du résumé survit à un rendu."""
    pg, fr = ouvrir(browser, outil)
    boite, vide, _ = BOITE[outil]
    attendre(fr, "!!document.querySelector('%s')" % boite, 'la boîte posée')
    ouvert = "(s) => document.querySelector(s).open"
    assert fr.evaluate(ouvert, boite) is True
    # un contenu : la section n'est plus vide, la boîte se replie
    if outil == 'rp':
        fr.evaluate("() => { addWaypoint(35.0, 36.0, 'A'); }") if fr.evaluate("() => typeof addWaypoint === 'function'") else fr.evaluate("() => { S.points.push({ nom: 'A', lat: 35, lon: 36, alt: 0, ref: 'AGL' }); renderAll(); }")
    elif outil == 'fc':
        fr.evaluate("() => addFlight()")
    elif outil == 'dg':
        fr.evaluate("() => { curCard().flight.callsign = 'ZZ1'; renderAll(); }")
    else:
        fr.evaluate("() => { state.meta.operation = 'OP'; persistState(); }")
    attendre(fr, "document.querySelector('%s').open === false" % boite, 'la boîte repliée : la section n\'est plus vide', delai=15000)
    # un pliage manuel tient : on déplie à la main, des rendus s'enchaînent sans changer la vacuité
    fr.evaluate("(s) => { document.querySelector(s).open = true; }", boite)
    fr.focus(boite + ' > summary')
    for _ in range(3):
        if outil == 'rp':
            fr.evaluate('() => renderAll()')
        elif outil == 'fc':
            fr.evaluate('() => renderLeft()')
        elif outil == 'dg':
            fr.evaluate("() => { curCard().flight.callsign += 'X'; renderAll(); }")
        else:
            fr.evaluate("() => { state.meta.operation += 'X'; persistState(); }")
    assert fr.evaluate(ouvert, boite) is True, 'un pliage à la main ne tient pas'
    if outil in ('fc', 'dg'):
        assert fr.evaluate("(s) => document.activeElement === document.querySelector(s + ' > summary')", boite), 'le focus du résumé ne survit pas au rendu'
    assert pg.errs == []


@pytest.mark.parametrize('theme', ['cartes-jour', 'cartes-nuit'])
def test_cartes_la_tete_de_la_boite_est_une_sous_tete_et_le_summary_fait_44_px_au_toucher(browser, theme):
    pg, fr = ouvrir(browser, 'dg', 390, 844, touch=True)
    pg.evaluate('(t) => setTheme(t)', theme)
    attendre(fr, "!!document.querySelector('#pk-imp')", 'la boîte posée')
    fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
    r = fr.evaluate("""() => { const s = document.querySelector('#pk-imp > summary'), sp = s.querySelector('span'), c = getComputedStyle(sp), q = s.getBoundingClientRect();
      return { fs: c.fontSize, h: q.height, w: q.width, exp: s.getAttribute('aria-expanded') }; }""")
    assert r['fs'] == '13px' and r['exp'] is None, r
    assert r['h'] >= 44, r
