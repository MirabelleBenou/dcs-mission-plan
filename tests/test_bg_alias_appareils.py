"""Briefing Generator : chaque nom d'appareil que la suite affiche est reconnu par le plan radio (alias générés au build, resolveAircraftRadioKey).
Sans navigateur (node, sur le JS du dist/ du Briefing Generator tel que le build l'a écrit : les postes radio, la table des alias, _normalizeAcft, resolveAircraftRadioKey, getRadiosForAircraft).
Les contrôles passent par le code évalué et les données, jamais par une capture."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from radio_block import BLOCK_BEGIN  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')

WWII = {'FW-190D9', 'FW-190A8', 'Bf-109K-4', 'SpitfireLFMkIX', 'SpitfireLFMkIXCW', 'P-51D', 'P-51D-30-NA', 'P-47D-30', 'P-47D-30bl1', 'P-47D-40',
        'MosquitoFBMkVI', 'F4U-1D', 'I-16', 'La-7', 'TF-51D'}
CONFLITS = {'Ka-50': 'Ka-50_3', 'MiG-29': 'MiG-29S', 'Su-25': 'Su-25T'}

TYPES = json.loads((ROOT / 'data' / 'aircraft_types.json').read_text(encoding='utf-8'))
ALL_IDS = TYPES['helicopters'] + TYPES['planes']
NAMES = json.loads((ROOT / 'data' / 'aircraft_names.json').read_text(encoding='utf-8'))['names']
IDS60 = [t for t in ALL_IDS if t not in WWII]


def _js():
    html = (ROOT / 'dist' / 'dcs_briefing_generator.html').read_text(encoding='utf-8')
    a = html.index(BLOCK_BEGIN)
    b = html.index('// Catalogue complet dédupliqué', a)
    c = html.index('function getRadiosForAircraft', b)
    d = html.index('\n}\n', c) + 3
    return html[a:d]


def run(expr_js):
    """Évalue expr_js (une expression JSON-sérialisable) après le code du dist ; rend la valeur."""
    prog = _js() + '\nconsole.log(JSON.stringify(' + expr_js + '));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def resolve_many(names):
    return run('(%s).map(n => resolveAircraftRadioKey(n))' % json.dumps(names))


@needs_node
def test_t1_noms_et_identifiants_des_60_types():
    postes = set(run('Object.keys(RADIO_POSTES)'))
    attendu_noms = []
    for t in IDS60:
        attendu_noms.append((NAMES[t], t))
        attendu_noms.append((t, t))
    got = resolve_many([n for n, _ in attendu_noms])
    for (n, t), g in zip(attendu_noms, got):
        attendu = CONFLITS.get(n, t)  # les trois conflits de D1 : le nom de famille garde son appareil par défaut
        if t in postes:
            assert g == attendu, (n, t, g, attendu)
        else:
            assert g is None or g in postes, (n, t, g)
    # types aux postes recopiés de Mission Tools 4f8e74e : F-14BU, F-14B(U), AJS-37 et AJS37 vont vers leur type
    cas = {'F-14BU': 'F-14BU', 'F-14B(U)': 'F-14BU', 'F-5E-3_FC': 'F-5E-3', 'MiG-15bis_FC': 'MiG-15bis', 'MiG-15bis (FC)': 'MiG-15bis', 'AJS-37': 'AJS37', 'AJS37': 'AJS37'}
    got = resolve_many(list(cas))
    assert dict(zip(cas, got)) == cas
    # les trois conflits de D1, par le nom affiché
    got = resolve_many(list(CONFLITS))
    assert dict(zip(CONFLITS, got)) == CONFLITS


@needs_node
def test_t2_noms_de_la_suite_surnoms_et_mirage_seul():
    fa, m2 = 'FA-18C_hornet', 'M-2000C'
    cas = {'F/A-18C': fa, 'F/A-18C Hornet': fa, 'Mirage 2000C': m2, 'M-2000C': m2,
           'mirage': None, 'Mirage': None, '  MIRAGE  ': None,
           'hind': 'Mi-24P', 'hornet': fa, 'warthog': 'A-10C_2'}
    got = resolve_many(list(cas))
    assert dict(zip(cas, got)) == cas


NORM_CAS = ['F/A-18C', 'FA-18C_hornet', 'a--b__c', '  Mi   24 -- P  ', 'F-5E-3_FC', 'MiG-15bis (FC)', 'AV-8B N/A', 'Su-25', '_x_', 'M-2000C', '', 'ÉCOLE-Aé']


@needs_node
def test_t3_normalisation_python_et_js_identiques():
    sys.path.insert(0, str(ROOT))
    src = (ROOT / 'build_briefing_generator.py').read_text(encoding='utf-8')
    a = src.index('def normalize_acft')
    b = src.index('\n\n\n', a)
    ns = {'re': __import__('re')}
    exec(src[a:b], ns)  # noqa: S102 — la fonction du build, telle quelle
    py = [ns['normalize_acft'](n) for n in NORM_CAS]
    js = run('(%s).map(n => _normalizeAcft(n))' % json.dumps(NORM_CAS))
    assert py == js
    assert ns['normalize_acft']('F/A-18C') == 'fa 18c' and ns['normalize_acft']('FA-18C_hornet') == 'fa 18c hornet'


@needs_node
def test_t4_getRadiosForAircraft_ne_leve_pour_aucun_nom():
    noms = [NAMES[t] for t in ALL_IDS] + list(ALL_IDS)
    assert len(noms) == 150
    got = run('(%s).map(n => { const r = getRadiosForAircraft(n); return r === null || Array.isArray(r); })' % json.dumps(noms))
    assert all(got)


@needs_node
def test_t5_aucun_alias_ne_mene_a_un_wwii():
    alias = run('AIRCRAFT_RADIO_ALIAS')
    assert len(alias) > 106
    assert not [k for k, v in alias.items() if v in WWII]
