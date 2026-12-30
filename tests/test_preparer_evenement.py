"""Préparer une mission depuis son évènement de la Ready Room : l'adresse « event » + « occ », la clé mp_mission_v1, la question, l'étiquette de l'accueil, la mission choisie d'avance au retour.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium). La Ready Room est le faux serveur de test_partage_mission.py, étendu de la route du contexte ; l'horloge est fixée (2026-12-07 19:30 UTC), le fuseau Europe/Paris.
Deux fenêtres : 1 280 et 360 px. Chaque geste attend un état (tests/banc_attente.py), jamais une durée."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_outil, attendre_python, attendre_suite_a_jour, exemple  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from test_bg_ready_room import FAUSSES_PAGES, exporter, liste_prete  # noqa: E402
from test_kneeboard import open_tool  # noqa: E402
from test_lisibilite import CONTRASTE_JS  # noqa: E402
from test_ouvrir_sans_perdre import ENTREE, choisir, doc, garde_ecrite, mien, sans_toast_restaurer  # noqa: E402
from test_partage_mission import (APP, CLES, HAS_PW, INDIC, LIRE_LIGNES, RR, SHELL_URL, TOAST, FauxRR, browser, close_contexts,  # noqa: E402,F401
                                  contexte, fenetre_prete, n_toast, nouveau_toast, occ, ouvrir_fenetre, page, rr_fini, rr_shell, sauvegarder)
from test_remettre_vol import ouvre  # noqa: E402

pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

EA, EB = '7c1f0c52-6a0e-4b7e-9f0e-2f1f5f0a9d11', '9d2e1a63-7b1f-4c8f-8a1f-3a2a6a1bae22'
DEPOT = 'd3b07384-d9a0-4c9e-8f3a-5e2f1c7a9b10'
JOUR, JOUR_B = '2026-12-09', '2026-12-11'
TITRE, TITRE_B = 'Fulda, deuxième soir', 'Trouée de Hof'
LONG = 'Opération « Contre-attaque sur la trouée de Fulda », troisième soirée de la campagne d’hiver, départ groupé, version longue'
NB = '\u00a0'
MISSION = 'mp_mission_v1'
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit']
ETIQUETTE = """() => { const e = document.getElementById('mp-ev'); if (e.hidden || !e.getClientRects().length) return null; const w = e.querySelector('.ev-w');
  return { k: e.querySelector('.ev-k').textContent, titre: e.querySelector('b').textContent, info: e.querySelector('b').title, ligne: e.querySelector('.ev-l').textContent, alerte: w.hidden ? null : w.textContent }; }"""
QUESTION = """() => { const q = id => document.getElementById(id), m = q('mp-evq-modal'); if (m.hidden) return null; const vis = e => !e.hidden && e.getClientRects().length > 0;
  return { titre: q('mp-evq-title').textContent, has: q('mp-evq-has').textContent, note: vis(q('mp-evq-note')), focus: document.activeElement.id,
    boutons: ['mine', 'keep', 'new'].filter(k => vis(q('mp-evq-' + k))), primaire: ['mine', 'keep', 'new'].filter(k => q('mp-evq-' + k).classList.contains('primary')),
    mine2: q('mp-evq-mine2').textContent, keep2: q('mp-evq-keep2').textContent, new2: q('mp-evq-new2').textContent }; }"""
ETAPE2 = "() => document.getElementById('card-bg').getAttribute('data-etat')"


def mission(eid=EA, date=JOUR, titre=TITRE, debut=None):
    """La valeur de mp_mission_v1, telle que le shell l'écrit (JSON.stringify)."""
    return json.dumps({'event_id': eid, 'occ_date': date, 'titre': titre, 'debut': debut or date + 'T20:00:00+00:00'}, ensure_ascii=False, separators=(',', ':'))


def briefing_minimal(titre=TITRE):
    return json.dumps({'meta': {'format': 'simple'}, 'cover': {'title': titre}, 'phases': []}, ensure_ascii=False, separators=(',', ':'))


def theatre(t):
    return '{"theatre":"%s"}' % t


def reponse(eid=EA, date=JOUR, titre=TITRE, theatre='GermanyCW', mon=None, peut=True, debut=None, **plus):
    """Le contexte d'une mission : l'exemple du contrat, § 2."""
    o = {'format': 'dcs-mission-context-v1', 'event_id': eid, 'occ_date': date, 'titre': titre, 'type': 'mission', 'debut': debut or date + 'T20:00:00+00:00', 'duree_min': 120,
         'theatre': theatre, 'map_name': 'Germany (Cold War)',
         'inscrits': [{'nom': 'Pilote 1', 'etat': 'present', 'moi': True, 'escadrille': {'designation': 'ALPHA-1', 'callsign': 'Exemple'}, 'types': ['Mi-24P']},
                      {'nom': 'Pilote 2', 'etat': 'maybe', 'moi': False, 'escadrille': None, 'types': []}],
         'mon_travail': mon, 'peut_deposer': peut}
    o.update(plus)
    return o


MON = {'id': DEPOT, 'nom': 'mon plan', 'le': '2026-12-02T18:12:00+00:00'}


class RRContexte(FauxRR):
    """FauxRR, plus GET …/contexte : self.ctx[(event, occ)] = (statut, corps), 404 sinon."""

    def __init__(self, *missions):
        super().__init__()
        self.ctx = {}
        self.retient_depot = None       # une liste : GET /api/depots/<id> est retenu, le test le lâche par self.answer
        for c in missions:
            self.ctx[(c['event_id'], c['occ_date'])] = (200, c)

    def handle(self, route):
        u = urlparse(route.request.url)
        m = re.fullmatch(r'/api/events/([^/]+)/occurrences/([^/]+)/contexte', u.path)
        if not m:
            if self.retient_depot is not None and u.path.startswith('/api/depots/'):
                self.retient_depot.append(route)
                return
            return super().handle(route)
        self.log.append({'method': route.request.method, 'path': u.path, 'qs': u.query, 'query': {}, 'body': None, 'ctype': None})
        self.answer(route, self.ctx.get((unquote(m.group(1)), unquote(m.group(2))), (404, {})))

    def contextes(self):
        return [x for x in self.log if x['path'].endswith('/contexte')]


def adresse(eid=EA, date=JOUR):
    return '?event=%s&occ=%s' % (eid, date)


def lu(pg):
    """L'arrivée a fini : la détection, puis chaque contexte demandé (la suite de suiteEvArrive est posée avant la nôtre sur la même promesse)."""
    pg.evaluate('async () => { await SUITE.rrReady; for (const e of SUITE.ev.values()) await e.p; return true; }')


def arriver(br, rr, eid=EA, date=JOUR, **kw):
    pg = rr_shell(br, rr, query=adresse(eid, date), **kw)
    lu(pg)
    return pg


def revenir(pg, eid=EA, date=JOUR, query=None):
    """La même page arrive de nouveau : l'adresse reprend event et occ, puis un rechargement (le stockage remis à l'identique, banc_stockage)."""
    attendre(pg, '!SUITE.busy', 'le geste fini', delai=30000)
    attendre(pg, 'activeModule || !history.state || history.state.mp === 0', 'l’entrée d’historique d’une fenêtre fermée rendue', lu='JSON.stringify(history.state)', polling=100)
    garde_ecrite(pg)
    pg.evaluate("(u) => history.replaceState(null, '', u)", APP + (adresse(eid, date) if query is None else query))
    reopen(pg, lambda p: (attendre(p, "typeof SUITE !== 'undefined' && !!SUITE.rrReady && typeof window.MP_WORK_EXAMPLE === 'function' && document.readyState === 'complete'", 'le shell rechargé', delai=60000), lu(p)))


def cles(pg):
    pg.evaluate('() => suiteFlush()')
    return pg.evaluate(CLES)


def pose(pg):
    return {k: v for k, v in cles(pg).items() if v is not None}


def question(pg):
    attendre(pg, "!document.getElementById('mp-evq-modal').hidden", 'la question de la mission', delai=30000)
    return pg.evaluate(QUESTION)


def fermee(pg):
    attendre(pg, "document.getElementById('mp-evq-modal').hidden", 'la question fermée', delai=30000)


def cliquer(pg, sel):
    """Clic, et le toast qui le suit."""
    n = n_toast(pg)
    pg.click(sel)
    return nouveau_toast(pg, n)


def travail():
    """Le travail en place : deux vols, un briefing, sur Syrie."""
    return mien()


# ------------------------------------------------------------------------------------------------ 1 : un travail vide
def test_travail_vide_titre_theatre_etiquette_et_adresse(browser):
    rr = RRContexte(reponse())
    pg = rr_shell(browser, rr, query='?x=1&event=%s&occ=%s' % (EA, JOUR))
    lu(pg)
    assert nouveau_toast(pg, 0).startswith('Prêt pour «%s%s%s» : titre et théâtre remplis' % (NB, TITRE, NB))
    assert pose(pg) == {MISSION: mission(), 'briefing_state_v2': briefing_minimal(), 'mp_theatre_v1': theatre('GermanyCW')}
    assert pg.evaluate('() => location.search') == '?x=1'
    assert pg.evaluate(ETIQUETTE) == {'k': 'Pour la mission', 'titre': TITRE, 'info': TITRE, 'ligne': 'mer. 9 déc. · 21 h 00 — 1 présent, 1 peut-être', 'alerte': None}
    assert 'Pilote' not in pg.evaluate("() => document.getElementById('mp-ev').outerHTML")
    assert pg.evaluate(ETAPE2) != 'fait' and pg.evaluate(INDIC)['st'] == 'vide' and pg.evaluate(QUESTION) is None
    assert len(rr.contextes()) == 1
    # la même mission de nouveau : rien ne se demande, rien ne s'écrit
    avant = cles(pg)
    revenir(pg)
    assert pg.evaluate(QUESTION) is None and n_toast(pg) == 0 and cles(pg) == avant and len(rr.contextes()) == 2
    assert pg.evaluate('() => location.search') == '' and pg.evaluate(ETIQUETTE)['titre'] == TITRE
    # les outils lisent le briefing minimal, le titre et le théâtre posés, et les gardent
    bg = open_tool(pg, 'bg')
    t, op, date, phases, fmt = bg.evaluate('() => [state.cover.title, state.meta.operation || "", state.meta.date || "", Array.isArray(state.phases), state.meta.format]')
    assert t == TITRE and TITRE not in op and JOUR not in date and phases is True and fmt == 'simple'
    rp = open_tool(pg, 'rp')
    assert rp.evaluate('() => S.theatre') == 'GermanyCW'
    pg.evaluate('() => suiteFlush()')
    k = cles(pg)
    assert json.loads(k['briefing_state_v2'])['cover']['title'] == TITRE and k['mp_theatre_v1'] == theatre('GermanyCW') and k[MISSION] == mission()
    assert pg.errs == []


def test_un_outil_ouvert_par_l_adresse_lit_la_mission(browser):
    """L'arrivée avec « #bg » : le paramètre tiers et « # » restent ; l'outil ouvert au chargement montre le titre posé, sans l'écraser."""
    rr = RRContexte(reponse())
    pg = rr_shell(browser, rr, query='?x=1&event=%s&occ=%s#bg' % (EA, JOUR))
    lu(pg)
    nouveau_toast(pg, 0)
    assert pg.evaluate('() => [location.search, location.hash]') == ['?x=1', '#bg']
    bg = open_tool(pg, 'bg')
    attendre(bg, 'state.cover.title === arg', 'le titre dans le Briefing Generator', lu='state.cover.title', arg=TITRE)
    pg.evaluate('() => suiteFlush()')
    k = cles(pg)
    assert json.loads(k['briefing_state_v2'])['cover']['title'] == TITRE and k['mp_theatre_v1'] == theatre('GermanyCW') and k[MISSION] == mission()
    assert pg.errs == []


@pytest.mark.parametrize('connu,depart', [(None, None), ('Atlantis', 'Syria')])
def test_theatre_nul_ou_inconnu_reste(browser, connu, depart):
    rr = RRContexte(reponse(theatre=connu, titre='  Fulda,   deuxième\nsoir ', inscrits=[]))
    pg = arriver(browser, rr, seed={'mp_theatre_v1': theatre(depart)} if depart else None)
    toast = nouveau_toast(pg, 0)
    assert toast.startswith('Prêt pour «%s%s%s» : titre rempli ·' % (NB, TITRE, NB)), toast
    k = pose(pg)
    assert k.get('mp_theatre_v1') == (theatre(depart) if depart else None) and k['briefing_state_v2'] == briefing_minimal()
    assert pg.evaluate(ETIQUETTE)['ligne'] == 'mer. 9 déc. · 21 h 00 — aucun inscrit'
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ 2 : un travail en cours
def test_travail_en_cours_la_question_annuler_puis_garder(browser):
    rr = RRContexte(reponse())
    pg = arriver(browser, rr, seed=travail())
    q = question(pg)
    assert q == {'titre': 'Préparer «%s%s%s»' % (NB, TITRE, NB), 'has': 'Vous avez déjà un travail en cours : 2 vols et un briefing, sur Syrie.', 'note': True, 'focus': 'mp-evq-cancel',
                 'boutons': ['keep', 'new'], 'primaire': ['keep'], 'mine2': '', 'keep2': 'Il est rattaché à la mission, rien d’autre ne change. La mission est sur Allemagne (guerre froide).',
                 'new2': 'Le titre et le théâtre de la mission sont remplis.'}
    avant, indic = cles(pg), pg.evaluate(INDIC)
    assert avant[MISSION] is None and pg.evaluate(ETIQUETTE) is None
    # Annuler, ✕, Échap, le voile, le retour du téléphone : rien n'est écrit
    for geste in ('#mp-evq-cancel', '#mp-evq-close', 'Escape', 'voile', 'retour'):
        if geste != '#mp-evq-cancel':
            revenir(pg)
            question(pg)
        if geste == 'retour':
            attendre(pg, "history.state && history.state.mp === 1", 'l’entrée d’historique de la fenêtre', lu='JSON.stringify(history.state)', polling=100)
            pg.evaluate('() => history.back()')
        elif geste == 'Escape':
            pg.keyboard.press('Escape')
        elif geste == 'voile':
            attendre(pg, 'performance.now() - SUITE.winAt > 400', 'le voile armé', polling=100)
            pg.mouse.click(5, 5)
        else:
            pg.click(geste)
        fermee(pg)
        assert cles(pg) == avant and pg.evaluate(INDIC) == indic and n_toast(pg) == 0, geste
    # changement de langue, fenêtre ouverte
    revenir(pg)
    question(pg)
    pg.evaluate("() => setLang('en')")
    attendre(pg, "document.getElementById('mp-evq-has').textContent.startsWith('You already')", 'la question en anglais')
    q = pg.evaluate(QUESTION)
    assert q['has'] == 'You already have work in progress: 2 flights and a briefing, on Syria.' and q['titre'] == 'Prepare “%s”' % TITRE
    pg.evaluate("() => setLang('fr')")
    attendre(pg, "document.getElementById('mp-evq-has').textContent.startsWith('Vous')", 'la question en français')
    # Garder : le rattachement seul
    open_tool(pg, 'bg')       # un outil ouvert derrière la fenêtre : « Garder » ne le recharge pas
    pg.evaluate("() => { window.__iframes = Object.assign({}, iframes); }")
    assert pg.evaluate('() => Object.keys(window.__iframes)') == ['bg']
    avant, indic = cles(pg), pg.evaluate(INDIC)
    assert cliquer(pg, '#mp-evq-keep') == 'Travail rattaché à «%s%s%s»' % (NB, TITRE, NB)
    fermee(pg)
    apres = cles(pg)
    assert apres.pop(MISSION) == mission() and avant.pop(MISSION) is None and apres == avant
    assert pg.evaluate(INDIC)['st'] == indic['st'] and pg.evaluate('() => SUITE.restore') is None
    assert pg.evaluate("() => Object.keys(window.__iframes).every(k => iframes[k] === window.__iframes[k])")
    accueil(pg)
    e = pg.evaluate(ETIQUETTE)
    assert e['titre'] == TITRE and e['alerte'] == '⚠ Votre travail est sur Syrie, la mission sur Allemagne (guerre froide).'
    assert pg.errs == []


def lire_outils(pg):
    """Le titre du Briefing Generator et le théâtre du Route Planner, outils ouverts."""
    bg = open_tool(pg, 'bg')
    titre = bg.evaluate('() => state.cover.title')
    rp = open_tool(pg, 'rp')
    return [titre, rp.evaluate('() => S.theatre')]


def test_commencer_neuf_restaurer_revenir_outils_ouverts(browser):
    rr = RRContexte(reponse())
    pg = arriver(browser, rr, seed=travail())
    question(pg)
    avant_titre, avant_th = lire_outils(pg)
    assert avant_th == 'Syria' and avant_titre != TITRE
    avant = cles(pg)
    assert cliquer(pg, '#mp-evq-new').startswith('Prêt pour «%s%s%s» : titre et théâtre remplis' % (NB, TITRE, NB))
    fermee(pg)
    garde_ecrite(pg)
    entree = pg.evaluate(ENTREE)
    assert entree['keys'] == {k: avant[k] for k in pg.evaluate('() => SUITE_PREV_KEYS') if avant[k] is not None}
    neuf = pose(pg)
    assert neuf[MISSION] == mission() and neuf['mp_theatre_v1'] == theatre('GermanyCW') and json.loads(neuf['briefing_state_v2'])['cover']['title'] == TITRE
    assert 'flight_set_v1' not in neuf or json.loads(neuf['flight_set_v1'])['flights'] == []
    assert neuf['mp_units_v1'] == avant['mp_units_v1']
    # Restaurer (le bouton du toast)
    pg.click('#toast button')
    attendre(pg, "localStorage.getItem('mp_mission_v1') === null", 'le travail restauré', delai=30000)
    restaure = cles(pg)
    assert restaure == avant
    assert lire_outils(pg) == [avant_titre, 'Syria']
    # neuf de nouveau, les outils ouverts relus, puis « Ouvrir… » > « Revenir au travail d'avant »
    revenir(pg)
    question(pg)
    cliquer(pg, '#mp-evq-new')
    fermee(pg)
    assert lire_outils(pg) == [TITRE, 'GermanyCW']
    assert open_tool(pg, 'bg').evaluate('() => [state.meta.format, state.cover.title]') == ['simple', TITRE]
    garde_ecrite(pg)
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); SUITE.restore = null; MP_WORK_OPEN(); }")
    attendre(pg, "!document.getElementById('mp-prev-modal').hidden", 'la fenêtre « Ouvrir un travail »')
    cliquer(pg, '#mp-prev-back')
    attendre(pg, "localStorage.getItem('mp_mission_v1') === null", 'le travail d’avant repris', delai=30000)
    assert lire_outils(pg) == [avant_titre, 'Syria']
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ 3 : mon travail partagé
def partage_depot():
    k = mien()
    k['mp_theatre_v1'] = theatre('Syria')
    return doc(k)


def test_reprendre_mon_travail_sans_travail_en_cours(browser):
    rr = RRContexte(reponse(mon=MON))
    rr.depot = (200, partage_depot())
    pg = arriver(browser, rr)
    q = question(pg)
    assert q['has'] == 'Vous avez déjà partagé un travail à cette mission.' and q['boutons'] == ['mine', 'new'] and q['primaire'] == ['mine'] and q['note'] is False
    assert q['mine2'] == '«%smon plan%s» · partagé le 2 déc.' % (NB, NB) or q['mine2'].startswith('«%smon plan%s» · partagé le ' % (NB, NB)), q['mine2']
    cliquer(pg, '#mp-evq-mine')
    fermee(pg)
    k = pose(pg)
    attendu = json.loads(partage_depot())['keys']
    assert k[MISSION] == mission() and k['flight_set_v1'] == attendu['flight_set_v1'] and k['briefing_state_v2'] == attendu['briefing_state_v2'] and k['mp_theatre_v1'] == theatre('Syria')
    assert len(rr.api('GET', '/api/depots/' + DEPOT)) == 1 and pg.errs == []


def test_reprendre_refuse_puis_reussi_le_travail_d_avant_reste(browser):
    rr = RRContexte(reponse(mon=MON))
    rr.depot = (404, '{}')
    pg = arriver(browser, rr, seed=travail())
    q = question(pg)
    assert q['boutons'] == ['mine', 'keep', 'new'] and q['primaire'] == ['mine'] and q['note'] is True
    avant = cles(pg)
    assert cliquer(pg, '#mp-evq-mine') == '⚠ Ce travail partagé n\'existe plus (effacé 30 jours après la mission, ou retiré).'
    assert pg.evaluate(QUESTION) is not None and cles(pg) == avant and not pg.is_disabled('#mp-evq-mine')
    d = json.loads(partage_depot())
    d['keys']['flight_set_v1'] = d['keys']['flight_set_v1'].replace('ALFA', 'PARTAGE')
    rr.depot = (200, json.dumps(d))
    cliquer(pg, '#mp-evq-mine')
    fermee(pg)
    garde_ecrite(pg)
    assert pg.evaluate(ENTREE)['keys'] == {k: avant[k] for k in pg.evaluate('() => SUITE_PREV_KEYS') if avant[k] is not None}
    k = pose(pg)
    assert k[MISSION] == mission() and 'PARTAGE' in k['flight_set_v1'] and k['briefing_state_v2'] == d['keys']['briefing_state_v2']
    assert pg.evaluate(ETIQUETTE)['titre'] == TITRE and pg.errs == []


def test_fenetre_fermee_pendant_la_lecture_du_depot_rien_n_est_fait(browser):
    rr = RRContexte(reponse(mon=MON))
    rr.retient_depot = []
    pg = arriver(browser, rr, seed=travail())
    question(pg)
    avant = cles(pg)
    pg.click('#mp-evq-mine')
    attendre(pg, "document.getElementById('mp-evq-mine').disabled", 'la lecture en cours')
    attendre_python(pg, lambda: len(rr.retient_depot) == 1, 'le dépôt demandé')
    pg.click('#mp-evq-cancel')
    fermee(pg)
    with pg.expect_response('**/api/depots/*') as rep:
        rr.answer(rr.retient_depot[0], (200, partage_depot()))
    rep.value.finished()
    pg.evaluate('() => new Promise(r => setTimeout(r, 0))')
    assert cles(pg) == avant and n_toast(pg) == 0 and pg.evaluate(ENTREE) is None and pg.errs == []


# ------------------------------------------------------------------------------------------------ 4 : la même, une autre
def test_meme_mission_puis_une_autre(browser):
    rr = RRContexte(reponse(), reponse(EB, JOUR_B, TITRE_B, 'Caucasus'))
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    # seul le titre posé : pas de question, le titre et le théâtre de l'autre
    revenir(pg, EB, JOUR_B)
    assert nouveau_toast(pg, 0).startswith('Prêt pour «%s%s%s»' % (NB, TITRE_B, NB)) and pg.evaluate(QUESTION) is None
    assert pose(pg) == {MISSION: mission(EB, JOUR_B, TITRE_B), 'briefing_state_v2': briefing_minimal(TITRE_B), 'mp_theatre_v1': theatre('Caucasus')}
    # un travail préparé pour B : la question le dit
    exemple(pg, 'fl')
    pg.evaluate("() => { suiteFlush(); }")
    revenir(pg, EA, JOUR)
    q = question(pg)
    assert q['has'].endswith(' Il est préparé pour «%s%s%s».' % (NB, TITRE_B, NB)), q['has']
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ 5 : les refus
REFUS = [
    ('401', (401, {}), '⚠ Session de la Ready Room expirée : reconnectez-vous.'),
    ('403', (403, {}), None),
    ('404', (404, {}), None),
    ('500', (500, {}), '⚠ La Ready Room ne répond pas (500).'),
    ('reseau', 'abort', '⚠ La Ready Room ne répond pas (réseau).'),
    ('format', (200, {'format': 'x', 'titre': TITRE, 'debut': '2026-12-09T20:00:00Z'}), None),
    ('sans titre', (200, dict(reponse(), titre='  ')), None),
    ('sans debut', (200, dict(reponse(), debut='bientôt')), None),
    ('texte', (200, 'pas du JSON'), None),
]


def test_chaque_refus_dit_et_rien_n_est_ecrit(browser):
    rr = RRContexte()
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    attendu = pg.evaluate("() => ({ '403': t('ev.err.denied'), '404': t('ev.err.gone'), format: t('ev.err.read'), 'sans titre': t('ev.err.read'), 'sans debut': t('ev.err.read'), texte: t('ev.err.read') })")
    vide = cles(pg)
    for nom, rep, texte in REFUS:
        rr.ctx[(EA, JOUR)] = rep
        revenir(pg)
        assert nouveau_toast(pg, 0) == (texte or attendu[nom]), nom
        assert cles(pg) == vide and pg.evaluate(QUESTION) is None and pg.evaluate(ETIQUETTE) is None and pg.evaluate('() => location.search') == '', nom
    # event ou occ mal formé : « introuvable », sans requête ; un seul des deux : ignoré
    n = len(rr.contextes())
    for query in ('?event=abc&occ=%s' % JOUR, '?event=%s&occ=demain' % EA):
        revenir(pg, query=query)
        assert nouveau_toast(pg, 0) == attendu['404'], query
    for query in ('?event=%s' % EA, '?occ=%s' % JOUR):
        revenir(pg, query=query)
        assert n_toast(pg) == 0 and pg.evaluate('() => location.search') == '', query
    assert len(rr.contextes()) == n and cles(pg) == vide and pg.errs == []
    pg.context.close()
    # /api/me refuse
    rr = RRContexte(reponse())
    rr.me = (401, {})
    pg = arriver(browser, rr)
    assert nouveau_toast(pg, 0) == '⚠ Session de la Ready Room expirée : reconnectez-vous.'
    assert rr.contextes() == [] and pose(pg) == {} and pg.evaluate(ETIQUETTE) is None
    pg.context.close()
    # « partage » présent : event et occ sont ignorés
    rr = RRContexte(reponse())
    rr.depot = (200, doc({'mp_theatre_v1': theatre('Syria'), 'recon_state_v1': '{"a":1}'}))
    pg = rr_shell(browser, rr, query='?partage=%s&event=%s&occ=%s' % (DEPOT, EA, JOUR))
    attendre(pg, "localStorage.getItem('recon_state_v1') !== null", 'le partage ouvert', delai=30000)
    lu(pg)
    assert rr.contextes() == [] and MISSION not in pose(pg) and pg.evaluate('() => location.search') == '' and pg.errs == []


# ------------------------------------------------------------------------------------------------ 6 : des suites de gestes
def test_tout_effacer_puis_restaurer_et_la_croix(browser):
    rr = RRContexte(reponse())
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    sans_toast_restaurer(pg)       # sinon « Restaurer » défait aussi l'arrivée : une seule restauration par toast affiché
    avant = cles(pg)
    pg.click('#btn-work-clear')
    attendre(pg, "!document.getElementById('ui-confirm').hidden", 'la question')
    cliquer(pg, '#ui-confirm-ok')
    attendre(pg, "localStorage.getItem('mp_mission_v1') === null", 'le rattachement effacé')
    assert pg.evaluate(ETIQUETTE) is None
    pg.click('#toast button')
    attendre(pg, "localStorage.getItem('mp_mission_v1') !== null", 'restauré')
    assert cles(pg) == avant
    attendre(pg, "!document.getElementById('mp-ev').hidden", 'l’étiquette revenue')
    # la croix sur ce travail vide : le titre part avec le rattachement, le théâtre reste
    sans_toast_restaurer(pg)
    assert cliquer(pg, '#mp-ev .ev-x').startswith('Travail détaché de «%s%s%s» ·' % (NB, TITRE, NB))
    apres = cles(pg)
    assert apres.pop(MISSION) is None and apres.pop('briefing_state_v2') is None
    assert avant.pop(MISSION) == mission() and avant.pop('briefing_state_v2') == briefing_minimal() and apres == avant
    assert pg.evaluate(ETIQUETTE) is None and pg.evaluate('() => document.activeElement.id') == 'landing'
    assert pg.errs == []


def accueil(pg):
    pg.evaluate('() => goHub()')
    attendre(pg, "!activeModule && document.getElementById('mp-ev').getClientRects().length > 0", 'l’accueil et son étiquette')


def test_croix_apres_une_arrivee_le_titre_part_puis_une_autre_arrivee(browser):
    rr = RRContexte(reponse(), reponse(EB, JOUR_B, TITRE_B, 'Caucasus'))
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    bg = open_tool(pg, 'bg')       # le Briefing Generator, ouvert avant la croix, montre le titre
    attendre(bg, 'state.cover.title === arg', 'le titre dans le Briefing Generator', lu='state.cover.title', arg=TITRE)
    accueil(pg)
    sans_toast_restaurer(pg)
    assert cliquer(pg, '#mp-ev .ev-x').startswith('Travail détaché de «%s%s%s» ·' % (NB, TITRE, NB))
    assert pose(pg) == {'mp_theatre_v1': theatre('GermanyCW')}
    assert pg.evaluate(INDIC)['st'] == 'vide' and pg.evaluate(ETAPE2) != 'fait' and pg.evaluate(ETIQUETTE) is None
    bg = open_tool(pg, 'bg')
    assert bg.evaluate('() => state.cover.title') == ''
    pg.evaluate('() => suiteFlush()')
    k = pose(pg)
    assert MISSION not in k and TITRE not in k.get('briefing_state_v2', '')
    pg.evaluate('() => goHub()')
    # puis l'arrivée pour B : aucune question, le titre est celui de B
    revenir(pg, EB, JOUR_B)
    assert nouveau_toast(pg, 0).startswith('Prêt pour «%s%s%s»' % (NB, TITRE_B, NB)) and pg.evaluate(QUESTION) is None
    k = pose(pg)
    assert k[MISSION] == mission(EB, JOUR_B, TITRE_B) and json.loads(k['briefing_state_v2'])['cover']['title'] == TITRE_B and k['mp_theatre_v1'] == theatre('Caucasus')
    assert pg.errs == []


def test_croix_apres_une_arrivee_puis_restaurer(browser):
    """Le toast de l'arrivée parti : « Restaurer » défait la croix. (Ce toast encore à l'écran, la règle commune vaut : « Restaurer » défait toute la suite, arrivée comprise.)"""
    rr = RRContexte(reponse())
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    sans_toast_restaurer(pg)
    avant = cles(pg)
    cliquer(pg, '#mp-ev .ev-x')
    assert cles(pg)[MISSION] is None and cles(pg)['briefing_state_v2'] is None
    pg.click('#toast button')
    attendre(pg, "localStorage.getItem('mp_mission_v1') !== null", 'restauré', delai=30000)
    assert cles(pg) == avant and pg.evaluate(INDIC)['st'] == 'vide'
    attendre(pg, "!document.getElementById('mp-ev').hidden", 'l’étiquette revenue')
    assert pg.evaluate(ETIQUETTE)['titre'] == TITRE and pg.evaluate(ETAPE2) != 'fait' and pg.errs == []


def test_croix_apres_une_saisie_la_saisie_et_le_titre_restent(browser):
    rr = RRContexte(reponse())
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    bg = open_tool(pg, 'bg')
    bg.evaluate("""() => { const e = document.querySelector('[data-bind="meta.operation"]'); e.value = 'Exemple saisi';
      e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); }""")
    attendre(pg, "(localStorage.getItem('briefing_state_v2') || '').includes('Exemple saisi')", 'la saisie écrite', delai=30000)
    accueil(pg)
    sans_toast_restaurer(pg)
    avant = cles(pg)
    assert cliquer(pg, '#mp-ev .ev-x') == 'Travail détaché de «%s%s%s»' % (NB, TITRE, NB)
    apres = cles(pg)
    assert apres.pop(MISSION) is None and avant.pop(MISSION) == mission() and apres == avant
    assert json.loads(apres['briefing_state_v2'])['cover']['title'] == TITRE and pg.evaluate(ETIQUETTE) is None and pg.errs == []


def test_un_fichier_sans_rattachement_puis_revenir(browser):
    rr = RRContexte(reponse())
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    exemple(pg, 'fl')
    garde_ecrite(pg)
    avant = cles(pg)
    pg.evaluate("() => { SUITE.restore = null; }")
    choisir(pg, doc({'mp_theatre_v1': theatre('Syria'), 'recon_state_v1': '{"a":1}'}))
    attendre(pg, "!document.getElementById('mp-ask-modal').hidden || localStorage.getItem('mp_mission_v1') === null", 'le fichier ouvert, ou la question', delai=30000)
    if pg.evaluate("() => !document.getElementById('mp-ask-modal').hidden"):
        pg.click('#mp-ask-replace')
    attendre(pg, "localStorage.getItem('mp_mission_v1') === null", 'le travail remplacé', delai=30000)
    assert pg.evaluate(ETIQUETTE) is None
    garde_ecrite(pg)
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); SUITE.restore = null; MP_WORK_OPEN(); }")
    attendre(pg, "!document.getElementById('mp-prev-modal').hidden", 'la fenêtre « Ouvrir un travail »')
    cliquer(pg, '#mp-prev-back')
    attendre(pg, "localStorage.getItem('mp_mission_v1') !== null", 'le travail d’avant repris', delai=30000)
    assert cles(pg)[MISSION] == avant[MISSION] and pg.evaluate(ETIQUETTE)['titre'] == TITRE and pg.errs == []


def test_sauvegarde_garder_et_detacher_l_indicateur_ne_bouge_pas(browser):
    rr = RRContexte(reponse(), reponse(EB, JOUR_B, TITRE_B, 'Caucasus'))
    pg = arriver(browser, rr)
    nouveau_toast(pg, 0)
    exemple(pg, 'fl')
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    nom = pg.evaluate('(s) => suiteCleanName(s)', TITRE)
    assert pg.input_value('#mp-work-name') == nom and nom.startswith('Fulda')
    with pg.expect_download(timeout=60000) as dl:
        pg.click('#mp-work-go')
    fichier = json.loads(Path(dl.value.path()).read_text(encoding='utf-8'))
    assert fichier['keys'][MISSION] == mission() and dl.value.suggested_filename == nom + '.json'
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's'", 'sauvegardé', delai=30000)
    revenir(pg, EB, JOUR_B)
    question(pg)
    attendre(pg, "document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's'", 'sauvegardé au rechargement', delai=30000)
    cliquer(pg, '#mp-evq-keep')
    assert pg.evaluate(INDIC)['st'] == 's' and cles(pg)[MISSION] == mission(EB, JOUR_B, TITRE_B)
    cliquer(pg, '#mp-ev .ev-x')
    assert pg.evaluate(INDIC)['st'] == 's' and cles(pg)[MISSION] is None
    d = json.loads(sauvegarder(pg, 'sans mission'))
    assert MISSION not in d['keys'] and pg.errs == []


def test_le_nom_propose_nettoye(browser):
    for titre in ('Fulda : soir 2 / "nord"', '///'):
        rr = RRContexte()
        pg = rr_shell(browser, rr, seed={MISSION: mission(titre=titre)})
        exemple(pg, 'fl')
        ouvrir_fenetre(pg)
        propose = pg.input_value('#mp-work-name')
        base = pg.evaluate('(s) => suiteCleanName(s)', titre)
        if base:
            assert propose == base and '/' not in propose
        else:
            assert propose and propose != titre
        pg.context.close()


# ------------------------------------------------------------------------------------------------ ce qui est « vide » : exactement ce que l'arrivée a écrit
def arrivee_et_briefing(br):
    """Une arrivée sur un travail vide, puis le Briefing Generator ouvert."""
    pg = arriver(br, RRContexte(reponse(), reponse(EB, JOUR_B, TITRE_B, 'Caucasus')))
    nouveau_toast(pg, 0)
    bg = open_tool(pg, 'bg')
    attendre(bg, 'state.cover.title === arg', 'le titre dans le Briefing Generator', lu='state.cover.title', arg=TITRE)
    return pg, bg


def photo_sans_image(bg):
    bg.click('#s-photo-add')
    bg.fill('#s-photos-list .ph-title', 'Exemple de pont')
    bg.fill('#s-photos-list .ph-caption', 'Légende saisie, sans image')
    attendre(bg, "(localStorage.getItem('briefing_state_v2') || '').includes('Légende saisie, sans image')", 'la saisie écrite', delai=30000)


def test_une_photo_sans_image_est_un_travail_croix_puis_tout_effacer(browser):
    pg, bg = arrivee_et_briefing(browser)
    photo_sans_image(bg)
    accueil(pg)
    avant = cles(pg)
    assert pg.evaluate('() => suiteHasWork(suiteRead())') is True
    assert cliquer(pg, '#mp-ev .ev-x') == 'Travail détaché de «%s%s%s»' % (NB, TITRE, NB)
    apres = cles(pg)
    assert apres.pop(MISSION) is None and avant.pop(MISSION) == mission() and apres == avant
    assert pg.errs == []
    pg.context.close()
    # « Tout effacer » : le travail reste sous « Ouvrir… »
    pg, bg = arrivee_et_briefing(browser)
    photo_sans_image(bg)
    accueil(pg)
    avant = cles(pg)
    pg.click('#btn-work-clear')
    attendre(pg, "!document.getElementById('ui-confirm').hidden", 'la question')
    cliquer(pg, '#ui-confirm-ok')
    attendre(pg, "localStorage.getItem('mp_mission_v1') === null", 'le travail effacé')
    garde_ecrite(pg)
    entree = pg.evaluate(ENTREE)
    assert entree['keys']['briefing_state_v2'] == avant['briefing_state_v2'] and entree['keys'][MISSION] == mission()
    pg.evaluate("() => { document.getElementById('toast').classList.remove('show'); SUITE.restore = null; MP_WORK_OPEN(); }")
    attendre(pg, "!document.getElementById('mp-prev-modal').hidden", 'la fenêtre « Ouvrir un travail »')
    assert pg.errs == []


def test_le_format_passe_en_complet_est_un_travail_sans_faire_l_etape_2(browser):
    pg, bg = arrivee_et_briefing(browser)
    bg.evaluate("() => setFormat('full')")
    attendre(bg, "(localStorage.getItem('briefing_state_v2') || '').includes('\"format\":\"full\"')", 'le format écrit', delai=30000)
    accueil(pg)
    pg.evaluate('() => { suiteFlush(); trameRefresh(); }')
    assert pg.evaluate('() => suiteHasWork(suiteRead())') is True and pg.evaluate(ETAPE2) != 'fait'
    revenir(pg, EB, JOUR_B)
    q = question(pg)
    assert q['has'].endswith(' Il est préparé pour «%s%s%s».' % (NB, TITRE, NB)) and 'keep' in q['boutons'], q
    assert pg.errs == []


def test_les_six_outils_ouverts_sans_y_toucher_le_briefing_reste_vide(browser):
    pg = arriver(browser, RRContexte(reponse()))
    nouveau_toast(pg, 0)
    for tid in ('rs', 'bg', 'hq', 'fc', 'rp', 'dg'):
        open_tool(pg, tid)
    pg.evaluate("(t) => setTheme(t)", 'cartes-jour')
    for tid in ('rs', 'bg', 'hq', 'fc', 'rp', 'dg'):
        open_tool(pg, tid)
    accueil(pg)
    pg.evaluate('() => suiteFlush()')
    attendre_suite_a_jour(pg)
    assert cles(pg)['briefing_state_v2'] == briefing_minimal()
    assert pg.evaluate('() => suiteHasWork(suiteRead())') is False and pg.evaluate(INDIC)['st'] == 'vide' and pg.errs == []


# ------------------------------------------------------------------------------------------------ le clavier reste à la fenêtre
def test_un_outil_qui_finit_de_charger_ne_prend_pas_le_clavier_de_la_question(browser):
    rr = RRContexte(reponse())
    pg = rr_shell(browser, rr, query=adresse() + '#bg', seed=travail())
    question(pg)
    attendre_outil(pg, 'bg', delai=60000)
    attendre_images(pg, 3)
    assert pg.evaluate('() => document.activeElement.id') == 'mp-evq-cancel'
    pg.keyboard.press('Escape')
    fermee(pg)
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ 7 : les trois listes
AUTRE = occ(EB, '2026-12-08T19:30:00Z', 'Autre mission', 'Syria')
LA_MIENNE = occ(EA, '2026-12-09T20:00:00Z', TITRE, 'Germany (Cold War)')
ATT, ATT_OFF = 'la mission que vous préparez', 'la mission que vous préparez ; passez d’abord «%sprésent%s»' % (NB, NB)
LIGNES_BG = """() => Array.from(document.querySelectorAll('#export-rr-body .rr-row')).map(li => ({ what: li.querySelector('.rr-what').textContent, att: li.querySelector('.rr-att') && li.querySelector('.rr-att').textContent,
  off: li.querySelector('input').disabled, coche: li.querySelector('input').checked }))"""
LIGNES_FC = LIGNES_BG.replace('#export-rr-body', '#rv-mission')
LIGNES_SV = """() => Array.from(document.querySelectorAll('#mp-share-list .mp-share-row')).map(li => ({ what: li.querySelector('.mp-share-what span').textContent, att: li.querySelector('.mp-share-att') && li.querySelector('.mp-share-att').textContent,
  off: li.querySelector('input').disabled, coche: li.querySelector('input').checked }))"""


def liste_rr(br, events, ctx=None, seed=True):
    rr = RRContexte()
    rr.events = (200, events)
    if ctx is not None:
        rr.ctx[(EA, JOUR)] = ctx
    pg = rr_shell(br, rr, seed={MISSION: mission()} if seed else None)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    return rr, pg


def trois_listes(pg):
    """Les lignes de la fenêtre « Sauvegarder », du Briefing Generator et du Flight Configurator, et leurs boutons (grisés ?)."""
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    sv = (pg.evaluate(LIGNES_SV), pg.is_disabled('#mp-share-go'))
    pg.click('#mp-work-cancel')
    bg = open_tool(pg, 'bg')
    bg.evaluate(FAUSSES_PAGES)
    exporter(bg)
    bg.locator('#export-fmt-rr').click()
    liste_prete(bg)
    b = (bg.evaluate(LIGNES_BG), bg.is_disabled('#export-png-go'))
    bg.locator('#export-modal-close').click()
    pg.evaluate("() => openModule('fc')")
    fc = open_tool(pg, 'fc')
    ouvre(fc)
    f = (fc.evaluate(LIGNES_FC), fc.is_disabled('#rv-go'))
    fc.evaluate("() => document.getElementById('fn-cancel').click()")
    return sv, b, f


def test_la_mission_rattachee_passe_en_tete_des_trois_listes(browser):
    rr, pg = liste_rr(browser, [AUTRE, LA_MIENNE])
    for lignes, off in trois_listes(pg):
        assert [(x['what'].split(' <')[0], x['att'], x['off'], x['coche']) for x in lignes] == [(lignes[0]['what'], ATT, False, True), (lignes[1]['what'], None, False, False)], lignes
        assert lignes[0]['what'].startswith(TITRE) and lignes[1]['what'].startswith('Autre mission') and off is False
    assert pg.errs == []


@pytest.mark.parametrize('peut', [True, False])
def test_une_mission_au_dela_de_sept_jours_est_relue_et_ajoutee(browser, peut):
    loin = reponse(peut=peut, debut='2026-12-27T20:00:00+00:00')
    rr, pg = liste_rr(browser, [AUTRE], (200, loin))
    for lignes, off in trois_listes(pg):
        assert lignes[0]['what'].startswith(TITRE) and lignes[1]['what'].startswith('Autre mission') and len(lignes) == 2, lignes
        assert lignes[0]['att'] == (ATT if peut else ATT_OFF) and lignes[0]['off'] is (not peut) and lignes[0]['coche'] is peut and lignes[1]['coche'] is False
        assert off is (not peut)
    assert pg.errs == []


def test_context_introuvable_ou_sans_rattachement_la_liste_d_aujourd_hui(browser):
    rr, pg = liste_rr(browser, [AUTRE], (404, {}))
    for lignes, off in trois_listes(pg):
        assert [(x['what'][:13], x['att'], x['coche']) for x in lignes] == [('Autre mission', None, True)] and off is False
    pg.context.close()
    rr, pg = liste_rr(browser, [AUTRE, LA_MIENNE], seed=False)
    for lignes, off in trois_listes(pg):
        assert [(x['att'], x['off']) for x in lignes] == [(None, False), (None, False)] and lignes[0]['what'].startswith('Autre mission') and lignes[0]['coche'] is True
    assert rr.contextes() == [] and pg.errs == []


# ------------------------------------------------------------------------------------------------ 8 : hors Ready Room
def test_hors_ready_room_rien_et_le_rattachement_suit_le_fichier(browser):
    pg = page(contexte(browser), SHELL_URL + adresse())
    rr_fini(pg)
    assert pg.evaluate(ETIQUETTE) is None and n_toast(pg) == 0 and pg.api == [] and pose(pg) == {} and pg.evaluate('() => location.search') == ''
    choisir(pg, doc({MISSION: mission(), 'mp_theatre_v1': theatre('Syria'), 'recon_state_v1': '{"a":1}'}))
    attendre(pg, "localStorage.getItem('mp_mission_v1') !== null", 'le fichier ouvert', delai=30000)
    assert pg.evaluate(ETIQUETTE) is None and pg.api == []
    ouvrir_fenetre(pg)
    assert pg.input_value('#mp-work-name') != TITRE
    pg.click('#mp-work-cancel')
    assert json.loads(sauvegarder(pg))['keys'][MISSION] == mission() and pg.api == [] and pg.errs == []
    pg.context.close()
    # une valeur invalide vaut absente : ni étiquette, ni clé au fichier
    rr = RRContexte()
    pg = rr_shell(browser, rr, seed={MISSION: '{"event_id":"x","occ_date":"2026-12-09","titre":"T","debut":"2026-12-09"}'})
    exemple(pg, 'fl')
    assert pg.evaluate(ETIQUETTE) is None and MISSION not in json.loads(sauvegarder(pg))['keys'] and rr.contextes() == [] and pg.errs == []


@pytest.mark.parametrize('statut', [404, 500])
def test_contexte_non_lu_l_etiquette_dit_ce_qu_elle_sait(browser, statut):
    rr = RRContexte()
    rr.ctx[(EA, JOUR)] = (statut, {})
    pg = rr_shell(browser, rr, seed={MISSION: mission()})
    lu(pg)
    attendre(pg, "!document.getElementById('mp-ev').hidden", 'l’étiquette')
    lu(pg)
    ligne = 'mer. 9 déc. · 21 h 00' + (' — cette mission n’est plus au planning' if statut == 404 else '')
    assert pg.evaluate(ETIQUETTE) == {'k': 'Pour la mission', 'titre': TITRE, 'info': TITRE, 'ligne': ligne, 'alerte': None}
    pg.evaluate('() => { trameRefresh(); trameRefresh(); }')
    assert n_toast(pg) == 0 and len(rr.contextes()) == 1 and pg.errs == []


# ------------------------------------------------------------------------------------------------ 9 : les écrans
CHEVAUCHE = """() => { const e = document.getElementById('mp-ev'), r = e.getBoundingClientRect(), out = [];
  ['.tab', '#mp-crest', '#bigstamp', '.mp-tab', '.print', '.tr-num', '.ar-cartouche'].forEach(s => document.querySelectorAll(s).forEach(o => {
    const q = o.getBoundingClientRect(), cs = getComputedStyle(o); if (!q.width || !q.height || cs.display === 'none' || cs.visibility === 'hidden') return;
    if (q.left < r.right - 1 && q.right > r.left + 1 && q.top < r.bottom - 1 && q.bottom > r.top + 1) out.push(s); }));
  const textes = Array.from(e.querySelectorAll('.ev-k, b, .ev-l i, .ev-w, .ev-x')).filter(x => x.getClientRects().length);
  const x = e.querySelector('.ev-x').getBoundingClientRect();
  return { vu: r.width > 0, chevauche: out, deborde: document.documentElement.scrollWidth - innerWidth, hors: r.left < -1 || r.right > innerWidth + 1,
    cible: [x.width, x.height], tailles: textes.map(t => parseFloat(getComputedStyle(t).fontSize)), contrastes: textes.map(t => [t.className || t.tagName, window.__contraste(t).ratio]) }; }"""
CONTRASTES_Q = """() => Array.from(document.querySelectorAll('#mp-evq-has, #mp-evq-note, #mp-evq-modal .mp-prev-b:not([hidden]) small'))
  .map(t => [t.id || t.parentElement.id, window.__contraste(t).ratio, parseFloat(getComputedStyle(t).fontSize), !!t.closest('.ui-btn')])"""
BOITE_Q = """() => { const p = document.querySelector('#mp-evq-modal .ui-panel'); return { large: p.scrollWidth - p.clientWidth, deborde: document.documentElement.scrollWidth - innerWidth,
  hauteurs: Array.from(p.querySelectorAll('button')).filter(b => b.getClientRects().length).map(b => b.getBoundingClientRect().height) }; }"""


def poser_theme(pg, th):
    pg.evaluate('(t) => setTheme(t)', th)
    attendre(pg, "document.body.getAttribute('data-theme') === arg && document.fonts.status === 'loaded' && document.getAnimations().every(a => a.playState !== 'running')", 'le thème ' + th, arg=th, polling=100)


@pytest.mark.parametrize('w,h,lang', [(1280, 800, 'fr'), (1280, 800, 'en'), (360, 740, 'fr'), (360, 740, 'en')])
def test_l_etiquette_sous_les_huit_themes(browser, w, h, lang):
    rr = RRContexte(reponse(titre=LONG))
    seed = dict(travail(), **{MISSION: mission(titre=LONG)})
    pg = rr_shell(browser, rr, seed=seed, w=w, h=h, lang=lang, touch=w < 500)
    lu(pg)
    attendre(pg, "!document.getElementById('mp-ev').hidden && !document.querySelector('#mp-ev .ev-w').hidden", 'l’étiquette et l’écart de théâtre')
    pg.evaluate(CONTRASTE_JS)
    echecs, mesures = [], []
    for th in THEMES:
        poser_theme(pg, th)
        r = pg.evaluate(CHEVAUCHE)
        mesures.append((th, min(c for _, c in r['contrastes'])))
        if not r['vu'] or r['chevauche'] or r['deborde'] > 0 or r['hors'] or min(r['cible']) < 44 or min(r['tailles']) < 12 or any(c < 4.5 for _, c in r['contrastes']):
            echecs.append((th, r))
    print('contrastes minimaux de l’étiquette', w, lang, mesures)
    assert not echecs, echecs
    assert pg.errs == []


@pytest.mark.parametrize('w,h,lang', [(1280, 800, 'fr'), (360, 740, 'en')])
def test_la_question_sous_cw_et_cartes_jour(browser, w, h, lang):
    rr = RRContexte(reponse(titre=LONG, mon=dict(MON, nom='x' * 90)))
    pg = arriver(browser, rr, seed=travail(), w=w, h=h, lang=lang, touch=w < 500)
    question(pg)
    pg.evaluate(CONTRASTE_JS)
    echecs = []
    for th in THEMES:
        poser_theme(pg, th)
        c, b = pg.evaluate(CONTRASTES_Q), pg.evaluate(BOITE_Q)
        # le texte d'un .ui-btn (sa seconde ligne comprise) a la couleur commune des fenêtres : mesuré et imprimé, hors du seuil
        print('question', w, lang, th, 'textes', min(x[1] for x in c if not x[3]), 'boutons', min(x[1] for x in c if x[3]))
        if b['large'] > 0 or b['deborde'] > 0 or min(b['hauteurs']) < 44 or min(x[2] for x in c) < 12 or any(x[1] < 4.5 for x in c if not x[3]):
            echecs.append((th, b, c))
    assert not echecs, echecs
    assert pg.errs == []


# l'opacité des parents entre dans la couleur lue (la ligne grisée)
MESURE_ATT = """(s) => { const e = document.querySelector(s); let a = 1; for (let x = e; x; x = x.parentElement) a *= parseFloat(getComputedStyle(x).opacity);
  const c = getComputedStyle(e).color.match(/[0-9.]+/g), r = window.__contraste(e, 'rgba(' + c[0] + ', ' + c[1] + ', ' + c[2] + ', ' + (c.length > 3 ? c[3] * a : a) + ')');
  return [r.ratio, parseFloat(getComputedStyle(e).fontSize)]; }"""


def sous_les_huit_themes(pg, cadre, sel, ou, w, echecs):
    """Le contraste et la taille d'une ligne, sous chaque thème (le shell le change, l'outil ouvert le suit)."""
    cadre.evaluate(CONTRASTE_JS)
    mesures = []
    for th in THEMES:
        poser_theme(pg, th)
        if cadre is not pg:
            attendre(cadre, "document.body.getAttribute('data-theme') === arg && document.getAnimations().every(a => a.playState !== 'running')", 'le thème ' + th + ' dans l’outil', arg=th, polling=100)
        r = cadre.evaluate(MESURE_ATT, sel)
        mesures.append((th, r[0]))
        if r[0] < 4.5 or r[1] < 12:
            echecs.append((ou, th, r))
    print('ligne', ou, w, mesures)
    poser_theme(pg, 'cw-nato')


@pytest.mark.parametrize('w,h,peut', [(1280, 800, True), (360, 740, True), (1280, 800, False), (360, 740, False)])
def test_la_ligne_des_listes_se_lit_sous_les_huit_themes(browser, w, h, peut):
    """La ligne « la mission que vous préparez », et, sans être inscrit présent (la mission relue au-delà de sept jours), la ligne grisée."""
    rr = RRContexte()
    if peut:
        rr.events = (200, [LA_MIENNE])
    else:
        rr.ctx[(EA, JOUR)] = (200, reponse(peut=False, debut='2026-12-27T20:00:00+00:00'))
    pg = rr_shell(browser, rr, seed={MISSION: mission()}, w=w, h=h, touch=w < 500)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    echecs = []
    ouvrir_fenetre(pg)
    fenetre_prete(pg)
    sous_les_huit_themes(pg, pg, '.mp-share-att', 'Sauvegarder', w, echecs)
    if not peut:
        sous_les_huit_themes(pg, pg, '.mp-share-off .mp-share-what span', 'Sauvegarder, ligne grisée', w, echecs)
    pg.click('#mp-work-cancel')
    bg = open_tool(pg, 'bg')
    bg.evaluate(FAUSSES_PAGES)
    exporter(bg)
    bg.locator('#export-fmt-rr').click()
    liste_prete(bg)
    sous_les_huit_themes(pg, bg, '#export-rr-body .rr-att', 'Briefing Generator', w, echecs)
    if not peut:
        sous_les_huit_themes(pg, bg, '#export-rr-body .rr-off .rr-what span', 'Briefing Generator, ligne grisée', w, echecs)
    bg.locator('#export-modal-close').click()
    fc = open_tool(pg, 'fc')
    ouvre(fc)
    sous_les_huit_themes(pg, fc, '#rv-mission .rr-att', 'Flight Configurator', w, echecs)
    if not peut:
        sous_les_huit_themes(pg, fc, '#rv-mission .rr-off .rr-what span', 'Flight Configurator, ligne grisée', w, echecs)
    assert not echecs, echecs
    assert pg.errs == []
