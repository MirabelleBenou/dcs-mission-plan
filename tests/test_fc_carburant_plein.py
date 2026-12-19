"""Flight Configurator : le plein s'affiche arrondi au kilo (en kg), l'emport garde le maximum exact. Des règles, pas des faits du lot : les types et les maxima se lisent dans la page.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucune requête externe) ; les contrôles passent par le DOM."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_release_v2_2 import READ_JS, TYPE_JS, browser, needs_pw, open_fc  # noqa: E402,F401
from banc_attente import attendre, attendre_images  # noqa: E402

TYPES_JS = "() => PAYLOAD_TYPES.filter(t => payloadKnown(t, 'fuel')).map(t => [t, AIRCRAFT_LIMITS[t].fuel_max])"
BAR_JS = """(v) => { const b = document.querySelector('#blk-cmp input[data-k=fuel-bar]'); b.value = String(v); b.dispatchEvent(new Event('input', { bubbles: true })); return null; }"""
STATE_JS = """() => { const s = selUnit(), lo = s.u.loadout, i = document.querySelector('#blk-cmp input[data-k=fuel]');
  return { value: i.value, max: i.getAttribute('max'), label: i.closest('.ed-field').querySelector('label').textContent, stored: lo ? lo.fuel : String(payloadDefaults(s.u.type).fuel) }; }"""
TYPED_JS = """(v) => { const i = document.querySelector('#blk-cmp input[data-k=fuel]'); i.value = v; i.dispatchEvent(new Event('change', { bubbles: true }));
  const lo = selUnit().u.loadout; return { value: i.value, stored: lo ? lo.fuel : String(payloadDefaults(selUnit().u.type).fuel) }; }"""


def pick(types):
    frac = [t for t in types if t[1] != int(t[1])]
    whole = [t for t in types if t[1] == int(t[1])]
    assert len(frac) >= 11 and len(whole) >= 3, (len(frac), len(whole))
    return frac + whole[:3]


def attendre_max(fr, v):
    """Le champ du plein porte la borne attendue (le type posé, la zone de droite redessinée)."""
    attendre(fr, "document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max') === arg", 'la borne du plein à %s' % v, lu="document.querySelector('#blk-cmp input[data-k=fuel]').getAttribute('max')", arg=str(v))


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_full_fuel_in_kg_shows_the_rounded_maximum_and_keeps_the_exact_one(browser, lang):
    pg, fr = open_fc(browser, lang)
    for t, fm in pick(fr.evaluate(TYPES_JS)):
        fr.evaluate(TYPE_JS, t)
        bound = fr.evaluate("(fm) => Math.round(fm)", fm)
        attendre_max(fr, bound)
        exact = fr.evaluate("(fm) => String(fm)", fm)
        shown = fr.evaluate("(n) => cmpNum(n)", bound)
        fr.evaluate(BAR_JS, 100)
        for step in ('bar', 'rerender'):
            if step == 'rerender':
                fr.evaluate("() => renderRight()")
                attendre_max(fr, bound)
            s = fr.evaluate(STATE_JS)
            assert s['value'] == str(bound), (t, step, s)             # le champ : le maximum arrondi
            assert s['max'] == str(bound) and s['label'].endswith('max ' + shown), (t, step, s)
            assert s['stored'] == exact, (t, step, s)                  # l'emport : le maximum exact
        if fm != int(fm):
            below = round(fm - 0.001, 3)                              # sous le maximum exact : montré tel quel
            r = fr.evaluate(TYPED_JS, repr(below))
            assert r['value'] == repr(below).rstrip('0').rstrip('.') and r['stored'] == r['value'], (t, r)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_fuel_in_lb_shows_what_it_showed_before(browser):
    pg, fr = open_fc(browser, 'en')
    fr.evaluate("() => { UMASS = 'lb'; renderRight(); }")
    attendre_images(fr, 2)
    for t, fm in pick(fr.evaluate(TYPES_JS)):
        fr.evaluate(TYPE_JS, t)
        lb = str(fr.evaluate("(fm) => Math.round(payloadMassIn(fm, 'lb'))", fm))
        attendre_max(fr, lb)
        fr.evaluate(BAR_JS, 100)
        assert fr.evaluate(STATE_JS)['value'] == lb, t
        fr.evaluate("() => renderRight()")
        attendre_max(fr, lb)
        s = fr.evaluate(STATE_JS)
        assert s['value'] == lb and s['max'] == lb, (t, s)
    assert pg.errs == []
    pg.context.close()
