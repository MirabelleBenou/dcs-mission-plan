"""HQ dit qu'un vol du paquet est dans la mission, dans l'autre camp ; le Briefing Generator reprend la date et l'heure de la mission d'HQ sous leurs champs, seulement quand elles sont connues."""
import json
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import banc_outil
from banc_attente import attendre, attendre_images
from _navigateur import CHROMIUM
import test_hq_depart_paquet as DP


OTHER_FR = 'camp différent : bleu dans la mission, rouge dans le paquet · rien n’est appliqué ; corrigez la coalition du groupe dans le Flight Configurator, ou dans la mission'
OTHER_EN = 'different side: blue in the mission, red in the package · nothing is applied; correct the coalition of the group in the Flight Configurator, or in the mission'


def lignes(hq): return hq.evaluate("[...document.querySelectorAll('.pk-flight')].map(e => e.querySelector('.pk-flight-head').innerText.replace(/\\s+/g, ' '))")


def test_un_vol_de_l_autre_camp_dit_la_cause(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br, pg, hq = DP.launch(p, tmp_path)
        try:
            DP.open_miz(hq, tmp_path, 'camp')
            DP.load_package(hq, tmp_path, 'p.json', DP.package(DP.flight(coalition='red'), DP.flight()))
            hq.evaluate("document.getElementById('btn-pk') && document.getElementById('btn-pk').click()")
            etat = hq.evaluate("_PK_LIST[0].flights.map(f => [f.found ? 1 : 0, f.why, f.whyArgs, f.canCreate, f.offer])")
            print(etat, lignes(hq))
            assert etat[0] == [0, 'otherSide', ['blue', 'red'], False, False], etat
            assert etat[1][0] == 1
            assert hq.evaluate("pkWhyText('otherSide', ['blue', 'red'])") == OTHER_FR
            assert OTHER_FR in hq.evaluate("document.body.textContent")
            hq.evaluate("setLang('en')")
            assert hq.evaluate("pkWhyText('otherSide', ['blue', 'red'])") == OTHER_EN
            assert OTHER_EN in hq.evaluate("document.body.textContent")
        finally:
            br.close()


def snap(date='1985-06-15', time=28800):
    return json.dumps({'schema': 'dcs-mission-snapshot-v2', 'flights': [], 'sourceMission': {'theatre': 'Caucasus', 'filename': 'Steppe_Wind.miz', 'missionDate': date, 'startTime': time}, 'weather': {'raw': {}}})


VU = "(() => { const b = document.getElementById('bg-when-hq'); return b.hidden ? null : b.textContent; })()"
FOCUS_AU_TITRE = "document.activeElement === document.querySelector('details[data-section=header] > summary')"
CHAMPS = "[...document.querySelectorAll('[data-bind=\"meta.date\"], [data-bind=\"meta.time\"]')].map(i => i.value)"


def test_la_date_et_l_heure_se_reprennent_quand_elles_sont_connues():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        try:
            pg, bg = banc_outil.ouvrir(br, 'bg', 1280, 900, None)
            attendre(bg, "document.getElementById('bg-when-hq') !== null", 'le BG ouvert')
            attendre_images(bg)                                                       # le bouton se règle au rendu de l'aperçu, une image après le geste
            assert bg.evaluate(VU) is None                                             # aucune mission dans HQ
            pg, bg = banc_outil.ouvrir(br, 'bg', 1280, 900, None, graine={'mission_snapshot_v1': snap(None, None)})
            attendre(bg, "document.body.classList.contains('mp-ml-on')", 'la ligne de la mission')
            attendre_images(bg)
            assert bg.evaluate(VU) is None                                             # une mission sans date ni heure
            pg, bg = banc_outil.ouvrir(br, 'bg', 1280, 900, None, graine={'mission_snapshot_v1': snap()})
            attendre(bg, VU + " !== null", 'le bouton')
            assert bg.evaluate(VU) == 'Reprendre de la mission d’HQ : 15.06.1985\u00a0·\u00a008:00L'
            bg.evaluate("document.getElementById('bg-when-hq').click()")
            assert bg.evaluate(CHAMPS) == ['1985-06-15', '08:00']
            attendre(bg, VU + " === null", 'le bouton parti')
            assert bg.evaluate(FOCUS_AU_TITRE)
            bg.fill('[data-bind="meta.time"]', '09:30')
            attendre(bg, VU + " !== null", 'le bouton revenu')
            bg.evaluate("document.getElementById('bg-when-hq').click()")
            attendre(bg, "document.body.innerText.toLowerCase().indexOf('remplacement par la mission d’hq : heure') >= 0", 'le message', lu="document.body.innerText.slice(-400)")
            assert bg.evaluate(CHAMPS) == ['1985-06-15', '08:00'] and pg.errs == []
            assert bg.evaluate(FOCUS_AU_TITRE)                                          # aussi quand la valeur est remplacée
            bg.evaluate("[...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Restaurer').click()")
            attendre(bg, "document.querySelector('[data-bind=\"meta.time\"]').value === '09:30'", 'Restaurer')
            attendre(bg, VU + " !== null", 'le bouton revenu après Restaurer')          # le champ est rendu tout de suite, le bouton au rendu de l'aperçu
            assert bg.evaluate(CHAMPS) == ['1985-06-15', '09:30'] and bg.evaluate(VU) is not None and pg.errs == []
        finally:
            br.close()


LARGEUR = """(() => { const b = document.getElementById('bg-when-hq'), r = b.getBoundingClientRect(), p = b.parentElement.getBoundingClientRect();
  return [b.scrollWidth <= b.clientWidth, r.left >= p.left - 0.5 && r.right <= p.right + 0.5, r.width > 0, document.documentElement.scrollWidth <= innerWidth]; })()"""


@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w', [1280, 360])
def test_le_bouton_ne_deborde_pas(w, lang):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        try:
            pg, bg = banc_outil.ouvrir(br, 'bg', w, 800, None, lang, graine={'mission_snapshot_v1': snap()})
            attendre(bg, VU + " !== null", 'le bouton')
            assert bg.evaluate(VU) == ('Reprendre de la mission d’HQ : ' if lang == 'fr' else 'Take from HQ mission: ') + '15.06.1985\u00a0·\u00a008:00L'
            bg.evaluate("document.getElementById('bg-when-hq').scrollIntoView({block: 'center'})")
            assert bg.evaluate(LARGEUR) == [True, True, True, True]
        finally:
            br.close()
