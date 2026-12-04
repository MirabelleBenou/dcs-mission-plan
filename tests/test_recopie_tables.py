"""Les tables recopiées de Mission Tools (postes radio, bandes, emports) : des règles, aucune valeur figée.
Sans navigateur : node sur le texte des blocs du dist/ du Flight Configurator (postes, bandes, tables, emport) et du Briefing Generator (getRadiosForAircraft).
Les contrôles passent par le code évalué et les données, jamais par une capture."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from radio_block import BLOCK_BEGIN as RADIO_BEGIN  # noqa: E402
from payload_rules_block import BLOCK_END as RULES_END  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')


def _fc_js():
    html = (ROOT / 'dist' / 'dcs_flight_configurator.html').read_text(encoding='utf-8')
    a = html.index(RADIO_BEGIN)
    b = html.index(RULES_END, a) + len(RULES_END)
    c = html.index('function weaponLabel(type, clsid) {')
    d = html.index('\n}\n', c) + 3
    return "const t = k => '<' + k + '>';\n" + html[a:b] + '\n' + html[c:d]


def _bg_js():
    html = (ROOT / 'dist' / 'dcs_briefing_generator.html').read_text(encoding='utf-8')
    a = html.index(RADIO_BEGIN)
    b = html.index('// Catalogue complet dédupliqué', a)
    c = html.index('function getRadiosForAircraft', b)
    d = html.index('\n}\n', c) + 3
    return html[a:d]


def run(js, expr):
    prog = js + '\nconsole.log(JSON.stringify(' + expr + '));\n'
    r = subprocess.run(['node', '-'], input=prog, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_a_chaque_poste_libre_a_un_nom():
    bad = run(_fc_js(), "Object.keys(RADIO_FREE).flatMap(ty => Object.keys(RADIO_FREE[ty]).filter(r => !radioPostLabel(ty, Number(r))).map(r => ty + ':' + r))")
    assert bad == []


@needs_node
def test_b_le_bg_rend_les_postes_de_la_table_et_les_postes_libres():
    for ty in ('Mi-24P', 'Mi-8MT'):
        got = run(_bg_js(), "[getRadiosForAircraft(%s).length, Object.keys(RADIO_POSTES[%s]).length + Object.keys(RADIO_FREE_NAMES[%s]).length]" % ((json.dumps(ty),) * 3))
        assert got[0] == got[1] and got[0] > 0, (ty, got)


@needs_node
def test_c_aucun_pylone_ne_porte_deux_fois_le_meme_clsid():
    dup = run(_fc_js(), "PAYLOAD_TYPES.flatMap(ty => (payloadPylons(ty) || []).filter(p => new Set(p.allowed).size !== p.allowed.length).map(p => ty + ':' + p.n))")
    assert dup == []


@needs_node
def test_d_clean_pese_zero():
    assert run(_fc_js(), "payloadWeaponMass('<CLEAN>')") == 0


@needs_node
def test_e_weaponLabel_rend_une_chaine_non_vide_pour_chaque_clsid_permis():
    bad = run(_fc_js(), "PAYLOAD_TYPES.flatMap(ty => (payloadPylons(ty) || []).flatMap(p => p.allowed.filter(c => { const l = weaponLabel(ty, c); return typeof l !== 'string' || l === ''; }).map(c => ty + ':' + p.n + ':' + c)))")
    assert bad == []
