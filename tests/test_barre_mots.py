"""La barre garde les mots des fichiers : l'étape 5 se prend en quatre temps (a : les boutons qui ne sont pas des fichiers ; b : les mêmes et l'étape 6 ;
c : aussi la phrase de sauvegarde, qui passe sous la barre, et « Annuler » et « Paquets de vol » d'HQ ; d : tous les mots).
Joué sur le shell construit (chromium, aucun réseau) ; les contrôles passent par le DOM, et chaque geste attend un état (tests/banc_attente.py).
① à 1 024 px au doigt, les mots d'Ouvrir, Sauvegarder et Exporter, avec les trois phrases ; ② rétrécir puis élargir ; ③ à 768 px, l'état d'avant ; ④ l'accueil et le Field Manual n'ont ni a ni b ; ⑤ un bouton réduit à l'icône dit son nom."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_barre_stable, attendre_images, attendre_outil  # noqa: E402
from miz_fixture import make as make_miz  # noqa: E402
from test_base_depart_route import module  # noqa: E402
from test_route_heures import CHROMIUM, shell  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

OUTILS = ('hq', 'fc', 'bg', 'rs', 'rp', 'dg')
THEMES = ('cw-nato', 'cartes-jour', 'archives-jour')
LARGEURS = (1024, 900, 768)
REF_KEY = 'mp_work_saved_v1'
BARRE_DE = "document.querySelector('.toolbar') || document.querySelector('.rail .ctrl')"
# la barre : ses classes d'étape, le débordement, « ⋯ », et ses boutons affichés (mot lu, fichier, infobulle, nom accessible)
LIRE = """() => { const b = %s, vis = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  return { st: [...b.classList].filter(c => c.startsWith('tb-st')).sort().join(' '), deborde: b.scrollWidth > b.clientWidth, plus: !!b.querySelector('.tb-more-btn:not([data-mp-off])'),
    boutons: [...b.children].filter(e => e.matches('button') && vis(e) && !e.hasAttribute('data-mp-off')).map(e => ({ id: e.id, fichier: e.classList.contains('tb-file'),
      mot: [...e.querySelectorAll('.tb-btn-label, :scope > span:not(.tb-count):not(.mp-sv-col)')].some(s => vis(s) && s.textContent.trim() !== ''),
      etiquette: !!e.querySelector('.tb-btn-label, :scope > span:not(.tb-count)'), titre: e.title, nom: e.getAttribute('aria-label') || e.title })) }; }""" % BARRE_DE
# à 768 px, au doigt : l'état d'avant le lot (Cold War OTAN, français)
A_768 = {'hq': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5', 'fc': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5 tb-st6 tb-st7', 'bg': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5',
         'rs': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5', 'rp': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5 tb-st6', 'dg': 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5 tb-st6 tb-st7'}


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def au_repos(fr, largeur):
    attendre(fr, 'window.innerWidth === arg', 'la fenêtre à %d px' % largeur, arg=largeur, polling=100)
    fr.evaluate('() => document.fonts.ready.then(() => 1)')
    attendre_barre_stable(fr)
    return fr.evaluate(LIRE)


def theme(pg, fr, th):
    pg.evaluate('(t) => setTheme(t)', th)
    attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + th, arg=th, polling=100)


def mots(etat):
    return sum(b['mot'] for b in etat['boutons'])


# où se lit la phrase de sauvegarde : dans le bouton, sur la ligne sous la barre
PHRASE = """() => { const w = document.querySelector('.toolbar .mp-sv-word'), l = document.querySelector('.mp-sv-line');
  return { bouton: w && w.getClientRects().length ? w.textContent : '', ligne: l && l.getClientRects().length ? l.textContent : '' }; }"""


def phrase(pg, jours):
    """Pose l'état de sauvegarde : None, jamais sauvegardé ; sinon non sauvegardé depuis 14 h 32, il y a `jours` jours."""
    pg.evaluate("""([k, j]) => { if (j === null) localStorage.removeItem(k);
        else { const d = new Date(); d.setDate(d.getDate() - j); d.setHours(14, 32, 0, 0); localStorage.setItem(k, JSON.stringify({ sig: '00000000:0', at: 1, dirtyAt: d.getTime() })); }
        suiteSaveRecalc(); }""", [REF_KEY, jours])


def phrase_lue(fr, debut):
    attendre(fr, "(() => { const w = document.querySelector('.toolbar .mp-sv-word'); return !!w && w.textContent.indexOf(arg) === 0; })()", 'la phrase « %s… »' % debut, arg=debut, polling=100)


def mission_modifiee(pg, fr, miz):
    """HQ avec un .miz ouvert et des modifications en attente : « Annuler » et le compteur affichés."""
    make_miz(miz)
    fr.set_input_files('#miz-file-input', str(miz))
    attendre(fr, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert', polling=100)
    fr.evaluate('() => { _HQ_DIRTY = 12; hqChrome(); }')


@pytest.mark.parametrize('lang,debuts', [('fr', ('Jamais sauvegardé', 'Non sauvegardé depuis 14', 'Non sauvegardé depuis le ')),
                                          ('en', ('Never saved', 'Unsaved since 14', 'Unsaved since '))])
def test_a_1024_au_doigt_les_fichiers_gardent_leurs_mots(browser, tmp_path, lang, debuts):
    pg = shell(browser, 1024, 768, True, lang)
    frs = {t: module(pg, t) for t in OUTILS}
    module(pg, 'hq')
    mission_modifiee(pg, frs['hq'], tmp_path / 'barre.miz')
    echecs = []

    def lire(tid, fr, th, quoi):
        e = au_repos(fr, 1024)
        fichiers = [b for b in e['boutons'] if b['fichier']]
        attendus = [b for b in fichiers if b['id'] not in ('btn-revert', 'btn-packages')]
        sans = [b['id'] for b in attendus if not b['mot']]
        if len(attendus) != (2 if tid == 'hq' else 3) or sans or e['plus'] or e['deborde']:
            echecs.append('%s %s %s %s : sans mot %s, « ⋯ » %s, déborde %s, %s' % (tid, th, lang, quoi, sans, e['plus'], e['deborde'], e['st']))
        muets = [b['id'] for b in e['boutons'] if not b['mot'] and b['etiquette'] and not (b['titre'] and b['nom'])]
        if muets:
            echecs.append('%s %s %s : sans nom %s' % (tid, th, lang, muets))
        return e

    for th in THEMES:
        fr = frs['hq']
        module(pg, 'hq')
        theme(pg, fr, th)
        e = lire('hq', fr, th, 'modifié')
        assert {'btn-revert', 'btn-packages'} <= {b['id'] for b in e['boutons']}, e
        assert fr.evaluate("() => document.getElementById('save-count').getClientRects().length") == 1
    for jours, debut in zip((None, 0, 3), debuts):
        phrase(pg, jours)
        for tid in OUTILS[1:]:
            fr = module(pg, tid)
            phrase_lue(fr, debut)
            for th in THEMES:
                theme(pg, fr, th)
                lire(tid, fr, th, debut)
                lu = fr.evaluate(PHRASE)
                if bool(lu['bouton']) == bool(lu['ligne']) or not (lu['bouton'] or lu['ligne']).startswith(debut):
                    echecs.append('%s %s : la phrase n\'est pas lue à un seul endroit %s' % (tid, th, lu))
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


def test_retrecir_puis_elargir(browser):
    pg = shell(browser, 1024, 768, True)
    echecs, lignes = [], set()
    for tid in OUTILS:
        pg.set_viewport_size({'width': 1024, 'height': 768})
        fr = module(pg, tid)
        if tid != 'hq':       # HQ sauvegarde un .miz : pas de phrase
            phrase(pg, 3)
            phrase_lue(fr, 'Non sauvegardé depuis le ')
        lus = []
        for w in LARGEURS + LARGEURS[::-1][1:]:
            pg.set_viewport_size({'width': w, 'height': 768})
            e = au_repos(fr, w)
            ligne = bool(fr.evaluate(PHRASE)['ligne'])
            fr.evaluate('() => uiBarFit()')       # la ligne paraît ou s'efface : le recalcul suivant garde le même état
            if (au_repos(fr, w), bool(fr.evaluate(PHRASE)['ligne'])) != (e, ligne):
                echecs.append('%s à %d px : l\'état change au recalcul suivant' % (tid, w))
            lignes.add(ligne)
            lus.append((w, mots(e), e['st'], ligne, [(b['id'], b['mot']) for b in e['boutons']]))
        descente = [x[1] for x in lus[:len(LARGEURS)]]
        if descente != sorted(descente, reverse=True):
            echecs.append('%s : plus de mots dans une fenêtre plus étroite %s' % (tid, descente))
        for w in LARGEURS:
            vus = [x[1:] for x in lus if x[0] == w]
            if any(v != vus[0] for v in vus):
                echecs.append('%s à %d px : l\'état dépend du sens %s' % (tid, w, vus))
    assert not echecs, '\n'.join(echecs)
    assert lignes == {True, False}
    assert pg.errs == []


def test_a_768_l_etat_d_avant_et_le_nom_des_boutons_reduits(browser):
    pg = shell(browser, 768, 768, True)
    echecs = []
    for tid in OUTILS:
        pg.set_viewport_size({'width': 768, 'height': 768})
        fr = module(pg, tid)
        c = au_repos(fr, 768)
        if c['st'] != A_768[tid]:
            echecs.append('%s à 768 px : %s au lieu de %s' % (tid, c['st'], A_768[tid]))
        noms = {b['id']: (b['titre'], b['nom']) for b in c['boutons']}
        # ⑤ en a ou b, un bouton réduit à l'icône dit le même nom qu'en c
        for w in (1024, 900):
            pg.set_viewport_size({'width': w, 'height': 768})
            e = au_repos(fr, w)
            if 'tb-st5a' not in e['st']:
                continue
            for b in e['boutons']:
                if b['mot'] or not b['etiquette']:
                    continue
                if not b['titre'] or not b['nom'] or (b['id'] in noms and noms[b['id']] != (b['titre'], b['nom'])):
                    echecs.append('%s %s à %d px : %r / %r, en c %r' % (tid, b['id'], w, b['titre'], b['nom'], noms.get(b['id'])))
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


def test_l_accueil_et_le_field_manual_ne_changent_pas(browser):
    pg = shell(browser, 1024, 768, True)
    accueil = 'tb-st1 tb-st2 tb-st3 tb-st4 tb-st5'
    for w in LARGEURS:
        pg.set_viewport_size({'width': w, 'height': 768})
        attendre(pg, 'window.innerWidth === arg', 'la fenêtre à %d px' % w, arg=w, polling=100)
        attendre_images(pg, 4)
        attendre(pg, "[...document.querySelector('.rail .ctrl').classList].filter(c => c.startsWith('tb-st')).sort().join(' ') === arg", "l'accueil à %d px : %s" % (w, accueil),
                 lu="document.querySelector('.rail .ctrl').className", arg=accueil, polling=100)
    pg.evaluate("() => openModule('fm')")
    fr = attendre_outil(pg, 'fm', 60000)
    for w in LARGEURS:
        pg.set_viewport_size({'width': w, 'height': 768})
        assert au_repos(fr, w)['st'] == '', w
    assert pg.errs == []
