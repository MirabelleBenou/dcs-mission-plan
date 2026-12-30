"""Les outils se présentent : la description courte de chaque fiche de l'accueil, « Wing » sur la fiche d'HQ, la ligne « à qui va le fichier » de « Remettre mon vol » hors Ready Room, le lien de la signature, et la planche de l'accueil du manuel.
Joué sur le shell construit (dist/, chromium), sauf la planche (lecture du manuel construit). Les contrôles passent par le DOM (positions, tailles, contrastes), jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_accueil_stable, attendre_fenetre, attendre_outil, attendre_style_pose  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_contrastes_textes import CONTRASTE_SRGB_JS, THEMES  # noqa: E402
from test_partage_mission import APP, RR, SHELL_URL, contexte, page, rr_fini  # noqa: E402
from test_remettre_vol import RRPaquets, exemple, open_tool, ouvre, vol  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

FR = {'rs': 'Photos annotées pour le briefing, ou en PNG.', 'bg': 'Le briefing complet, en PDF, PNG ou kneeboard.', 'hq': 'Pose les vols dans le .miz final.',
      'fc': 'L’emport et les radios du vol, remis à HQ.', 'rp': 'La route du vol, reprise dans la datacard.', 'dg': 'La page du pilote, en PNG, PDF ou kneeboard.'}
EN = {'rs': 'Annotated photos for the briefing, or as PNG.', 'bg': 'The full briefing, as PDF, PNG or kneeboard.', 'hq': 'Puts the flights in the final .miz.',
      'fc': 'The flight’s loadout and radios, sent to HQ.', 'rp': 'The flight’s route, reused in the datacard.', 'dg': 'The pilot’s page, as PNG, PDF or kneeboard.'}
DESC = {'fr': FR, 'en': EN}
TIP = {'fr': 'Régler le wing dans HQ', 'en': 'Set up the wing in HQ'}
LIGNE = {'fr': 'À envoyer au Mission Commander, pour HQ. S’ouvre aussi dans Mission Map ↗, la carte en vol.',
         'en': 'Send it to the Mission Commander, for HQ. It also opens in Mission Map ↗, the in-flight map.'}
FAMILLE = 'https://mirabellebenou.github.io/'
LARGEURS = (1280, 1024, 820, 720, 390, 360)
GERE = {'managedBy': 'ready-room', 'wing': {'fullName': 'Wing', 'shortName': 'W'}, 'squadrons': []}
ROOT = Path(__file__).resolve().parents[1]

# les voisins de « Wing » sur la fiche d'HQ, et les descriptions coupées (la mesure de la maquette, les deux boutons de la fiche en plus)
MESURE = """() => { const c = document.querySelector('#card-hq'), b = c.querySelector('.hq-wing'), w = b.getBoundingClientRect(), R = c.getBoundingClientRect(), out = [];
  for (const s of ['.ptitle', '.tr-quoi', '.pdesc', '.cta', '.pstatus', '.logo']) {
    const e = c.querySelector(s);
    if (!e || getComputedStyle(e).display === 'none') continue;
    const r = document.createRange(); r.selectNodeContents(e);
    const boxes = [...r.getClientRects()];
    if (e.matches('button, .cta')) boxes.push(e.getBoundingClientRect());
    for (const x of boxes) if (x.width && x.left < w.right - 1 && x.right > w.left + 1 && x.top < w.bottom - 1 && x.bottom > w.top + 1) out.push('recouvre ' + s);
  }
  if (w.right > R.right + 1 || w.left < R.left - 1 || w.width < 30) out.push('sort de la fiche');
  for (const e of document.querySelectorAll('.print .pdesc')) if (e.scrollHeight > e.clientHeight + 1) out.push('coupée : ' + e.closest('.print').id);
  if (document.documentElement.scrollWidth > innerWidth) out.push('la page déborde');
  return [...new Set(out)]; }"""
# la zone ::after (posée sur la boîte intérieure du bouton, à son inset) et le corps du texte
CIBLE = """() => { const b = document.querySelector('#card-hq .hq-wing'), a = getComputedStyle(b, '::after');
  return { w: parseFloat(a.width), h: parseFloat(a.height), police: parseFloat(getComputedStyle(b).fontSize) }; }"""
WING_MODAL = "(() => { const f = document.getElementById('iframe-hq'), m = f && f.contentDocument && f.contentDocument.getElementById('wing-modal'); return !!m && !m.hidden; })()"
MASQUE = "document.querySelector('#card-hq .hq-wing').hidden"


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def poser(pg, theme):
    pg.evaluate('(t) => setTheme(t)', theme)
    attendre_style_pose(pg)
    attendre_accueil_stable(pg)


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_fiches_et_wing_sous_les_huit_themes(browser, lang):
    pg = page(contexte(browser, 1280, 900, lang=lang), SHELL_URL)
    rr_fini(pg)
    pg.evaluate(CONTRASTE_SRGB_JS)
    assert {k: pg.text_content('#card-%s .pdesc' % k) for k in DESC[lang]} == DESC[lang]
    b = pg.locator('#card-hq .hq-wing')
    assert b.inner_text().strip().lower() == 'wing'
    assert [b.get_attribute(a) for a in ('type', 'title', 'aria-label')] == ['button', TIP[lang], TIP[lang]]
    assert pg.evaluate("() => document.querySelector('#card-hq .cap-row').lastElementChild.className") == 'hq-wing'
    fautes = []
    for w in LARGEURS:
        pg.set_viewport_size({'width': w, 'height': 900})
        attendre_fenetre(pg, w, 900)
        for th in THEMES:
            poser(pg, th)
            fautes += ['%d %s : %s' % (w, th, f) for f in pg.evaluate(MESURE)]
            r = pg.evaluate("() => { const e = document.querySelector('#card-hq .hq-wing span'); return window.__contraste(e, getComputedStyle(e).color).ratio; }")
            if r < 4.5:
                fautes.append('%d %s : contraste %s' % (w, th, r))
    assert not fautes, '\n'.join(fautes)
    assert not pg.errs, pg.errs


@needs_pw
def test_cible_de_wing(browser):
    pg = page(contexte(browser, 1280, 900), SHELL_URL)
    for w in (1280, 360):
        pg.set_viewport_size({'width': w, 'height': 900})
        attendre_fenetre(pg, w, 900)
        for th in THEMES:
            poser(pg, th)
            c = pg.evaluate(CIBLE)
            assert c['w'] >= 44 and c['h'] >= 44 and c['police'] >= 12, (w, th, c)


def accueil(pg):
    pg.evaluate('() => goHub()')
    attendre(pg, "activeModule === null && document.getElementById('landing').style.display === ''", "l'accueil")


def wing_ouvert(pg):
    """La fenêtre du wing est à l'écran, seule, HQ affiché ; Échap la ferme et le focus va à « Wing » de la barre."""
    attendre(pg, WING_MODAL, 'la fenêtre du wing', delai=30000)
    fr = attendre_outil(pg, 'hq', delai=30000)
    assert fr.evaluate('() => uiModalsOpen().map(m => m.id)') == ['wing-modal']
    attendre(fr, "!!document.activeElement.closest('#wing-modal')", 'le focus dans la fenêtre')
    pg.keyboard.press('Escape')
    attendre(fr, "document.getElementById('wing-modal').hidden", 'la fenêtre fermée par Échap')
    attendre(fr, "document.activeElement.id === 'btn-wing'", 'le focus à « Wing » de la barre', lu='document.activeElement.id')
    assert fr.evaluate('() => uiModalsOpen().length') == 0


@needs_pw
@pytest.mark.parametrize('geste', ['clic', 'Enter', ' '])
def test_wing_ouvre_hq_puis_sa_fenetre(browser, geste):
    pg = page(contexte(browser), SHELL_URL)
    pg.evaluate("() => { window.__ouverts = []; const o = openModule; window.openModule = id => { window.__ouverts.push(id); return o(id); }; }")

    def joue():
        if geste == 'clic':
            pg.click('#card-hq .hq-wing')
        else:
            pg.focus('#card-hq .hq-wing')
            pg.keyboard.press(geste)

    assert pg.evaluate('() => !iframes.hq')       # HQ jamais ouvert
    joue()
    wing_ouvert(pg)
    accueil(pg)
    joue()                                        # HQ déjà ouvert
    wing_ouvert(pg)
    assert pg.evaluate('() => window.__ouverts') == ['hq', 'hq']       # la fiche n'ouvre pas l'outil une seconde fois
    assert not pg.errs, pg.errs


@needs_pw
def test_wing_abandonne_au_retour_a_l_accueil(browser):
    pg = page(contexte(browser), SHELL_URL)
    pg.evaluate("() => { document.querySelector('#card-hq .hq-wing').click(); goHub(); }")       # pendant le chargement, « ◄ Mission Plan »
    attendre(pg, "!!iframes.hq && iframes.hq.mpState === 'ready' && typeof iframes.hq.contentWindow.MP_WING === 'function'", 'HQ prêt, caché', delai=30000, polling=100)
    pg.evaluate('() => new Promise(r => setTimeout(r, 250))')       # posée après le tour de 100 ms de mpWing : celui-ci est passé
    assert pg.evaluate("() => !(%s) && activeModule === null && document.getElementById('module-view').style.display === 'none'" % WING_MODAL)
    pg.click('#card-hq .cta')                                      # HQ rouvert par sa fiche : aucune fenêtre
    attendre_outil(pg, 'hq')
    assert not pg.evaluate('() => %s' % WING_MODAL)


@needs_pw
def test_wing_cache_quand_le_wing_vient_d_un_autre_outil(browser):
    pg = page(contexte(browser, seed={'wing_config_v1': json.dumps(GERE)}), SHELL_URL)
    attendre(pg, MASQUE, '« Wing » caché (managedBy)')
    assert not pg.locator('#card-hq .hq-wing').is_visible()
    # la clé retirée puis remise, et annoncée par la page elle-même : Chromium sans interface perd parfois l'évènement storage venu d'un autre cadre (attendre_ecoute_storage)
    annonce = "window.dispatchEvent(new StorageEvent('storage', { key: 'wing_config_v1' }));"
    pg.evaluate("() => { localStorage.removeItem('wing_config_v1'); " + annonce + " }")
    attendre(pg, '!' + MASQUE, '« Wing » de nouveau visible')
    assert pg.locator('#card-hq .hq-wing').is_visible()
    pg.evaluate("(v) => { localStorage.setItem('wing_config_v1', v); " + annonce + " }", json.dumps(GERE))
    attendre(pg, MASQUE, '« Wing » de nouveau caché')


@needs_pw
def test_remettre_hors_ready_room_dit_a_qui_va_le_fichier(browser):
    pg, fc = vol(browser)
    for _ in range(2):                             # deux ouvertures de suite : une seule ligne
        ouvre(fc, rr=False)
        attendre(fc, "!!document.querySelector('#fn-modal .rv-to')", 'la ligne')
        assert fc.locator('#fn-modal .rv-to').count() == 1 and fc.text_content('.rv-to') == LIGNE['fr']
        assert fc.evaluate('() => document.activeElement.id') == 'fn-name'
        assert fc.evaluate("() => { const p = document.querySelector('.rv-to'); return p.previousElementSibling.className === 'rv-pk' && p.nextElementSibling.className === 'ui-field'; }")
        fc.evaluate("() => document.getElementById('fn-close').click()")
        assert fc.locator('.rv-to').count() == 0
    ouvre(fc, rr=False)
    a = fc.locator('.rv-to a')
    assert [a.text_content(), a.get_attribute('href'), a.get_attribute('target'), a.get_attribute('rel')] == ['Mission Map ↗', FAMILLE + 'dcs-mission-map/', '_blank', 'noopener']
    st = a.evaluate("e => [getComputedStyle(e).color === getComputedStyle(e.parentNode).color, getComputedStyle(e).textDecorationLine]")
    assert st == [True, 'underline']
    fc.evaluate("() => setLang('en')")
    attendre(fc, "document.querySelector('.rv-to').textContent === arg", 'la ligne en anglais', arg=LIGNE['en'])
    assert fc.locator('.rv-to').count() == 1
    assert not pg.errs, pg.errs


GUETTE = "() => { window.__lignes = 0; new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.classList && n.classList.contains('rv-to')) window.__lignes++; }).observe(document.getElementById('fn-modal'), { childList: true, subtree: true }); }"


@needs_pw
@pytest.mark.parametrize('me', [200, 401])
def test_remettre_attend_la_detection(browser, me):
    """La Ready Room simulée répond à /api/me après l'ouverture de la fenêtre : la ligne n'y passe jamais si c'est une Ready Room (200), et se pose à la réponse sinon (401)."""
    rr = RRPaquets()
    rr.hold_me = True
    rr.me = (me, {'id': 1})
    pg = page(contexte(browser, rr=rr), RR + APP)
    exemple(pg, 'fl')
    fc = open_tool(pg, 'fc')
    fc.evaluate(GUETTE)
    ouvre(fc, rr=False)
    assert fc.locator('.rv-to').count() == 0 and len(rr.held_me) == 1
    rr.answer(rr.held_me[0], rr.me)
    rr_fini(pg)
    if me == 200:
        attendre(fc, "!!document.querySelector('#rv-mission .rr-row, #rv-mission p[role=status]')", 'la partie « À la mission »', delai=30000)
        assert fc.evaluate('() => window.__lignes') == 0
        fc.evaluate("() => document.getElementById('fn-close').click()")
        ouvre(fc)                                  # détection finie : toujours pas de ligne
        assert fc.locator('.rv-to').count() == 0 and fc.evaluate('() => window.__lignes') == 0
    else:
        attendre(fc, "!!document.querySelector('#fn-modal .rv-to')", 'la ligne, la détection finie')
        assert fc.locator('.rv-to').count() == 1


@needs_pw
def test_signature_mene_au_site(browser):
    pg = page(contexte(browser), SHELL_URL)
    a = pg.locator('#credits .mp-signature a')
    assert [a.get_attribute(x) for x in ('href', 'target', 'rel')] == [FAMILLE, '_blank', 'noopener']
    assert a.inner_text().upper() == 'SQUADRON READY ROOM FAMILY ↗'
    assert a.evaluate("e => [e.querySelector('[aria-hidden=true]').textContent, e.querySelectorAll('img, button').length, getComputedStyle(e).textDecorationLine]") == ['↗', 0, 'underline']
    assert a.evaluate("e => getComputedStyle(e).color === getComputedStyle(e.parentNode).color && getComputedStyle(e.firstElementChild).color === getComputedStyle(e).color")
    assert pg.evaluate("() => [...document.querySelector('#credits .mp-signature').children].map(e => e.tagName)") == ['IMG', 'A', 'BUTTON']
    pg.click('#credits .mpc-i')
    attendre(pg, "!!document.querySelector('#credits .mpc-pop')", 'la bulle des crédits')
    assert not pg.errs, pg.errs


def test_planche_de_l_accueil_porte_wing():
    html = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    debut = html.index('id="page-start"')
    page_start = html[debut:html.index('</section>', debut)]
    for vue in ('pl-wide', 'pl-tall'):
        svg = re.search(r'<svg class="%s".*?</svg>' % vue, page_start, re.S).group(0)
        wing = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="40" height="(\d+)"[^>]*/>\s*<text [^>]*font-size="8"[^>]*>Wing</text>', svg)
        assert len(wing) == 1 and svg.count('>Wing</text>') == 1, (vue, wing)
        x, y, h = map(float, wing[0])
        sx, sy = map(float, re.search(r'<rect class="sv-pill" x="([\d.]+)" y="([\d.]+)"[^>]*/>\s*<text [^>]*>H·Q</text>', svg).groups())
        assert x > sx and y - 4 <= sy <= y + h, (vue, x, y, sx, sy)       # sur la carte d'HQ : sa ligne du sigle et du nom
        assert h == (14 if vue == 'pl-wide' else 17)
