"""Les retours du train (lot mp-retours-train-2), au navigateur, à 1 280 × 800 et 360 × 780 seulement : l'Emport pleine largeur et les réglages alignés du Flight Configurator, l'aperçu d'une page
du kneeboard, et l'édition et les passages de nos tuiles dans le Route Planner (fichier tuiles.json). Aucun réseau : le banc (Bench de test_rp_menaces) sert les tuiles et les fichiers tuiles.json.
Les contrôles passent par le DOM, les requêtes et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tests' / 'fixtures' / 'rp_papier'))
from banc_attente import attendre  # noqa: E402
import test_kneeboard as KB  # noqa: E402
import test_rp_tuiles_syria as TS  # noqa: E402
from test_kneeboard import open_shell, open_tool, needs_pw, browser  # noqa: E402,F401
from test_rp_tuiles_syria import open_rp, close, choose, set_theatre, pose, serve_tiles, tile_urls, ALT, SAT, PT, TILE, CORS, JSON_CORS  # noqa: E402,F401

SIZES = [(1280, 800), (360, 780)]


# ------------------------------------------------------------------------------------------------------------------ l'Emport pleine largeur
@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_the_loadout_drawing_takes_the_width_of_the_box_and_the_list_is_below(browser, w, h):
    pg = open_shell(browser, w, h, groups=('fl',))
    fc = open_tool(pg, 'fc')
    attendre(fc, "!!document.getElementById('cmp-wrap') && document.getElementById('cmp-wrap').getBoundingClientRect().width > 0", "l'emport dessiné")
    g = fc.evaluate("""() => { const bc = document.querySelector('#blk-cmp > .fc-bc'), cs = getComputedStyle(bc), r = bc.getBoundingClientRect(),
        inner = r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - parseFloat(cs.borderLeftWidth) - parseFloat(cs.borderRightWidth),
        a = document.getElementById('cmp-wrap').getBoundingClientRect(), l = document.getElementById('cmp-list').getBoundingClientRect();
      return { dw: Math.abs(a.width - inner), below: l.top >= a.bottom - 1, left: Math.abs(l.left - a.left), lw: Math.abs(l.width - a.width),
               compact: !!document.querySelector('.cmp-compact, #cmp-pair, .cmp-pair') }; }""")
    assert g['dw'] <= 2 and g['below'] and not g['compact'], g
    assert fc.evaluate("typeof cmpCompact") == 'undefined'
    assert pg.errs == []
    pg.context.close()


# ------------------------------------------------------------------------------------------------------------------ les réglages alignés
ROWS = """() => { const rows = new Map(); document.querySelectorAll('.fc-set > .ed-field').forEach(e => { const k = Math.round(e.getBoundingClientRect().top), i = e.querySelector('input:not([type=range])'), b = e.querySelector('.fc-bar');
  if (!rows.has(k)) rows.set(k, []); rows.get(k).push({ top: i.getBoundingClientRect().top, bottom: i.getBoundingClientRect().bottom, bar: b ? b.getBoundingClientRect().top : null, field: e.getBoundingClientRect().height,
    label: e.querySelector('label').textContent.trim(), lines: Math.round(e.querySelector('label').getBoundingClientRect().height / 15) }); }); return [...rows.values()]; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w,h', SIZES)
def test_the_settings_of_a_row_line_up_for_both_aircraft(browser, w, h, lang):
    pg = open_shell(browser, w, h, lang=lang, groups=('fl',))
    fc = open_tool(pg, 'fc')
    # le groupe d'exemple a deux Mi-24P ; la seconde unité devient un Ka-50 III (le cas de la capture : « Leurres · max 128 » sur une ligne)
    fc.evaluate("() => { changeUnitType(S.flights[0], 0, 1, { value: 'Ka-50_3' }); }")          # l'unité a des radios : la confirmation du changement de type
    attendre(fc, "!!document.querySelector('.ui-btn.primary.danger')", 'la confirmation du changement de type')
    fc.evaluate("() => document.querySelector('.ui-btn.primary.danger').click()")
    attendre(fc, "S.flights[0].units[1].type === 'Ka-50_3'", 'la seconde unité en Ka-50 III', lu='S.flights[0].units.map(u => u.type)')
    for ui, ty in ((0, 'Mi-24P'), (1, 'Ka-50_3')):
        fc.evaluate('(u) => { selectUnit(0, u); }', ui)
        attendre(fc, "!!document.querySelector('.fc-set') && selUnit().u.type === arg", "l'unité choisie, ses réglages", arg=ty)
        rows = fc.evaluate(ROWS)
        assert rows and sum(len(r) for r in rows) >= 3, rows
        for r in rows:
            assert max(c['top'] for c in r) - min(c['top'] for c in r) <= 1, (ty, w, lang, r)
            assert max(c['bottom'] for c in r) - min(c['bottom'] for c in r) <= 1, (ty, w, lang, r)
            bars = [c['bar'] for c in r if c['bar'] is not None]
            assert max(bars) - min(bars) <= 1, (ty, w, lang, r)
            assert max(c['field'] for c in r) - min(c['field'] for c in r) <= 1, (ty, w, lang, r)
            assert all(c['bar'] is None or c['bar'] >= c['bottom'] for c in r)         # la barre suit son champ
    assert pg.errs == []
    pg.context.close()
