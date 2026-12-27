"""Le briefing part en PDF sur la fiche de la mission : le format « Ready Room » de la fenêtre d'export du Briefing Generator (dans le shell d'une Ready Room seulement).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), la Ready Room simulée de test_partage_mission (FauxRR) : deux fenêtres, 1 280 × 800 à la souris et 360 × 740 au doigt.
Les contrôles passent par le DOM et les requêtes interceptées, jamais par une capture. La liste et les refus se jouent avec de fausses pages (renderPageToPng remplacé) : seuls l'envoi et le poids de l'exemple rendent les vraies."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from _changelog import section_contenant  # noqa: E402
from test_kneeboard import open_tool  # noqa: E402
from test_partage_mission import (APP, CTX, RR, SHELL_URL, TOAST, FauxRR, attendre_python_len, contexte, n_toast, nouveau_toast, occ, page,  # noqa: E402
                                  rr_shell, taille)

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
BUREAU = {'w': 1280, 'h': 800, 'touch': False}
TELEPHONE = {'w': 360, 'h': 740, 'touch': True}
FENETRES = [pytest.param(BUREAU, id='bureau'), pytest.param(TELEPHONE, id='telephone')]
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit']

A = occ('e-m3', '2026-12-09T19:30:00Z', 'Steppe Wind — M3', 'Syria')
B = occ('e-m4', '2026-12-11T19:30:00Z', 'Steppe Wind — M4 <b>', '')
C = occ('e-peutetre', '2026-12-08T19:30:00Z', 'Peut-être', 'Syria', 'maybe')
# « le mien » se lit sur le briefing : un travail à moi sur M4 n'y compte pas
DEPOTS_A = {'depots': [{'id': 'b1', 'kind': 'briefing', 'nom': 'b', 'mien': True}]}
DEPOTS_B = {'depots': [{'id': 't1', 'kind': 'travail', 'nom': 't', 'mien': True}, {'id': 'b2', 'kind': 'briefing', 'nom': 'autre', 'mien': False}]}
# une page rendue factice : un PNG d'un petit canvas, à la place de renderPageToPng
FAUSSES_PAGES = """() => { window.__rendus = 0; window.renderPageToPng = () => { window.__rendus++; const c = document.createElement('canvas'); c.width = 20; c.height = 28; c.getContext('2d').fillRect(2, 2, 9, 9);
  return new Promise(res => c.toBlob(res, 'image/png')); }; }"""
# la même, retenue : le test la lâche par window.__lacher()
PAGES_RETENUES = """() => { const rendre = window.renderPageToPng; window.__attente = []; window.renderPageToPng = el => new Promise(res => window.__attente.push(() => rendre(el).then(res)));
  window.__lacher = () => window.__attente.splice(0).forEach(f => f()); }"""
FORMATS = "() => Array.from(document.querySelectorAll('#export-modal [id^=export-fmt-]')).filter(e => e.tagName === 'BUTTON').map(e => e.textContent)"
LIGNES = """() => Array.from(document.querySelectorAll('#export-rr-body .rr-row')).map(li => { const sm = li.querySelector('small'), mi = li.querySelector('.rr-mine'), rd = li.querySelector('input');
  return { when: li.querySelector('.rr-when').textContent, what: li.querySelector('.rr-what').textContent, small: sm ? sm.textContent : null, mine: mi ? mi.textContent : null,
           checked: rd.checked, aria: li.getAttribute('aria-checked'), role: li.getAttribute('role'), type: rd.type, h: li.getBoundingClientRect().height, gras: li.querySelectorAll('b').length }; })"""
FENETRE = """() => { const q = id => document.getElementById(id), vis = e => !!e && e.getClientRects().length > 0;
  return { ouverte: !q('export-modal').hidden, note: q('export-fmt-note').textContent, champ: vis(q('export-rr-field')), nom: q('export-png-fname').value, nomVu: vis(q('export-png-fname')), ext: q('export-png-ext').textContent,
           bouton: q('export-png-go').textContent, off: q('export-png-go').disabled,
           ordre: Array.from(document.querySelector('#export-modal .ui-xbody').children).map(e => e.id || (e.querySelector('[id]') || {}).id || e.className),
           texte: q('export-rr-body') && vis(q('export-rr-body')) ? q('export-rr-body').textContent : null }; }"""


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture(autouse=True)
def fermer_les_contextes():
    yield
    while CTX:
        try:
            CTX.pop().close()
        except Exception:
            pass


class RRRetenue(FauxRR):
    """FauxRR, plus hold_post : le POST est retenu (self.held_post), le test le libère."""

    def __init__(self):
        super().__init__()
        self.events = (200, [B, C, A])
        self.depots = {('e-m3', '2026-12-09'): (200, DEPOTS_A), ('e-m4', '2026-12-11'): (200, DEPOTS_B)}
        self.hold_post = False
        self.held_post = []

    def answer(self, route, rep):
        if self.hold_post and route.request.method == 'POST':
            self.held_post.append(route)
        else:
            super().answer(route, rep)


def briefing(br, rr, fen=BUREAU, lang='fr', fausses=True, **kw):
    """Le Briefing Generator (exemple Mission Commander) dans le shell d'une Ready Room ; rend (page, cadre)."""
    pg = rr_shell(br, rr, lang=lang, **fen, **kw)
    exemple(pg, 'mc')
    bg = open_tool(pg, 'bg')
    if fausses:
        bg.evaluate(FAUSSES_PAGES)
    return pg, bg


def exporter(bg):
    bg.evaluate('() => openExportModal()')
    attendre(bg, "!document.getElementById('export-modal').hidden", "la fenêtre d'export")


def geste(bg, sel, fen):
    loc = bg.locator(sel)
    loc.tap() if fen['touch'] else loc.click()


def choisir_rr(bg, fen=BUREAU):
    geste(bg, '#export-fmt-rr', fen)


def liste_prete(bg):
    attendre(bg, "document.querySelectorAll('#export-rr-body .rr-row').length > 0", 'la liste des missions', lu="(document.getElementById('export-rr-body') || {}).textContent", delai=30000)


def toast_du_cadre(bg, motif, delai=60000):
    attendre(bg, "document.getElementById('toast').classList.contains('show') && document.getElementById('toast').textContent.includes(arg)", 'le toast « %s »' % motif,
             lu="document.getElementById('toast').textContent", arg=motif, delai=delai, polling=100)


def pdf_lu(octets):
    """La structure d'un PDF écrit par bgPdf : l'en-tête, la ligne d'octets ≥ 128, la table xref dont chaque décalage tombe sur « n 0 obj », le titre et les images."""
    assert octets.startswith(b'%PDF-1.4\n%'), octets[:12]
    ligne = octets.split(b'\n')[1]
    assert len(ligne) >= 5 and all(o >= 128 for o in ligne[1:])
    debut = int(re.search(rb'startxref\n(\d+)\n%%EOF\n$', octets).group(1))
    table = re.match(rb'xref\n0 (\d+)\n0000000000 65535 f \n', octets[debut:])
    n = int(table.group(1))
    for i in range(1, n):
        entree = octets[debut + table.end() + 20 * (i - 1):debut + table.end() + 20 * i]
        assert re.fullmatch(rb'\d{10} 00000 n \n', entree), entree
        assert octets[int(entree[:10]):].startswith(b'%d 0 obj\n' % i), i
    assert octets[debut + table.end() + 20 * (n - 1):].startswith(b'trailer\n<< /Size %d /Root 1 0 R /Info 3 0 R >>\n' % n)
    pages = int(re.search(rb'/Type /Pages /Kids \[[^\]]*\] /Count (\d+)', octets).group(1))
    assert octets.count(b'/MediaBox [0 0 595.28 841.89]') == pages
    images = []
    for m in re.finditer(rb'/Subtype /Image /Width (\d+) /Height (\d+) /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length (\d+) >>\nstream\n', octets):
        flux = octets[m.end():m.end() + int(m.group(3))]
        assert flux[:2] == b'\xff\xd8' and flux[-2:] == b'\xff\xd9' and octets[m.end() + len(flux):].startswith(b'\nendstream\n')
        images.append((int(m.group(1)), int(m.group(2))))
    assert len(images) == pages
    info = re.search(rb'/Title <([0-9A-F]+)> /Producer \(DCS Mission Plan\)', octets)
    return {'pages': pages, 'images': images, 'titre': bytes.fromhex(info.group(1).decode()).decode('utf-16')}


# ---------------------------------------------------------------------------------------------------- hors Ready Room
@pytest.mark.parametrize('fen', FENETRES)
def test_hors_ready_room_trois_formats_et_aucune_requete(browser, fen):
    """file://, un autre chemin de la même origine, puis /api/me en 401 : trois formats, ni champ « Mission » ni requête /api (hors la détection)."""
    for cas in ('fichier', 'autre chemin', 'refus'):
        rr = RRRetenue()
        if cas == 'fichier':
            pg = page(contexte(browser, **fen), SHELL_URL)
        else:
            if cas == 'refus':
                rr.me = (401, {})
            pg = rr_shell(browser, rr, path=APP if cas == 'refus' else '/dcs-mission-plan/', **fen)
        exemple(pg, 'mc')
        bg = open_tool(pg, 'bg')
        exporter(bg)
        assert bg.evaluate(FORMATS) == ['PDF', 'PNG', 'Kneeboard'], cas
        assert bg.evaluate("() => !!document.getElementById('export-rr-field')") is False
        assert [x['path'] for x in rr.log] == (['/api/me'] if cas == 'refus' else []), cas
        assert len(pg.api) == (1 if cas == 'refus' else 0) and pg.errs == [], (cas, pg.api)
        pg.context.close()


# ---------------------------------------------------------------------------------------------------- la liste
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('fen', FENETRES)
def test_la_liste_le_nom_et_le_bouton(browser, fen, lang):
    fr = lang == 'fr'
    rr = RRRetenue()
    rr.hold_events = True
    pg, bg = briefing(browser, rr, fen=fen, lang=lang)
    exporter(bg)
    assert bg.evaluate(FORMATS) == ['PDF', 'PNG', 'Kneeboard', 'Ready Room']
    d = bg.evaluate(FENETRE)
    assert d['champ'] is False and d['ext'] == '.pdf' and bg.evaluate("() => document.getElementById('export-fmt-pdf').getAttribute('aria-pressed')") == 'true'
    assert re.fullmatch(r'briefing_\w+_\d{8}-\d{6}', d['nom']) and rr.api('GET', '/api/events') == []
    sans_date = d['nom'][:-16]
    choisir_rr(bg, fen)
    attendre_python_len(pg, rr, 1)
    d = bg.evaluate(FENETRE)
    assert d['texte'].endswith('Recherche de vos missions…' if fr else 'Looking for your missions…') and d['off'] is True and d['champ'] is True
    assert d['nom'] == sans_date and d['ext'] == '.pdf' and d['nomVu']
    assert d['note'] == ('PDF déposé sur la fiche de la mission, dans la Ready Room' if fr else 'PDF placed on the mission page, in the Ready Room')
    assert d['ordre'][:4] == ['export-fmt-lbl', 'export-rr-field', 'export-pg-lbl', 'export-fname-field'], d['ordre']
    rr.answer(rr.held[0], rr.events)
    liste_prete(bg)
    lignes = bg.evaluate(LIGNES)
    assert [x['when'] for x in lignes] == (['mer. 9 déc. · 20 h 30', 'ven. 11 déc. · 20 h 30'] if fr else ['Wed 9 Dec · 20:30', 'Fri 11 Dec · 20:30'])
    assert [x['what'] for x in lignes] == ['Steppe Wind — M3 · Syria', 'Steppe Wind — M4 <b>']       # le titre du serveur est un texte
    assert [x['small'] for x in lignes] == ['· Syria', None] and [x['gras'] for x in lignes] == [0, 0]
    assert [x['mine'] for x in lignes] == ['votre briefing y est déjà : il sera remplacé' if fr else 'your briefing is already there: it will be replaced', None]
    assert [(x['checked'], x['aria'], x['role'], x['type']) for x in lignes] == [(True, 'true', 'radio', 'radio'), (False, 'false', 'radio', 'radio')]
    assert all(x['h'] >= 44 for x in lignes)
    d = bg.evaluate(FENETRE)
    assert d['bouton'] == ('Envoyer (4)' if fr else 'Send (4)') and d['off'] is False
    assert ('Visible des pilotes inscrits' if fr else 'Seen by the pilots signed up') in d['texte']
    assert bg.evaluate("() => [document.querySelector('#export-rr-field .ui-lbl').textContent, document.querySelector('#export-rr-body ul').getAttribute('role')]") == ['Mission', 'radiogroup']
    # le choix : un clic sur la ligne (hors du bouton radio), puis les flèches du clavier
    geste(bg, '#export-rr-body .rr-row:nth-child(2) .rr-when', fen)
    assert [x['aria'] for x in bg.evaluate(LIGNES)] == ['false', 'true']
    pg.keyboard.press('ArrowUp')
    assert [(x['checked'], x['aria']) for x in bg.evaluate(LIGNES)] == [(True, 'true'), (False, 'false')]
    # une seule lecture par ouverture ; une page seule : pas de compte ; aucune page : bouton inactif
    geste(bg, '#export-fmt-pdf', fen)
    assert bg.evaluate(FENETRE)['champ'] is False and re.fullmatch(r'.+_\d{8}-\d{6}', bg.evaluate(FENETRE)['nom'])
    choisir_rr(bg, fen)
    geste(bg, '#export-pg-pick', fen)
    geste(bg, '#export-png-none', fen)
    assert bg.evaluate(FENETRE)['off'] is True
    bg.locator('.export-png-page-cb').nth(1).check()
    d = bg.evaluate(FENETRE)
    assert d['off'] is False and d['bouton'] == ('Envoyer' if fr else 'Send')
    # un nom écrit à la main ne change plus
    bg.fill('#export-png-fname', 'mon_briefing')
    geste(bg, '#export-fmt-png', fen)
    choisir_rr(bg, fen)
    assert bg.evaluate(FENETRE)['nom'] == 'mon_briefing'
    assert len(rr.api('GET', '/api/events')) == 1 and len(rr.api('GET')) == 4 and rr.posts() == [] and pg.errs == []       # me, events, deux listes de dépôts


@pytest.mark.parametrize('theme', THEMES)
def test_les_quatre_formats_sur_une_ligne_a_360_px(browser, theme):
    rr = RRRetenue()
    pg, bg = briefing(browser, rr, fen=TELEPHONE)
    bg.evaluate("t => document.body.setAttribute('data-theme', t)", theme)
    exporter(bg)
    choisir_rr(bg, TELEPHONE)
    liste_prete(bg)
    boites = bg.evaluate("() => ['pdf', 'png', 'kb', 'rr'].map(v => { const r = document.getElementById('export-fmt-' + v).getBoundingClientRect(); return [r.top, r.height, r.left, r.right]; })")
    assert len({round(b[0]) for b in boites}) == 1, boites
    assert all(b[1] >= 44 and b[2] >= 0 and b[3] <= 360 for b in boites), boites
    g = bg.evaluate("() => { const p = document.querySelector('#export-modal .ui-panel'); return [p.scrollWidth, p.clientWidth]; }")
    assert g[0] <= g[1] and all(x['h'] >= 44 for x in bg.evaluate(LIGNES)) and pg.errs == []


def test_le_dg_n_a_pas_ce_format(browser):
    rr = RRRetenue()
    pg = rr_shell(browser, rr)
    exemple(pg, 'fl')
    dg = open_tool(pg, 'dg')
    dg.evaluate('() => openExportModal()')
    attendre(dg, "!document.getElementById('export-modal').hidden", "la fenêtre d'export")
    assert dg.evaluate(FORMATS) == ['PDF', 'PNG', 'Kneeboard'] and [x['path'] for x in rr.log] == ['/api/me'] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- l'envoi
@pytest.mark.parametrize('fen', FENETRES)
def test_envoyer(browser, fen):
    """Les vraies pages : la requête du contrat, le PDF reçu, la fenêtre fermée et le toast ; la trame ne bouge pas."""
    rr = RRRetenue()
    rr.hold_post = True
    pg, bg = briefing(browser, rr, fen=fen, fausses=False)
    trame = "() => [localStorage.getItem('trame_mc_v1'), localStorage.getItem('trame_fl_v1')]"
    avant = pg.evaluate(trame)
    exporter(bg)
    choisir_rr(bg, fen)
    liste_prete(bg)
    nom = bg.evaluate(FENETRE)['nom']
    bg.evaluate("""() => { window.__dits = []; const b = document.getElementById('export-go-label'); new MutationObserver(() => window.__dits.push(b.textContent)).observe(b, { childList: true }); }""")
    geste(bg, '#export-png-go', fen)
    attendre(bg, "document.getElementById('export-go-label').textContent === 'Envoi…'", '« Envoi… »', delai=90000, polling=100)
    d = bg.evaluate(FENETRE)
    assert d['bouton'] == 'Envoi…' and d['off'] is True
    assert bg.evaluate('() => window.__dits') == ['Génération 1/4…', 'Génération 2/4…', 'Génération 3/4…', 'Génération 4/4…', 'Envoi…']
    # pendant l'envoi, un clic sur un format ne défait pas le bouton et un second geste n'envoie rien
    geste(bg, '#export-fmt-pdf', fen)
    choisir_rr(bg, fen)
    bg.press('#export-png-fname', 'Enter')
    assert bg.evaluate(FENETRE)['bouton'] == 'Envoi…' and len(rr.posts()) == 1
    post = rr.posts()[0]
    assert unquote(post['path']) == '/api/events/e-m3/occurrences/2026-12-09/depots'
    assert post['query'] == {'kind': ['briefing'], 'nom': [nom]} and post['ctype'] == 'application/pdf'
    pdf = pdf_lu(post['body'])
    assert pdf == {'pages': 4, 'images': [(1654, 2339)] * 4, 'titre': nom}
    assert len(post['body']) <= 8 * 1024 * 1024
    rr.hold_post = False
    rr.answer(rr.held_post[0], rr.post)
    toast_du_cadre(bg, 'Briefing envoyé')
    assert bg.evaluate(TOAST) == 'Briefing envoyé à la mission : Steppe Wind — M3 (%s)' % taille(len(post['body']))
    assert bg.evaluate("() => [document.getElementById('export-modal').hidden, document.getElementById('toast').classList.contains('ok')]") == [True, True]
    assert pg.evaluate(trame) == avant and pg.errs == [] and pg.downloads == []


def test_l_exemple_en_anglais_pese_un_peu_plus_d_un_mo(browser):
    rr = RRRetenue()
    rr.post = (200, {'id': 'd1', 'sha256': 'x'})
    pg, bg = briefing(browser, rr, lang='en', fausses=False)
    exporter(bg)
    choisir_rr(bg)
    liste_prete(bg)
    bg.locator('#export-png-go').click()
    toast_du_cadre(bg, 'Briefing sent')
    corps = rr.posts()[0]['body']
    assert pdf_lu(corps)['pages'] == 4 and 0.8e6 <= len(corps) <= 1.8e6, len(corps)
    assert bg.evaluate(TOAST) == 'Briefing sent to the mission: Steppe Wind — M3 (%s)' % taille(len(corps), 'en') and pg.errs == []


@pytest.mark.parametrize('events,texte', [
    ((200, []), {'fr': 'Aucune mission à venir où vous êtes présent (de −12 h à 7 jours).', 'en': 'No upcoming mission where you are present (from −12 h to 7 days).'}),
    ((500, {}), {'fr': '⚠ Vos missions ne se lisent pas : réessayez plus tard.', 'en': '⚠ Your missions cannot be read: try again later.'}),
    ('abort', {'fr': '⚠ Vos missions ne se lisent pas : réessayez plus tard.', 'en': '⚠ Your missions cannot be read: try again later.'})])
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_aucune_mission_ou_liste_illisible(browser, lang, events, texte):
    rr = RRRetenue()
    rr.events = events
    pg, bg = briefing(browser, rr, lang=lang)
    exporter(bg)
    choisir_rr(bg)
    attendre(bg, "document.getElementById('export-rr-body').textContent === arg", 'le message seul', lu="document.getElementById('export-rr-body').textContent", arg=texte[lang])
    d = bg.evaluate(FENETRE)
    assert d['off'] is True and bg.evaluate(LIGNES) == []
    bg.press('#export-png-fname', 'Enter')
    assert bg.evaluate(FENETRE)['ouverte'] and bg.evaluate('() => window.__rendus') == 0 and rr.posts() == [] and pg.errs == []


REFUS = [(401, '⚠ Session de la Ready Room expirée : reconnectez-vous.', '⚠ Ready Room session expired: sign in again.'),
         (403, "⚠ Envoi refusé : vous n'êtes pas inscrit présent à cette mission.", '⚠ Sending refused: you are not signed up as present for this mission.'),
         (404, '⚠ Mission introuvable ou annulée.', '⚠ Mission not found or cancelled.'),
         (413, '⚠ Briefing trop lourd : {0} (8 Mo au plus). Choisissez moins de pages.', '⚠ Briefing too heavy: {0} (8 MB at most). Choose fewer pages.'),
         (422, '⚠ Cette Ready Room ne reçoit pas encore les briefings.', '⚠ This Ready Room does not accept briefings yet.'),
         (500, '⚠ La Ready Room ne répond pas (500).', '⚠ The Ready Room does not answer (500).'),
         ('abort', '⚠ La Ready Room ne répond pas (réseau).', '⚠ The Ready Room does not answer (network).')]


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_les_refus_laissent_la_fenetre_ouverte(browser, lang):
    rr = RRRetenue()
    pg, bg = briefing(browser, rr, lang=lang)
    exporter(bg)
    choisir_rr(bg)
    liste_prete(bg)
    envoyer = 'Envoyer (4)' if lang == 'fr' else 'Send (4)'
    for i, (statut, fr_, en_) in enumerate(REFUS):
        rr.post = statut if statut == 'abort' else (statut, {'detail': 'x'})
        bg.locator('#export-png-go').click()
        attendre_python_posts(pg, rr, i + 1)
        attendu = (fr_ if lang == 'fr' else en_).replace('{0}', taille(len(rr.posts()[-1]['body']) if statut != 'abort' else 0, lang))
        toast_du_cadre(bg, attendu)
        attendre(bg, "!document.getElementById('export-png-go').disabled", 'le bouton actif de nouveau')
        d = bg.evaluate(FENETRE)
        assert d['ouverte'] and d['bouton'] == envoyer and bg.evaluate(TOAST) == attendu, (statut, d)
        assert bg.evaluate("() => document.getElementById('toast').classList.contains('err')")
    # puis un envoi qui remplace le sien (200)
    rr.post = (200, {'id': 'd1', 'sha256': 'x'})
    bg.locator('#export-png-go').click()
    toast_du_cadre(bg, 'Briefing envoyé' if lang == 'fr' else 'Briefing sent')
    assert bg.evaluate(FENETRE)['ouverte'] is False and pg.errs == []


def attendre_python_posts(pg, rr, n):
    for _ in range(600):
        if len(rr.posts()) >= n:
            return
        pg.evaluate('() => new Promise(r => setTimeout(r, 50))')
    raise AssertionError('POST attendus : %d, lus : %d' % (n, len(rr.posts())))


def test_fermee_pendant_la_generation_rien_n_est_envoye(browser):
    rr = RRRetenue()
    pg, bg = briefing(browser, rr)
    bg.evaluate(PAGES_RETENUES)
    exporter(bg)
    choisir_rr(bg)
    liste_prete(bg)
    # fermée pendant la première page, puis pendant la dernière (rouverte entre-temps : la fenêtre neuve n'est pas touchée)
    for rendues in (0, 3):
        if rendues:
            exporter(bg)
            choisir_rr(bg)
            liste_prete(bg)
        n0 = bg.evaluate('() => window.__rendus')
        bg.locator('#export-png-go').click()
        for i in range(rendues):
            attendre(bg, 'window.__attente.length === 1', 'une page en attente', polling=50)
            bg.evaluate('() => window.__lacher()')
        attendre(bg, 'window.__attente.length === 1', 'une page en attente', polling=50)
        assert bg.evaluate(FENETRE)['bouton'] == 'Génération %d/4…' % (rendues + 1)
        bg.locator('#export-cancel').click()
        exporter(bg)
        neuve = bg.evaluate(FENETRE)
        bg.evaluate('() => window.__lacher()')
        attendre(bg, 'window.__rendus === arg', 'la page rendue', arg=n0 + rendues + 1, polling=50)
        pg.evaluate('() => new Promise(r => setTimeout(r, 500))')
        assert bg.evaluate('() => window.__attente.length') == 0 and bg.evaluate(FENETRE) == neuve and rr.posts() == []
        bg.locator('#export-cancel').click()
    assert pg.errs == []


def test_fermee_pendant_l_envoi_le_resultat_est_dit(browser):
    rr = RRRetenue()
    rr.hold_post = True
    pg, bg = briefing(browser, rr)
    exporter(bg)
    choisir_rr(bg)
    liste_prete(bg)
    bg.locator('#export-png-go').click()
    attendre_python_posts(pg, rr, 1)
    bg.locator('#export-cancel').click()
    exporter(bg)
    rr.hold_post = False
    rr.answer(rr.held_post[0], rr.post)
    toast_du_cadre(bg, 'Briefing envoyé à la mission : Steppe Wind — M3')
    assert bg.evaluate(FENETRE)['ouverte'] and pg.errs == []       # la fenêtre rouverte reste


def test_une_reponse_apres_la_fermeture_est_ignoree(browser):
    rr = RRRetenue()
    rr.hold_events = True
    pg, bg = briefing(browser, rr)
    exporter(bg)
    choisir_rr(bg)
    attendre_python_len(pg, rr, 1)
    bg.locator('#export-cancel').click()
    exporter(bg)
    rr.answer(rr.held[0], rr.events)
    pg.evaluate('() => new Promise(r => setTimeout(r, 500))')
    d = bg.evaluate(FENETRE)
    assert d['champ'] is False and bg.evaluate(LIGNES) == [] and bg.evaluate("() => document.getElementById('export-rr-body').textContent") == ''
    choisir_rr(bg)
    attendre_python_len(pg, rr, 2)
    rr.answer(rr.held[1], rr.events)
    liste_prete(bg)
    assert len(bg.evaluate(LIGNES)) == 2 and pg.errs == []


# ---------------------------------------------------------------------------------------------------- le PDF et son poids
def test_bg_pdf_et_la_regle_du_poids(browser):
    """bgPdf et bgPdfFit, sans rendre de pages : des « JPEG » factices et une limite choisie."""
    rr = RRRetenue()
    pg, bg = briefing(browser, rr)
    r = bg.evaluate("""async () => {
      const jpeg = n => { const u = new Uint8Array(n); u.set([0xFF, 0xD8]); u.set([0xFF, 0xD9], n - 2); return u; };
      const demandes = [], encode = async (w, h) => { demandes.push([w, h]); return [{ jpeg: jpeg(w), w: w, h: h }, { jpeg: jpeg(10), w: w, h: h }]; };
      const grand = await bgPdfFit(encode, 'Été — « M3 » 😀', 1e6), a = demandes.splice(0);
      const petit = await bgPdfFit(encode, 'x', grand.length - 100), b = demandes.splice(0);
      const trop = await bgPdfFit(encode, 'x', 10), c = demandes.splice(0);
      return { grand: Array.from(grand), petit: Array.from(petit), trop: trop.length, a: a, b: b, c: c, type: Object.prototype.toString.call(grand) };
    }""")
    assert r['type'] == '[object Uint8Array]'
    assert r['a'] == [[1654, 2339]] and r['b'] == r['c'] == [[1654, 2339], [1240, 1754]] and r['trop'] > 10
    assert pdf_lu(bytes(r['grand'])) == {'pages': 2, 'images': [(1654, 2339)] * 2, 'titre': 'Été — « M3 » 😀'}
    assert pdf_lu(bytes(r['petit']))['images'] == [(1240, 1754)] * 2 and pg.errs == []


def test_trop_lourd_le_second_essai_puis_le_refus(browser):
    """La limite abaissée : les mêmes rendus refaits en 1 240 × 1 754 ; au-delà encore, rien n'est envoyé et la fenêtre reste ouverte."""
    rr = RRRetenue()
    pg, bg = briefing(browser, rr)
    assert pg.evaluate('() => MP_RR_BRIEF.max') == 8388608
    exporter(bg)
    choisir_rr(bg)
    liste_prete(bg)
    # le poids des deux essais, relevé sur les mêmes fausses pages
    poids = bg.evaluate("""async () => { const p = []; for (let i = 0; i < 4; i++) p.push(await renderPageToPng()); window.__rendus = 0;
      return [(bgPdf(await bgPdfPages(p, 1654, 2339), 'x')).length, (bgPdf(await bgPdfPages(p, 1240, 1754), 'x')).length]; }""")
    assert poids[1] < poids[0]
    pg.evaluate('m => { MP_RR_BRIEF.max = m; }', 10)
    bg.locator('#export-png-go').click()
    toast_du_cadre(bg, 'Briefing trop lourd')
    assert re.fullmatch(r'⚠ Briefing trop lourd : \d+ Ko \(8 Mo au plus\)\. Choisissez moins de pages\.', bg.evaluate(TOAST))
    assert bg.evaluate(FENETRE)['ouverte'] and rr.posts() == [] and bg.evaluate('() => window.__rendus') == 4
    attendre(bg, "!document.getElementById('export-png-go').disabled", 'le bouton actif de nouveau')
    pg.evaluate('m => { MP_RR_BRIEF.max = m; }', (poids[0] + poids[1]) // 2)
    bg.evaluate('() => { window.__rendus = 0; }')
    bg.locator('#export-png-go').click()
    toast_du_cadre(bg, 'Briefing envoyé')
    assert pdf_lu(rr.posts()[0]['body'])['images'] == [(1240, 1754)] * 4 and bg.evaluate('() => window.__rendus') == 4 and pg.errs == []


# ---------------------------------------------------------------------------------------------------- les textes
TEXTES = {
    'fr': {'share.brief.mine': 'votre briefing y est déjà : il sera remplacé', 'share.brief.done': 'Briefing envoyé à la mission : {0} ({1})',
           'share.brief.denied': "⚠ Envoi refusé : vous n'êtes pas inscrit présent à cette mission.", 'share.brief.old': '⚠ Cette Ready Room ne reçoit pas encore les briefings.',
           'share.brief.size': '⚠ Briefing trop lourd : {0} (8 Mo au plus). Choisissez moins de pages.'},
    'en': {'share.brief.mine': 'your briefing is already there: it will be replaced', 'share.brief.done': 'Briefing sent to the mission: {0} ({1})',
           'share.brief.denied': '⚠ Sending refused: you are not signed up as present for this mission.', 'share.brief.old': '⚠ This Ready Room does not accept briefings yet.',
           'share.brief.size': '⚠ Briefing too heavy: {0} (8 MB at most). Choose fewer pages.'}}
FM = ('Ouverte depuis une <strong>Ready Room</strong>, la fenêtre a un format de plus, <strong>Ready Room</strong> : les pages choisies partent en un seul PDF sur la fiche d’une de vos missions à venir où vous êtes présent. '
      'Les pilotes inscrits l’y ouvrent, et vous pouvez l’annoncer sur Discord depuis cette fiche. Un second envoi sur la même mission remplace le vôtre. Le texte de ce PDF ne se sélectionne pas ; '
      'pour un PDF au texte sélectionnable, prenez <strong>PDF</strong>.',
      'Opened from a <strong>Ready Room</strong>, the window has one more format, <strong>Ready Room</strong>: the chosen pages leave as a single PDF on the page of one of your upcoming missions where you are present. '
      'The pilots signed up for it open it there, and you can announce it on Discord from that page. Sending again on the same mission replaces yours. The text of this PDF cannot be selected; '
      'for a PDF with selectable text, choose <strong>PDF</strong>.')


def test_les_textes_le_field_manual_et_le_changelog(browser):
    pg = page(contexte(browser), SHELL_URL)
    for lang, textes in TEXTES.items():
        d = pg.evaluate('l => I18N[l]', lang)
        assert {k: d.get(k) for k in textes} == textes
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace('\u202f', ' ').replace('\u00a0', ' ')
    assert [fm.count(t) for t in FM] == [1, 1]
    bg = fm[fm.index('<section id="page-bg"'):fm.index('<!-- /page-bg -->')]
    assert bg.index('Vers le kneeboard</h4>') < bg.index(FM[0]) < bg.index('Saisir sur les pages</h4>')
    rp = fm[fm.index('<section id="page-rp"'):fm.index('<!-- /page-rp -->')]
    i = [rp.index(x) for x in ('Les symboles</h4>', 'Sous <strong>Symboles</strong>', 'Les menaces</h4>', 'Pour qu’une menace s’affiche')]
    assert i == sorted(i) and 'Symbols</h4>' in rp
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    bloc = ('**Send to the Ready Room**\n- Opened from a Ready Room, the Export window sends the chosen pages, as a single PDF, to the page of one of your upcoming missions. Sending again replaces it.\n')
    section = section_contenant(log, bloc)
    brief = section[section.index('### Briefing Generator'):section.index('### Datacard Generator')]
    assert brief.index('**Charts**') < brief.index(bloc) < brief.index('**Weather**') and pg.errs == []
