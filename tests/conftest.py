"""Commun à tous les tests du dossier : chaque test ferme les contextes de navigateur qu'il a ouverts.
Un shell construit pèse plusieurs dizaines de Mo de tas JavaScript et un processus de rendu par page : des contextes jamais fermés s'empilent dans le navigateur du fichier
(module, un Chromium par fichier) et, vers le quarantième, le rendu d'une page meurt (« Target crashed »)."""
import json
import os
import re
from pathlib import Path

import pytest

DOSSIER = Path(__file__).resolve().parent


@pytest.fixture(autouse=True)
def _ferme_les_contextes(request):
    yield
    br = request.node.funcargs.get('browser') if hasattr(request.node, 'funcargs') else None
    if br is None:        # pas de navigateur dans ce test, ou il ne s'est pas lancé : rien à fermer
        return
    for ctx in list(br.contexts):
        try:
            ctx.close()
        except Exception:        # déjà fermé par le test, ou navigateur parti : rien à faire
            pass


def pytest_sessionfinish(session, exitstatus):
    """MP_SANS_SAUT=1 : un test sauté, quelle qu'en soit la raison, fait échouer la session (une action mal réglée ne doit pas être verte avec des tests sautés)."""
    if os.environ.get('MP_SANS_SAUT') != '1':
        return
    tr = session.config.pluginmanager.get_plugin('terminalreporter')
    sautes = tr.stats.get('skipped', []) if tr is not None else []
    if sautes:
        tr.write_line('MP_SANS_SAUT=1 : %d test(s) sauté(s), la session échoue.' % len(sautes), red=True)
        session.exitstatus = 1


def _lire_part():
    """MP_PART=<k>/<n> : (k, n), ou None si la variable n'est pas posée. Une valeur mal formée fait échouer la session, jamais une collecte vide en silence."""
    val = os.environ.get('MP_PART')
    if val is None:
        return None
    m = re.fullmatch(r'(\d+)/(\d+)', val.strip())
    if not m or not 1 <= int(m.group(1)) <= int(m.group(2)):
        raise pytest.UsageError("MP_PART=%r : attendu <k>/<n> avec 1 <= k <= n (par exemple 2/3)." % val)
    return int(m.group(1)), int(m.group(2))


_PARTS = {}


def _repartition(n):
    """Les fichiers tests/test_*.py répartis en n parts, de façon déterministe : par durée décroissante (durees_suite.json) puis par nom ; chacun va à la part la moins chargée (la plus basse à égalité).
    Un fichier absent de durees_suite.json compte pour la médiane des durées. Rend {nom du fichier: numéro de part (de 1 à n)}."""
    if n not in _PARTS:
        try:
            durees = json.loads((DOSSIER / 'durees_suite.json').read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise pytest.UsageError("MP_PART : tests/durees_suite.json illisible (%s)." % e)
        valeurs = sorted(durees.values())
        mediane = (valeurs[(len(valeurs) - 1) // 2] + valeurs[len(valeurs) // 2]) / 2 if valeurs else 0
        noms = sorted(p.name for p in DOSSIER.glob('test_*.py'))
        poids = {nom: durees.get(nom, mediane) for nom in noms}
        charges = [0] * n
        part = {}
        for nom in sorted(noms, key=lambda x: (-poids[x], x)):
            i = min(range(n), key=lambda j: (charges[j], j))
            charges[i] += poids[nom]
            part[nom] = i + 1
        _PARTS[n] = part
    return _PARTS[n]


def pytest_configure(config):
    """Une valeur de MP_PART mal formée échoue dès le départ de la session."""
    _lire_part()


def pytest_ignore_collect(collection_path, config):
    """MP_PART=<k>/<n> : un fichier tests/test_*.py n'est collecté que s'il tombe dans la part k. Sans la variable, tout est collecté."""
    cp = _lire_part()
    if cp is None:
        return None
    k, n = cp
    if collection_path.parent == DOSSIER and collection_path.name.startswith('test_') and collection_path.suffix == '.py':
        return _repartition(n).get(collection_path.name) != k
    return None
