"""Remettre mon vol : la fenêtre du Flight Configurator (« À la mission » dans une Ready Room, « Ou par fichier » partout), les quatre chemins de l'étape 4, et « Remis à la mission » dans HQ.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium). La Ready Room est simulée comme au partage (test_partage_mission.FauxRR), avec en plus les paquets remis (PUT et lecture par id).
Les contrôles passent par le DOM, le stockage et les requêtes interceptées, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import base64
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_accueil_stable, attendre_outil, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_contrastes_textes import BALAYAGE, CONTRASTE_SRGB_JS  # noqa: E402
from test_kneeboard import LAND, PORT, add_files, fixture_files, open_tool  # noqa: E402
from test_partage_mission import (APP, INDIC, SHELL_URL, FauxRR, contexte, n_toast, nouveau_toast, occ, page, rr_fini,  # noqa: E402
                                  rr_shell, sans_date, sauvegarder)

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

A = occ('e-sable', '2026-12-09T19:30:00Z', 'Op. Tempête de sable', 'Caucasus')
B = occ('e-cas', '2026-12-11T19:30:00Z', 'Entraînement CAS', '')
DEPOTS_A = '/api/events/e-sable/occurrences/2026-12-09/depots'
QUAND = {'fr': ['mer. 9 déc. · 20 h 30', 'ven. 11 déc. · 20 h 30'], 'en': ['Wed 9 Dec · 20:30', 'Fri 11 Dec · 20:30']}
NOTE = 'Visible des pilotes inscrits à la mission (présent ou peut-être) ; effacé 30 jours après la mission.'
OUVERTE = "!document.getElementById('fn-modal').hidden"
LIRE = """() => { const q = s => document.querySelector(s), m = q('#fn-modal'), txt = s => q(s) ? q(s).textContent : null;
  return { title: txt('#fn-title'), pk: [...m.querySelectorAll('.rv-pk > *')].map(e => e.textContent), h: [...m.querySelectorAll('.rv-h')].map(e => e.textContent),
    rows: [...m.querySelectorAll('.rr-row')].map(li => ({ when: li.querySelector('.rr-when').textContent, what: li.querySelector('.rr-what').textContent,
      mine: li.querySelector('.rr-mine') && li.querySelector('.rr-mine').textContent, also: li.querySelector('.rr-also') && li.querySelector('.rr-also').textContent,
      checked: li.querySelector('input').checked })),
    msg: txt('#rv-mission p[role=status]'), note: txt('#rv-mission .rv-note'), go: q('#rv-go') && { text: q('#rv-go').textContent, off: q('#rv-go').disabled },
    file: { text: txt('#fn-go'), primary: q('#fn-go').classList.contains('primary') }, focus: document.activeElement && (document.activeElement.id || document.activeElement.type) }; }"""
ETAPE = "() => localStorage.getItem('trame_fl_v1')"
MARQUEE = {'format': 1, 'marks': {'4': True}}


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


class RRPaquets(FauxRR):
    """La Ready Room des paquets remis : self.put la réponse d'un PUT /api/depots/<id>, self.bodies les réponses d'un GET /api/depots/<id> (404 sinon).
    self.retient ('list', 'post', 'put', 'read') garde ces requêtes sans répondre, dans self.gardees : le test les libère avec self.answer."""

    def __init__(self):
        super().__init__()
        self.events = (200, [A, B])
        self.put = (200, {'id': 'p1'})
        self.bodies = {}
        self.retient = set()
        self.gardees = []

    def handle(self, route):
        req = route.request
        u = urlparse(req.url)
        m = re.fullmatch(r'/api/depots/([^/]+)', u.path)
        liste = re.fullmatch(r'/api/events/[^/]+/occurrences/[^/]+/depots', u.path)
        sorte = ('put' if req.method == 'PUT' else 'read') if m and req.method in ('PUT', 'GET') else ('post' if req.method == 'POST' else 'list') if liste else None
        if sorte and (m or sorte in self.retient):
            self.log.append({'method': req.method, 'path': u.path, 'qs': u.query, 'query': parse_qs(u.query), 'body': req.post_data_buffer, 'ctype': req.headers.get('content-type')})
            if sorte in self.retient:
                self.gardees.append(route)
            else:
                self.answer(route, self.put if sorte == 'put' else self.bodies.get(m.group(1), (404, {})))
            return
        super().handle(route)

    def retenue(self, pg, n=1):
        """Attend que n requêtes soient retenues."""
        for _ in range(600):
            if len(self.gardees) >= n:
                return self.gardees[n - 1]
            pg.evaluate('() => 0')
            time.sleep(0.05)
        raise AssertionError('état attendu : %d requête(s) retenue(s) ; lu : %d' % (n, len(self.gardees)))

    def depose(self, liste, ev=A):
        self.depots[(ev['event_id'], ev['occ_date'])] = (200, {'depots': liste})

    def envois(self):
        return [(x['method'], x['path']) for x in self.log if x['method'] in ('POST', 'PUT')]


def depot(did, nom, sha='s1', par='Viper', taille=2048, mien=True, kind='paquet'):
    return {'id': did, 'kind': kind, 'nom': nom, 'format': 'dcs-flight-package-v2', 'par': {'profile_id': 7, 'nom': par}, 'le': '2026-12-07T18:00:00Z', 'taille': taille, 'sha256': sha, 'mien': mien}


def vol(br, rr=None, pages=0, nom=None, **kw):
    """Un vol de Flight Leader (l'exemple) ouvert dans le Flight Configurator, avec `pages` pages de kneeboard ; rr absent : la page file://."""
    pg = page(contexte(br, **kw), SHELL_URL) if rr is None else rr_shell(br, rr, **kw)
    exemple(pg, 'fl')
    fc = open_tool(pg, 'fc')
    if nom:
        fc.evaluate('(n) => { S.flights[0].name = n; }', nom)
    if pages:
        add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}, {'name': 'portrait.png', 'mimeType': 'image/png', 'buffer': PORT}][:pages], pages)
    return pg, fc


def noms(fc):
    return fc.evaluate("() => S.flights.map(f => f.name.trim()).join(' + ')")


def ouvre(fc, rr=True):
    """« Remettre » : la fenêtre, et dans une Ready Room la liste (ou son message) arrivée."""
    fc.evaluate('() => MP_REMETTRE()')
    attendre(fc, OUVERTE, 'la fenêtre « Remettre mon vol »')
    if rr:
        attendre(fc, "(() => { const m = document.querySelector('#rv-mission'); if (!m) return false; const p = m.querySelector('p[role=status]'); return !!m.querySelector('.rr-row') || (!!p && p.textContent !== window.parent.MP_RR_PAQUET.loadText); })()",
                 'les missions, ou leur message', lu="document.querySelector('#fn-modal').outerHTML.slice(0, 900)", delai=30000)


def fichier(pg, fc):
    """Le bouton par fichier de la fenêtre ouverte : (nom, octets) du téléchargement."""
    with pg.expect_download(timeout=60000) as dl:
        fc.evaluate("() => document.getElementById('fn-go').click()")
    attendre(fc, "!KB.busy", 'les pages finies')
    return dl.value.suggested_filename, Path(dl.value.path()).read_bytes()


def archive(octets):
    with zipfile.ZipFile(io.BytesIO(octets)) as z:
        return {n: z.read(n) for n in z.namelist()}


def remet(pg, fc):
    n0 = n_toast(fc)
    fc.locator('#rv-go').click()
    msg = nouveau_toast(fc, n0, delai=60000)
    attendre(fc, '!RV.sending && !KB.busy', 'la remise finie')
    return msg


# ---------------------------------------------------------------------------------------------------- 1 : par fichier, hors Ready Room
def test_par_fichier_hors_ready_room(browser, tmp_path):
    pg, fc = vol(browser)
    ouvre(fc, rr=False)
    vu = fc.evaluate(LIRE)
    groupe = noms(fc)
    assert vu['title'] == 'Remettre mon vol' and vu['h'] == [] and vu['go'] is None and vu['rows'] == [] and vu['file'] == {'text': 'Exporter', 'primary': True}
    assert vu['pk'][0] == groupe and len(vu['pk']) == 2 * len(fc.evaluate('() => S.flights')) and re.search(r'^\d+ Mi-24P · route, radios, emports$', vu['pk'][1]), vu['pk']
    nom, octets = fichier(pg, fc)
    d = json.loads(octets)
    assert nom.endswith('.json') and 'kneeboardImages' not in d
    assert sans_date(octets.decode('utf-8')) == sans_date(fc.evaluate('() => JSON.stringify(buildPackage())'))
    assert json.loads(pg.evaluate(ETAPE)) == MARQUEE
    # avec des pages : le .zip, qui ne porte jamais kneeboardImages
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}], 1)
    ouvre(fc, rr=False)
    assert fc.evaluate(LIRE)['pk'][1].endswith(', 1 page de kneeboard')
    nom, octets = fichier(pg, fc)
    z = archive(octets)
    assert nom.endswith('.zip') and sorted(z)[-1] == 'package.json' and len([n for n in z if n.startswith('kneeboard/')]) == 1 and 'kneeboardImages' not in json.loads(z['package.json'])
    # HQ : ni section, ni bouton renommé
    hq = open_tool(pg, 'hq')
    hq.set_input_files('#miz-file-input', str(fixture_files(tmp_path)))
    attendre(hq, '!!_HQ_MIZ_CONTEXT', 'le .miz ouvert', delai=30000)
    hq.locator('#btn-packages').click()
    attendre(hq, "!document.getElementById('pk-load-btn').closest('[hidden]')", 'la fenêtre des paquets')
    assert hq.evaluate("() => [document.querySelectorAll('.rm, #rm-load').length, document.getElementById('pk-load-btn').textContent]") == [0, 'Importer des paquets']
    assert pg.api == [] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 2 : remettre à une mission
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_remettre_a_une_mission(browser, lang):
    fr = lang == 'fr'
    rr = RRPaquets()
    pg, fc = vol(browser, rr, pages=2, lang=lang)
    bande = 'Le paquet de vol part à la mission choisie ; HQ l’y retrouve.' if fr else 'The flight package goes to the mission you choose; HQ finds it there.'
    assert bande in pg.evaluate("() => document.getElementById('tr-band-fl').textContent")
    ouvre(fc)
    nom, vu = noms(fc), fc.evaluate(LIRE)
    assert vu['title'] == ('Remettre mon vol' if fr else 'Hand over my flight')
    assert vu['h'] == (['À la mission', 'Ou par fichier'] if fr else ['To the mission', 'Or as a file'])
    assert [r['when'] for r in vu['rows']] == QUAND[lang] and [r['what'] for r in vu['rows']] == ['Op. Tempête de sable · Caucasus', 'Entraînement CAS']
    assert [(r['checked'], r['mine'], r['also']) for r in vu['rows']] == [(True, None, None), (False, None, None)]
    assert vu['note'] == (NOTE if fr else 'Seen by the pilots signed up for the mission (present or maybe); deleted 30 days after the mission.')
    assert vu['go'] == {'text': 'Remettre' if fr else 'Hand over', 'off': False} and vu['file'] == {'text': 'Exporter' if fr else 'Export', 'primary': False} and vu['focus'] == 'radio'
    assert vu['pk'][1].endswith(', 2 pages de kneeboard' if fr else ', 2 kneeboard pages')
    avant = pg.evaluate(INDIC)
    assert pg.evaluate(ETAPE) is None
    msg = remet(pg, fc)
    [post] = rr.posts()
    assert post['path'] == DEPOTS_A and post['query'] == {'kind': ['paquet'], 'nom': [nom]} and post['ctype'] == 'application/json'
    poids = '%d %s' % (int(len(post['body']) / 1024 + 0.5), 'Ko' if fr else 'KB')
    assert msg == ('Vol remis à la mission : Op. Tempête de sable (%s)' if fr else 'Flight handed over to the mission: Op. Tempête de sable (%s)') % poids
    assert json.loads(pg.evaluate(ETAPE)) == MARQUEE and fc.evaluate("() => document.getElementById('fn-modal').hidden")
    apres = pg.evaluate(INDIC)
    assert (apres['st'], apres['texte'], apres['hidden']) == (avant['st'], avant['texte'], avant['hidden']) and pg.downloads == []
    # le corps : le package.json du .zip du même vol, plus ses images
    ouvre(fc)
    _, octets = fichier(pg, fc)
    z, corps = archive(octets), json.loads(post['body'])
    images = corps.pop('kneeboardImages')
    corps.pop('createdAt')
    assert corps == sans_date(z.pop('package.json').decode('utf-8'))
    assert {'kneeboard/' + n: base64.b64decode(v) for n, v in images.items()} == z and len(z) == 2
    assert len(rr.posts()) == 1 and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 3 : le même nom remplace
def test_le_meme_vol_remis_de_nouveau(browser):
    rr = RRPaquets()
    pg, fc = vol(browser, rr)
    nom = noms(fc)
    rr.depose([depot('p1', nom), depot('x', nom, mien=False), depot('t', nom, kind='travail')])
    ouvre(fc)
    assert [(r['mine'], r['also']) for r in fc.evaluate(LIRE)['rows']] == [('votre vol %s y est déjà : il sera remplacé' % nom, None), (None, None)]
    assert remet(pg, fc).startswith('Vol remis à la mission')
    assert rr.envois() == [('PUT', '/api/depots/p1')] and rr.api('PUT')[0]['query'] == {'nom': [nom]} and json.loads(rr.api('PUT')[0]['body'])['flights']
    # retiré entre-temps : le PUT rend 404, le paquet est déposé
    del rr.log[:]
    rr.put = (404, {})
    ouvre(fc)
    assert remet(pg, fc).startswith('Vol remis à la mission')
    assert rr.envois() == [('PUT', '/api/depots/p1'), ('POST', DEPOTS_A)]
    # un autre nom : un nouveau dépôt, et l'autre est dit
    del rr.log[:]
    rr.depose([depot('p2', 'AUTRE'), depot('p3', 'ENCORE')])
    ouvre(fc)
    assert [(r['mine'], r['also']) for r in fc.evaluate(LIRE)['rows']][0] == (None, 'vous y avez aussi remis : AUTRE, ENCORE')
    remet(pg, fc)
    assert rr.envois() == [('POST', DEPOTS_A)] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 4 : les refus ; la liste vide ou illisible
REFUS = {'trop lourd': '⚠ Vol trop lourd pour la Ready Room : %s (10 Mo au plus). Retirez des pages du kneeboard, ou passez par le fichier.',
         401: '⚠ Session de la Ready Room expirée : reconnectez-vous.',
         403: "⚠ Remise refusée : vous n'êtes pas inscrit présent à cette mission.",
         404: None,
         409: '⚠ Cette mission a déjà 30 paquets et calques : passez par le fichier.',
         413: '⚠ Vol trop lourd pour la Ready Room : %s (10 Mo au plus). Retirez des pages du kneeboard, ou passez par le fichier.',
         500: '⚠ La Ready Room ne répond pas (500).',
         'abort': '⚠ La Ready Room ne répond pas (réseau).'}


@pytest.mark.parametrize('cas', list(REFUS))
def test_les_refus(browser, cas):
    rr = RRPaquets()
    pg, fc = vol(browser, rr)
    if cas == 'trop lourd':
        pg.evaluate('() => { MP_RR_PAQUET.max = 100; }')
    else:
        rr.post = 'abort' if cas == 'abort' else (cas, {})
    ouvre(fc)
    del rr.log[:]
    msg = remet(pg, fc)
    assert cas != 'trop lourd' or rr.log == []
    attendu = REFUS[cas] if cas != 404 else pg.evaluate("() => t('share.err.gone')")
    if '%s' in attendu:
        assert re.fullmatch(re.escape(attendu).replace('%s', r'\d+ Ko'), msg), msg
    else:
        assert msg == attendu
    assert len(rr.posts()) == (0 if cas == 'trop lourd' else 1) and pg.evaluate(ETAPE) is None and pg.errs == []


@pytest.mark.parametrize('evenements,cle', [((200, []), 'share.none'), ((500, {}), 'share.err.list')])
def test_sans_mission_le_fichier_reste(browser, evenements, cle):
    rr = RRPaquets()
    rr.events = evenements
    pg, fc = vol(browser, rr)
    ouvre(fc)
    vu = fc.evaluate(LIRE)
    assert vu['msg'] == pg.evaluate('(k) => t(k)', cle) and vu['rows'] == [] and vu['go']['off'] is True and vu['focus'] == 'fn-name'
    with pg.expect_download(timeout=60000) as dl:
        fc.locator('#fn-name').press('Enter')
    assert dl.value.suggested_filename.endswith('.json') and json.loads(Path(dl.value.path()).read_bytes())['flights'] and rr.envois() == [] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 5 : HQ, « Remis à la mission »
def paquet(groupe, **plus):
    d = {'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-07T18:00:00.000Z', 'createdBy': 'Flight Configurator', 'theatre': 'Syria',
         'flights': [{'groupName': groupe, 'coalition': 'blue', 'groupFrequency': None, 'route': None, 'departure': None,
                      'units': [{'name': groupe + '-1', 'type': 'Mi-8MT', 'callsign': 'Enfield11', 'liveryId': None, 'radios': None, 'payload': {'fuel': 900}, 'stand': None}]}]}
    d.update(plus)
    return (200, json.dumps(d))


LIRE_HQ = """() => ({ h: document.getElementById('rm-h').textContent, msg: document.getElementById('rm-msg').style.display === 'none' ? null : document.getElementById('rm-msg').textContent,
  options: [...document.querySelectorAll('#rm-mission option')].map(o => o.textContent),
  rows: [...document.querySelectorAll('#rm-list .rm-r')].map(r => ({ nom: r.querySelector('.rm-n').textContent, par: r.querySelector('.rm-w').textContent,
    etat: r.querySelector('.rm-s') ? r.querySelector('.rm-s').textContent : null, on: r.querySelector('input').checked, balises: r.querySelectorAll('.rm-n *, .rm-w *').length })),
  bouton: { text: document.getElementById('rm-load').textContent, off: document.getElementById('rm-load').disabled } })"""


def fenetre_hq(hq):
    """Ferme la fenêtre si elle est ouverte, l'ouvre, attend la liste (ou son message)."""
    hq.evaluate("() => { hqWinClose('pk'); }")
    hq.locator('#btn-packages').click()
    attendre(hq, "!!RM.br && !!RM.list && !RM.busy && !_PK_BUSY", 'la liste des paquets remis', lu="document.getElementById('hq-pk-win') && document.getElementById('hq-pk-win').outerHTML.slice(0, 600)", delai=30000)


def hq_ouvert(br, rr, miz, **kw):
    pg = rr_shell(br, rr, **kw)
    hq = open_tool(pg, 'hq')
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT', 'le .miz ouvert', delai=30000)
    return pg, hq


def mission(hq, i):
    """La liste « Mission » est le choix commun de la suite : on l'ouvre et on touche la ligne."""
    hq.locator('.rm .tbm-trigger').click()
    hq.locator('.tbm-panel li.tbm-opt').nth(i).click()


def charge(hq):
    hq.locator('#rm-load').click()
    attendre(hq, '!RM.busy && !_PK_BUSY', 'le chargement fini', delai=30000)


def test_hq_les_paquets_remis(browser, tmp_path):
    pilote = '<img src=x onerror="window.__x=1">'
    rr = RRPaquets()
    d1, d2 = depot('h1', '<b>HIND</b>', par=pilote), depot('h2', 'SAME', sha='t1', taille=3 * 1024 * 1024)
    rr.depose([d1, d2, depot('tr', 'un travail', kind='travail')])
    rr.bodies = {'h1': paquet('HIND'), 'h2': paquet('SAME')}
    miz = fixture_files(tmp_path)
    pg, hq = hq_ouvert(browser, rr, miz)
    fenetre_hq(hq)
    vu = hq.evaluate(LIRE_HQ)
    assert vu['h'] == 'Remis à la mission (2)' and vu['msg'] is None
    assert vu['options'] == ['mer. 9 déc. · 20 h 30 — Op. Tempête de sable', 'ven. 11 déc. · 20 h 30 — Entraînement CAS']
    assert vu['rows'] == [{'nom': '<b>HIND</b>', 'par': 'par %s · lun. 7 déc. · 19 h 00 · 2 Ko' % pilote, 'etat': None, 'on': True, 'balises': 0},
                          {'nom': 'SAME', 'par': 'par Viper · lun. 7 déc. · 19 h 00 · 3,0 Mo', 'etat': None, 'on': True, 'balises': 0}]
    assert vu['bouton'] == {'text': 'Charger 2 paquets', 'off': False} and hq.evaluate("() => [window.__x, document.getElementById('pk-load-btn').textContent]") == [None, 'Importer des fichiers']
    assert [x['path'] for x in rr.api('GET') if x['path'].startswith('/api/depots/')] == []
    charge(hq)
    vu = hq.evaluate(LIRE_HQ)
    assert [(r['etat'], r['on']) for r in vu['rows']] == [('chargé', False), ('chargé', False)] and vu['bouton'] == {'text': 'Charger', 'off': True}
    assert hq.evaluate("() => _PK_LIST.map(p => [p.depot.id, p.flights.map(f => f.groupName)])") == [['h2', ['SAME']], ['h1', ['HIND']]]
    # retiré de la liste des paquets chargés : plus « chargé » ; rechargé
    hq.locator('#pk-list button[data-pk-remove]').first.click()
    fenetre_hq(hq)
    assert [(r['etat'], r['on']) for r in hq.evaluate(LIRE_HQ)['rows']] == [('chargé', False), (None, False)]
    hq.locator('#rm-list .rm-r input').nth(1).click()
    charge(hq)
    # remis de nouveau depuis le chargement
    rr.depose([dict(d1, sha256='s2'), d2])
    fenetre_hq(hq)
    vu = hq.evaluate(LIRE_HQ)
    assert [(r['etat'], r['on']) for r in vu['rows']] == [('changé depuis votre chargement', True), ('chargé', False)] and vu['bouton'] == {'text': 'Charger 1 paquet', 'off': False}
    # un illisible parmi deux : l'autre entre, l'illisible est dit
    rr.depose([dict(d1, sha256='s3'), dict(d2, sha256='t2')])
    rr.bodies['h2'] = (500, {})
    fenetre_hq(hq)
    n0 = n_toast(hq)
    charge(hq)
    assert nouveau_toast(hq, n0).startswith('⚠ ') and 'SAME.json' in nouveau_toast(hq, n0)
    refus = hq.evaluate("() => _PK_REFUSED.map(r => [r.name, pkReasonText(r.reason)])")
    assert refus == [['SAME.json', 'La Ready Room ne répond pas (500).']]
    assert 'refusé : SAME.json — La Ready Room ne répond pas (500).' in hq.evaluate("() => document.getElementById('hq-pk-win') ? document.getElementById('hq-pk-win').textContent : document.body.textContent")
    assert [(r['etat'], r['on']) for r in hq.evaluate(LIRE_HQ)['rows']] == [('chargé', False), ('changé depuis votre chargement', True)]
    # appliqués, les paquets sortent de la liste et restent « chargé »
    rr.bodies['h2'] = paquet('SAME')
    charge(hq)
    hq.evaluate("() => document.getElementById('pk-apply-btn').click()")
    attendre(hq, '!!_PK_REPORT && !_PK_BUSY', 'le compte rendu', delai=30000)
    assert hq.evaluate('() => _PK_LIST.length') == 0
    fenetre_hq(hq)
    assert [r['etat'] for r in hq.evaluate(LIRE_HQ)['rows']] == ['chargé', 'chargé']
    # la mission effacée puis rouverte : plus rien n'est « chargé »
    assert hq.evaluate("() => { hqWinClose('pk'); return window.MP_HQ.clear(); }") is True
    attendre(hq, '!_HQ_MIZ_CONTEXT', 'la mission effacée')
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT && !_mizLoading', 'le .miz rouvert', delai=30000)
    fenetre_hq(hq)
    assert [(r['etat'], r['on']) for r in hq.evaluate(LIRE_HQ)['rows']] == [(None, True), (None, True)]
    # une autre mission, sans paquet ; une liste illisible
    mission(hq, 1)
    attendre(hq, "!!RM.list && !document.querySelector('#rm-list .rm-r')", "la liste de l'autre mission")
    vu = hq.evaluate(LIRE_HQ)
    assert vu['h'] == 'Remis à la mission (0)' and vu['msg'] == 'Aucun paquet remis à cette mission.' and vu['bouton'] == {'text': 'Charger', 'off': True}
    rr.depots[(A['event_id'], A['occ_date'])] = (500, {})
    mission(hq, 0)
    attendre(hq, "!!RM.list && !!RM.list.msg", 'la liste illisible')
    assert hq.evaluate(LIRE_HQ)['msg'] == '⚠ La Ready Room ne répond pas (500).' and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 6 : aller et retour
def enregistre(pg, hq, chemin):
    hq.evaluate("() => { hqWinClose('pk'); document.getElementById('btn-save').click(); }")
    attendre(hq, OUVERTE, 'la fenêtre du nom')
    with pg.expect_download(timeout=60000) as dl:
        hq.evaluate("() => document.getElementById('fn-go').click()")
    dl.value.save_as(str(chemin))
    return archive(chemin.read_bytes())


def applique(hq):
    hq.evaluate("() => document.getElementById('pk-apply-btn').click()")
    attendre(hq, '!!_PK_REPORT && !_PK_BUSY', 'le compte rendu', delai=30000)


def test_le_vol_remis_ecrit_la_meme_mission_que_le_zip(browser, tmp_path):
    rr = RRPaquets()
    pg, fc = vol(browser, rr, pages=2, nom='HIND')
    fc.evaluate("() => { S.flights[0].coalition = 'blue'; }")      # le camp du groupe HIND de la mission
    ouvre(fc)
    remet(pg, fc)
    ouvre(fc)
    _, octets = fichier(pg, fc)
    (tmp_path / 'vol.zip').write_bytes(octets)
    corps = rr.posts()[0]['body'].decode('utf-8')
    miz = fixture_files(tmp_path)
    # par le .zip
    pg1, hq1 = hq_ouvert(browser, RRPaquets(), miz)
    hq1.set_input_files('#pk-file-input', str(tmp_path / 'vol.zip'))
    attendre(hq1, "_PK_LIST.length === 1 && !_PK_BUSY", 'le .zip chargé', delai=30000)
    applique(hq1)
    par_zip = enregistre(pg1, hq1, tmp_path / 'par_zip.miz')
    # par la mission
    rr2 = RRPaquets()
    rr2.depose([depot('h1', 'HIND')])
    rr2.bodies = {'h1': (200, corps)}
    pg2, hq2 = hq_ouvert(browser, rr2, miz)
    fenetre_hq(hq2)
    charge(hq2)
    applique(hq2)
    remis = enregistre(pg2, hq2, tmp_path / 'remis.miz')
    pages = [n for n in remis if n.startswith('KNEEBOARD/') and '/HIND_' in n]
    assert len(pages) == 2, sorted(remis)
    assert remis == par_zip
    assert pg.errs == pg1.errs == pg2.errs == []


# ---------------------------------------------------------------------------------------------------- 7 : les quatre chemins de l'étape 4
def fenetre_fc(pg):
    attendre(pg, "activeModule === 'fc' && !!iframes.fc && iframes.fc.mpState === 'ready'", 'le Flight Configurator', lu='[activeModule, iframes.fc && iframes.fc.mpState]', delai=60000)
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre(fc, OUVERTE, 'la fenêtre « Remettre mon vol »', delai=30000)
    assert fc.evaluate("() => document.getElementById('fn-title').textContent") == 'Remettre mon vol'
    fc.evaluate("() => document.getElementById('fn-close').click()")
    attendre(fc, "document.getElementById('fn-modal').hidden", 'la fenêtre fermée')
    pg.evaluate('() => goHub()')
    attendre(pg, 'activeModule === null', "l'accueil", lu='activeModule')
    attendre_accueil_stable(pg)      # la barre de l'accueil se replace au retour : un menu ouvert avant serait refermé


def test_les_quatre_chemins_de_l_etape_4(browser):
    pg = page(contexte(browser), SHELL_URL)
    exemple(pg, 'fl')
    # la fiche de l'étape 1 : l'outil seul
    pg.locator('#card-fc .cta').click()
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre(fc, "typeof MP_REMETTRE === 'function' && !!document.getElementById('col-kb')", 'le Flight Configurator prêt')
    assert fc.evaluate("() => document.getElementById('fn-modal').hidden")
    pg.evaluate('() => goHub()')
    attendre(pg, 'activeModule === null', "l'accueil", lu='activeModule')
    # la bande de l'accueil
    assert pg.evaluate("() => [document.querySelector('#tr-band-fl .tr-txt, #tr-band-fl').textContent.includes('Le paquet de vol s’exporte en fichier, à envoyer au Mission Commander.'), document.querySelector('#tr-band-fl .cta').textContent.trim()]") == [True, '▶ Remettre mon vol']
    pg.locator('#tr-band-fl .cta').click()
    fenetre_fc(pg)
    # la ligne « 4 ▶ » du Datacard Generator
    dg = open_tool(pg, 'dg')
    dg.locator('.toolbar .mp-trame-role').click()
    fenetre_fc(pg)
    # la ligne 4 de la liste des outils
    bg = open_tool(pg, 'bg')
    bg.locator('.toolbar .tb-brand .tb-brand-main').click()
    bg.locator('.tb-sw-panel li.tbm-opt').filter(has=bg.locator('.tbm-txt', has_text=re.compile('^Remettre le vol$'))).first.click()
    fenetre_fc(pg)
    # le menu Check-list
    pg.locator('#btn-checklist').click()
    attendre(pg, "!!document.getElementById('cl-panel')", 'le menu ouvert')
    pg.locator('#cl-panel li.tbm-opt').filter(has=pg.locator('.tbm-txt', has_text=re.compile('^Remettre le vol$'))).first.click()
    fenetre_fc(pg)
    assert pg.api == [] and pg.errs == []


def test_un_vol_incomplet_montre_le_bandeau(browser):
    pg = page(contexte(browser), SHELL_URL)
    pg.locator('#tr-band-fl .cta').click()
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre(fc, "(() => { const b = document.getElementById('fc-status'); return !!b && b.checkVisibility() && UI.exportTried === true; })()", 'le bandeau du vol incomplet', delai=30000)
    assert fc.evaluate("() => document.getElementById('fn-modal').hidden") and pg.errs == []


def test_quitter_avant_la_fin_n_ouvre_rien(browser):
    pg = page(contexte(browser), SHELL_URL)
    exemple(pg, 'fl')
    pg.evaluate('() => { mpRemettre(); goHub(); }')
    attendre(pg, "!!iframes.fc && iframes.fc.mpState === 'ready'", 'le Flight Configurator chargé', delai=60000)
    pg.evaluate('() => new Promise(r => setTimeout(r, 600))')
    assert pg.evaluate("() => [activeModule, iframes.fc.contentDocument.getElementById('fn-modal').hidden]") == [None, True]
    fc = open_tool(pg, 'fc')
    assert fc.evaluate("() => document.getElementById('fn-modal').hidden") and pg.errs == []


# ---------------------------------------------------------------------------------------------------- 8 : des images mal formées
def test_des_images_mal_formees_sont_ignorees(browser, tmp_path):
    jpeg = base64.b64encode(b'\xff\xd8\xff\xe0suite').decode('ascii')
    images = {'a/HIND_01.jpg': jpeg, '__proto__': jpeg, 'HIND_02_b64.jpg': '!!! pas du base64 !!!', 'HIND_03_png.jpg': base64.b64encode(LAND).decode('ascii'),
              'HIND_04_nombre.jpg': 7, 'HIND 05.jpg': jpeg, 'HIND_06_ok.jpg': jpeg}
    p = tmp_path / 'malforme.json'
    p.write_text(paquet('HIND', kneeboardImages=images)[1], encoding='utf-8')
    q = tmp_path / 'liste.json'
    q.write_text(paquet('SAME', kneeboardImages='rien')[1], encoding='utf-8')
    pg = page(contexte(browser), SHELL_URL)
    hq = open_tool(pg, 'hq')
    hq.set_input_files('#miz-file-input', str(fixture_files(tmp_path)))
    attendre(hq, '!!_HQ_MIZ_CONTEXT', 'le .miz ouvert', delai=30000)
    hq.set_input_files('#pk-file-input', [str(p), str(q)])
    attendre(hq, '_PK_LIST.length === 2 && !_PK_BUSY', 'les deux paquets chargés', delai=30000)
    assert hq.evaluate('() => [_PK_LIST.map(x => Object.keys(x.kbData)), _PK_REFUSED.length, Object.getPrototypeOf(_PK_LIST[0].kbData) === Object.prototype]') == [[['HIND_06_ok.jpg'], []], 0, True]
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- 9 : les largeurs, les langues, les thèmes du jour
DEBORDE = """(racine) => { const m = document.querySelector(racine), w = document.documentElement.clientWidth, out = [];
  for (const e of [m, ...m.querySelectorAll('*')]) { if (!e.checkVisibility()) continue; const r = e.getBoundingClientRect(); if (r.width <= 1) continue;
    if (r.right > w + 0.5 || r.left < -0.5) out.push('hors de la fenêtre ' + e.tagName + '.' + e.className + ' ' + Math.round(r.left) + '→' + Math.round(r.right));
    if (getComputedStyle(e).overflowX !== 'visible' && getComputedStyle(e).textOverflow !== 'ellipsis' && e.scrollWidth > e.clientWidth + 1 && !['INPUT', 'SELECT'].includes(e.tagName)) out.push('déborde ' + e.tagName + '.' + e.className); }
  for (const b of m.querySelectorAll('button')) { if (!b.checkVisibility()) continue; const g = document.createRange(); g.selectNodeContents(b);
    const hauts = [...g.getClientRects()].filter(r => r.width > 1).map(r => r.top + r.height / 2).sort((x, y) => x - y);
    if (hauts.length && hauts[hauts.length - 1] - hauts[0] > 8) out.push('bouton sur deux lignes ' + b.id + ' « ' + b.textContent + ' »'); }
  return out; }"""


def controle(pg, fr, racine, ou):
    assert fr.evaluate(DEBORDE, racine) == [], ou
    fr.evaluate(CONTRASTE_SRGB_JS)
    balayage = BALAYAGE.replace('createTreeWalker(document.body,', "createTreeWalker(document.querySelector('%s')," % racine)
    assert balayage != BALAYAGE
    for theme in ('cartes-jour', 'archives-jour'):
        pg.evaluate('(t) => setTheme(t)', theme)
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + theme, arg=theme)
        fr.evaluate('() => new Promise(r => setTimeout(r, 400))')
        r = fr.evaluate(balayage)
        assert r['n'] > 5 and r['fautes'] == {}, (ou, theme, r)


@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w,h', [(1280, 800), (720, 900), (360, 740)])
def test_largeurs_et_contrastes(browser, tmp_path, lang, w, h):
    long = occ('e-long', '2026-12-13T14:00:00Z', 'Escorte de convoi et couverture du point de ravitaillement avancé', 'PersianGulf')
    rr = RRPaquets()
    rr.events = (200, [A, B, long])
    pg, fc = vol(browser, rr, pages=1, lang=lang, w=w, h=h, touch=w < 700)
    nom = noms(fc)
    rr.depose([depot('p1', nom), depot('p2', 'UN AUTRE GROUPE AU NOM PLUTOT LONG + ENCORE UN AUTRE')])
    ouvre(fc)
    controle(pg, fc, '#fn-modal .ui-panel', 'Remettre mon vol %s %d' % (lang, w))
    fc.evaluate("() => document.getElementById('fn-close').click()")
    pg.evaluate('() => goHub()')
    hq = open_tool(pg, 'hq')
    hq.set_input_files('#miz-file-input', str(fixture_files(tmp_path)))
    attendre(hq, '!!_HQ_MIZ_CONTEXT', 'le .miz ouvert', delai=30000)
    rr.bodies = {'p1': paquet('HIND'), 'p2': deux_vols('HIND', 'SAME'), 'p3': paquet('MIXED')}
    liste = [depot('p2', 'SAME'), depot('p1', nom, par='Un pilote au nom de vol nettement plus long que la moyenne'), depot('p3', 'MIXED')]
    rr.depose(liste)
    hq.evaluate("() => document.getElementById('btn-packages').click()")
    attendre(hq, '!!RM.list && !RM.busy', 'la liste des paquets remis', delai=30000)
    charge(hq)
    rr.depose(liste[:2] + [dict(liste[2], sha256='s2')])
    fenetre_hq(hq)
    assert [r['etat'] for r in hq.evaluate(LIRE_HQ)['rows']] == (['chargé', 'remplacé par un autre paquet', 'changé depuis votre chargement'] if lang == 'fr'
                                                               else ['loaded', 'replaced by another package', 'changed since you loaded it'])
    controle(pg, hq, '.rm', 'Remis à la mission %s %d' % (lang, w))
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- HQ : remplacé, ✕, cases touchées
REMPLACE = 'remplacé par un autre paquet'


def deux_vols(*groupes):
    d = json.loads(paquet(groupes[0])[1])
    for g in groupes[1:]:
        d['flights'] += json.loads(paquet(g)[1])['flights']
    return (200, json.dumps(d))


def etats_hq(hq):
    return [(r['nom'], r['etat'], r['on']) for r in hq.evaluate(LIRE_HQ)['rows']]


def vols_charges(hq):
    return hq.evaluate("() => _PK_LIST.map(p => [p.depot && p.depot.id, p.flights.map(f => f.groupName)])")


def lectures(rr):
    return len([x for x in rr.api('GET') if x['path'].startswith('/api/depots/')])


def coche(hq, nom):
    hq.locator('#rm-list .rm-r').filter(has=hq.locator('.rm-n', has_text=re.compile('^%s$' % re.escape(nom)))).locator('input').click()


def retire(hq, depot_id):
    hq.evaluate("(id) => { const p = _PK_LIST.find(x => x.depot.id === id); document.querySelector('#pk-list [data-pk-remove=\"' + p.id + '\"]').click(); }", depot_id)


def test_hq_un_paquet_remplace_ne_revient_pas(browser, tmp_path):
    rr = RRPaquets()
    ancien, recent = depot('h1', 'HIND'), depot('h2', 'HIND + SAME', sha='t1')
    rr.depose([recent, ancien])                                                  # le serveur : le plus récent en tête
    rr.bodies = {'h1': paquet('HIND'), 'h2': deux_vols('HIND', 'SAME'), 'h3': paquet('MIXED')}
    pg, hq = hq_ouvert(browser, rr, fixture_files(tmp_path))
    fenetre_hq(hq)
    charge(hq)
    voulu = [['h2', ['HIND', 'SAME']]]
    assert vols_charges(hq) == voulu and etats_hq(hq) == [('HIND + SAME', 'chargé', False), ('HIND', REMPLACE, False)]
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND + SAME', 'chargé', False), ('HIND', REMPLACE, False)] and hq.evaluate(LIRE_HQ)['bouton'] == {'text': 'Charger', 'off': True}
    # un autre paquet arrive : le second « Charger » ne prend que lui, le récent reste
    rr.depose([depot('h3', 'MIXED', sha='u1'), recent, ancien])
    fenetre_hq(hq)
    assert hq.evaluate(LIRE_HQ)['bouton'] == {'text': 'Charger 1 paquet', 'off': False}
    avant = lectures(rr)
    charge(hq)
    assert vols_charges(hq) == voulu + [['h3', ['MIXED']]] and lectures(rr) == avant + 1
    applique(hq)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('MIXED', 'chargé', False), ('HIND + SAME', 'chargé', False), ('HIND', REMPLACE, False)]
    assert pg.errs == []


def test_hq_la_croix_et_les_cases_touchees(browser, tmp_path):
    rr = RRPaquets()
    d1, d2 = depot('h1', 'HIND'), depot('h2', 'SAME', sha='t1')
    rr.depose([d1, d2])
    rr.bodies = {'h1': paquet('HIND'), 'h2': paquet('SAME')}
    miz = fixture_files(tmp_path)
    pg, hq = hq_ouvert(browser, rr, miz)
    fenetre_hq(hq)
    # décochée à la main : elle le reste, fenêtre rouverte, mission changée
    coche(hq, 'SAME')
    assert etats_hq(hq) == [('HIND', None, True), ('SAME', None, False)]
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', None, True), ('SAME', None, False)]
    mission(hq, 1)
    attendre(hq, "!!RM.list && !document.querySelector('#rm-list .rm-r')", "la liste de l'autre mission")
    mission(hq, 0)
    attendre(hq, "!!RM.list && document.querySelectorAll('#rm-list .rm-r').length === 2", 'la première mission')
    assert etats_hq(hq) == [('HIND', None, True), ('SAME', None, False)]
    # le paquet change : de nouveau cochée
    rr.depose([d1, dict(d2, sha256='t2')])
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', None, True), ('SAME', None, True)]
    charge(hq)
    # ✕ : plus d'état, et décochée
    retire(hq, 'h1')
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', None, False), ('SAME', 'chargé', False)]
    # un autre .miz : tout repart de zéro (le paquet resté dans la liste est « chargé »)
    hq.evaluate("() => hqWinClose('pk')")
    autre = tmp_path / 'autre.miz'
    autre.write_bytes(miz.read_bytes())
    hq.set_input_files('#miz-file-input', str(autre))
    attendre(hq, "!_mizLoading && _mizFilename === 'autre.miz'", "l'autre .miz", delai=30000)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', None, True), ('SAME', 'chargé', False)] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- HQ : annuler les modifications
def annule(hq):
    hq.evaluate("() => { hqWinClose('pk'); document.getElementById('btn-revert').click(); }")
    attendre(hq, "!!document.getElementById('ui-confirm') && !document.getElementById('ui-confirm').hidden", 'la question')
    hq.evaluate("() => document.getElementById('ui-confirm-ok').click()")
    attendre(hq, "_HQ_DIRTY === 0 && document.getElementById('ui-confirm').hidden", 'les modifications annulées')


def test_hq_annuler_rend_l_etat_d_avant(browser, tmp_path):
    rr = RRPaquets()
    d1, d2 = depot('h1', 'HIND'), depot('h2', 'SAME', sha='t1')
    rr.depose([d1])
    rr.bodies = {'h1': paquet('HIND'), 'h2': paquet('SAME')}
    pg, hq = hq_ouvert(browser, rr, fixture_files(tmp_path))
    fenetre_hq(hq)
    charge(hq)
    applique(hq)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', 'chargé', False)]
    annule(hq)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('HIND', None, True)]
    # sauvegardé entre les deux : « chargé » reste ; ce qui est appliqué depuis perd son état
    charge(hq)
    applique(hq)
    enregistre(pg, hq, tmp_path / 'garde.miz')
    rr.depose([d2, d1])
    fenetre_hq(hq)
    charge(hq)
    applique(hq)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('SAME', 'chargé', False), ('HIND', 'chargé', False)]
    annule(hq)
    fenetre_hq(hq)
    assert etats_hq(hq) == [('SAME', None, True), ('HIND', 'chargé', False)] and pg.errs == []


# ---------------------------------------------------------------------------------------------------- HQ : la mission change pendant « Charger » ; le focus
@pytest.mark.parametrize('reponse', [None, (500, {})], ids=['lu', 'illisible'])
def test_hq_la_mission_change_pendant_charger(browser, tmp_path, reponse):
    rr = RRPaquets()
    rr.depose([depot('h1', 'HIND')])
    miz = fixture_files(tmp_path)
    pg, hq = hq_ouvert(browser, rr, miz)
    fenetre_hq(hq)
    rr.retient = {'read'}
    hq.locator('#rm-load').click()
    lecture = rr.retenue(pg)
    assert hq.evaluate("() => { hqWinClose('pk'); return window.MP_HQ.clear(); }") is True
    autre = tmp_path / 'autre.miz'
    autre.write_bytes(miz.read_bytes())
    hq.set_input_files('#miz-file-input', str(autre))
    attendre(hq, '!!_HQ_MIZ_CONTEXT && !_mizLoading', "l'autre .miz", delai=30000)
    n0 = n_toast(hq)
    rr.answer(lecture, reponse or paquet('HIND'))
    attendre(hq, '!RM.busy', 'le chargement abandonné', delai=30000)
    assert hq.evaluate('() => [_PK_LIST.length, _PK_REFUSED.length]') == [0, 0] and n_toast(hq) == n0 and pg.errs == []


FOCUS = "() => document.activeElement && document.activeElement.id"


def test_hq_le_focus_apres_charger(browser, tmp_path):
    rr = RRPaquets()
    rr.depose([depot('h1', 'HIND')])
    pg, hq = hq_ouvert(browser, rr, fixture_files(tmp_path))
    fenetre_hq(hq)
    # la lecture échoue : rien à appliquer, le focus va à « Importer des fichiers »
    hq.locator('#rm-load').press('Enter')
    attendre(hq, '!RM.busy && !_PK_BUSY', 'le chargement fini', delai=30000)
    assert hq.evaluate(FOCUS) == 'pk-load-btn'
    rr.bodies = {'h1': paquet('HIND')}
    hq.locator('#rm-load').press('Enter')
    attendre(hq, '!RM.busy && !_PK_BUSY && _PK_LIST.length === 1', 'le paquet chargé', delai=30000)
    assert hq.evaluate(FOCUS) == 'pk-apply-btn' and pg.errs == []


# ---------------------------------------------------------------------------------------------------- la liste relue avant l'envoi
def test_la_mission_est_relue_avant_l_envoi(browser):
    rr = RRPaquets()
    pg, fc = vol(browser, rr)
    nom = noms(fc)
    rr.depots_def = (500, {})                                                    # illisible à l'ouverture : la fenêtre ne sait rien
    ouvre(fc)
    assert [(r['mine'], r['also']) for r in fc.evaluate(LIRE)['rows']] == [(None, None), (None, None)]
    rr.depots_def = (200, {'depots': []})
    rr.depose([depot('p9', nom, mien=False), depot('p1', nom), depot('p0', nom)])
    assert remet(pg, fc).startswith('Vol remis à la mission')
    assert rr.envois() == [('PUT', '/api/depots/p1')]
    # illisible à l'envoi : son message, rien ne part, rien n'est marqué
    pg.evaluate("() => localStorage.removeItem('trame_fl_v1')")
    for reponse, message in (((500, {}), '⚠ La Ready Room ne répond pas (500).'), ((200, 'pas du JSON'), '⚠ La Ready Room ne répond pas (200).'),
                             ('abort', '⚠ La Ready Room ne répond pas (réseau).')):
        rr.depose([])
        ouvre(fc)
        rr.depots[(A['event_id'], A['occ_date'])] = reponse
        del rr.log[:]
        assert remet(pg, fc) == message
        assert rr.envois() == [] and pg.evaluate(ETAPE) is None
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- la remise se voit, et elle finit
BOUTON = """() => { const b = document.getElementById('btn-export'), top = b.querySelector('.tb-over'), bar = document.querySelector('.toolbar');
  return { off: b.disabled, busy: b.getAttribute('aria-busy'), dit: top && top.textContent, mot: b.querySelector('.tb-btn-label').textContent, barre: bar.className, large: b.getBoundingClientRect().width }; }"""


@pytest.mark.parametrize('pages', [0, 1])
def test_le_bouton_est_occupe_pendant_l_envoi(browser, pages):
    rr = RRPaquets()
    pg, fc = vol(browser, rr, pages=pages)
    ouvre(fc)
    avant = fc.evaluate(BOUTON)
    assert (avant['off'], avant['busy'], avant['dit']) == (False, None, None)
    rr.retient = {'post'}
    n0 = n_toast(fc)
    fc.locator('#rv-go').click()
    envoi = rr.retenue(pg)
    attendre(fc, "!!document.querySelector('#btn-export .tb-over')", '« Remise… »')
    vu = fc.evaluate(BOUTON)
    assert (vu['off'], vu['busy'], vu['dit'], vu['mot']) == (True, 'true', 'Remise…', 'Remettre') and (vu['barre'], vu['large']) == (avant['barre'], avant['large']), (avant, vu)
    fc.evaluate('() => refreshBar()')                                            # un geste pendant l'envoi ne rend pas le bouton
    assert fc.evaluate(BOUTON)['off'] is True
    rr.answer(envoi, (201, {'id': 'd1'}))
    assert nouveau_toast(fc, n0).startswith('Vol remis à la mission')
    attendre(fc, '!RV.sending && !KB.busy', 'la remise finie')
    assert fc.evaluate(BOUTON) == avant and pg.errs == []


@pytest.mark.parametrize('retenue', ['list', 'put', 'post'])
def test_une_requete_sans_reponse_s_arrete_a_120_secondes(browser, retenue):
    rr = RRPaquets()
    pg, fc = vol(browser, rr)
    if retenue == 'put':
        rr.depose([depot('p1', noms(fc))])
    ouvre(fc)
    rr.retient = {retenue}
    n0 = n_toast(fc)
    fc.locator('#rv-go').click()
    rr.retenue(pg)
    pg.clock.run_for(100000)
    assert fc.evaluate('() => RV.sending') is True and n_toast(fc) == n0
    pg.clock.run_for(21000)
    assert nouveau_toast(fc, n0) == '⚠ La Ready Room ne répond pas (réseau).'
    attendre(fc, '!RV.sending', 'le bouton rendu')
    vu = fc.evaluate(BOUTON)
    assert (vu['off'], vu['busy'], vu['dit']) == (False, None, None) and pg.evaluate(ETAPE) is None
    assert len(rr.envois()) == (0 if retenue == 'list' else 1) and pg.errs == []


@pytest.mark.parametrize('lang,dit', [('fr', 'Remise…'), ('en', 'Handing over…')])
def test_le_bouton_occupe_garde_le_palier_de_la_barre(browser, lang, dit):
    pg = page(contexte(browser, lang=lang), SHELL_URL)
    exemple(pg, 'fl')
    fc = open_tool(pg, 'fc')
    pose = "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    for w in (360, 720, 860, 900, 910, 1000, 1070, 1120, 1300, 1600):
        pg.set_viewport_size({'width': w, 'height': 800})
        fc.evaluate(pose)
        fc.evaluate('() => uiBarFit()')
        avant = fc.evaluate(BOUTON)
        fc.evaluate('(t) => kbBusy(t, true)', dit)
        fc.evaluate(pose)
        fc.evaluate('() => uiBarFit()')
        vu = fc.evaluate(BOUTON)
        assert (vu['barre'], vu['large']) == (avant['barre'], avant['large']), (w, avant, vu)
        # le texte tient sur le bouton, ou le bouton est réduit à l'icône
        assert fc.evaluate("() => { const t = document.querySelector('#btn-export .tb-over'); return !t.checkVisibility() || t.scrollWidth <= t.clientWidth; }"), (w, vu)
        fc.evaluate("() => kbBusy('')")
        assert fc.evaluate(BOUTON) == avant, w
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- l'indicateur de sauvegarde à la remise
def sauvegarde_puis_fc(br):
    rr = RRPaquets()
    pg, fc = vol(br, rr)
    pg.evaluate('() => goHub()')
    attendre(pg, 'activeModule === null', "l'accueil", lu='activeModule')
    sauvegarder(pg, 'travail')
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's'", 'sauvegardé')
    fc = open_tool(pg, 'fc')
    return rr, pg, fc


@pytest.mark.parametrize('etat', ['s', 'u'])
def test_la_remise_marque_l_etape_4_sans_toucher_l_indicateur(browser, etat):
    rr, pg, fc = sauvegarde_puis_fc(browser)
    if etat == 'u':
        pg.evaluate("() => localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ name: 'autre', points: [{}, {}] }] }))")
    pg.evaluate("() => suiteSaveRecalc()")
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === '%s'" % etat, "l'état de départ")
    avant = pg.evaluate(INDIC)
    ouvre(fc)
    remet(pg, fc)
    apres = pg.evaluate(INDIC)
    assert apres['st'] == etat and apres['texte'] == avant['texte'] and apres['hidden'] is False, (avant, apres)
    ref0, ref1 = json.loads(avant['ref']), json.loads(apres['ref'])
    assert ref1['at'] == ref0['at'] and ref1['dirtyAt'] == ref0['dirtyAt'], (ref0, ref1)
    assert json.loads(pg.evaluate(ETAPE)) == MARQUEE and len(rr.posts()) == 1 and pg.errs == []


def test_un_travail_modifie_et_pas_encore_relu_reste_non_sauvegarde_apres_une_remise(browser):
    """La marque de l'étape 4 décide « sauvegardé » d'après la signature relue au moment de la marque, non d'après l'état en cache."""
    rr, pg, fc = sauvegarde_puis_fc(browser)
    ouvre(fc)
    pg.evaluate("() => suiteSaveRecalc()")
    attendre(pg, "SUITE.sv.st === 's'", 'sauvegardé', lu='SUITE.sv.st')
    pg.evaluate("() => { suiteSaveSync = function () {}; localStorage.setItem('route_set_v1', JSON.stringify({ routes: [{ name: 'modifié', points: [{}, {}] }] })); }")
    assert pg.evaluate('() => SUITE.sv.st') == 's'
    remet(pg, fc)
    assert json.loads(pg.evaluate(ETAPE)) == MARQUEE
    pg.evaluate("() => suiteSaveRecalc()")
    assert pg.evaluate(INDIC)['st'] == 'u', pg.evaluate(INDIC)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- une page absente
def test_la_remise_avec_une_page_absente(browser):
    rr = RRPaquets()
    pg, fc = vol(browser, rr, pages=2)
    premiere = fc.evaluate('() => kbLines(S.flights[0])[0].id')
    fc.evaluate("""(id) => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
      rq.onsuccess = () => { const db = rq.result, t = db.transaction('pages', 'readwrite'); t.objectStore('pages').delete(id); t.oncomplete = () => { db.close(); res(); }; }; })""", premiere)
    ouvre(fc)
    msg = remet(pg, fc)
    absente = fc.evaluate('() => kbMissingText(1)')
    assert absente and msg.startswith('Vol remis à la mission') and msg.endswith(absente), msg
    corps = json.loads(rr.posts()[0]['body'])
    assert len(corps['kneeboardImages']) == 1 and [p['file'] for p in corps['flights'][0]['kneeboard']] == list(corps['kneeboardImages']) and pg.errs == []
