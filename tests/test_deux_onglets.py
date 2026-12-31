"""Deux onglets sur le même travail : le Briefing Generator, Recon Station et les calques du Route Planner suivent ce qu'un autre onglet a enregistré, au lieu de réécrire leur ancienne version par-dessus.
La saisie dans deux onglets en même temps n'est pas un cas : on écrit dans un seul à la fois.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) : deux pages d'un même contexte, la suite servie par context.route. Chaque geste attend un état (tests/banc_attente.py).
Le retour sur un onglet : chromium sans tête garde toutes les pages « visibles », les évènements « focus » et « visibilitychange » sont donc SIMULÉS (envoyés à la page de l'outil, visibilityState redéfini).
Une absence (aucune écriture, un écran inchangé) se lit après que la fonction de suivi a rendu la main : elle est comptée par un repère posé sur elle (ESPION)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_outil, attendre_rp, attendre_shell  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_ouvrir_sans_perdre import leur, mien  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
ICI = 'https://suite.test/mp/'
CLE = {'bg': 'briefing_state_v2', 'rs': 'recon_state_v1', 'rp': 'route_layers_v1'}
SUIVI = {'bg': 'bgFollow', 'rs': 'rsFollow', 'rp': 'rpLayersFollow'}
# B remplace tout le travail, comme « Ouvrir… » puis « Remplacer » ; « Tout effacer » retire tout le contenu
REMPLACE = "(n) => { const o = {}; SUITE_KEYS.forEach(k => { o[k] = n[k] === undefined ? null : n[k]; }); suiteDo(o, SUITE_KEYS.slice(), SUITE_DROP.slice(), 'x', true, 'replaced'); }"
EFFACE = "() => { const o = suiteRead(); SUITE_CONTENT_KEYS.forEach(k => { o[k] = null; }); suiteDo(o, SUITE_CONTENT_KEYS.slice(), SUITE_DROP.slice(), 'x', false, 'cleared'); }"
LU = "(k) => localStorage.getItem(k)"
# dans le cadre de l'outil : compte les écritures de sa clé par CE cadre, et les retours de sa fonction de suivi (absente sur une page qui ne suit pas)
ESPION = """([cle, suivi]) => { window.__n = 0; window.__suivi = 0; const s = Storage.prototype.setItem;
  Storage.prototype.setItem = function (k, v) { if (k === cle) window.__n++; return s.call(this, k, v); };
  const f = window[suivi]; if (f) window[suivi] = function () { const r = f.apply(this, arguments); window.__suivi++; return r; }; }"""
RETOUR = "() => { window.dispatchEvent(new Event('focus')); }"
VISIBLE = """(v) => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => v }); document.dispatchEvent(new Event('visibilitychange')); }"""
SAISIE = """([sel, v]) => { const i = document.querySelector(sel); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); }"""
OPERATION = '[data-bind="meta.operation"]'
MISSION = '[data-bind="meta.mission"]'


def calques(lid, nom, objet=None):
    return json.dumps({'format': 'dcs-layers-v1', 'layers': [{'id': lid, 'name': nom + '-CALQUE', 'visible': True, 'source': {'kind': 'drawn', 'file': ''}, 'items': [
        {'id': lid + 'p', 'type': 'point', 'name': objet or nom + '-POINT', 'lat': 34.5, 'lon': 36.5, 'kind': 'other'}]}]})


def travaux():
    """Les deux travaux (tests/test_ouvrir_sans_perdre.py), avec pour chacun des calques au format « dcs-layers-v1 » et une cible de Recon Station."""
    m, lo = mien(), leur()
    rs = json.loads(m['recon_state_v1'])
    rs.pop('exampleImage', None)
    for d, nom, lid in ((m, 'MINE', 'm1'), (lo, 'THEIRS', 't1')):
        r = json.loads(json.dumps(rs))
        r['fields']['target'] = nom + '-RS'
        d['recon_state_v1'] = json.dumps(r, ensure_ascii=False)
        d['route_layers_v1'] = calques(lid, nom)
    return m, lo


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture(scope='module')
def html():
    return (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8')


class Banc:
    """Deux pages d'un même contexte : A garde un outil ouvert, B change le travail."""

    def __init__(self, browser, html, seed):
        self.ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR')
        self.ctx.route('**/*', lambda r: r.fulfill(body=html, content_type='text/html; charset=utf-8') if '/mp/' in r.request.url else r.abort())
        self.ctx.add_init_script("(() => { try { if (window === window.top && !localStorage.getItem('__seme')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); localStorage.setItem('__seme', '1'); } } catch (e) {} })()"
                                 % json.dumps(dict(seed, lang_v1='fr')))
        self.erreurs = []

    def page(self):
        p = self.ctx.new_page()
        p.on('pageerror', lambda e: self.erreurs.append(str(e)[:300]))
        p.goto(ICI, wait_until='commit')
        attendre_shell(p, 60000)
        return p

    def outil(self, pg, tid):
        pg.evaluate('(o) => openModule(o)', tid)
        fr = attendre_rp(pg, 60000) if tid == 'rp' else attendre_outil(pg, tid, 60000)
        if tid == 'bg':
            attendre(fr, "typeof state !== 'undefined' && !!state && !!document.querySelector('#preview .page')", 'le briefing affiché')
        if tid == 'rs':
            attendre(fr, 'RS_START_DONE === true', 'le démarrage de Recon Station fini')
        attendre_images(fr, 3)
        fr.evaluate(ESPION, [CLE[tid], SUIVI[tid]])
        return fr


@pytest.fixture
def banc(browser, html):
    bancs = []

    def nouveau(seed):
        b = Banc(browser, html, seed)
        bancs.append(b)
        return b
    yield nouveau
    for b in bancs:
        b.ctx.close()
    assert not [e for b in bancs for e in b.erreurs], [b.erreurs for b in bancs]


def suivre(fr, avant=0):
    """La fonction de suivi a rendu la main au moins une fois de plus, puis des images de rendu : ce qu'elle aurait écrit ou dessiné l'est."""
    attendre(fr, 'window.__suivi > arg', 'le suivi fait', lu='window.__suivi', arg=avant)
    attendre_images(fr, 3)


def marqueur(tid, fr):
    """Ce que l'outil a en mémoire : la preuve que le marqueur est bien dans son état avant de s'y fier."""
    return fr.evaluate({'bg': 'state.meta.operation', 'rs': 'STATE.fields.target', 'rp': "CF_LAYERS.map(l => l.name).join(',')"}[tid])


ATTENDU = {'bg': ('MINE', 'THEIRS'), 'rs': ('MINE-RS', 'THEIRS-RS'), 'rp': ('MINE-CALQUE', 'THEIRS-CALQUE')}
MONTRE = {
    'bg': "state.meta.operation === 'THEIRS' && document.querySelector('[data-bind=\"meta.operation\"]').value === 'THEIRS' && document.getElementById('preview').textContent.includes('THEIRS')",
    'rs': "STATE.fields.target === 'THEIRS-RS' && document.getElementById('f-target').value === 'THEIRS-RS' && document.querySelector('details[data-section=\"info\"] > summary').textContent.includes('THEIRS-RS')",
    'rp': "CF_LAYERS.map(l => l.name).join(',') === 'THEIRS-CALQUE' && document.getElementById('layers-list').textContent.includes('THEIRS-CALQUE')",
}


@pytest.mark.parametrize('tid', ['bg', 'rs', 'rp'])
def test_1_a_suit_b_sans_ecrire_puis_garde_le_reste(banc, tid):
    m, lo = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, tid)
    if tid == 'rs':
        a.evaluate("() => { document.querySelector('details[data-section=\"info\"]').open = false; }")       # le résumé de la section repliée doit suivre
    assert marqueur(tid, a) == ATTENDU[tid][0]
    pb = b.page()
    a.evaluate('() => { window.__n = 0; }')
    pb.evaluate(REMPLACE, lo)
    brut = pb.evaluate(LU, CLE[tid])
    attendre(a, MONTRE[tid], 'A montre le travail de B', delai=8000)
    attendre_images(a, 3)
    assert a.evaluate('window.__n') == 0
    assert pa.evaluate(LU, CLE[tid]) == brut
    if tid == 'bg':
        a.evaluate(SAISIE, [MISSION, 'APRES'])
        attendre(a, "JSON.parse(localStorage.getItem('briefing_state_v2')).meta.mission === 'APRES'", 'la saisie écrite')
        assert json.loads(pa.evaluate(LU, CLE[tid]))['meta']['operation'] == 'THEIRS'
    elif tid == 'rs':
        a.evaluate(SAISIE, ['#f-crew', 'APRES'])
        attendre(a, "JSON.parse(localStorage.getItem('recon_state_v1')).fields.crew === 'APRES'", 'la saisie écrite')
        assert json.loads(pa.evaluate(LU, CLE[tid]))['fields']['target'] == 'THEIRS-RS'
    else:
        a.evaluate("() => { document.querySelector('#layers-list input[data-act=\"vis\"]').click(); }")
        attendre(a, "JSON.parse(localStorage.getItem('route_layers_v1')).layers[0].visible === false", 'la case écrite')
        assert [c['name'] for c in json.loads(pa.evaluate(LU, CLE[tid]))['layers']] == ['THEIRS-CALQUE']


def test_1_la_selection_et_la_fiche_des_calques_suivent_l_objet(banc):
    m, _ = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'rp')
    a.evaluate("() => { setTapMode('draw'); drSelect('m1', 'm1p'); DR.sheet = true; DR.sheetKey = ''; drSyncUi(); }")
    attendre(a, "document.getElementById('dr-sheet').innerHTML.includes('MINE-POINT')", 'la fiche de l’objet')
    pb = b.page()
    pb.evaluate("(v) => localStorage.setItem('route_layers_v1', v)", calques('m1', 'MINE', 'RENOMME'))
    attendre(a, "document.getElementById('dr-sheet').innerHTML.includes('RENOMME') && !!DR.sel && DR.sel.id === 'm1p'", 'la sélection reste, la fiche suit')
    pb.evaluate("(v) => localStorage.setItem('route_layers_v1', v)", calques('t1', 'THEIRS'))
    attendre(a, "DR.sel === null && document.getElementById('dr-sheet').hidden", "l'objet disparu n'est plus sélectionné")


def test_2_le_briefing_ouvert_dans_les_deux_onglets_ne_se_repond_pas(banc):
    m, _ = travaux()
    b = banc(m)
    a = b.outil(b.page(), 'bg')
    fb = b.outil(b.page(), 'bg')
    a.evaluate('() => { window.__n = 0; window.__suivi = 0; }')
    fb.evaluate('() => { window.__n = 0; }')
    fb.evaluate(SAISIE, [OPERATION, 'ZOULOU'])
    attendre(a, "state.meta.operation === 'ZOULOU'", 'A suit la saisie de B')
    suivre(a)
    attendre_images(fb, 3)
    assert (a.evaluate('window.__n'), fb.evaluate('window.__n')) == (0, 1)


def saisie_sur_place(a):
    a.locator('#preview .p-sub [data-bgp="meta.operation"]').first.click()
    attendre(a, '!!BGE.ed', 'la saisie sur place ouverte')
    a.evaluate("() => { const i = BGE.ed.input; i.value = 'PERDU'; i.dispatchEvent(new Event('input', { bubbles: true })); }")


@pytest.mark.parametrize('evenement', ['recu', 'pas_encore_traite'])
def test_3_une_saisie_sur_place_ouverte_ne_reecrit_pas_le_briefing_remplace(banc, evenement):
    m, lo = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'bg')
    saisie_sur_place(a)
    pb = b.page()
    if evenement == 'pas_encore_traite':       # A se ferme avant d'avoir vu passer l'évènement « storage » : il est arrêté avant les écouteurs
        a.evaluate("() => { window.addEventListener('storage', e => e.stopImmediatePropagation(), true); }")
    pb.evaluate(REMPLACE, lo)
    if evenement == 'recu':
        attendre(a, "!BGE.ed && state.meta.operation === 'THEIRS'", 'la saisie fermée, le briefing de B affiché')
    else:
        assert a.evaluate('!!BGE.ed && state.meta.operation') == 'MINE'
    pa.goto('about:blank')
    attendre(pb, "JSON.parse(localStorage.getItem('briefing_state_v2')).meta.operation === 'THEIRS'", 'le briefing de B reste')


def test_3_la_saisie_sur_place_survit_a_un_aller_retour_sans_changement(banc):
    m, _ = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'bg')
    saisie_sur_place(a)
    brut = pa.evaluate(LU, CLE['bg'])
    a.evaluate(VISIBLE, 'hidden')          # simulé
    a.evaluate(VISIBLE, 'visible')         # simulé
    a.evaluate(RETOUR)                     # simulé
    attendre_images(a, 3)
    assert a.evaluate("!!BGE.ed && BGE.ed.input.value === 'PERDU'")
    assert pa.evaluate(LU, CLE['bg']) == brut


def test_3_l_onglet_qui_se_cache_ecrit_le_dessin_en_attente(banc):
    m, _ = travaux()
    b = banc(m)
    a = b.outil(b.page(), 'bg')
    ecrit = a.evaluate("""([sel]) => { const i = document.querySelector(sel); i.value = 'VITE'; i.dispatchEvent(new Event('input', { bubbles: true }));
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' }); document.dispatchEvent(new Event('visibilitychange'));
      return JSON.parse(localStorage.getItem('briefing_state_v2')).meta.operation; }""", [OPERATION])
    assert ecrit == 'VITE'


VIDE = {
    'bg': "state.meta.operation === '' && document.querySelector('[data-bind=\"meta.operation\"]').value === ''",
    'rs': "STATE.fields.target === '' && document.getElementById('f-target').value === ''",
    'rp': "CF_LAYERS.length === 0 && !document.getElementById('layers-empty').hidden",
}


@pytest.mark.parametrize('tid', ['bg', 'rs', 'rp'])
def test_4_tout_effacer_dans_b_vide_a_sans_ecrire(banc, tid):
    m, _ = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, tid)
    assert marqueur(tid, a) == ATTENDU[tid][0]
    pb = b.page()
    a.evaluate('() => { window.__n = 0; }')
    pb.evaluate(EFFACE)
    attendre(a, VIDE[tid], 'A vidé comme à une première ouverture')
    attendre_images(a, 3)
    assert a.evaluate('window.__n') == 0
    assert pa.evaluate(LU, CLE[tid]) is None


@pytest.mark.parametrize('tid', ['bg', 'rs', 'rp'])
def test_4_un_texte_illisible_ne_se_prend_pas(banc, tid):
    m, _ = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, tid)
    assert marqueur(tid, a) == ATTENDU[tid][0]
    pb = b.page()
    a.evaluate('() => { window.__n = 0; window.__suivi = 0; }')
    pb.evaluate("(k) => localStorage.setItem(k, '{illisible')", CLE[tid])
    suivre(a)
    assert marqueur(tid, a) == ATTENDU[tid][0]
    assert a.evaluate('window.__n') == 0
    assert pa.evaluate(LU, CLE[tid]) == '{illisible'


def test_5_recon_station_garde_la_photo_choisie_et_la_photo_d_exemple_suit_l_etat(banc):
    m, lo = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'rs')
    a.evaluate("""() => { const c = document.createElement('canvas'); c.width = 64; c.height = 48; MP_IMG_GIVE({ src: c.toDataURL(), dz: 'photo.png' }); }""")
    attendre(a, 'SOURCE_READY && SOURCE_IMG.naturalWidth === 64', 'la photo choisie dans A')
    pb = b.page()
    pb.evaluate(REMPLACE, lo)
    attendre(a, MONTRE['rs'].replace(' && document.querySelector(\'details[data-section="info"] > summary\').textContent.includes(\'THEIRS-RS\')', ''), 'les champs de B')
    assert a.evaluate("[SOURCE_READY && SOURCE_IMG.naturalWidth, document.getElementById('drop-zone-text').textContent]") == [64, 'photo.png']
    etat = json.loads(pb.evaluate(LU, CLE['rs']))
    etat['exampleImage'] = True
    pb.evaluate("(v) => localStorage.setItem('recon_state_v1', v)", json.dumps(etat))
    attendre(a, "SOURCE_READY && SOURCE_IMG.naturalWidth > 64 && !document.getElementById('img-credit').hidden", "la photo de l'exemple paraît")
    del etat['exampleImage']
    pb.evaluate("(v) => localStorage.setItem('recon_state_v1', v)", json.dumps(etat))
    attendre(a, "!SOURCE_READY && document.getElementById('img-credit').hidden && document.getElementById('btn-export').disabled", "la photo de l'exemple part")


def test_6_le_briefing_cache_derriere_l_accueil_se_reaffiche_a_jour(banc):
    m, lo = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'bg')
    pa.evaluate("() => { document.getElementById('iframe-bg').contentDocument.querySelector('.mp-back-injected').click(); }")
    attendre(pa, "document.getElementById('iframe-bg').style.display === 'none'", 'le Briefing Generator caché')
    pb = b.page()
    pb.evaluate(REMPLACE, lo)
    attendre(a, "state.meta.operation === 'THEIRS'", 'le briefing relu, outil caché', polling=100)
    pa.evaluate("openModule('bg')")
    attendre_outil(pa, 'bg')
    attendre(a, MONTRE['bg'] + " && document.querySelector('#preview .page').getBoundingClientRect().width > 200", "le briefing de B à l'écran")


def test_7_stockage_plein_le_briefing_en_memoire_n_est_pas_relu_par_dessus(banc):
    m, _ = travaux()
    b = banc(m)
    pa = b.page()
    a = b.outil(pa, 'bg')
    a.evaluate("""() => { const s = Storage.prototype.setItem; window.__refus = 0; Storage.prototype.setItem = function (k, v) {
      if (k === 'briefing_state_v2') { window.__refus++; throw new DOMException('plein', 'QuotaExceededError'); } return s.call(this, k, v); }; }""")
    a.evaluate(SAISIE, [OPERATION, 'EN-MEMOIRE'])
    attendre(a, 'window.__refus > 0', "l'écriture refusée")
    a.evaluate(VISIBLE, 'visible')         # simulé
    a.evaluate(RETOUR)                     # simulé
    attendre_images(a, 3)
    assert a.evaluate("[state.meta.operation, document.querySelector('[data-bind=\"meta.operation\"]').value]") == ['EN-MEMOIRE', 'EN-MEMOIRE']
    assert json.loads(pa.evaluate(LU, CLE['bg']))['meta']['operation'] == 'MINE'
