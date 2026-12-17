"""Lot mp-lde-fichiers : « Ouvrir… » de la barre ne fait plus que le travail entier (un bouton simple, sans menu, sans chevron, le même texte et la même info-bulle qu'à l'accueil) ;
le fichier d'un outil et les imports d'un autre outil sont dans la boîte « Importer » de la section qui s'en sert (Route Planner : Route et Calques ; Flight Configurator : Groupes ; Datacard Generator : Datacards ;
Briefing Generator : 01 EN-TÊTE, avec la rangée Gabarits ; Recon Station : rien, l'image est dans « Image source »). La boîte est dépliée quand la section est vide, repliée sinon, sans mémoire.
Chaque bouton ouvre le bon sélecteur ou la bonne fenêtre. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau ; des règles, pas des faits du lot."""
import json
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
