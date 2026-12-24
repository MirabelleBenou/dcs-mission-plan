"""L'assistant METAR du Briefing Generator suit la langue : ses libellés et son bouton sont dans la langue de l'écran, le texte français ne change pas d'un caractère, et changer la langue assistant ouvert le
redessine dans la nouvelle langue en gardant les valeurs saisies. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, 1 280 × 800, aucun réseau) ; les contrôles passent par le DOM, jamais par une
capture, et chaque geste attend un état (tests/banc_attente.py)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from test_bg_saisie import HAS_PW, browser, close_contexts, open_bg  # noqa: E402,F401
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

METAR = 'UGKO 111200Z 27008KT 9999 SCT015 20/15 Q1013'
LIBELLES = {
    'fr': ['Calme (00000KT)', 'Vit kt', 'Rafales kt', 'Visibilité m', 'Nuages', 'Rosée °C', '▸ Plus', '✔ Insérer dans METAR'],
    'en': ['Calm (00000KT)', 'Speed kt', 'Gusts kt', 'Visibility m', 'Clouds', 'Dew point °C', '▸ More', '✔ Insert into METAR'],
}
FORM = "() => document.querySelector('#metar-assistant-content .metar-form').textContent.replace(/\\s+/g, ' ').trim()"
# le texte du formulaire à la base pour ce METAR (les libellés français écrits ici, à la main), à la ligne d'aperçu près
TEXTE_FR = ('ICAO DDhhmmZ Calme (00000KT) VRB Dir ° Vit kt Rafales kt CAVOK Visibilité m Nuages SCT NSCFEWSCTBKNOVC Base ft Temp °C Rosée °C QNH hPa '
            '▸ Plus RA SN BR FG TS DU SA SS @@ Reprendre de la mission d’HQ ✔ Insérer dans METAR Ouvrez un .miz dans HQ')


def ouvrir_assistant(fr, lang):
    fr.evaluate("(m) => { state.sitac.metar = m; openMetarAssistant(); }", METAR)
    attendre(fr, "!!document.getElementById('ma-insert') && document.getElementById('metar-assistant-panel').open", "l'assistant construit et ouvert")
    attendre(fr, "CURRENT_LANG === arg", 'la langue %s' % lang, arg=lang)


def saisir(fr, id, valeur):
    """Une saisie comme au clavier, au niveau du DOM (le panneau est dans l'éditeur, l'aperçu est l'onglet affiché à cette largeur)"""
    fr.evaluate("([i, v]) => { const e = document.getElementById(i); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", [id, valeur])


def libelles(fr):
    return fr.evaluate("""() => { const f = document.querySelector('#metar-assistant-content .metar-form');
        const t = e => e.textContent.replace(/\\s+/g, ' ').trim();
        return [...f.querySelectorAll('label:not(.metar-check-label), .metar-check-label')].map(t).concat([t(f.querySelector('summary')), t(f.querySelector('#ma-insert'))]); }""")


def test_en_libelles_anglais(browser):
    pg, fr = open_bg(browser, 1280, 800, lang='en')
    ouvrir_assistant(fr, 'en')
    ls = libelles(fr)
    for l in LIBELLES['en']:
        assert l in ls, (l, ls)
    texte = fr.evaluate(FORM)
    for l in LIBELLES['fr']:
        assert l not in texte, (l, texte)
    assert pg.errs == []


def test_fr_texte_inchange(browser):
    pg, fr = open_bg(browser, 1280, 800, lang='fr')
    ouvrir_assistant(fr, 'fr')
    ls = libelles(fr)
    for l in LIBELLES['fr']:
        assert l in ls, (l, ls)
    apercu = fr.evaluate("() => document.querySelector('.metar-preview-line').textContent")
    attendu = TEXTE_FR.replace('@@', re.sub(r'\s+', ' ', apercu).strip())
    assert fr.evaluate(FORM) == attendu
    assert pg.errs == []


def test_changer_la_langue_redessine_et_garde_les_valeurs(browser):
    pg, fr = open_bg(browser, 1280, 800, lang='fr')
    ouvrir_assistant(fr, 'fr')
    saisir(fr, 'ma-wspd', '17')
    saisir(fr, 'ma-dew', '9')
    attendre(fr, "_metarParams.windSpd === 17 && _metarParams.dew === 9", 'la saisie lue')
    apercu = fr.evaluate("() => document.querySelector('.metar-preview-line').textContent")
    fr.evaluate("() => setLang('en')")
    attendre(fr, "CURRENT_LANG === 'en' && document.getElementById('ma-insert').textContent.trim() === arg", "l'assistant redessiné en anglais", arg=LIBELLES['en'][7])
    ls = libelles(fr)
    for l in LIBELLES['en']:
        assert l in ls, (l, ls)
    assert fr.evaluate("() => [document.getElementById('ma-wspd').value, document.getElementById('ma-dew').value, document.getElementById('metar-assistant-panel').open]") == ['17', '9', True]
    assert fr.evaluate("() => document.querySelector('.metar-preview-line').textContent") == apercu
    fr.evaluate("() => { state.sitac.metar = ''; }")
    fr.evaluate("() => document.getElementById('ma-insert').click()")
    attendre(fr, "state.sitac.metar === arg && [...document.querySelectorAll('[data-bind=\"sitac.metar\"]')].every(i => i.value === arg)", 'le METAR écrit dans la mission et le champ', arg=apercu)
    assert pg.errs == []
