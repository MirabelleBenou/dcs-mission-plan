#!/usr/bin/env python3
"""Bloc « BANDES ET POSTES NON PRÉ-RÉGLÉS DES RADIOS » — une seule source pour le Flight Configurator, le Datacard Generator, HQ, le Route Planner et le Briefing Generator.

Rend le texte JavaScript du bloc :
  RADIO_BANDS — la bande de chaque poste, par type et par numéro de poste, en MHz, [bas, haut] bornes comprises, sans contrôle de pas.
                Règle de Mission Tools : les bornes du jeu telles quelles.
  RADIO_FREE  — les postes que la mission ne pré-règle pas, par type : numéro de poste → nombre de fréquences. Ces postes n'ont pas de numéro de canal.
  RADIO_FREE_NAMES — le nom des postes non pré-réglés (le HF des Mi-24P et Mi-8MT), par type et numéro de poste : radio_block.py ne les porte pas.
  et les fonctions radioBand, radioInBand, radioFreeCount et radioPostLabel (le nom d'un poste : radioPosteName de radio_block.py, sinon RADIO_FREE_NAMES).
Les noms des postes pré-réglés sont ceux de radio_block.py, dont radioPostLabel dépend ; les postes pré-réglés et leurs canaux (RADIO_CHANNELS) sont dans import_block.py.
Aucune dépendance au reste de la page (ni t(), ni DOM). Les builds insèrent ce texte tel quel : le bloc est identique à l'octet dans chaque dist/ qui l'emploie.

Usage (par les builds) : from radio_bands_block import build_block ; texte = build_block()
"""

BLOCK_BEGIN = '/* ===== BANDES ET POSTES NON PRÉ-RÉGLÉS DES RADIOS ===== */'
BLOCK_END = '/* ===== FIN DES BANDES ET DES POSTES NON PRÉ-RÉGLÉS ===== */'

_JS = r"""
// La bande de chaque poste, en MHz, [bas, haut] bornes comprises, sans contrôle de pas (clé = unit.type). Source : la table RADIO_BANDES du Comm Plan Editor de Mission Tools (dcs-mission-tools 4f8e74e), recopiée valeur pour valeur : les bornes du jeu telles quelles.
//   Seule exception : le poste 3 des Mi-24P et Mi-8MT, le Jadro (HF), 2 à 17,999, que la table de Mission Tools ne porte pas (guide du Mi-24P, p. 423 ; guide du Mi-8MTV2, p. 169).
const RADIO_BANDS = {
  'A-10C': { 1: [[116, 151.975]], 2: [[225, 399.975]], 3: [[30, 87.995]] },
  'A-10C_2': { 1: [[30, 87.975], [108, 135.995], [136, 155.995], [156, 173.975], [225, 399.975]], 2: [[225, 399.975]], 3: [[30, 87.995]] },
  'AH-64D_BLK_II': { 1: [[108, 151.975]], 2: [[225, 399.975]], 3: [[30, 87.975]], 4: [[30, 87.975]] },
  'AJS37': { 1: [[103, 400]] },
  'AV8BNA': { 1: [[30, 400]], 2: [[30, 400]], 3: [[30, 400]] },
  'C-101CC': { 1: [[118, 399.975]] },
  'C-101EB': { 1: [[225, 399.975]] },
  'C-130J-30': { 1: [[225, 399.975]], 2: [[30, 200.975]] },
  'CH-47Fbl1': { 1: [[30, 87.975], [108, 115.975], [116, 151.975]], 2: [[225, 399.975]], 3: [[30, 87.975]] },
  'Christen Eagle II': { 1: [[118, 140], [220, 390]] },
  'F-100D': { 1: [[225, 399.9]] },
  'F-14A-135-GR': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 173.975], [225, 399.975]] },
  'F-14A-135-GR-Early': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 173.975], [225, 399.975]] },
  'F-14A-95-GR': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 173.975], [225, 399.975]] },
  'F-14B': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 173.975], [225, 399.975]] },
  'F-14BU': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 173.975], [225, 399.975]] },
  'F-15ESE': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 117.975], [118, 173.975], [225, 399.975]] },
  'F-16C_50': { 1: [[225, 399.975]], 2: [[30, 87.975], [116, 155.975]] },
  'F-4E-45MC': { 1: [[225, 399.95]], 2: [[265, 284.9]] },
  'F-5E-3': { 1: [[225, 399.999]] },
  'F-86F Sabre': { 1: [[225, 399.9]] },
  'F-86F_FC': { 1: [[225, 399.9]] },
  'FA-18C_hornet': { 1: [[30, 87.995], [118, 135.995], [136, 155.995], [156, 173.995], [225, 399.975]], 2: [[30, 87.995], [118, 135.995], [136, 155.995], [156, 173.995], [225, 399.975]] },
  'Hawk': { 1: [[225, 399.9]] },
  'Ka-50': { 1: [[20, 59.9]], 2: [[0.15, 1.75]] },
  'Ka-50_3': { 1: [[20, 59.9]], 2: [[0.15, 1.75]] },
  'L-39C': { 1: [[118, 140], [220, 390]] },
  'L-39ZA': { 1: [[118, 140], [220, 390]] },
  'M-2000C': { 1: [[225, 400]], 2: [[118, 140], [225, 400]] },
  'MB-339A': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 117.975], [118, 136.9917], [137, 155.975], [156, 173.975], [225, 399.975]] },
  'MB-339APAN': { 1: [[225, 399.975]], 2: [[30, 87.975], [108, 117.975], [118, 136.9917], [137, 155.975], [156, 173.975], [225, 399.975]] },
  'Mi-24P': { 1: [[100, 399.9]], 2: [[20, 59.9]], 3: [[2, 17.999]] },
  'Mi-8MT': { 1: [[100, 399.9]], 2: [[20, 59.9]], 3: [[2, 17.999]] },
  'MiG-19P': { 1: [[100, 150]] },
  'MiG-21Bis': { 1: [[118, 140], [220, 390]] },
  'MiG-29 Fulcrum': { 1: [[100, 149.975], [220, 399.975]], 2: [[0.15, 1.2995]] },
  'Mirage-F1BE': { 1: [[118, 399.975]], 2: [[225, 399.975]] },
  'Mirage-F1CE': { 1: [[118, 399.975]], 2: [[225, 399.975]] },
  'Mirage-F1EE': { 1: [[118, 399.975]], 2: [[225, 399.975]] },
  'OH58D': { 1: [[225, 399.975]], 2: [[116, 151.975]], 3: [[30, 87.975]], 4: [[30, 87.975]] },
  'SA342L': { 1: [[30, 87.975]] },
  'SA342M': { 1: [[30, 87.975]] },
  'SA342Minigun': { 1: [[30, 87.975]] },
  'SA342Mistral': { 1: [[30, 87.975]] },
  'UH-1H': { 1: [[225, 399.975]] },
  'Yak-52': { 1: [[0.1, 1.795]] }
};

// Les postes que la mission ne pré-règle pas, par type : numéro de poste → nombre de fréquences. Leurs fréquences vivent dans la fiche comme les canaux d'un poste pré-réglé
// (radios[poste][1 à n]) mais sans numéro de canal, et HQ ne les écrit jamais dans la mission.
const RADIO_FREE = { 'Mi-24P': { 3: 5 }, 'Mi-8MT': { 3: 5 } };
// Le nom des postes non pré-réglés, par type et numéro de poste : la table commune des postes (radio_block.py) ne les porte pas.
const RADIO_FREE_NAMES = { 'Mi-24P': { 3: 'Jadro-1I (HF)' }, 'Mi-8MT': { 3: 'Jadro-1A (HF)' } };
// Le nom d'un poste : celui de la table commune, sinon celui des postes non pré-réglés, sinon ''.
function radioPostLabel(type, r) {
  const n = radioPosteName(type, r);
  if (n) return n;
  return Object.prototype.hasOwnProperty.call(RADIO_FREE_NAMES, type) && Object.prototype.hasOwnProperty.call(RADIO_FREE_NAMES[type], r) ? RADIO_FREE_NAMES[type][r] : '';
}

// La bande d'un poste : [[bas, haut], …] ; [] si le type ou le poste n'est pas connu (bande non contrôlée : radioInBand l'accepte toute).
function radioBand(type, r) {
  return Object.prototype.hasOwnProperty.call(RADIO_BANDS, type) && Object.prototype.hasOwnProperty.call(RADIO_BANDS[type], r) ? RADIO_BANDS[type][r] : [];
}
// Dans la bande = dans l'un de ses intervalles, bornes comprises. Une bande inconnue ([] : un type ou un poste sans bande) ne refuse rien : la fréquence est libre, la bande n'est pas contrôlée.
function radioInBand(band, v) { return band.length === 0 || band.some(b => v >= b[0] - 1e-9 && v <= b[1] + 1e-9); }
// Le nombre de fréquences d'un poste que la mission ne pré-règle pas ; 0 pour tout autre poste (pré-réglé, ou inconnu).
function radioFreeCount(type, r) {
  return Object.prototype.hasOwnProperty.call(RADIO_FREE, type) && Object.prototype.hasOwnProperty.call(RADIO_FREE[type], r) ? RADIO_FREE[type][r] : 0;
}
"""


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, avec un saut de ligne final."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    txt = build_block()
    print(f"[OK] bloc des bandes et des postes non pré-réglés : {len(txt)} caractères")
