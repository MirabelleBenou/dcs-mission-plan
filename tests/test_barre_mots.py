"""La barre garde les mots des fichiers : l'étape 5 se prend en trois temps (a : les boutons qui ne sont pas des fichiers ; b : les mêmes et l'étape 6 ; c : tous les mots).
Joué sur le shell construit (chromium, aucun réseau) ; les contrôles passent par le DOM, et chaque geste attend un état (tests/banc_attente.py).
① à 1 024 px au doigt, les mots de tous les boutons de fichier ; ② rétrécir puis élargir ; ③ à 768 px, l'état d'avant ; ④ l'accueil et le Field Manual n'ont ni a ni b ; ⑤ un bouton réduit à l'icône dit son nom."""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_barre_stable, attendre_images, attendre_outil  # noqa: E402
from test_base_depart_route import module  # noqa: E402
from test_route_heures import CHROMIUM, shell  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

OUTILS = ('hq', 'fc', 'bg', 'rs', 'rp', 'dg')
THEMES = ('cw-nato', 'cartes-jour')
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


@pytest.mark.parametrize('lang,debut', [('fr', 'Non sauvegardé depuis le '), ('en', 'Unsaved since ')])
def test_a_1024_au_doigt_les_fichiers_gardent_leurs_mots(browser, lang, debut):
    pg = shell(browser, 1024, 768, True, lang)
    frs = {t: module(pg, t) for t in OUTILS}
    # un libellé de sauvegarde long : non sauvegardé depuis un autre jour
    ref = {'sig': '00000000:0', 'at': 1, 'dirtyAt': int((time.time() - 3 * 86400) * 1000)}
    pg.evaluate('([k, v]) => { localStorage.setItem(k, v); suiteSaveRecalc(); }', [REF_KEY, json.dumps(ref)])
    echecs = []
    for tid, fr in frs.items():
        module(pg, tid)
        if tid != 'hq':       # HQ sauvegarde un .miz : pas de phrase
            attendre(fr, "(() => { const w = document.querySelector('.toolbar .mp-sv-word'); return !!w && w.textContent.indexOf(arg) === 0; })()", 'la phrase longue sous « Sauvegarder » (%s)' % tid, arg=debut, polling=100)
        for th in THEMES:
            theme(pg, fr, th)
            e = au_repos(fr, 1024)
            sans = [b['id'] for b in e['boutons'] if b['fichier'] and not b['mot']]
            if sans or e['plus'] or e['deborde'] or not any(b['fichier'] for b in e['boutons']):
                echecs.append('%s %s %s : sans mot %s, « ⋯ » %s, déborde %s, %s' % (tid, th, lang, sans, e['plus'], e['deborde'], e['st']))
    assert not echecs, '\n'.join(echecs)
    assert pg.errs == []


def test_retrecir_puis_elargir(browser):
    pg = shell(browser, 1024, 768, True)
    echecs = []
    for tid in OUTILS:
        pg.set_viewport_size({'width': 1024, 'height': 768})
        fr = module(pg, tid)
        lus = []
        for w in LARGEURS + LARGEURS[::-1][1:]:
            pg.set_viewport_size({'width': w, 'height': 768})
            e = au_repos(fr, w)
            lus.append((w, mots(e), e['st'], [(b['id'], b['mot']) for b in e['boutons']]))
        descente = [n for _, n, _, _ in lus[:len(LARGEURS)]]
        if descente != sorted(descente, reverse=True):
            echecs.append('%s : plus de mots dans une fenêtre plus étroite %s' % (tid, descente))
        for w in LARGEURS:
            vus = [x[1:] for x in lus if x[0] == w]
            if any(v != vus[0] for v in vus):
                echecs.append('%s à %d px : l\'état dépend du sens %s' % (tid, w, vus))
    assert not echecs, '\n'.join(echecs)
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
                if b['mot'] or b['fichier'] or not b['etiquette']:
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
