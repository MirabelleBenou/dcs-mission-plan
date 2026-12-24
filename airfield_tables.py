"""The airfield tables that more than one build reads, each verified when read: the game facts (airfield_facts.json) and today's ICAO codes
(airfield_icao.json). Used by build_datacard_generator.py and build_hq.py."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS_PATH = os.path.join(HERE, 'airfield_facts.json')
ICAO_PATH = os.path.join(HERE, 'airfield_icao.json')


def airfield_facts():
    """Les faits du jeu sur les aérodromes (airfield_facts.json, format dcs-airfield-facts-v1) : { théâtre: [ [nom, lat, lon, pistes, radios], … ] }, vérifiés."""
    if not os.path.isfile(FACTS_PATH):
        raise SystemExit(f"[ERREUR] Entrée manquante : {FACTS_PATH} (airfield_facts.json attendu à la racine du dépôt)")
    with open(FACTS_PATH, encoding='utf-8') as f:
        d = json.load(f)
    if not isinstance(d, dict) or d.get('format') != 'dcs-airfield-facts-v1' or not isinstance(d.get('theatres'), dict):
        raise SystemExit("[ERREUR] airfield_facts.json : le format doit être « dcs-airfield-facts-v1 » avec une table « theatres »")

    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    for th, rows in d['theatres'].items():
        if not isinstance(rows, list):
            raise SystemExit(f"[ERREUR] airfield_facts.json : la liste de {th} est illisible")
        for a in rows:
            ok = (isinstance(a, list) and len(a) == 5 and isinstance(a[0], str) and a[0] != '' and num(a[1]) and num(a[2])
                  and isinstance(a[3], list) and all(isinstance(x, str) and x != '' for x in a[3])
                  and (a[4] is None or (isinstance(a[4], list) and len(a[4]) == 4 and all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in a[4]))))
            if not ok:
                raise SystemExit(f"[ERREUR] airfield_facts.json : entrée illisible dans {th} : {a!r}")
    return d['theatres']


def airfield_icao(facts):
    """Les codes OACI d'aujourd'hui des aérodromes (airfield_icao.json, format dcs-airfield-icao-v1) : { théâtre: { nom: OACI } }, vérifiés contre les faits du jeu (facts = airfield_facts()) :
    chaque théâtre et chaque nom sont dans airfield_facts.json, chaque code est de quatre caractères A-Z ou 0-9."""
    if not os.path.isfile(ICAO_PATH):
        raise SystemExit(f"[ERREUR] Entrée manquante : {ICAO_PATH} (airfield_icao.json attendu à la racine du dépôt)")
    with open(ICAO_PATH, encoding='utf-8') as f:
        d = json.load(f)
    if not isinstance(d, dict) or d.get('format') != 'dcs-airfield-icao-v1' or not isinstance(d.get('theatres'), dict):
        raise SystemExit("[ERREUR] airfield_icao.json : le format doit être « dcs-airfield-icao-v1 » avec une table « theatres »")
    for th, codes in d['theatres'].items():
        if th not in facts:
            raise SystemExit(f"[ERREUR] airfield_icao.json : le théâtre « {th} » n'est pas dans airfield_facts.json")
        if not isinstance(codes, dict):
            raise SystemExit(f"[ERREUR] airfield_icao.json : la table de {th} est illisible")
        names = {a[0] for a in facts[th]}
        for name, code in codes.items():
            if name not in names:
                raise SystemExit(f"[ERREUR] airfield_icao.json : {th} : « {name} » n'est pas un aérodrome de ce théâtre dans airfield_facts.json")
            if not isinstance(code, str) or not re.fullmatch(r'[A-Z0-9]{4}', code):
                raise SystemExit(f"[ERREUR] airfield_icao.json : {th} : « {name} » : le code {code!r} n'est pas de quatre caractères A-Z ou 0-9")
    return d['theatres']
