"""Les inscrits de la mission, proposés au champ du pilote : le Datacard Generator (équipage) et le Briefing Generator (« Équipage »).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium). La Ready Room est le faux serveur de test_preparer_evenement.py (RRContexte) ; les noms sont inventés.
Chaque geste attend un état (tests/banc_attente.py), jamais une durée."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import inscrits_block  # noqa: E402
from banc_attente import attendre, attendre_python  # noqa: E402
from test_kneeboard import open_tool  # noqa: E402
from test_ouvrir_sans_perdre import flight, j  # noqa: E402
from test_partage_mission import HAS_PW, SHELL_URL, browser, close_contexts, contexte, page, rr_shell  # noqa: E402,F401
from test_preparer_evenement import EA, EB, JOUR, TITRE, TITRE_B, RRContexte, mission, reponse  # noqa: E402

needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SQ = {'designation': 'ALPHA-1', 'callsign': 'Exemple'}
AUTRE = {'designation': 'BRAVO-2', 'callsign': 'Témoin'}
PANNEAU = '.tbm-panel[id^="tbm-panel-ins-"]'
MECHANT = '<img src=x onerror="window.top.__xss=1">'
LIRE = """() => { const p = document.querySelector('.tbm-panel[id^="tbm-panel-ins-"]'), out = [];
  p.querySelectorAll('.tbm-list > li').forEach(li => { if (li.classList.contains('tbm-group')) out.push([li.textContent, []]);
    else if (li.classList.contains('tbm-opt')) { const n = li.querySelector('.tbm-note'); out[out.length - 1][1].push([li.querySelector('.tbm-txt').textContent, n ? n.textContent : '']); } });
  return { titre: p.querySelector(':scope > .tbm-head').textContent, groupes: out }; }"""


def ins(nom, etat='present', moi=False, esc=None, types=()):
    return {'nom': nom, 'etat': etat, 'moi': moi, 'escadrille': esc, 'types': list(types)}


# une « peut-être » au milieu des présents : les groupes gardent l'ordre de la fiche, chacun chez soi
LISTE = [ins('Faucon', moi=True, esc=SQ, types=['Mi-24P']), ins('Brise', esc=AUTRE, types=['UH-1H']), ins('Loutre', 'maybe', esc=SQ, types=['Mi-24P']),
         ins('Husky', esc=SQ, types=['Mi-24P']), ins('Nomade'), ins('Sierra', esc=SQ, types=['Mi-24P', 'Mi-8MT', 'UH-1H']), ins('Orage', 'maybe')]


def unite(ty, indicatif, bord):
    return {'type': ty, 'callsign': indicatif, 'onboard': bord, 'radios': {}, 'loadout': None}


def carte_libre(*types):
    return {'meta': {}, 'flight': {'callsign': 'SOLO'}, 'crew': [{'callsign': 'SOLO%d' % (i + 1), 'pilot': '', 'type': ty, 'board': ''} for i, ty in enumerate(types)]}


def travail(libre=None, rattache=True, de_plus=0):
    """Deux groupes (CAESAR : deux Mi-24P, et `de_plus` autres ; KAMOV : un Ka-50), donc deux cartes liées, et une carte libre ; le travail est préparé pour la mission."""
    caesar = [unite('Mi-24P', 'CAESAR11', '41'), unite('Mi-24P', 'CAESAR12', '44')] + [unite('Mi-24P', 'CAESAR1%d' % (3 + i), str(45 + i)) for i in range(de_plus)]
    vols = [flight('fins', 'CAESAR', units=caesar),
            flight('fkam', 'KAMOV', units=[unite('Ka-50', 'KAMOV11', '7')])]
    k = {'flight_set_v1': j({'format': 'dcs-flight-set-v1', 'theatre': 'Syria', 'flights': vols}), 'mp_theatre_v1': j({'theatre': 'Syria'})}
    if libre:
        k['datacard_state_v1'] = j({'format': 'dcs-datacard-v1', 'mode': 'day', 'cards': [libre]})
    if rattache:
        k['mp_mission_v1'] = mission()
    return k


def faux(inscrits=LISTE, **plus):
    return RRContexte(reponse(inscrits=inscrits, **plus))


class RRRetenu(RRContexte):
    """Les contextes de self.retenus (des évènements) sont gardés sans réponse ; lacher(event) les sert."""

    def __init__(self, retenus, *missions):
        super().__init__(*missions)
        self.retenus, self.routes = set(retenus), []

    def handle(self, route):
        m = re.search(r'/api/events/([^/]+)/occurrences/[^/]+/contexte', route.request.url)
        if m and m.group(1) in self.retenus:
            self.routes.append((m.group(1), route))
            return
        super().handle(route)

    def lacher(self, eid):
        self.retenus.discard(eid)
        for e, route in list(self.routes):
            if e == eid:
                self.routes.remove((e, route))
                super().handle(route)


def ouvre_dg(pg, boutons=None):
    fr = open_tool(pg, 'dg')
    attendre(fr, "!!document.querySelector('#editor [data-path=\"crew.0.pilot\"]')", 'l’équipage de la datacard', delai=30000)
    fr.evaluate("() => { setActiveTab('group'); document.querySelectorAll('#editor details').forEach(d => { d.open = true; }); }")
    if boutons is not None:
        compte(fr, boutons)
    return fr


def ouvre_bg(pg, pilotes, boutons=None):
    """Le BG en brief complet, avec un groupe de « Équipage » par liste de `pilotes` [(nom, indicatif)]."""
    fr = open_tool(pg, 'bg')
    attendre(fr, "typeof state === 'object' && !!document.getElementById('roster-groups-list')", 'le Briefing Generator prêt', delai=30000)
    fr.evaluate("""(groupes) => { state.meta.format = 'full';
      state.phases = groupes.map((g, i) => ({ squadron: '__guest__', guestSquadron: { name: 'WOLF' + (i + 1), subgroup: '', aircraft: 'Mi-24P' }, aircraft: 'Mi-24P', subgroup: '', execution: [] }));
      document.body.dataset.format = 'full'; renderEditorBindings();
      state.roster = { groups: getMissionGroups().map((m, i) => ({ missionKey: m.key, pilots: groupes[i].map(p => ({ name: p[0], callsign: p[1] })) })) };
      renderRoster(); persistState(); setActiveTab('mission'); document.querySelectorAll('#editor details').forEach(d => { d.open = true; }); }""", pilotes)
    attendre(fr, "document.querySelectorAll('#roster-groups-list .rp-name').length === arg", 'les lignes de l’équipage', arg=sum(len(g) for g in pilotes))
    if boutons is not None:
        compte(fr, boutons)
    return fr


def compte(fr, n):
    attendre(fr, "document.querySelectorAll('button.ins-b').length === arg", '%d boutons des inscrits' % n, arg=n, lu="document.querySelectorAll('button.ins-b').length", delai=30000)


def dg_champ(i):
    return '#editor [data-path="crew.%d.pilot"]' % i


def bg_champ(fr, i):
    """La i-ième ligne de « Équipage », tous groupes confondus."""
    chemin = fr.evaluate("(i) => document.querySelectorAll('#roster-groups-list .rp-name')[i].dataset.bgf", i)
    return '#roster-groups-list [data-bgf="%s"]' % chemin


def ouvrir(fr, champ):
    fr.locator(champ + ' + button.ins-b').click()
    attendre(fr, "!!document.querySelector(arg)", 'la liste des inscrits ouverte', arg=PANNEAU)
    return fr.evaluate(LIRE)


def fermer(fr):
    fr.locator(PANNEAU + ' .tbm-list').press('Escape')
    attendre(fr, "!document.querySelector('.tbm-panel')", 'la liste fermée')


def choisir(fr, nom):
    fr.locator(PANNEAU + ' .tbm-opt').filter(has=fr.locator('.tbm-txt', has_text=re.compile('^%s$' % re.escape(nom)))).click()
    attendre(fr, "!document.querySelector('.tbm-panel')", 'la liste fermée')


def toucher(fr, champ, nom):
    ouvrir(fr, champ)
    choisir(fr, nom)
    return fr.locator(champ).input_value()


def droite(liste):
    return {nom: note for _t, lignes in liste['groupes'] for nom, note in lignes}


def noms(liste):
    return [(titre, [n for n, _ in lignes]) for titre, lignes in liste['groupes']]


def vers_carte(fr, k):
    fr.evaluate("(k) => { curIdx = k; renderAll(); document.querySelectorAll('#editor details').forEach(d => { d.open = true; }); }", k)


GROUPES_FR = [('Mon escadrille · Exemple', ['Faucon', 'Husky', 'Sierra']), ('Autres présents', ['Brise', 'Nomade']), ('Peut-être', ['Loutre', 'Orage'])]


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_dg_carte_liee_les_groupes_leur_ordre_et_les_textes_de_droite(browser, lang):
    pg = rr_shell(browser, faux(), seed=travail(), lang=lang)
    fr = ouvre_dg(pg, 2)
    en = lang == 'en'
    nom_bouton = ('Pick from the sign-ups — Unit 1' if en else 'Choisir parmi les inscrits — Unité 1')
    assert fr.get_by_role('button', name=nom_bouton, exact=True).count() == 1
    vers_carte(fr, 1)
    compte(fr, 1)
    fr.fill(dg_champ(0), 'Husky')       # sur la carte d'un autre groupe
    vers_carte(fr, 0)
    compte(fr, 2)
    fr.fill(dg_champ(0), 'faucon')
    fr.fill(dg_champ(1), '  BRISE  ')
    liste = ouvrir(fr, dg_champ(0))
    types = fr.evaluate("() => [gameAircraftName('Mi-24P'), gameAircraftName('Mi-8MT'), gameAircraftName('UH-1H')]")
    assert liste['titre'] == ('Sign-ups · ' if en else 'Inscrits · ') + TITRE
    assert noms(liste) == ([('My squadron · Exemple', ['Faucon', 'Husky', 'Sierra']), ('Others present', ['Brise', 'Nomade']), ('Maybe', ['Loutre', 'Orage'])] if en else GROUPES_FR)
    unit = 'unit' if en else 'unité'
    assert droite(liste) == {'Faucon': '✓ %s 1' % unit, 'Brise': '%s 2' % unit, 'Husky': 'KAMOV', 'Sierra': '%s · %s +1' % (types[0], types[1]), 'Nomade': '', 'Loutre': types[0], 'Orage': ''}
    assert fr.evaluate("() => document.querySelectorAll('.tbm-panel .tbm-opt[aria-disabled]').length") == 0
    fermer(fr)
    assert pg.errs == []


@needs_pw
def test_dg_carte_libre_plusieurs_places_une_place_et_la_casse(browser):
    pg = rr_shell(browser, faux(), seed=travail(libre=carte_libre('Mi-24P', 'Ka-50', '')))
    fr = ouvre_dg(pg, 3)       # la carte libre, celle qui était à l'écran, le reste après le rattachement des deux groupes
    mi, ka, sans = dg_champ(0), dg_champ(1), dg_champ(2)
    # Mi-24P : deux noms, un tiers ajouté, un retiré
    assert toucher(fr, mi, 'Faucon') == 'Faucon'
    assert toucher(fr, mi, 'Husky') == 'Faucon / Husky'
    assert toucher(fr, mi, 'Sierra') == 'Faucon / Husky / Sierra'
    assert toucher(fr, mi, 'Husky') == 'Faucon / Sierra'
    assert droite(ouvrir(fr, mi))['Faucon'] == '✓ unité 1'
    fermer(fr)
    # à quatre noms, le nouveau remplace le dernier
    fr.fill(mi, 'Alpha / Bravo / Charlie / Delta')
    assert toucher(fr, mi, 'Nomade') == 'Alpha / Bravo / Charlie / Nomade'
    # tapé à la main dans une autre casse : reconnu, et retiré ; « / » sans espaces ne découpe pas
    fr.fill(mi, '  fAUCON   /  Delta ')
    assert droite(ouvrir(fr, mi))['Faucon'] == '✓ unité 1'
    choisir(fr, 'Faucon')
    assert fr.locator(mi).input_value() == 'Delta'
    fr.fill(mi, 'Faucon/Husky')
    assert droite(ouvrir(fr, mi))['Faucon'] == 'Mi-24P'
    fermer(fr)
    # Ka-50 et type vide : une place, le nom remplace, le retoucher vide
    for champ in (ka, sans):
        assert toucher(fr, champ, 'Brise') == 'Brise'
        assert toucher(fr, champ, 'Orage') == 'Orage'
        assert toucher(fr, champ, 'Orage') == ''
    # un nom placé ailleurs y reste
    fr.fill(mi, 'Husky')
    assert toucher(fr, ka, 'Husky') == 'Husky' and fr.locator(mi).input_value() == 'Husky'
    assert pg.errs == []


@needs_pw
def test_dg_la_carte_liee_d_un_ka_50_remplace(browser):
    pg = rr_shell(browser, faux(), seed=travail())
    fr = ouvre_dg(pg, 2)
    vers_carte(fr, 1)
    compte(fr, 1)
    assert toucher(fr, dg_champ(0), 'Faucon') == 'Faucon'
    assert toucher(fr, dg_champ(0), 'Husky') == 'Husky'
    assert toucher(fr, dg_champ(0), 'Husky') == ''
    assert pg.errs == []


@needs_pw
def test_ce_qui_s_enregistre_est_ce_qu_aurait_ecrit_la_frappe_et_la_liste_nulle_part(browser):
    pg = rr_shell(browser, faux(), seed=travail())
    fr = ouvre_dg(pg, 2)
    lire = "() => localStorage.getItem('datacard_state_v1')"
    assert toucher(fr, dg_champ(0), 'Faucon') == 'Faucon'
    assert toucher(fr, dg_champ(0), 'Husky') == 'Faucon / Husky'
    attendre(fr, "JSON.parse(localStorage.getItem('datacard_state_v1')).cards[0].crew[0].pilot === 'Faucon / Husky'", 'le pilote enregistré', lu=lire[6:])
    choisi = fr.evaluate(lire)
    assert 'Faucon\u00a0/ Husky' in fr.evaluate("() => document.getElementById('preview').textContent")       # à l'affichage, la barre tient à son nom
    fr.fill(dg_champ(0), '')
    fr.locator(dg_champ(0)).press_sequentially('Faucon / Husky')
    attendre(fr, "localStorage.getItem('datacard_state_v1') === arg", 'la frappe écrit le même document', arg=choisi)
    bg = ouvre_bg(pg, [[('', 'CAESAR 1-1')]], 1)
    assert toucher(bg, bg_champ(bg, 0), 'Brise') == 'Brise'
    attendre(bg, "JSON.parse(localStorage.getItem('briefing_state_v2')).roster.groups[0].pilots[0].name === 'Brise'", 'le pilote du briefing enregistré')
    # les autres inscrits ne sont dans aucune clé, ni dans le fichier de travail
    stock = pg.evaluate("() => { suiteFlush(); return JSON.stringify([Object.assign({}, localStorage), Object.assign({}, sessionStorage)]); }")
    fichier = pg.evaluate("() => suiteWorkText(suiteWorkKeys(), {})")
    assert 'Faucon / Husky' in fichier
    for nom in ('Nomade', 'Orage', 'Loutre', 'Sierra'):
        assert nom not in stock and nom not in fichier, nom
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_bg_les_groupes_une_personne_par_ligne(browser, lang):
    pg = rr_shell(browser, faux(), seed=travail(), lang=lang)
    fr = ouvre_bg(pg, [[('', 'CAESAR 1-1'), ('husky', '')], [('Brise', 'KAMOV 1-1')]], 3)
    en = lang == 'en'
    groupe = 'group' if en else 'groupe'
    bouton = 'Pick from the sign-ups — ' if en else 'Choisir parmi les inscrits — '
    assert fr.get_by_role('button', name=bouton + 'CAESAR 1-1', exact=True).count() == 1
    assert fr.get_by_role('button', name=bouton + '%s 1 · 2' % groupe, exact=True).count() == 1
    un, deux = bg_champ(fr, 0), bg_champ(fr, 1)
    liste = ouvrir(fr, un)
    assert liste['titre'] == ('Sign-ups · ' if en else 'Inscrits · ') + TITRE
    assert [n for _t, n in noms(liste)] == [n for _t, n in GROUPES_FR]
    assert droite(liste)['Husky'] == '%s 1' % groupe and droite(liste)['Brise'] == '%s 2' % groupe and droite(liste)['Faucon'] == 'Mi-24P'
    choisir(fr, 'Faucon')
    assert fr.locator(un).input_value() == 'Faucon'
    assert droite(ouvrir(fr, un))['Faucon'] == '✓ %s 1' % groupe
    choisir(fr, 'Orage')
    assert fr.locator(un).input_value() == 'Orage'       # une personne par ligne : le nom remplace
    assert toucher(fr, un, 'Orage') == ''
    assert toucher(fr, deux, 'Husky') == ''              # « husky » tapé : reconnu, retoucher vide
    assert toucher(fr, deux, 'Sierra') == 'Sierra'
    assert fr.evaluate("() => state.roster.groups[0].pilots.map(p => p.name)") == ['', 'Sierra']
    assert pg.errs == []


VARIANTES = {
    'sans_moi': ([ins('Faucon', esc=SQ), ins('Brise'), ins('Orage', 'maybe')], [('Présents', ['Faucon', 'Brise']), ('Peut-être', ['Orage'])]),
    'moi_sans_escadrille': ([ins('Faucon', moi=True), ins('Brise', esc=SQ), ins('Orage', 'maybe')], [('Présents', ['Faucon', 'Brise']), ('Peut-être', ['Orage'])]),
    'peut_etre_seuls': ([ins('Orage', 'maybe', moi=True, esc=SQ), ins('Loutre', 'maybe')], [('Peut-être', ['Orage', 'Loutre'])]),
    'designation_seule': ([ins('Faucon', moi=True, esc={'designation': 'ALPHA-1', 'callsign': ''}), ins('Brise', esc=SQ)], [('Mon escadrille · ALPHA-1', ['Faucon']), ('Autres présents', ['Brise'])]),
    'ni_l_un_ni_l_autre': ([ins('Faucon', moi=True, esc={'designation': None, 'callsign': None})], [('Mon escadrille', ['Faucon'])]),
    'nettoye': ([ins('  Faucon \n  Gris ', moi=True, esc=SQ, types=[3, 'Mi-24P', None]), {'nom': '   ', 'etat': 'present'}, {'nom': 'Refus', 'etat': 'absent'}, 7, None],
                [('Mon escadrille · Exemple', ['Faucon Gris'])]),
}


@needs_pw
@pytest.mark.parametrize('cas', list(VARIANTES))
def test_les_groupes_selon_la_liste(browser, cas):
    inscrits, attendu = VARIANTES[cas]
    pg = rr_shell(browser, faux(inscrits), seed=travail())
    fr = ouvre_dg(pg, 2)
    liste = ouvrir(fr, dg_champ(0))
    assert noms(liste) == attendu
    if cas == 'nettoye':
        assert droite(liste) == {'Faucon Gris': 'Mi-24P'}
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('outil', ['dg', 'bg'])
def test_la_reponse_arrive_pendant_la_frappe_le_champ_reste(browser, outil):
    rr = RRRetenu([EA], reponse(inscrits=LISTE))
    pg = rr_shell(browser, rr, seed=travail())
    if outil == 'dg':
        fr = ouvre_dg(pg)
        champ = dg_champ(0)
    else:
        fr = ouvre_bg(pg, [[('', 'CAESAR 1-1')]])
        champ = bg_champ(fr, 0)
    assert fr.locator('button.ins-b').count() == 0
    fr.locator(champ).click()
    fr.locator(champ).press_sequentially('Fau')
    fr.evaluate("(s) => { const e = document.querySelector(s); e.setSelectionRange(1, 2); window.__champ = e; }", champ)
    attendre_python(pg, lambda: len(rr.routes) >= 1, 'le contexte demandé')
    rr.lacher(EA)
    compte(fr, 2 if outil == 'dg' else 1)
    assert fr.evaluate("(s) => { const e = document.querySelector(s); return [e === window.__champ, document.activeElement === e, e.value, e.selectionStart, e.selectionEnd]; }", champ) == [True, True, 'Fau', 1, 2]
    pg.keyboard.type('x')
    assert fr.locator(champ).input_value() == 'Fxu'
    assert len(rr.contextes()) == 1 and pg.errs == []


@needs_pw
def test_la_mission_changee_puis_detachee_la_liste_change_puis_le_bouton_part(browser):
    rr = RRRetenu([EA], reponse(inscrits=LISTE), reponse(eid=EB, titre=TITRE_B, inscrits=[ins('Autre Pilote')]))
    pg = rr_shell(browser, rr, seed=travail())
    fr = ouvre_dg(pg)
    changer = "(m) => localStorage.setItem('mp_mission_v1', m)"
    # la réponse de la première mission arrive après le changement : elle est ignorée
    attendre_python(pg, lambda: len(rr.routes) >= 1, 'le contexte demandé')
    pg.evaluate(changer, mission(EB, titre=TITRE_B))
    compte(fr, 2)
    rr.lacher(EA)
    pg.evaluate('async () => { for (const e of SUITE.ev.values()) await e.p; await MP_RR_INSCRITS.list(); }')
    liste = ouvrir(fr, dg_champ(0))
    assert liste['titre'] == 'Inscrits · ' + TITRE_B and noms(liste) == [('Présents', ['Autre Pilote'])]
    # la liste ouverte se ferme quand la mission change ; revenue à la première, la sienne
    pg.evaluate(changer, mission())
    attendre(fr, "!document.querySelector('.tbm-panel') && document.querySelectorAll('button.ins-b').length === 2", 'la liste fermée et refaite')
    assert noms(ouvrir(fr, dg_champ(0))) == GROUPES_FR
    fermer(fr)
    fr.evaluate("(s) => { window.__champ = document.querySelector(s); }", dg_champ(0))
    pg.evaluate('() => suiteEvDetach()')
    compte(fr, 0)
    assert fr.evaluate("(s) => { const e = document.querySelector(s); return [e === window.__champ, e.parentNode.className, e.parentNode.querySelectorAll('select, button').length]; }", dg_champ(0)) == [True, 'ed-field', 0]
    assert pg.errs == []


CHAMPS_DG = "() => Array.from(document.querySelectorAll('#editor [data-path$=\".pilot\"]')).map(e => e.parentNode.outerHTML)"


def sans_bouton(pg, fr):
    assert fr.evaluate("() => document.querySelectorAll('button.ins-b, select[data-ins], .ins-f').length") == 0
    assert pg.errs == []


def demandes_finies(pg):
    """La liste demandée par l'outil est servie : la nôtre, posée après la sienne sur la même promesse, rend après elle."""
    return pg.evaluate('async () => await MP_RR_INSCRITS.list()')


@needs_pw
def test_hors_ready_room_ni_bouton_ni_requete(browser):
    pg = page(contexte(browser, seed=travail()), SHELL_URL)
    fr = ouvre_dg(pg)
    assert demandes_finies(pg) is None
    sans_bouton(pg, fr)
    bg = ouvre_bg(pg, [[('', 'CAESAR 1-1')]])
    sans_bouton(pg, bg)
    assert bg.evaluate("() => document.querySelector('.roster-pilot-row').className") == 'roster-pilot-row'
    assert pg.api == []


@needs_pw
@pytest.mark.parametrize('cas', ['sans_mission', 'introuvable', 'vide', 'pas_une_liste', 'illisibles', 'autre_format'])
def test_sans_liste_ni_bouton_ni_requete_de_plus(browser, cas):
    rr = {'sans_mission': faux(), 'introuvable': RRContexte(), 'vide': faux([]), 'pas_une_liste': faux('Faucon'),
          'illisibles': faux([{'nom': '', 'etat': 'present'}, {'nom': 'A', 'etat': 'x'}, 'B']), 'autre_format': faux(format='autre')}[cas]
    pg = rr_shell(browser, rr, seed=travail(rattache=cas != 'sans_mission'))
    fr = ouvre_dg(pg)
    assert demandes_finies(pg) is None
    sans_bouton(pg, fr)
    bg = ouvre_bg(pg, [[('', 'CAESAR 1-1')]])
    demandes_finies(pg)
    sans_bouton(pg, bg)
    assert len(rr.contextes()) == (0 if cas == 'sans_mission' else 1)
    assert pg.evaluate("() => { const t = document.getElementById('toast'); return t.classList.contains('show') ? t.textContent : null; }") is None


@needs_pw
def test_le_dom_des_champs_sans_liste_est_celui_de_la_page_seule(browser):
    seule = page(contexte(browser, seed=travail()), SHELL_URL)
    attendu = ouvre_dg(seule).evaluate(CHAMPS_DG)
    pg = rr_shell(browser, faux([]), seed=travail())
    fr = ouvre_dg(pg)
    demandes_finies(pg)
    assert fr.evaluate(CHAMPS_DG) == attendu


@needs_pw
def test_un_nom_avec_une_balise_s_affiche_en_texte(browser):
    pg = rr_shell(browser, faux([ins(MECHANT, moi=True, esc={'designation': '', 'callsign': MECHANT}, types=[MECHANT])], titre=MECHANT), seed=travail())
    fr = ouvre_dg(pg, 2)
    liste = ouvrir(fr, dg_champ(0))
    assert liste['titre'] == 'Inscrits · ' + MECHANT
    assert liste['groupes'] == [['Mon escadrille · ' + MECHANT, [[MECHANT, MECHANT]]]]
    assert fr.evaluate("(s) => document.querySelectorAll(s + ' img').length", PANNEAU) == 0
    fermer(fr)
    assert toucher(fr, dg_champ(0), MECHANT) == MECHANT
    bg = ouvre_bg(pg, [[('', 'CAESAR 1-1')]], 1)
    assert toucher(bg, bg_champ(bg, 0), MECHANT) == MECHANT
    assert pg.evaluate('() => window.__xss') is None and pg.errs == []


# Le bouton, le champ et ce qui les contient : des rectangles
BOITES = """() => Array.from(document.querySelectorAll('button.ins-b')).filter(b => b.getClientRects().length).map(b => {
  const h = b.parentNode, i = h.querySelector('input'), r = e => { const q = e.getBoundingClientRect(); return { l: q.left, r: q.right, t: q.top, b: q.bottom, w: q.width, h: q.height }; };
  const x = h.querySelector('[data-pilot-rm]'), c = h.querySelector('.rp-callsign');
  return { bouton: r(b), champ: r(i), hote: r(h), croix: x ? r(x) : null, indicatif: c ? r(c) : null, deborde: h.scrollWidth - h.clientWidth, icone: r(b.querySelector('svg')) }; })"""


def mesurer(fr, n, telephone, bg):
    boites = fr.evaluate(BOITES)
    assert len(boites) == n
    for m in boites:
        b, c, h = m['bouton'], m['champ'], m['hote']
        assert (round(b['w']), round(b['h'])) == (44, 44), m
        assert c['r'] <= b['l'] + 0.5 and b['r'] <= h['r'] + 0.5 and c['l'] >= h['l'] - 0.5 and m['deborde'] <= 0, m
        assert m['icone']['w'] > 10 and m['icone']['l'] >= b['l'] and m['icone']['r'] <= b['r'], m
        if bg:
            x, i = m['croix'], m['indicatif']
            assert x['r'] <= h['r'] + 0.5 and i['r'] <= h['r'] + 0.5, m
            if telephone:
                assert c['w'] >= 150, m
                assert i['t'] >= c['b'] and abs(i['l'] - h['l']) < 1 and abs(i['r'] - h['r']) < 1, m       # dessous, sur toute la largeur
                assert x['l'] >= b['r'] and x['t'] < c['b'], m


def liste_dans_la_fenetre(fr, champ):
    fr.locator(champ + ' + button.ins-b').scroll_into_view_if_needed()
    ouvrir(fr, champ)
    p = fr.evaluate("(s) => { const p = document.querySelector(s), r = p.getBoundingClientRect(); return [r.left, r.right, window.innerWidth, p.scrollWidth - p.clientWidth]; }", PANNEAU)
    assert p[0] >= 0 and p[1] <= p[2] and p[3] <= 0, p
    fermer(fr)


@needs_pw
@pytest.mark.parametrize('theme', ['cw-nato', 'cartes-jour', 'archives-jour'])
@pytest.mark.parametrize('w,h,touch', [(1280, 800, False), (390, 844, True)], ids=['bureau', 'telephone'])
def test_le_bouton_de_44_px_et_rien_ne_deborde(browser, w, h, touch, theme):
    long = 'Opération « Contre-attaque sur la trouée de Fulda », troisième soirée de la campagne d’hiver'
    pg = rr_shell(browser, faux(titre=long), seed=travail(), w=w, h=h, touch=touch)
    pg.evaluate('(t) => setTheme(t)', theme)
    fr = ouvre_dg(pg, 2)
    attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème', arg=theme, polling=100)
    mesurer(fr, 2, touch, False)
    liste_dans_la_fenetre(fr, dg_champ(0))
    bg = ouvre_bg(pg, [[('Faucon', 'CAESAR 1-1'), ('', 'CAESAR 1-2')]], 2)
    mesurer(bg, 2, touch, True)
    liste_dans_la_fenetre(bg, bg_champ(bg, 0))
    assert pg.errs == []


# Chaque nom de la liste : le nombre de lignes qu'il prend, et sa note
LIGNES = """(s) => { const p = document.querySelector(s), r = p.getBoundingClientRect();
  return { bords: [r.left, r.right, window.innerWidth, p.scrollWidth - p.clientWidth], noms: Array.from(p.querySelectorAll('.tbm-opt')).map(li => {
    const g = document.createRange(); g.selectNodeContents(li.querySelector('.tbm-txt')); const n = li.querySelector('.tbm-note');
    return [li.querySelector('.tbm-txt').textContent, new Set(Array.from(g.getClientRects()).map(q => Math.round(q.top))).size, n ? n.textContent : '']; }) }; }"""


@needs_pw
@pytest.mark.parametrize('w', [390, 360])
def test_au_telephone_un_nom_n_est_pas_coupe(browser, w):
    noms_longs = ['Sierra', 'Marmottine', 'Albatros Gris', 'Capitaine Tournesol', 'Albatros Gris des Marais', 'Marmottealpinedugrandparc']
    assert (len(noms_longs[0]), len(noms_longs[-1])) == (6, 25)
    pg = rr_shell(browser, faux([ins(n, types=['Mi-24P', 'Mi-8MT', 'UH-1H']) for n in noms_longs]), seed=travail(), w=w, h=844, touch=True)
    for outil in ('dg', 'bg'):
        cadre = ouvre_dg(pg, 2) if outil == 'dg' else ouvre_bg(pg, [[('', 'CAESAR 1-1')]], 1)
        champ = dg_champ(0) if outil == 'dg' else bg_champ(cadre, 0)
        cadre.locator(champ + ' + button.ins-b').scroll_into_view_if_needed()
        ouvrir(cadre, champ)
        m = cadre.evaluate(LIGNES, PANNEAU)
        assert [(n, lignes) for n, lignes, _note in m['noms']] == [(n, 1) for n in noms_longs], m
        assert all(note.endswith(' +1') and ' · ' in note for _n, _l, note in m['noms']), m
        gauche, dr, largeur, deborde = m['bords']
        assert gauche >= 0 and dr <= largeur + 0.5 and deborde <= 0, m
        fermer(cadre)
    assert pg.errs == []


# La cellule du pilote de chaque rangée de la carte : son texte, ses lignes, ce qui en sort
CELLULES = """() => Array.from(document.querySelectorAll('#preview section[data-block="crew"] tbody tr')).map(tr => {
  const td = tr.children[1], r = td.getBoundingClientRect(), g = document.createRange(); g.selectNodeContents(td);
  const q = Array.from(g.getClientRects());
  return { texte: td.textContent, classe: td.className, html: tr.innerHTML, deborde: [td.scrollWidth - td.clientWidth, td.scrollHeight - td.clientHeight],
    dehors: q.filter(x => x.left < r.left - 1 || x.right > r.right + 1 || x.top < r.top - 2 || x.bottom > r.bottom + 2).length, lignes: new Set(q.map(x => Math.round(x.top))).size }; })"""
PAGES = """() => ({ avis: document.getElementById('dc-warn').hidden, pages: Array.from(document.querySelectorAll('#preview .dc-page .dc-body')).map(b => {
  const rows = b.querySelectorAll(':scope > .dc-row'), last = rows[rows.length - 1];
  return [b.scrollHeight - b.clientHeight, last ? last.getBoundingClientRect().bottom - b.getBoundingClientRect().bottom : -99]; }) })"""


def cellules(fr, i, valeur):
    """La valeur tapée à la i-ième unité, la carte redessinée : ses cellules."""
    fr.fill(dg_champ(i), valeur)
    attendre(fr, "(document.querySelectorAll('#preview section[data-block=\\\"crew\\\"] tbody tr')[arg[0]] || {children: [0, {}]}).children[1].textContent.replace(/\\u00a0/g, ' ') === arg[1]",
             'le pilote sur la carte', arg=[i, valeur])
    return fr.evaluate(CELLULES)


@needs_pw
def test_la_carte_imprimee_montre_tous_les_noms(browser):
    pg = rr_shell(browser, faux(), seed=travail())
    fr = ouvre_dg(pg, 2)
    type_ = fr.evaluate("() => gameAircraftName('Mi-24P')")
    base = '<td class="nm">CAESAR11</td><td class="m">%s</td><td class="m">' + type_ + '</td><td class="m">41</td>'
    # un seul nom, ou « / » sans espaces : le HTML de la base
    for nom in ('Faucon', 'Faucon/Husky'):
        c = cellules(fr, 0, nom)[0]
        assert c['html'] == base % nom and c['classe'] == 'm', c
    for valeur in ('Marmotte / Albatros', 'Marmotte / Albatros / Capitaine Tournesol / Sierra'):
        c = cellules(fr, 0, valeur)[0]
        assert c['classe'] == 'm dc-names' and c['texte'] == valeur.replace(' / ', '\u00a0/ '), c
        assert max(c['deborde']) <= 0 and c['dehors'] == 0 and c['lignes'] > 1, c
        attendre(fr, "JSON.parse(localStorage.getItem('datacard_state_v1')).cards[0].crew[0].pilot === arg", 'le pilote enregistré', arg=valeur)
        assert fr.evaluate("() => Object.values(localStorage).join('').indexOf('\\u00a0/')") == -1
        # la saisie sur la carte s'ouvre sur la valeur de l'éditeur, pas sur le texte affiché
        fr.locator('#preview section[data-block="crew"] tbody tr td:nth-child(2)').first.click()
        attendre(fr, '!!DGE.ed && !!document.activeElement.closest(".dge-ed")', 'la case ouverte sur la carte')
        assert fr.evaluate("() => [DGE.ed.paths, document.querySelector('.dge-ed input').value]") == [['crew.0.pilot'], valeur]
        pg.keyboard.press('Escape')
        attendre(fr, '!DGE.ed', 'la saisie fermée')
    assert pg.errs == []


@needs_pw
def test_quatre_unites_a_quatre_noms_aucune_page_ne_deborde(browser):
    pg = rr_shell(browser, faux(), seed=travail(de_plus=2))
    fr = ouvre_dg(pg, 4)
    noms_ = 'Marmotte / Albatros / Pingouin / Hirondelle'       # quatre lignes par cellule ; des noms bien plus longs remplissent la page, et l'avis de débordement le dit
    for i in range(4):
        c = cellules(fr, i, noms_)
    assert len(c) == 4 and all(max(x['deborde']) <= 0 and x['dehors'] == 0 and x['lignes'] > 1 for x in c), c
    m = fr.evaluate(PAGES)
    assert m['avis'] and m['pages'] and all(trop <= 1 and bas <= 0 for trop, bas in m['pages']), m
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('outil', ['dg', 'bg'])
def test_un_evenement_storage_manque_se_rattrape_au_reaffichage(browser, outil):
    rr = RRContexte(reponse(inscrits=LISTE), reponse(eid=EB, titre=TITRE_B, inscrits=[ins('Autre Pilote')]))
    pg = rr_shell(browser, rr, seed=travail())
    if outil == 'dg':
        autre = ouvre_bg(pg, [[('', 'CAESAR 1-1')]], 1)
        fr = ouvre_dg(pg, 2)
        champ, n = dg_champ(0), 2
    else:
        ouvre_dg(pg, 2)
        fr = ouvre_bg(pg, [[('', 'CAESAR 1-1')]], 1)
        champ, n = bg_champ(fr, 0), 1
    voisin = 'bg' if outil == 'dg' else 'dg'

    def reafficher():
        open_tool(pg, voisin)
        open_tool(pg, outil)

    # l'outil écrit lui-même la clé : son écouteur « storage » n'en reçoit rien
    fr.evaluate("(m) => localStorage.setItem('mp_mission_v1', m)", mission(EB, titre=TITRE_B))
    assert ouvrir(fr, champ)['titre'] == 'Inscrits · ' + TITRE
    fermer(fr)
    reafficher()
    attendre(fr, "(() => { const s = document.querySelector('select[data-ins]'); return !!s && !!INS.data && INS.data.titre === arg; })()", 'la liste de la nouvelle mission', arg=TITRE_B)
    liste = ouvrir(fr, champ)
    assert liste['titre'] == 'Inscrits · ' + TITRE_B and noms(liste) == [('Présents', ['Autre Pilote'])]
    fermer(fr)
    # réaffiché sans changement : la liste est relue, le même bouton, aucune requête
    pg.evaluate("() => { const l = MP_RR_INSCRITS.list; window.__lu = 0; MP_RR_INSCRITS.list = () => { window.__lu++; return l(); }; }")
    fr.evaluate("() => { window.__bouton = document.querySelector('button.ins-b'); }")
    demandes = len(pg.api)
    reafficher()
    attendre_python(pg, lambda: pg.evaluate('() => window.__lu') >= 1, 'la liste relue')
    demandes_finies(pg)
    assert fr.evaluate("() => window.__bouton === document.querySelector('button.ins-b')") and len(pg.api) == demandes, pg.api[demandes:]
    # la liste ouverte reste ouverte
    ouvrir(fr, champ)
    fr.evaluate("(s) => { window.__liste = document.querySelector(s); window.__focus = document.activeElement; }", PANNEAU)
    fr.evaluate('() => mpOnShow()')
    demandes_finies(pg)
    assert fr.evaluate("(s) => document.querySelector(s) === window.__liste && document.activeElement === window.__focus", PANNEAU)
    fermer(fr)
    # détachée sans évènement : le bouton part au réaffichage
    fr.evaluate("() => localStorage.removeItem('mp_mission_v1')")
    assert fr.locator('button.ins-b').count() == n
    reafficher()
    compte(fr, 0)
    assert pg.errs == []


def test_la_table_des_appareils_et_le_bloc_commun(monkeypatch):
    for nom in ('dcs_datacard_generator.html', 'dcs_briefing_generator.html'):
        inscrits_block.verify((ROOT / 'dist' / nom).read_text(encoding='utf-8'))
    table = json.loads((ROOT / 'data' / 'aircraft_types.json').read_text(encoding='utf-8'))
    assert set(inscrits_block.MULTI_SEAT) <= set(table['helicopters'] + table['planes'])
    monkeypatch.setattr(inscrits_block, 'MULTI_SEAT', inscrits_block.MULTI_SEAT + ['Mi-99'])
    with pytest.raises(SystemExit, match='Mi-99'):
        inscrits_block.build_block()
