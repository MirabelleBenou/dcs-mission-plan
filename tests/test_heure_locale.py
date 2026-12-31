"""L'heure de la mission est l'heure locale du théâtre : « h:mm » ou « hh:mm » s'imprime « L » (briefing, datacard, ligne de la mission d'HQ), tout autre texte tel quel, vide : rien ; au format Avancé,
la puce d'un vol sans escadron porte son sous-groupe et son appareil. Les contrôles passent par le DOM et l'état, jamais par une capture, et chaque geste attend un état."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
from banc_attente import attendre  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_bg_saisie import open_bg, set_state  # noqa: E402
from test_retouches_hq_bg import snap  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# (ce qui est tapé, ce qui s'imprime, ce qu'imprime le cartouche des thèmes Archives)
HEURES = [('08:00', '08:00L', '0800L'), ('8:00', '8:00L', '0800L'), ('08:00Z', '08:00Z', '08:00Z'), ('05:40 L', '05:40 L', '05:40 L'),
          ('0800', '0800', '0800'), ('24:00', '24:00', '24:00'), ('', '', '')]
SPANS = "() => [...document.querySelectorAll('#preview [data-bgp=\"meta.time\"]')].map(e => e.textContent)"
ORPHELINS = "() => document.getElementById('preview').innerText.split('\\n').map(l => l.trim()).filter(l => /[·▸]$/.test(l))"
CHIPS = """() => [...document.querySelectorAll('#preview .squadron-chip')].map(c => [c.dataset.bgp, [...c.querySelectorAll('span')].map(s => [s.className, s.textContent]), c.querySelectorAll('b, i').length])"""
ROWS = "() => [...document.querySelectorAll('#preview .fl-vol')].map((v, i) => [v.textContent, document.querySelectorAll('#preview .fl-ac')[i].textContent])"
PHASES = "(p) => { state.phases = p.map(x => Object.assign({ title: 'Vol', execution: { text: '', subtasks: [] }, images: [], notes: '', threatLevel: 'low' }, x)); }"
INVITE = {'name': '', 'subgroup': 'WOLF 2', 'aircraft': ''}
VOLS = [{'squadron': '', 'subgroup': 'UZI 1', 'aircraft': 'FA-18C_hornet'},
        {'squadron': '', 'subgroup': '', 'aircraft': 'FA-18C_hornet'},
        {'squadron': '', 'subgroup': 'UZI 2', 'aircraft': ''},
        {'squadron': '', 'subgroup': '', 'aircraft': ''},
        {'squadron': 'INCONNU', 'subgroup': 'UZI 3', 'aircraft': 'Mi-24P'},
        {'squadron': '__guest__', 'subgroup': '', 'aircraft': 'Mi-24P', 'guestSquadron': INVITE},
        {'squadron': '', 'subgroup': 'UZI <b>', 'aircraft': '<i>x</i>'}]
CS, AC = 'sq-cs', 'sq-ac'
PUCES = {0: [[CS, 'UZI 1'], [AC, 'F/A-18C']], 1: [[AC, 'F/A-18C']], 2: [[CS, 'UZI 2']], 4: [[CS, 'UZI 3'], [AC, 'Mi-24P']], 5: [[CS, 'WOLF 2']], 6: [[CS, 'UZI <b>'], [AC, '<i>x</i>']]}
LIGNES = [['UZI 1', 'F/A-18C'], ['—', 'F/A-18C'], ['UZI 2', '—'], ['—', '—'], ['UZI 3', 'Mi-24P'], ['WOLF 2', '—'], ['UZI <b>', '<i>x</i>']]
THEMES = ['cw-nato', 'cartes-jour', 'archives-jour']


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def bg_sous(browser, fmt, theme):
    pg, fr = open_bg(browser, 1280, 900, fmt)
    set_state(fr, "(t) => { document.body.dataset.theme = t; }", theme)
    return pg, fr


@pytest.mark.parametrize('theme', THEMES)
@pytest.mark.parametrize('fmt', ['simple', 'full'])
def test_1_l_heure_au_briefing(browser, fmt, theme):
    pg, fr = bg_sous(browser, fmt, theme)
    try:
        for tape, imprime, cartouche in HEURES:
            set_state(fr, "(v) => { state.meta.time = v; }", tape)
            vu = fr.evaluate(SPANS)
            attendu = cartouche if theme == 'archives-jour' else imprime
            assert set(vu) == {attendu} if attendu else not any(vu), (tape, vu)
            assert fr.evaluate(ORPHELINS) == [], tape
            assert fr.evaluate("() => state.meta.time") == tape
        assert pg.errs == []
    finally:
        pg.context.close()


def test_2_l_heure_sur_la_datacard(browser):
    pg, dg = banc_outil.ouvrir(browser, 'dg', 1280, 900, 'mc', 'fr')
    try:
        pose = "(v) => { doc.cards.forEach(c => { c.meta.date = '1989-03-22'; c.meta.time = v; }); renderEditor(); renderPreview(); }"
        lu = "[...document.querySelectorAll('.dc-dt')].map(e => e.textContent)"
        dg.evaluate(pose, '')
        attendre(dg, lu + ".length > 0 && " + lu + ".every(x => x.indexOf('·') < 0)", 'la date seule, sans séparateur')
        date = dg.evaluate(lu)[0]
        for tape, imprime, _ in HEURES:
            dg.evaluate(pose, tape)
            voulu = date + (' · ' + imprime if imprime else '')
            attendre(dg, lu + ".length > 0 && " + lu + ".every(x => x === arg)", 'la datacard %r' % voulu, lu=lu, arg=voulu)
            assert dg.evaluate("() => doc.cards[0].meta.time") == tape
        assert pg.errs == []
    finally:
        pg.context.close()


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_3_la_ligne_de_la_mission_d_hq(browser, lang):
    pg, bg = banc_outil.ouvrir(browser, 'bg', 1280, 900, None, lang, graine={'mission_snapshot_v1': snap()})
    try:
        attendre(bg, "document.querySelector('.mp-ml-when') !== null && document.querySelector('.mp-ml-sr') !== null", 'la ligne de la mission')
        vu, lu = bg.evaluate("[document.querySelector('.mp-ml-when').textContent, document.querySelector('.mp-ml-sr').textContent]")
        assert vu.endswith(' · 08:00L'), vu
        assert '08:00L' in lu and '08:00Z' not in lu, lu
    finally:
        pg.context.close()


@pytest.mark.parametrize('theme', THEMES)
def test_4_la_puce_d_un_vol_sans_escadron(browser, theme):
    pg, fr = bg_sous(browser, 'full', theme)
    try:
        set_state(fr, PHASES, VOLS)
        assert fr.evaluate(CHIPS) == [['phases.%d.squadron' % i, PUCES[i], 0] for i in sorted(PUCES)]
        if theme == 'archives-jour':
            tailles = fr.evaluate("() => [...document.querySelectorAll('#preview .squadron-chip span')].map(s => getComputedStyle(s).fontSize)")
            assert set(tailles) == {'12px'}, tailles
        fr.evaluate("() => setFormat('simple')")
        set_state(fr, PHASES, VOLS)
        assert fr.evaluate(ROWS) == LIGNES
        assert pg.errs == []
    finally:
        pg.context.close()


@pytest.mark.parametrize('lang,libelle', [('fr', 'Heure (L)'), ('en', 'Time (L)')])
def test_5_le_libelle_du_champ(browser, lang, libelle):
    for outil, lu in (('bg', "[...document.querySelectorAll('[data-i18n=\"editor.meta.time\"]')].map(e => e.textContent)"),
                      ('dg', "[...document.querySelectorAll('label')].map(e => e.textContent).filter(x => /^(Heure|Time) \\(/.test(x))")):
        pg, fr = banc_outil.ouvrir(browser, outil, 1280, 900, 'mc', lang)
        try:
            attendre(fr, lu + ".length > 0", 'le champ de l’heure (%s)' % outil)
            assert set(fr.evaluate(lu)) == {libelle}, outil
        finally:
            pg.context.close()
