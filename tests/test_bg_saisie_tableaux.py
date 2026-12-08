"""Saisir sur les pages du Briefing Generator, 2e temps : les lignes des tableaux de l'aperçu (cibles, terrains, plan radio, équipage, canaux des annexes radio, titres et légendes d'images, vols et photos du brief rapide).
Une valeur = un repère ; un clic sur une valeur d'un tableau l'ouvre sur place (la valeur de l'état, jamais le texte de la page), Entrée / Ctrl+Entrée valide, Échap annule, Tab parcourt la ligne et s'arrête à sa fin (jamais d'une ligne ni d'un groupe de
l'équipage à l'autre), la ligne est retenue par son objet (retirée : rien ne s'écrit ; déplacée : l'écriture suit l'objet), le numéro d'un canal libre s'écrit en nombre, un canal lié et une modulation restent à l'éditeur, l'éditeur suit
(le champ de même valeur, entouré), l'aperçu sans repères est celui d'un rendu sans repères, les exports (PNG, kneeboard) ont les mêmes octets, et au téléphone rien ne s'écrit sur place.
Brief complet et brief rapide, à 1 280 × 800 et sur toute la fenêtre à 1 920 × 1 080. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM et les fichiers, jamais par une capture ;
des règles, pas des faits du lot."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre  # noqa: E402
from test_bg_saisie import (FMTS, GET, HAS_PW, OVERLAY, PREVIEW, STATE, VIEW_IDS, VIEWS, browser, case_sel, close_contexts, open_bg, open_case, open_section, set_state, settle)  # noqa: E402,F401
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# L'exemple « mc » complété : tout ce que les tableaux impriment, dont des lignes sautées au rendu (une cible vide, un pilote vide, un item hors de l'aperçu, une image sans donnée), un terrain sans piste ni code, une FARP, un canal libre,
# un canal libre sans libellé, un canal relié à un item absent, un titre d'image vide, une photo sans titre, une photo sans image
FIXTURE = """() => {
  const PNG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
  state.mission.targets = [{ num: 'T1', nature: 'SAM', position: 'N35 E032', remark: 'r1' }, { num: '', nature: '', position: '', remark: '' }, { num: 'T3', nature: 'APC', position: 'N36', remark: '' }];
  state.mission.farp = [{ icao: 'LCRA', name: 'Akrotiri', isFarp: false, rwy: '10', atc: true }, { icao: '', name: 'FARP Nord', isFarp: true, rwy: '270', atc: false }, { icao: 'LCPH', name: 'Paphos', isFarp: false, rwy: '', atc: false }];
  state.radioPlan.items.forEach((it, i) => { it.radio = i % 2 ? 'R-863' : ''; it.channel = i % 2 ? String(i) : (i === 2 ? 'PRESET A' : ''); });
  const ap = state.radioPlan.aircraftPlans[0];
  ap.radios[0].channels.push({ channel: 9, mode: 'custom', label: 'LIBRE', frequency: '123.45', modulation: 'FM' }, { channel: 10, mode: 'custom', label: '', frequency: '124.00', modulation: 'AM' }, { channel: 11, mode: 'item', itemId: 'ghost' });
  state.phases[0].images = [{ title: 'Img A', data: PNG, caption: 'Légende A' }, { title: '', data: PNG, caption: '' }, { title: 'Img C', data: PNG, caption: 'Légende C' }];
  state.charts = [{ name: 'CHART A', img: PNG }, { name: '', img: PNG }];
  state.annexes = [{ title: 'Annexe A', img: PNG, caption: 'Commentaire A' }, { title: '', img: PNG, caption: '' }];
  state.photos = [{ title: 'Photo A', img: PNG, caption: 'Légende photo A' }, { title: '', img: PNG, caption: '' }, { title: 'Photo C', img: '', caption: 'Légende photo C' }];
  state.phases.forEach((p, i) => { p.departure = 'DEP ' + i; });
  { const p0 = state.phases[0], p1 = state.phases[1]; p0.squadron = '__guest__'; p0.guestSquadron = { name: 'WOLF', subgroup: '', aircraft: 'Mi-24P' }; p0.aircraft = 'Mi-24P'; p0.subgroup = 'SG1';
    p1.squadron = '__guest__'; p1.guestSquadron = { name: 'FOX', subgroup: '', aircraft: 'Mi-8MT' }; p1.aircraft = 'Mi-8MT'; p1.subgroup = 'SG2'; }
  state.roster = { groups: getMissionGroups().map(g => ({ missionKey: g.key, pilots: [{ name: 'Pilote ' + g.id + ' 1', callsign: 'c1' }, { name: '', callsign: '' }, { name: 'Pilote 2', callsign: 'c2' }] })) };
}"""

# (le chemin, sa nature) : les valeurs sur place de chaque format, sur l'exemple complété
TARGET = [('mission.targets.0.%s' % k, 't') for k in ('num', 'nature', 'position', 'remark')] + [('mission.targets.2.num', 't')]            # la ligne 1 (vide) est sautée au rendu : la cible 2 s'écrit à son rang réel
AIRFIELD = [('mission.farp.0.icao', 't'), ('mission.farp.0.name', 't'), ('mission.farp.0.rwy', 't'), ('mission.farp.1.name', 't'), ('mission.farp.1.rwy', 't'), ('mission.farp.2.name', 't')]
VALUES = {
    'full': TARGET + AIRFIELD + [
        ('radioPlan.items.1.label', 't'), ('radioPlan.items.1.frequency', 't'),
        ('roster.groups.0.pilots.0.name', 't'), ('roster.groups.0.pilots.0.callsign', 't'), ('roster.groups.1.pilots.0.name', 't'), ('roster.groups.1.pilots.2.name', 't'),             # le pilote 1 (vide) est sauté : le pilote 2 s'écrit à son rang réel
        ('radioPlan.aircraftPlans.0.radios.0.channels.4.frequency', 't'), ('radioPlan.aircraftPlans.0.radios.0.channels.4.label', 't'), ('radioPlan.aircraftPlans.0.radios.0.channels.5.frequency', 't'),
        ('phases.0.images.0.title', 't'), ('phases.0.images.0.caption', 'm'), ('phases.0.images.2.title', 't'), ('phases.0.images.2.caption', 'm'),
        ('charts.0.name', 't'), ('charts.1.name', 't'), ('annexes.0.title', 't'), ('annexes.0.caption', 'm'), ('annexes.1.title', 't'),
    ],
    'simple': TARGET + AIRFIELD + [
        ('radioPlan.items.1.label', 't'), ('radioPlan.items.1.radio', 't'), ('radioPlan.items.1.channel', 't'), ('radioPlan.items.1.frequency', 't'), ('radioPlan.items.2.channel', 't'),
        ('phases.0.title', 't'), ('phases.0.departure', 't'), ('phases.2.title', 't'), ('phases.2.departure', 't'),
        ('photos.0.title', 't'), ('photos.0.caption', 'm'), ('photos.2.title', 't'), ('photos.2.caption', 'm'),
        ('charts.0.name', 't'), ('charts.1.name', 't'),                  # les charts du Standard, après les photos : les mêmes pages qu'au brief complet
    ],
}
FIELDS = "(path) => Array.from(document.querySelectorAll('[data-bgf=\"' + path + '\"]'), e => e.value)"
# Les champs de l'éditeur d'une valeur de tableau portent son chemin (data-bgf) : tous (le brief complet et le rapide ont chacun les leurs) montrent la valeur


def fixture(fr):
    set_state(fr, FIXTURE)
    assert fr.evaluate("() => getMissionGroups().length") >= 2, 'l’exemple complété doit avoir au moins deux groupes d’équipage'


def table_is(fr, path, value):
    """L'état porte la valeur et tous les champs de l'éditeur qui la montrent aussi (un nombre dans l'état : son texte dans le champ)"""
    attendre(fr, "(%s)(arg[0]) === arg[1] && (%s)(arg[0]).length > 0 && (%s)(arg[0]).every(v => v === String(arg[1]))" % (GET, FIELDS, FIELDS), '%s = %r (état et éditeur)' % (path, value),
             lu="[(%s)(arg[0]), (%s)(arg[0])]" % (GET, FIELDS), arg=[path, value])


def line_values(fr, path, kind='t'):
    """Les valeurs sur place de la même ligne : même chemin sauf le dernier segment, dans l'ordre de la page"""
    pre = path.rsplit('.', 1)[0]
    return fr.evaluate("(a) => Array.from(document.querySelectorAll('#preview [data-bgk=\"' + a[1] + '\"][data-bgp^=\"' + a[0] + '.\"]'), e => e.dataset.bgp).filter(p => /^[A-Za-z]+$/.test(p.slice(a[0].length + 1)))", [pre, kind])


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# les repères

@pytest.mark.parametrize('fmt', FMTS)
def test_every_value_of_a_table_carries_its_own_mark_at_its_real_index_and_no_prefix_or_separator_is_in_a_mark(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    r = fr.evaluate("""() => {
      const out = { bad: [], seen: {} };
      document.querySelectorAll('#preview [data-bgk]').forEach(e => {
        const p = e.dataset.bgp || '', k = e.dataset.bgk;
        const flight = /^phases\\.\\d+\\.(title|departure)$/.test(p) && !!e.closest('.p-flights');       // le titre d'un vol : sa valeur peut porter « — » elle-même
        if (!(/^(mission\\.(targets|farp)\\.\\d+\\.|radioPlan\\.|roster\\.|phases\\.\\d+\\.images\\.|charts\\.|annexes\\.|photos\\.)/.test(p) || flight) || k === 'ed') return;
        out.seen[p] = k;
        if (!bgeResolve(p)) out.bad.push(['unresolved', p]);
        if (!e.dataset.bgz || !document.querySelector('#editor > details.ed-section[data-section="' + e.dataset.bgz + '"]')) out.bad.push(['sec', p, e.dataset.bgz]);
        const txt = e.textContent.trim();
        if (/^(RWY |CH |CAP |PHOTO |ANNEXE )/.test(txt) || (!flight && / — | · |░/.test(txt))) out.bad.push(['prefix or separator in a mark', p, txt]);       // un préfixe ou un séparateur n'est jamais dans un repère
        if (e.tagName === 'SPAN' && !e.className && (e.getAttribute('style') || e.attributes.length > 3)) out.bad.push(['span', p]);       // un <span> de repère n'a ni classe ni style
      });
      return out; }""")
    assert r['bad'] == [], r['bad']
    for path, kind in VALUES[fmt]:
        assert r['seen'].get(path) == kind, (path, kind, 'pas de case t/m à ce chemin')                    # chaque valeur sur place est une case, de la bonne nature, au rang réel
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_value_the_page_does_not_print_when_empty_has_no_mark_and_a_placeholder_is_inside_the_mark_of_its_value(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    def marks(path):
        return fr.locator(case_sel(path)).count()
    assert marks('mission.farp.2.rwy') == 0 and marks('mission.farp.1.icao') == 0                          # une piste vide, l'OACI d'une FARP : rien d'imprimé, pas de case
    assert marks('mission.targets.1.num') == 0                                                             # la ligne vide d'un tableau est sautée
    if fmt == 'full':
        assert marks('phases.0.images.1.title') == 0 and marks('phases.0.images.1.caption') == 0 and marks('annexes.1.caption') == 0
        assert marks('radioPlan.aircraftPlans.0.radios.0.channels.5.label') == 0                           # un canal libre sans libellé : cellule vide, pas de case
        assert marks('roster.groups.0.pilots.1.name') == 0
    else:
        assert marks('photos.1.title') == 0 and marks('photos.1.caption') == 0
    # un texte de remplacement est dans le repère de sa valeur vide : « — » (cible, fréquence), le nom de chart, le titre d'annexe
    set_state(fr, "() => { state.mission.targets[0].remark = ''; state.mission.farp[0].name = ''; state.radioPlan.items[2].frequency = ''; state.radioPlan.items[1].label = ''; if (state.charts[0]) state.charts[0].name = ''; if (state.annexes[0]) state.annexes[0].title = ''; }")
    paths = ['mission.targets.0.remark', 'mission.farp.0.name', 'radioPlan.items.2.frequency', 'radioPlan.items.1.label']
    if fmt == 'full':
        paths += ['charts.0.name', 'annexes.0.title']
    for k, path in enumerate(paths):
        sel = case_sel(path, 't')
        assert fr.locator(sel).count() >= 1, path
        assert fr.evaluate("(s) => Array.from(document.querySelectorAll(s)).every(e => e.textContent.trim() !== '')", sel), path               # la page imprime un tiret ou son texte de remplacement
        open_case(fr, sel)
        assert fr.evaluate("() => BGE.ed.input.value") == '', path                                          # le champ montre la valeur de l'état : vide, jamais le tiret
        pg.keyboard.type('Rempli %d' % k)
        pg.keyboard.press('Enter')
        settle(fr)
        table_is(fr, path, 'Rempli %d' % k)
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_the_choices_the_linked_channels_and_the_computed_values_stay_in_the_editor(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    kinds = fr.evaluate("""() => { const o = {}; document.querySelectorAll('#preview [data-bgk]').forEach(e => { o[e.dataset.bgp] = (o[e.dataset.bgp] || new Set()).add(e.dataset.bgk); }); return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Array.from(v)])); }""")
    assert kinds['radioPlan.items.1.modulation'] == ['ed'] and kinds['mission.farp.0.atc'] == ['ed'] and kinds['mission.farp.0'] == ['ed']             # une modulation, l'ATC, la nature FARP (la ligne) : l'éditeur
    if fmt == 'full':
        base = 'radioPlan.aircraftPlans.0.radios.0.channels.'
        assert kinds[base + '0.channel'] == ['ed'] and kinds[base + '6.channel'] == ['ed'] and kinds[base + '6.itemId'] == ['ed']                          # un canal relié, un canal sans item : tout à l'éditeur
        assert 'radioPlan.items.0.label' in kinds and 'ed' in kinds['radioPlan.items.0.label'] and 'ed' in kinds['radioPlan.items.0.frequency']        # les valeurs de l'item vues par le canal relié
        assert kinds[base + '4.modulation'] == ['ed'] and kinds['radioPlan.aircraftPlans.0.radios.0.name'] == ['ed']                                   # la modulation d'un canal libre, le poste radio : des choix
        assert kinds['roster.groups.0'] == ['ed']                                                                                                         # la tête de groupe (calculée)
    # un clic sur l'une d'elles ouvre l'éditeur, sur sa section, sans rien écrire
    before = fr.evaluate(STATE)
    cases = [('radioPlan.items.1.modulation', 'radio' if fmt == 'full' else 's-coord'), ('mission.farp.0.atc', 'mission' if fmt == 'full' else 's-coord')]
    if fmt == 'full':
        cases += [('radioPlan.aircraftPlans.0.radios.0.channels.0.channel', 'radio'), ('radioPlan.items.0.label', 'radio')]
    for path, sec in cases:
        fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
        loc = fr.locator('#preview [data-bgk="ed"][data-bgp="%s"]' % path).first
        loc.scroll_into_view_if_needed()
        loc.click()
        attendre(fr, "!BGE.ed && document.querySelector('#editor > details.ed-section[data-section=\"%s\"]').open" % sec, 'la section %s ouverte, aucune saisie sur place' % sec)
        attendre(fr, "!!document.querySelector('#editor .bge-flash')", 'le champ de même chemin, ou sa section, entouré')
        assert fr.evaluate("() => document.querySelectorAll('.bge-ed').length") == 0
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# la saisie

@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_every_table_value_is_typed_in_place_and_reaches_the_state_and_the_editor_field_which_the_editor_outlines(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    fixture(fr)
    for k, (path, kind) in enumerate(VALUES[fmt]):
        sel = case_sel(path, kind)
        assert fr.locator(sel).count() >= 1, 'pas de case %s (%s)' % (path, fmt)
        before = fr.evaluate(STATE)
        open_case(fr, sel)
        info = fr.evaluate("""() => { const e = BGE.ed, a = e.a, ia = getComputedStyle(e.input), ca = getComputedStyle(a), pg = a.closest('.page'), s = pg.getBoundingClientRect().width / pg.offsetWidth;
          return { tag: e.input.tagName, kind: e.kind, inWrap: e.box.parentElement.id === 'preview-wrap', inPreview: document.querySelectorAll('#preview .bge-ed, #preview .bge-box, #preview .bge-tip, #preview .bge-go').length,
                   fs: parseFloat(ia.fontSize), want: parseFloat(ca.fontSize) * s, tip: e.tip.textContent, value: e.input.value, cell: e.cell.length, sec: e.sec, tt: ia.textTransform }; }""")
        assert info['tag'] == ('TEXTAREA' if kind == 'm' else 'INPUT') and info['kind'] == kind, (path, info)
        assert info['inWrap'] and info['inPreview'] == 0, (path, info)                                      # le champ est posé hors des .page
        assert abs(info['fs'] - info['want']) < 0.6 and info['tt'] == 'none', (path, info)                  # la taille de la case × l'échelle de la page ; jamais en capitales : le champ montre la valeur de l'état
        line = line_values(fr, path, 't')
        want_tip = 'Entrée : valider · Tab : case suivante · Échap : annuler' if kind == 't' and len(line) > 1 else {'t': 'Entrée : valider · Échap : annuler', 'm': 'Ctrl+Entrée : valider · Échap : annuler'}[kind]
        assert info['tip'] == want_tip and info['cell'] == (len(line) if kind == 't' and len(line) > 1 else 0), (path, info, line)                  # tipc dès que la ligne a plus d'une valeur sur place
        assert info['value'] == fr.evaluate(GET, path), (path, info)
        value = 'Saisie %d é' % k
        pg.keyboard.press('Control+A')
        pg.keyboard.type(value)
        pg.keyboard.press('Control+Enter' if kind == 'm' else 'Enter')
        attendre(fr, "!BGE.ed && !!document.querySelector('#editor .bge-flash')", 'la saisie validée, l’éditeur sur sa section, le champ de même valeur entouré', lu="[!!BGE.ed, document.querySelectorAll('#editor .bge-flash').length]")
        assert fr.evaluate("(a) => document.querySelector('#editor > details.ed-section[data-section=\"' + a[0] + '\"]').open", [info['sec']])
        flashed = fr.evaluate("(a) => { const d = document.querySelector('#editor > details.ed-section[data-section=\"' + a[0] + '\"]'); const f = d.querySelector('[data-bgf=\"' + a[1] + '\"]'); return !f || f.classList.contains('bge-flash') || (f.previousElementSibling && f.previousElementSibling.classList.contains('bge-flash')) || !!f.closest('.bge-flash'); }", [info['sec'], path])
        assert flashed, (path, 'le champ de même valeur n’est pas entouré')
        settle(fr)
        table_is(fr, path, value)
        m = re.match(r'phases\.(\d+)\.', path)
        if m:
            assert fr.evaluate("() => currentPhaseIdx") == int(m.group(1)), path                               # une case d'une mission : l'éditeur passe à cette mission
        assert fr.evaluate(STATE) != before, path
        assert fr.evaluate("() => !!JSON.parse(localStorage.getItem('briefing_state_v2'))") is True
        if full:
            assert fr.evaluate("() => BG_FULL") is True                                                      # une saisie sur place ne quitte pas le plein écran
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_escape_changes_nothing_and_a_table_value_left_as_it_was_writes_nothing(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    before = fr.evaluate(STATE)
    paths = [('mission.targets.0.nature', 't'), ('mission.farp.0.name', 't')] + ([('phases.0.images.0.caption', 'm'), ('roster.groups.0.pilots.0.name', 't')] if fmt == 'full' else [('photos.0.caption', 'm'), ('phases.1.title', 't')])
    for path, kind in paths:
        open_case(fr, case_sel(path, kind))
        pg.keyboard.press('Control+A')
        pg.keyboard.type('à jeter')
        pg.keyboard.press('Escape')
        settle(fr)
        assert fr.evaluate(STATE) == before, path
        open_case(fr, case_sel(path, kind))                                                                  # rien tapé : la valeur est celle d'origine
        pg.keyboard.press('Control+Enter' if kind == 'm' else 'Enter')
        settle(fr)
        assert fr.evaluate(STATE) == before, path
    assert fr.evaluate("() => previewTimer") is None
    assert pg.errs == []


LINES = {
    'full': [('mission.targets.0', ['num', 'nature', 'position', 'remark']), ('mission.farp.0', ['icao', 'name', 'rwy']), ('mission.farp.1', ['name', 'rwy']), ('radioPlan.items.1', ['label', 'frequency']),
             ('roster.groups.0.pilots.0', ['name', 'callsign']), ('roster.groups.1.pilots.0', ['name', 'callsign']), ('radioPlan.aircraftPlans.0.radios.0.channels.4', ['channel', 'frequency', 'label'])],
    'simple': [('mission.targets.0', ['num', 'nature', 'position', 'remark']), ('mission.farp.0', ['icao', 'name', 'rwy']), ('radioPlan.items.1', ['label', 'radio', 'channel', 'frequency']), ('phases.1', ['title', 'departure'])],
}


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_tab_goes_along_the_line_stops_at_its_end_and_never_crosses_to_another_line_or_group(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    fixture(fr)
    for pre, keys in LINES[fmt]:
        paths = ['%s.%s' % (pre, k) for k in keys]
        numeric = [bool(re.search(r'channels\.\d+\.channel$', p)) for p in paths]                                 # le numéro d'un canal libre : un nombre
        typed = [str(20 + j) if numeric[j] else 'Tab %s %d' % (keys[j], j) for j in range(len(paths))]
        assert line_values(fr, paths[0], 't') == paths, (pre, line_values(fr, paths[0], 't'))                   # la case composée : les valeurs de la ligne, dans l'ordre de la page
        open_case(fr, case_sel(paths[0], 't'))
        assert fr.evaluate("() => BGE.ed.cell.length") == len(paths) and fr.evaluate("() => BGE.ed.tip.textContent") == 'Entrée : valider · Tab : case suivante · Échap : annuler'
        for j, path in enumerate(paths):
            attendre(fr, "!!BGE.ed && BGE.ed.path === arg && !!document.activeElement.closest('.bge-ed')", 'la valeur %s ouverte' % path, arg=path, lu='BGE.ed && BGE.ed.path')
            if j:
                assert fr.evaluate("() => BGE.ed.input.selectionStart === 0 && BGE.ed.input.selectionEnd === BGE.ed.input.value.length")      # Tab sélectionne la valeur
            else:
                pg.keyboard.press('Control+A')                                                                  # un clic pose le curseur en fin de valeur
            pg.keyboard.type(typed[j])
            pg.keyboard.press('Tab')
        settle(fr)                                                                                             # pas de valeur après la dernière : la saisie se ferme, rien d'autre ne s'ouvre
        for j, path in enumerate(paths):
            table_is(fr, path, 20 + j if numeric[j] else typed[j])
    # Maj+Tab revient à la valeur précédente, et ferme avant la première
    pre, keys = LINES[fmt][0]
    open_case(fr, case_sel('%s.%s' % (pre, keys[2]), 't'))
    pg.keyboard.press('Shift+Tab')
    attendre(fr, "!!BGE.ed && BGE.ed.path === arg", 'Maj+Tab : la valeur précédente', arg='%s.%s' % (pre, keys[1]))
    pg.keyboard.press('Shift+Tab')
    attendre(fr, "!!BGE.ed && BGE.ed.path === arg", 'Maj+Tab : la première', arg='%s.%s' % (pre, keys[0]))
    pg.keyboard.press('Shift+Tab')
    settle(fr)
    assert fr.evaluate("() => !BGE.ed")
    assert pg.errs == []


def test_tab_in_the_roster_never_goes_to_the_other_group_of_the_same_table_row(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    fixture(fr)
    left, right = 'roster.groups.0.pilots.0.', 'roster.groups.1.pilots.0.'
    same_tr = fr.evaluate("(a) => document.querySelector('#preview [data-bgp=\"' + a[0] + 'callsign\"]').closest('tr') === document.querySelector('#preview [data-bgp=\"' + a[1] + 'name\"]').closest('tr')", [left, right])
    assert same_tr                                                                                             # les deux groupes sont bien dans la même ligne du tableau
    open_case(fr, case_sel(left + 'callsign', 't'))
    assert fr.evaluate("() => BGE.ed.cell.map(e => e.dataset.bgp)") == [left + 'name', left + 'callsign']
    before = fr.evaluate("() => JSON.stringify(state.roster.groups[1])")
    pg.keyboard.press('Tab')                                                                                   # la dernière valeur du groupe de gauche : rien de l'autre groupe ne s'ouvre
    settle(fr)
    assert fr.evaluate("() => !BGE.ed") and fr.evaluate("() => JSON.stringify(state.roster.groups[1])") == before
    open_case(fr, case_sel(right + 'name', 't'))
    pg.keyboard.press('Shift+Tab')                                                                             # la première du groupe de droite : rien du groupe de gauche ne s'ouvre
    settle(fr)
    assert fr.evaluate("() => !BGE.ed")
    assert pg.errs == []


ROWS = {                                                                                                         # (lignes d'un tableau : le tableau de l'état, le rang de la ligne, le chemin d'une de ses valeurs, sa clé)
    'target': ('both', "state.mission.targets", 0, 'mission.targets.0.nature', 'nature'),
    'airfield': ('both', "state.mission.farp", 0, 'mission.farp.0.name', 'name'),
    'item': ('both', "state.radioPlan.items", 1, 'radioPlan.items.1.label', 'label'),
    'pilot': ('full', "state.roster.groups[0].pilots", 0, 'roster.groups.0.pilots.0.name', 'name'),
    'channel': ('full', "state.radioPlan.aircraftPlans[0].radios[0].channels", 4, 'radioPlan.aircraftPlans.0.radios.0.channels.4.label', 'label'),
    'image': ('full', "state.phases[0].images", 0, 'phases.0.images.0.title', 'title'),
    'chart': ('full', "state.charts", 0, 'charts.0.name', 'name'),
    'annex': ('full', "state.annexes", 0, 'annexes.0.title', 'title'),
    'flight': ('simple', "state.phases", 1, 'phases.1.title', 'title'),
    'photo': ('simple', "state.photos", 0, 'photos.0.title', 'title'),
}
ROW_PARAMS = [pytest.param(fmt, name, id='%s-%s' % (fmt, name)) for name, spec in ROWS.items() for fmt in (('full', 'simple') if spec[0] == 'both' else (spec[0],))]


@pytest.mark.parametrize('fmt,name', ROW_PARAMS)
def test_a_line_removed_during_the_typing_writes_nothing_and_a_moved_line_receives_the_value_by_its_object(browser, fmt, name):
    _, arr, rank, path, key = ROWS[name]
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    fr.evaluate("() => { window.__snap = structuredClone(state); }")
    orig = fr.evaluate("() => (%s)[%d]['%s']" % (arr, rank, key))
    # 1. la ligne visée est retirée pendant la saisie : rien ne s'écrit, et la ligne qui prend son rang ne reçoit rien
    open_case(fr, case_sel(path, 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('PERDU')
    fr.evaluate("() => { (%s).splice(%d, 1); }" % (arr, rank))
    pg.keyboard.press('Enter')
    settle(fr)
    assert 'PERDU' not in fr.evaluate(STATE), name
    # 2. la ligne visée change de rang pendant la saisie (une ligne neuve avant elle) : la valeur va à son objet, et la ligne neuve ne reçoit rien
    set_state(fr, "() => { state = structuredClone(window.__snap); }")
    open_case(fr, case_sel(path, 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('SUIVIE')
    fr.evaluate("() => { const a = %s; a.splice(%d, 0, JSON.parse(JSON.stringify(a[%d]))); }" % (arr, rank, rank))                   # une copie de la ligne, insérée à son rang : l'objet visé passe au rang suivant
    pg.keyboard.press('Enter')
    settle(fr)
    rows = fr.evaluate("() => (%s).map(r => r['%s'])" % (arr, key))
    assert rows[rank] == orig and rows[rank + 1] == 'SUIVIE', (name, rows)
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_state_replaced_or_a_value_changed_elsewhere_during_the_typing_writes_nothing_to_a_table_line(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    open_case(fr, case_sel('mission.targets.0.nature', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Perdu')
    fr.evaluate("(f) => { state = structuredClone(DEFAULTS); state.mission.targets = [{ num: 'x', nature: 'y', position: '', remark: '' }]; state.meta.format = f; }", fmt)
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.mission.targets") == [{'num': 'x', 'nature': 'y', 'position': '', 'remark': ''}]
    fr.evaluate("(f) => { state = structuredClone(DEFAULTS); state.meta.format = f; state.mission.targets = [{ num: 'a', nature: 'b', position: 'c', remark: 'd' }]; renderEditorBindings(); renderPreview(); }", fmt)
    attendre(fr, '!previewTimer')
    open_case(fr, case_sel('mission.targets.0.position', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Perdu aussi')
    fr.evaluate("() => { state.mission.targets[0].position = 'changé ailleurs'; }")
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.mission.targets[0].position") == 'changé ailleurs'
    assert fr.evaluate(OVERLAY) == 0
    assert pg.errs == []


def test_the_number_of_a_free_channel_is_written_as_a_number_and_a_text_that_is_not_an_integer_writes_nothing(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    fixture(fr)
    path = 'radioPlan.aircraftPlans.0.radios.0.channels.4.channel'
    assert fr.evaluate(GET, path) == 9 and fr.evaluate("(p) => typeof (%s)(p)" % GET, path) == 'number'
    open_case(fr, case_sel(path, 't'))
    assert fr.evaluate("() => BGE.ed.input.value") == '9' and fr.evaluate("() => BGE.ed.num") is True              # le champ s'ouvre avec le nombre
    pg.keyboard.press('Control+A')
    pg.keyboard.type('12')
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(GET, path) == 12 and fr.evaluate("(p) => typeof (%s)(p)" % GET, path) == 'number'            # l'état garde un nombre
    table_is(fr, path, 12)                                                                                          # le champ de l'éditeur montre « 12 »
    assert fr.evaluate("() => document.querySelector('#preview [data-bgp=\"%s\"]').textContent" % path) == '12'
    for bad in ['abc', '3.5', '-4', '1e2', '', '  ', '7 8', '12abc']:
        before = fr.evaluate(STATE)
        open_case(fr, case_sel(path, 't'))
        pg.keyboard.press('Control+A')
        if bad:
            pg.keyboard.type(bad)
        else:
            pg.keyboard.press('Backspace')
        pg.keyboard.press('Enter')
        settle(fr)
        assert fr.evaluate(STATE) == before, bad                                                                  # pas d'entier valide pour l'éditeur : rien ne s'écrit, comme Échap
        assert fr.evaluate(GET, path) == 12
    open_case(fr, case_sel(path, 't'))                                                                            # un entier avec des blancs ou des zéros : écrit en nombre
    pg.keyboard.press('Control+A')
    pg.keyboard.type(' 007 ')
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(GET, path) == 7 and fr.evaluate("(p) => typeof (%s)(p)" % GET, path) == 'number'
    table_is(fr, path, 7)
    assert pg.errs == []


def test_a_label_changed_in_place_shows_in_the_linked_channel_and_the_editor_lists_and_a_click_in_the_editor_keeps_its_typing(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    fixture(fr)
    open_section(fr, 'radio')
    assert fr.evaluate("() => state.radioPlan.aircraftPlans[0].radios[0].channels[0].itemId") == 'grp1'
    open_case(fr, case_sel('radioPlan.items.2.label', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('LIBELLE NEUF')
    ch = fr.locator('#editor [data-bgf="radioPlan.aircraftPlans.0.radios.0.channels.0.channel"]').first         # un champ de la liste des annexes, recréée par la validation
    ch.scroll_into_view_if_needed()
    ch.evaluate("(e) => { window.__old = e; }")
    ch.click()                                                                                                    # un vrai clic : la saisie sur place se valide au focusout
    attendre(fr, "!BGE.ed && document.activeElement.dataset.bgf === 'radioPlan.aircraftPlans.0.radios.0.channels.0.channel'", 'la saisie validée, le focus dans le champ équivalent', lu='document.activeElement.outerHTML.slice(0, 100)')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('5')
    attendre(fr, "state.radioPlan.aircraftPlans[0].radios[0].channels[0].channel === 5 && state.radioPlan.items[2].label === 'LIBELLE NEUF' && document.activeElement.value === '5'", 'la frappe dans le canal, le libellé écrit',
             lu='[state.radioPlan.aircraftPlans[0].radios[0].channels[0].channel, document.activeElement.tagName]')
    # la liste des annexes et l'aperçu montrent le libellé
    assert fr.evaluate("() => document.querySelector('#editor [data-ch-item] option[value=\"grp1\"]').textContent") == 'LIBELLE NEUF'
    settle(fr)
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#preview .ch-label'), e => e.textContent)").count('LIBELLE NEUF') >= 1
    assert pg.errs == []


@pytest.mark.parametrize('what', ['airfield', 'image'])
def test_a_table_line_keeps_its_typing_through_a_redraw_of_its_own_editor_list(browser, what):
    """renderAirfields (migrateAirfieldStrings) et renderPhaseEditor (normalizePhaseImages) gardent les objets déjà normaux : une saisie ouverte pendant ce redessin s'écrit, à son objet"""
    pg, fr = open_bg(browser, 1280, 800, 'full')
    fixture(fr)
    path, redraw, check = {'airfield': ('mission.farp.0.name', 'renderAirfields', "() => state.mission.farp[0].name"), 'image': ('phases.0.images.0.title', 'renderPhaseEditor', "() => state.phases[0].images[0].title")}[what]
    open_case(fr, case_sel(path, 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('APRES REDESSIN')
    fr.evaluate("() => { %s(); %s(); }" % (redraw, redraw))
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(check) == 'APRES REDESSIN'
    assert pg.errs == []


def test_the_two_normalizers_keep_the_objects_they_have_no_reason_to_change_and_give_the_same_result_as_before(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    r = fr.evaluate("""() => {
      const out = {};
      // l'ancien code, mot pour mot, comme référence
      const oldImgs = ph => { if (!Array.isArray(ph.images)) ph.images = []; if (ph.mapImage && ph.images.length === 0) ph.images = [{ title: t('phase.defaultMapTitle'), data: ph.mapImage, caption: '' }];
        ph.images = ph.images.map(img => ({ title: img.title || '', data: img.data || img.mapImage || '', caption: img.caption || '' })); delete ph.mapImage; };
      const cases = [[], [{ title: 'a', data: 'd', caption: 'c' }], [{ title: 'a', data: '', caption: '' }, { title: '', data: 'x' }], [{ data: 'd' }], [{ title: 'a', mapImage: 'M' }], [{ caption: 'k', title: 't', data: 'd' }], [{ title: 1, data: 'd', caption: null }],
                     [{ title: 'a', data: 'd', caption: 'c', extra: 1 }], 'none'];
      out.images = cases.map(imgs => { const a = { images: imgs === 'none' ? undefined : structuredClone(imgs) }, b = { images: imgs === 'none' ? undefined : structuredClone(imgs) }, c = { images: [], mapImage: 'LEGACY' }, d = { images: [], mapImage: 'LEGACY' };
        oldImgs(a); normalizePhaseImages(b); oldImgs(c); normalizePhaseImages(d); return JSON.stringify(a) === JSON.stringify(b) && JSON.stringify(c) === JSON.stringify(d); });
      const ph = { images: [{ title: 'a', data: 'd', caption: 'c' }, { title: '', data: '', caption: '' }] }, arr = ph.images, o0 = arr[0];
      normalizePhaseImages(ph); normalizePhaseImages(ph);
      out.imagesKept = ph.images === arr && ph.images[0] === o0;
      const ph2 = { images: [{ title: 'a', data: 'd', caption: 'c' }, { title: 'b' }] }, p0 = ph2.images[0];
      normalizePhaseImages(ph2);
      out.imagesMixed = ph2.images[0] === p0 && JSON.stringify(ph2.images[1]) === '{"title":"b","data":"","caption":""}';
      const oldFarp = list => list.map(f => { if (typeof f === 'object' && f !== null) return f; const str = String(f).trim(); const obj = { icao: '', name: '', isFarp: /^(FARP|FOB)\\b/i.test(str), rwy: '', atc: false };
        const sepMatch = str.match(/^(.+?)(?:\\s*[–\\-:]\\s*(?:Piste en service\\s*[:\\-]?\\s*|Cap D\\/A\\s*[:\\-]?\\s*)?)?(\\d+)?(.*)$/i); if (sepMatch) { obj.name = (sepMatch[1] || str).trim(); if (sepMatch[2]) obj.rwy = sepMatch[2].trim(); } else obj.name = str; return obj; });
      const farps = [[], [{ icao: 'A', name: 'a', isFarp: false, rwy: '1', atc: true }], ['Akrotiri - Piste en service : 10', { icao: 'B', name: 'b' }], ['FARP Nord', 'FOB 12', null, 'x : 27']];
      const keep = state.mission.farp;
      out.farp = farps.map(f => { const want = JSON.stringify(oldFarp(structuredClone(f))); state.mission.farp = structuredClone(f); migrateAirfieldStrings(); return JSON.stringify(state.mission.farp) === want; });
      state.mission.farp = [{ icao: 'A', name: 'a', isFarp: false, rwy: '1', atc: true }]; const fa = state.mission.farp, fo = fa[0];
      migrateAirfieldStrings(); renderAirfields();
      out.farpKept = state.mission.farp === fa && fa[0] === fo;
      state.mission.farp = ['Piste 10', fo]; migrateAirfieldStrings();
      out.farpMixed = state.mission.farp[1] === fo && typeof state.mission.farp[0] === 'object';
      state.mission.farp = keep;
      return out; }""")
    assert all(r['images']) and r['imagesKept'] and r['imagesMixed'], r
    assert all(r['farp']) and r['farpKept'] and r['farpMixed'], r
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# rien ne change hors saisie

PLAIN = """() => {
  const pages = () => Array.from(document.querySelectorAll('#preview .page'));
  const stripped = pages().map(p => { const c = p.cloneNode(true); bgStripMarks(c); return c.innerHTML; });
  const mk = bgMk, sp = bgSpan;
  let plain;
  try { bgMk = () => ''; bgSpan = (p, k, inner) => inner; renderPreview(); plain = pages().map(p => p.innerHTML); }
  finally { bgMk = mk; bgSpan = sp; renderPreview(); }
  return { n: stripped.length, same: stripped.every((h, i) => h === plain[i]), leftovers: stripped.filter(h => /data-bg|p-imglab/.test(h)).length, marks: document.querySelectorAll('#preview [data-bgk]').length }; }"""


@pytest.mark.parametrize('fmt', FMTS)
def test_the_preview_html_without_the_marks_is_that_of_a_render_without_marks_with_every_table_filled(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    set_state(fr, "() => { state.cover.title = ''; }")
    r = fr.evaluate(PLAIN)
    assert r['same'] and r['leftovers'] == 0, r
    fixture(fr)
    r = fr.evaluate(PLAIN)
    assert r['same'] and r['leftovers'] == 0 and r['n'] >= (10 if fmt == 'full' else 2) and r['marks'] > 60, r
    # le rendu sans repères est, hors attributs, celui d'aujourd'hui : l'aperçu vivant, sans ses attributs data-bg*, ses <span> de repère et le libellé en vrai nœud, est le même HTML
    live = fr.evaluate("""() => { const h = document.getElementById('preview').innerHTML.replace(/<span( data-bg[a-z]+="[^"]*")+>(.*?)<\\/span>/gs, '$2').replace(/<span class="p-imglab">[^<]*<\\/span>/g, '').replace(/ data-bg[a-z]+="[^"]*"/g, '');
      const mk = bgMk, sp = bgSpan; let plain; try { bgMk = () => ''; bgSpan = (p, k, inner) => inner; renderPreview(); plain = document.getElementById('preview').innerHTML; } finally { bgMk = mk; bgSpan = sp; renderPreview(); } return h === plain; }""")
    assert live is True
    assert pg.errs == []


def test_the_title_of_a_photo_is_a_real_node_drawn_where_and_as_the_label_of_the_frame_was_and_the_exports_do_not_have_it(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    fixture(fr)
    r = fr.evaluate("""() => Array.from(document.querySelectorAll('#preview .p-photo .p-imgframe')).map(f => {
      const lab = f.querySelector('.p-imglab'), data = f.dataset.label;
      if (!lab) return { data, node: false, before: getComputedStyle(f, '::before').content };
      const cs = getComputedStyle(lab), live = getComputedStyle(f, '::before').content;
      lab.style.display = 'none'; f.removeAttribute('data-bgl');
      const pc = getComputedStyle(f, '::before'), pw = parseFloat(pc.width), ph = parseFloat(pc.height);
      const old = { ff: pc.fontFamily, fs: pc.fontSize, fw: pc.fontWeight, ls: pc.letterSpacing, color: pc.color, bg: pc.backgroundColor, tt: pc.textTransform, pad: pc.padding, lh: pc.lineHeight, pos: pc.position, top: pc.top, left: pc.left, w: pw, h: ph, text: data };
      f.setAttribute('data-bgl', '1'); lab.style.display = '';
      const now = { ff: cs.fontFamily, fs: cs.fontSize, fw: cs.fontWeight, ls: cs.letterSpacing, color: cs.color, bg: cs.backgroundColor, tt: cs.textTransform, pad: cs.padding, lh: cs.lineHeight, pos: cs.position, top: cs.top, left: cs.left, w: parseFloat(cs.width), h: parseFloat(cs.height), text: lab.textContent };
      return { node: true, live, old, now, upper: getComputedStyle(lab).textTransform }; })""")
    titled = [x for x in r if x.get('node')]
    assert len(titled) == 2 and all(not x.get('node') for x in r if x not in titled), r
    for x in titled:
        assert x['live'] in ('none', 'normal'), x                                                              # le ::before d'avant est éteint pour ce cadre
        assert abs(x['old'].pop('w') - x['now'].pop('w')) < 0.1 and x['old'] == x['now'], x                    # mêmes police, taille, capitales, couleur, fond, rembourrage, place, hauteur et texte ; la largeur à un 64e de pixel près (deux nœuds de texte, un ::before)
    # un cadre sans titre garde son data-label et son ::before d'aujourd'hui
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#preview .p-photo .p-imgframe:not([data-bgl])'), f => [f.dataset.label, getComputedStyle(f, '::before').content])") == [['PHOTO 2', '"PHOTO 2"']]
    # l'export : le clone n'a ni le nœud ni l'attribut, mais son data-label complet
    ex = fr.evaluate("""() => Array.from(document.querySelectorAll('#preview .page')).flatMap(p => { const c = p.cloneNode(true); bgStripMarks(c);
      return Array.from(c.querySelectorAll('.p-photo .p-imgframe'), f => [f.dataset.label, f.querySelectorAll('.p-imglab, [data-bgl]').length + (f.hasAttribute('data-bgl') ? 1 : 0), f.getAttributeNames().filter(n => n !== 'class' && n !== 'data-label' && n !== 'data-empty-label')]); })""")
    assert [x[1] for x in ex] == [0, 0, 0] and all(x[2] == [] for x in ex) and ex[0][0] == 'PHOTO 1 — Photo A', ex
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_the_png_of_every_page_and_the_kneeboard_pages_are_the_same_bytes_with_and_without_the_marks(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    attendre(fr, "document.fonts.status === 'loaded' && !previewTimer", 'les polices chargées')
    JS = """async () => {
      const hex = async b => { const d = new Uint8Array(await crypto.subtle.digest('SHA-256', new Uint8Array(await b.arrayBuffer()))); return Array.from(d, x => x.toString(16).padStart(2, '0')).join(''); };
      const pages = Array.from(document.querySelectorAll('#preview .page')), png = [];
      for (const p of pages) png.push(await hex(await renderPageToPng(p)));
      return { png, n: pages.length }; }"""
    KB = """async () => {
      const hex = async b => { const d = new Uint8Array(await crypto.subtle.digest('SHA-256', new Uint8Array(await b.arrayBuffer()))); return Array.from(d, x => x.toString(16).padStart(2, '0')).join(''); };
      const n = document.querySelectorAll('#preview .page').length, kb = await window.MP_KB_PAGES({ op: 'render', pages: Array.from({ length: n }, (_, i) => i + 1) }), out = [];
      for (const b of kb.pngs) out.push(await hex(b));
      return out; }"""
    withmarks = fr.evaluate(JS)
    kneeboard = fr.evaluate(KB)
    fr.evaluate("() => { window.__mk = bgMk; window.__sp = bgSpan; bgMk = () => ''; bgSpan = (p, k, inner) => inner; renderPreview(); }")
    plain = fr.evaluate(JS)
    fr.evaluate("() => { bgMk = window.__mk; bgSpan = window.__sp; renderPreview(); }")
    assert withmarks['n'] == plain['n'] >= (10 if fmt == 'full' else 2)
    assert withmarks['png'] == plain['png'], [i for i, (a, b) in enumerate(zip(withmarks['png'], plain['png'])) if a != b]               # chaque page, à l'octet
    assert kneeboard == plain['png']                                                                                                        # les pages du kneeboard (MP_KB_PAGES), à l'octet
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_nothing_is_added_to_the_preview_while_hovering_or_typing_a_table_value(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    ref = fr.evaluate(PREVIEW)
    path = 'mission.targets.0.nature'
    loc = fr.locator(case_sel(path, 't')).first
    loc.scroll_into_view_if_needed()
    loc.hover()
    attendre(fr, 'document.querySelectorAll(".bge-box .bge-pen").length === 1', 'le contour et le ✎ du survol posés')
    assert fr.evaluate(PREVIEW) == ref and fr.evaluate("() => document.querySelector('.bge-box').parentElement.id") == 'preview-wrap'
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".bge-box").length === 0', 'le survol retiré')
    open_case(fr, case_sel(path, 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Une frappe')
    assert fr.evaluate(PREVIEW) == ref                                                                          # rien ne se redessine pendant la saisie
    assert fr.evaluate("() => document.querySelectorAll('#preview .bge-ed, #preview .bge-box, #preview .bge-tip').length") == 0
    pg.keyboard.press('Escape')
    settle(fr)
    assert fr.evaluate(PREVIEW) == ref
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_click_on_the_next_value_commits_the_open_one_and_opens_it_from_a_table_line_to_another(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    fixture(fr)
    open_case(fr, case_sel('mission.targets.0.nature', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('UN-CLIC')
    fr.locator(case_sel('mission.targets.2.nature', 't')).first.click()
    attendre(fr, "!!BGE.ed && BGE.ed.path === 'mission.targets.2.nature' && !!document.activeElement.closest('.bge-ed')", 'la valeur suivante ouverte du même clic', lu='BGE.ed && BGE.ed.path')
    table_is(fr, 'mission.targets.0.nature', 'UN-CLIC')
    pg.keyboard.press('Escape')
    settle(fr)
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# le téléphone

PHONE = {'full': [('mission.targets.0.nature', 'mission'), ('roster.groups.0.pilots.0.name', 'roster'), ('radioPlan.aircraftPlans.0.radios.0.channels.4.label', 'radio'), ('phases.0.images.0.caption', 'phases'), ('annexes.0.caption', 'annexes')],
         'simple': [('mission.targets.0.nature', 's-mission'), ('mission.farp.0.name', 's-coord'), ('phases.1.departure', 's-mission'), ('photos.0.caption', 's-photos')]}


@pytest.mark.parametrize('fmt', FMTS)
def test_on_a_phone_a_table_value_writes_nothing_in_place_and_edit_opens_the_tab_the_section_and_its_field(browser, fmt):
    pg, fr = open_bg(browser, 412, 915, fmt, touch=True)
    assert fr.evaluate("() => BGE_TABS.matches")
    fixture(fr)
    fr.evaluate("() => setActiveTab('preview')")
    attendre(fr, "document.body.dataset.activeTab === 'preview' && document.getElementById('preview-wrap').clientWidth > 0 && !previewTimer", "l'aperçu affiché")
    before = fr.evaluate(STATE)
    for path, sec in PHONE[fmt]:
        fr.evaluate("() => setActiveTab('preview')")
        attendre(fr, "document.body.dataset.activeTab === 'preview' && document.getElementById('preview-wrap').clientWidth > 0", "l'aperçu revenu")
        loc = fr.locator('#preview [data-bgp="%s"]' % path).first
        loc.scroll_into_view_if_needed()
        loc.tap()
        attendre(fr, "!!document.querySelector('.bge-go')", 'le bouton paru (%s)' % path)
        assert fr.evaluate("() => document.querySelectorAll('.bge-ed').length") == 0 and fr.evaluate("() => !BGE.ed")                  # rien ne s'écrit sur place
        h = fr.evaluate("() => document.querySelector('.bge-go').getBoundingClientRect().height")
        assert h >= 44 and fr.evaluate("() => document.querySelectorAll('.bge-box.on').length") == 1, path
        assert fr.evaluate(STATE) == before
        fr.locator('.bge-go').tap()
        tab = fr.evaluate("(a) => BG_TABS[a[0]].filter(x => x[1].indexOf(a[1]) >= 0)[0][0]", [fmt, sec])
        attendre(fr, "document.body.dataset.activeTab === arg[0] && document.activeElement.dataset.bgf === arg[1] && document.activeElement.getClientRects().length > 0",
                 "l'onglet de la section, la section ouverte et le champ de la valeur visible et focalisé", arg=[tab, path], lu='[document.body.dataset.activeTab, document.activeElement.outerHTML.slice(0, 100)]')
        assert fr.evaluate("(s) => document.querySelector('#editor > details.ed-section[data-section=\"' + s + '\"]').open", sec)
        assert fr.evaluate(OVERLAY) == 0 and fr.evaluate(STATE) == before
    assert pg.errs == []


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_after_a_typing_that_moves_a_table_block_to_the_next_page_the_view_follows_the_value(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    fixture(fr)
    path = 'mission.targets.0.remark' if fmt == 'full' else 'mission.farp.2.name'               # un tableau de la page qu'on remplit : celui des cibles (complet), celui des terrains (rapide)
    page_of = "(p) => Array.from(document.querySelectorAll('#preview .page')).indexOf(document.querySelector('#preview [data-bgp=\"' + p + '\"]').closest('.page'))"
    fill = "() => { state.mission.objectives.push('Objectif de remplissage'); }" if fmt == 'full' else "() => { state.sitac.points.push('Point de remplissage'); }"
    attendre(fr, '!previewTimer')
    p0 = fr.evaluate(page_of, path)
    for _ in range(80):                                   # on remplit la page jusqu'à ce que le tableau passe à la suivante, puis on retire une ligne : la page est pleine à une ligne près
        fr.evaluate(fill)
        fr.evaluate("() => renderPreview()")
        attendre(fr, '!previewTimer')
        if fr.evaluate(page_of, path) != p0:
            break
    else:
        raise AssertionError('la page ne déborde jamais')
    fr.evaluate("(fmt) => { if (fmt === 'full') state.mission.objectives.pop(); else state.sitac.points.pop(); }", fmt)
    fr.evaluate("() => { renderEditorBindings(); renderPreview(); }")
    attendre(fr, '!previewTimer')
    assert fr.evaluate(page_of, path) == p0
    # une saisie qui ne change rien à la page : rien ne bouge, rien n'est entouré
    open_case(fr, case_sel(path))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('autre')
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(page_of, path) == p0
    assert fr.evaluate("() => document.querySelectorAll('.bge-box.follow').length") == 0
    # un texte long : la ligne grandit, le tableau passe à la page suivante, la vue suit la valeur, entourée 1,6 s
    open_case(fr, case_sel(path))
    fr.locator('.bge-ed textarea, .bge-ed input').fill(' '.join(['Remarque très longue'] * 40))
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(page_of, path) == p0 + 1, 'le tableau est passé à la page suivante'
    attendre(fr, "document.querySelectorAll('.bge-box.follow').length === 1", 'la case entourée')
    vis = fr.evaluate("""(p) => { const w = document.getElementById('preview-wrap'), r = document.querySelector('#preview [data-bgp="' + p + '"]').getBoundingClientRect(), wr = w.getBoundingClientRect();
      return { top: r.top >= wr.top - 1, bottom: r.top < wr.bottom }; }""", path)
    assert vis['top'] and vis['bottom'], vis
    attendre(fr, "document.querySelectorAll('.bge-box.follow').length === 0", "l'entourage retiré après 1,6 s", delai=5000)
    assert fr.evaluate(GET, path).startswith('Remarque très longue')
    assert pg.errs == []
