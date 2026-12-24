"""La météo du Datacard Generator : l'assistant METAR du Briefing Generator (bloc commun metar_block.py) et « Reprendre de la mission d'HQ » sous le champ METAR d'une carte, et le formulaire du Briefing Generator,
que la mise en commun n'a pas changé d'un octet.
Une partie node (écrire puis relire un METAR redonne les mêmes paramètres) et une partie navigateur (un seul lancement de chromium ; 1 280 × 900, puis 390 × 844 au doigt), chaque outil ouvert par son fichier
(tests/banc_outil.py), sans réseau. Les contrôles passent par le DOM et l'état, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py)."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_images  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from metar_block import build_block  # noqa: E402

NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')


# ---------------------------------------------------------------------------------------------------------------------------
# 1. Node : écrire puis relire
BASE = dict(icao='LCRA', ddhhmm='221000', calm=False, vrb=False, windDir=180, windSpd=12, windGust=None, cavok=False, visibility=8000, phenomena=[], cloudCover='SCT', cloudBase=82 * 30.48,
            temp=20, dew=15, qnh=1013, qnhInHg=False)
# ce qu'un METAR ne porte pas revient à la valeur du lecteur : sans vent ni direction, 0 ; sous CAVOK, 9999 et SCT à 1 500
CAS = {
    'vent': {},
    'calme': dict(calm=True, windDir=0, windSpd=0),
    'variable': dict(vrb=True, windDir=0, windSpd=5),
    'rafales': dict(windDir=90, windSpd=8, windGust=18),
    'cavok': dict(cavok=True, visibility=9999, cloudCover='SCT', cloudBase=1500),
    'nsc': dict(cloudCover='NSC', cloudBase=1500, visibility=9999),
    'froid': dict(temp=-5, dew=-10, phenomena=['SN'], cloudCover='OVC', cloudBase=5 * 30.48, qnh=1003),
    'pouces': dict(qnh=29.92, qnhInHg=True),
    'basses': dict(qnh=998, phenomena=['BR', 'DU'], visibility=800, dew=None),
}


@needs_node
def test_ecrire_puis_relire_un_metar_redonne_les_memes_parametres():
    cas = {nom: dict(BASE, **d) for nom, d in CAS.items()}
    script = ('const I18N = { fr: {}, en: {} };\n' + build_block() + '\nconst cas = ' + json.dumps(cas) + ';\nconst r = {};\n'
              'Object.keys(cas).forEach(k => { const m = buildMetarString(cas[k]); r[k] = [m, parseMetarString(m), buildMetarString(parseMetarString(m))]; });\nconsole.log(JSON.stringify(r));')
    res = subprocess.run([NODE, '-e', script], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout)
    for nom, p in cas.items():
        metar, relu, reecrit = out[nom]
        assert relu == p, (nom, metar, relu)
        assert reecrit == metar, (nom, metar, reecrit)
    assert out['calme'][0].split()[2] == '00000KT' and out['variable'][0].split()[2] == 'VRB05KT' and out['rafales'][0].split()[2] == '09008G18KT'
    assert 'CAVOK' in out['cavok'][0] and ' NSC ' in out['nsc'][0] and ' M05/M10 ' in out['froid'][0]
    assert out['basses'][0] == 'LCRA 221000Z 18012KT 0800 BR DU SCT082 20/XX Q0998'


# une ligne lue puis réécrite : les lignes déjà enregistrées, celles d'HQ, un groupe inconnu, une tendance
RELUS = [
    ('LTAG 010101Z 18002KT 4000 OVC005 03/01 Q998', 'LTAG 010101Z 18002KT 4000 OVC005 03/01 Q0998'),
    ('UGKO 111200Z 27008KT 3000 BRDU SCT015 20/15 Q1013', 'UGKO 111200Z 27008KT 3000 BR DU SCT015 20/15 Q1013'),
    ('UGKO 111200Z 27008KT 800 FG SCT015 20/15 Q1013', 'UGKO 111200Z 27008KT 0800 FG SCT015 20/15 Q1013'),
    ('ZZZZXX 020930Z 09005KT 3000 SS NSC M05/XX Q1003', '020930Z 09005KT 3000 SS NSC M05/XX Q1003'),
    ('UGKO 111200Z AUTO 27008KT 6000 FEW020 BKN080 12/08 Q0998 TEMPO 2000 SN', 'UGKO 111200Z 27008KT 6000 FEW020 12/08 Q0998'),
]


@needs_node
def test_lire_un_metar_en_entier_puis_le_reecrire():
    script = ('const I18N = { fr: {}, en: {} };\n' + build_block() + '\nconsole.log(JSON.stringify(' + json.dumps([lu for lu, _ in RELUS]) + '.map(m => buildMetarString(parseMetarString(m)))));')
    res = subprocess.run([NODE, '-e', script], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout) == [reecrit for _, reecrit in RELUS]


# ---------------------------------------------------------------------------------------------------------------------------
# 2. Navigateur
CONTEXTS = []


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def ouvrir(br, outil, w=1280, h=900, groupe=None, lang='fr', touch=False):
    pg, fr = banc_outil.ouvrir(br, outil, w, h, groupe, lang, touch, CONTEXTS)
    attendre(fr, "typeof parseMetarString === 'function' && document.querySelector('.toolbar') !== null", "l'outil %s prêt" % outil, delai=30000)
    attendre_images(fr, 2)
    return pg, fr


METEO = 'LCRA 020800Z 09005KT 8000 BKN050 12/08 Q1008'


def mission(pg, fr, sm=None, weather=METEO, retirer=False):
    """La mission d'HQ, écrite (ou retirée) par la page qui porte le cadre : l'outil l'apprend comme d'un autre module, par l'évènement « storage »."""
    if retirer:
        pg.evaluate("() => localStorage.removeItem('mission_snapshot_v1')")
        return
    snap = {'schema': 'dcs-mission-snapshot-v2', 'flights': [],
            'sourceMission': dict({'theatre': 'Syria', 'filename': 'A.miz', 'missionDate': '1989-05-02', 'startTime': 9 * 3600 + 30 * 60} if sm is None else sm)}
    if weather:
        snap['weather'] = {'metar': weather}
    pg.evaluate("(s) => localStorage.setItem('mission_snapshot_v1', s)", json.dumps(snap))


# --- le Briefing Generator : le formulaire, à l'octet ------------------------------------------------------------------------
BG_CAS = ['', 'UGKO 111200Z 27008G18KT 8000 -RA BR SCT015 20/15 Q1013', 'LCRA 221000Z 00000KT CAVOK 20/15 Q1013', 'VRB05KT 9999 NSC M05/M10 A2992', 'LTAG 010101Z 18002KT 4000 OVC005 03/01 Q0998']
# le formulaire de la base 5037b4e (avant la mise en commun), à deux écarts voulus près : la case SS, et la ligne d'aperçu des cas « -RA BR » et « Q0998 »
BG_EMPREINTES = {'fr': '92248ac715244b82333652a443878e8b2096c6e47506f653de86b36da1dfa231', 'en': 'fe9af14b0ed1d1f53cc618b4c93d2c022739d58c26eb79280319b2ec19a9f0df'}
BG_FORMULAIRE = """(m) => { renderMetarAssistant(parseMetarString(m) || _metarDefaults()); return document.getElementById('metar-assistant-content').innerHTML; }"""


def empreinte_bg(br, lang):
    pg, fr = ouvrir(br, 'bg', lang=lang)
    html = [fr.evaluate(BG_FORMULAIRE, m) for m in BG_CAS]        # sans mission : « Reprendre » grisé et sa ligne d'aide
    mission(pg, fr)
    html += [fr.evaluate(BG_FORMULAIRE, m) for m in BG_CAS]       # avec : actif
    assert pg.errs == []
    return hashlib.sha256('\n'.join(html).encode('utf-8')).hexdigest()


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_le_formulaire_du_bg_est_celui_de_la_base_a_l_octet(browser, lang):
    assert empreinte_bg(browser, lang) == BG_EMPREINTES[lang]


# --- le Datacard Generator -------------------------------------------------------------------------------------------------
BOUTONS = """() => { const t = document.querySelector('#editor [data-ma="toggle"]'), h = document.getElementById('dg-ma-hq'), a = document.getElementById('dg-ma-hq-help'), box = document.getElementById('dg-ma-box');
  return { toggle: t.textContent, ouvert: t.getAttribute('aria-expanded'), form: !box.hidden && !!box.querySelector('.metar-form'), hq: h.textContent, grise: h.disabled, titre: h.title, aide: a.hidden ? '' : a.textContent }; }"""
CARTE = '() => JSON.stringify(curCard())'
ETAT = "() => localStorage.getItem(KEY_STATE)"
TOAST = "() => { const t = document.querySelector('.toast.show, #toast.show'); return t ? t.textContent : ''; }"
CHAMPS = "() => ['ma-icao', 'ma-ddhhmm', 'ma-wdir', 'ma-wspd', 'ma-base'].map(i => document.getElementById(i).value)"


def boutons(fr):
    return fr.evaluate(BOUTONS)


def cliquer(fr, sel):
    fr.evaluate("(s) => document.querySelector(s).click()", sel)


def basculer(fr):
    cliquer(fr, '#editor [data-ma="toggle"]')


def saisir(fr, id, valeur):
    fr.evaluate("([i, v]) => { const e = document.getElementById(i); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", [id, valeur])


def restaurer(fr):
    fr.evaluate("() => [...document.querySelectorAll('button')].find(b => /^(Restaurer|Restore)$/.test(b.textContent.trim()) && b.closest('.show')).click()")


def sans_toast(fr):
    fr.evaluate("() => { showToast(' ', { ms: 1 }); document.querySelectorAll('.toast, #toast').forEach(t => { t.classList.remove('show'); t.textContent = ''; }); }")


@needs_pw
def test_l_assistant_insere_dans_la_carte_et_restaurer_rend_tout(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    b = boutons(fr)
    assert b['toggle'] == '🛠 Assistant METAR' and b['hq'] == 'Reprendre de la mission d’HQ'
    assert b['ouvert'] == 'false' and not b['form']
    assert b['grise'] and b['titre'] == 'Ouvrez un .miz dans HQ' and b['aide'] == 'Ouvrez un .miz dans HQ'
    avant, etat = fr.evaluate(CARTE), fr.evaluate(ETAT)
    basculer(fr)
    assert boutons(fr)['ouvert'] == 'true' and boutons(fr)['form']
    assert fr.evaluate(CHAMPS) == ['LCRA', '221000', '180', '2', '8200']        # le METAR de la carte
    assert fr.evaluate(CARTE) == avant and fr.evaluate(ETAT) == etat           # ouvrir n'écrit rien
    # un redessin de la section le garde, avec ce qui est saisi ; rien n'est gardé dans le document
    saisir(fr, 'ma-wdir', '90')
    saisir(fr, 'ma-wspd', '15')
    fr.evaluate("() => renderEditor()")
    assert boutons(fr)['ouvert'] == 'true' and fr.evaluate(CHAMPS)[2:4] == ['90', '15']
    cliquer(fr, '#ma-calm')
    assert fr.evaluate("() => document.getElementById('ma-wdir').disabled && document.getElementById('ma-wspd').disabled")
    cliquer(fr, '#ma-calm')
    attendu = fr.evaluate("() => buildMetarString(_metarParams)")
    assert ' 09015KT ' in attendu
    cliquer(fr, '#ma-insert')
    b = boutons(fr)
    assert b['ouvert'] == 'false' and not b['form']
    carte = json.loads(fr.evaluate(CARTE))
    assert carte['weather']['metar'] == attendu and carte['weather']['wind'] == '090/15'
    assert fr.evaluate("() => document.querySelector('#editor [data-path=\"weather.metar\"]').value") == attendu
    assert fr.evaluate("() => document.querySelector('#editor [data-path=\"weather.wind\"]').value") == '090/15'
    attendre(fr, "[...document.querySelectorAll('.dc-page')].some(p => p.textContent.includes(arg) && p.textContent.includes('090/15'))", "l'aperçu à jour", arg=attendu)
    assert 'METAR remplacé' in fr.evaluate(TOAST)
    restaurer(fr)
    attendre(fr, "JSON.stringify(curCard()) === arg", 'la carte rendue à l’octet', arg=avant)
    assert fr.evaluate(ETAT) == etat
    assert pg.errs == []


@needs_pw
def test_un_champ_vide_se_remplit_sans_rien_dire_et_l_oaci_par_defaut_est_celui_du_depart(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    fr.evaluate("() => { const c = curCard(); Object.keys(c.weather).forEach(k => { c.weather[k] = ''; }); renderEditor(); touch(); }")
    sans_toast(fr)
    basculer(fr)
    assert fr.evaluate(CHAMPS)[:3] == ['LCRA', '', '270']                      # valeurs d'origine, l'OACI du terrain de départ
    cliquer(fr, '#ma-insert')
    assert json.loads(fr.evaluate(CARTE))['weather']['metar'].startswith('LCRA 27008KT CAVOK')
    assert fr.evaluate(TOAST) == ''
    # sans terrain de départ, l'OACI reste vide (jamais au hasard) ; un METAR qui ne se lit pas vaut un champ vide
    fr.evaluate("() => { const c = curCard(); c.fields.forEach(f => { if (f.role === 'dep') f.icao = ''; }); Object.keys(c.weather).forEach(k => { c.weather[k] = ''; }); c.weather.metar = 'à voir'; renderEditor(); }")
    basculer(fr)
    assert fr.evaluate(CHAMPS)[:3] == ['', '', '270']
    basculer(fr)
    assert boutons(fr)['ouvert'] == 'false' and not boutons(fr)['form']
    assert json.loads(fr.evaluate(CARTE))['weather']['metar'] == 'à voir'
    assert pg.errs == []


DEUX_CARTES = """() => { const b = clone(curCard()); b.gsId = 'banc-2'; b.flight.callsign = 'BANC'; b.meta.date = '1989-03-01'; b.meta.time = '06:15'; doc.cards.push(b); curIdx = 1; persistState(); renderAll(); }"""
IMPORT = """() => { const garde = doc; doc = clone(garde); dgHqFill({ fcIds: [curCard().gsId] }); const c = JSON.stringify(curCard()); doc = garde; return c; }"""


@needs_pw
def test_reprendre_ne_touche_que_la_carte_affichee_comme_l_import(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    fr.evaluate(DEUX_CARTES)
    basculer(fr)
    fr.evaluate("() => { curIdx = 0; renderAll(); }")
    assert boutons(fr)['ouvert'] == 'false'                                    # l'assistant n'est pas gardé quand la carte change
    fr.evaluate("() => { curIdx = 1; renderAll(); }")
    assert boutons(fr)['ouvert'] == 'false' and boutons(fr)['grise']
    mission(pg, fr)                                                           # la mission arrive : le bouton s'active
    attendre(fr, "!document.getElementById('dg-ma-hq').disabled", 'le bouton actif quand la mission arrive')
    assert boutons(fr)['titre'] == '' and boutons(fr)['aide'] == ''
    basculer(fr)
    autre, avant, etat = fr.evaluate("() => JSON.stringify(doc.cards[0])"), fr.evaluate(CARTE), fr.evaluate(ETAT)
    attendu = fr.evaluate(IMPORT)
    assert fr.evaluate(CARTE) == avant
    cliquer(fr, '#dg-ma-hq')
    assert fr.evaluate(CARTE) == attendu
    carte = json.loads(attendu)
    assert carte['weather']['metar'] == METEO and carte['meta']['date'] == '1989-05-02' and carte['meta']['time'] == '09:30' and carte['weather']['wind'] == '090/05'
    assert fr.evaluate("() => JSON.stringify(doc.cards[0])") == autre
    assert fr.evaluate(CHAMPS)[:4] == ['LCRA', '020800', '90', '5']            # l'assistant ouvert suit
    toast = fr.evaluate(TOAST)
    assert fr.evaluate("() => t('toast.hqReplaced', { what: ['wx', 'date', 'time'].map(k => t('toast.hqWhat.' + k)).join(', ') })") in toast, toast
    restaurer(fr)
    attendre(fr, "JSON.stringify(curCard()) === arg", 'la carte rendue à l’octet', arg=avant)
    assert fr.evaluate(ETAT) == etat and fr.evaluate("() => curIdx") == 1
    assert fr.evaluate(CHAMPS)[:4] == ['LCRA', '221000', '180', '2']
    # des champs vides se remplissent sans rien dire
    fr.evaluate("() => { const c = curCard(); Object.keys(c.weather).forEach(k => { c.weather[k] = ''; }); c.meta.date = ''; c.meta.time = ''; renderEditor(); touch(); }")
    sans_toast(fr)
    cliquer(fr, '#dg-ma-hq')
    carte = json.loads(fr.evaluate(CARTE))
    assert carte['weather']['metar'] == METEO and carte['meta']['time'] == '09:30' and fr.evaluate(TOAST) == ''
    mission(pg, fr, retirer=True)                                             # la mission retirée : grisé à nouveau
    attendre(fr, "document.getElementById('dg-ma-hq').disabled", 'le bouton grisé quand la mission est retirée')
    assert boutons(fr)['aide'] == 'Ouvrez un .miz dans HQ'
    assert pg.errs == []


@needs_pw
def test_une_mission_sans_meteo(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    mission(pg, fr, weather='')
    attendre(fr, "!document.getElementById('dg-ma-hq').disabled", 'la date et l’heure suffisent')
    metar = json.loads(fr.evaluate(CARTE))['weather']
    cliquer(fr, '#dg-ma-hq')
    carte = json.loads(fr.evaluate(CARTE))
    assert carte['weather'] == metar and carte['meta']['date'] == '1989-05-02' and carte['meta']['time'] == '09:30'
    toast = fr.evaluate(TOAST)
    assert toast.split(' · ')[:2] == [fr.evaluate("() => t('toast.hqReplaced', { what: ['date', 'time'].map(k => t('toast.hqWhat.' + k)).join(', ') })"), 'Pas de météo dans la mission d’HQ'], toast
    mission(pg, fr, sm={'theatre': 'Syria', 'filename': 'B.miz'}, weather='')  # ni météo, ni date, ni heure
    attendre(fr, "document.getElementById('dg-ma-hq').disabled", 'le bouton grisé : rien à reprendre')
    b = boutons(fr)
    assert b['titre'] == 'Pas de météo dans la mission d’HQ' and b['aide'] == 'Pas de météo dans la mission d’HQ'
    assert pg.errs == []


@needs_pw
def test_les_textes_anglais(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl', lang='en')
    b = boutons(fr)
    assert b['toggle'] == '🛠 METAR Assistant' and b['hq'] == 'Take from HQ mission' and b['aide'] == 'Open a .miz in HQ'
    basculer(fr)
    assert fr.evaluate("() => document.getElementById('ma-insert').textContent") == '✔ Insert into METAR'
    saisir(fr, 'ma-wspd', '9')
    cliquer(fr, '#ma-insert')
    assert 'METAR replaced' in fr.evaluate(TOAST)
    mission(pg, fr, sm={'theatre': 'Syria', 'filename': 'B.miz'}, weather='')
    attendre(fr, "document.getElementById('dg-ma-hq-help').textContent === 'No weather in the HQ mission'", 'la raison en anglais')
    assert pg.errs == []


# --- la météo d'une mission d'HQ se relit en entier --------------------------------------------------------------------------
@needs_pw
def test_le_metar_d_une_mission_d_hq_se_relit_en_entier(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    mission(pg, fr, weather='ZZZZXX 020800Z 09005KT 8000 BKN050 12/XX Q0998')
    attendre(fr, "!document.getElementById('dg-ma-hq').disabled", 'le bouton actif quand la mission arrive')
    cliquer(fr, '#dg-ma-hq')
    basculer(fr)
    assert fr.evaluate("() => ['ma-temp', 'ma-dew', 'ma-qnh'].map(i => document.getElementById(i).value)") == ['12', '', '998']
    cliquer(fr, '#ma-insert')
    meteo = json.loads(fr.evaluate(CARTE))['weather']
    assert meteo['metar'] == 'LCRA 020800Z 09005KT 8000 BKN050 12/XX Q0998' and meteo['qnh'] == '0998 hPa'
    attendre(fr, "[...document.querySelectorAll('.dc-page')].some(p => p.textContent.includes('0998 hPa'))", 'le QNH sur la carte')
    # une ligne déjà enregistrée : visibilité et QNH de trois chiffres
    d = fr.evaluate("() => decodeMetar('LCRA 09005KT 800 FG Q998')")
    assert d['visibility'] == '800 m' and d['qnh'] == '0998 hPa'
    assert pg.errs == []


# --- l'assistant ne suit que la même carte -----------------------------------------------------------------------------------
# une seconde fiche de groupe (donc une seconde carte liée) et trois cartes libres après les deux liées
CINQ_CARTES = """() => { const s = JSON.parse(localStorage.getItem(KEY_FLIGHT_SET)), f = clone(s.flights[0]); f.fcId = 'banc-2'; f.name = 'BANC'; s.flights.push(f); localStorage.setItem(KEY_FLIGHT_SET, JSON.stringify(s)); gsApplyAll();
  ['LIBRE 1', 'LIBRE 2', 'LIBRE 3'].forEach(n => { const c = clone(doc.cards[0]); delete c.gsId; delete c.rid; c.flight.callsign = n; doc.cards.push(c); }); persistState(); dgFollowDocNow(true); return doc.cards.map(c => c.gsId || c.flight.callsign); }"""
# le document tel qu'un autre onglet du DG l'écrit, puis relu (ce que fait l'évènement « storage ») ; retirer : la carte de ce rang, avec sa fiche de groupe
AILLEURS = """(geste) => { const d = JSON.parse(localStorage.getItem(KEY_STATE)), s = JSON.parse(localStorage.getItem(KEY_FLIGHT_SET));
  const retirer = i => { const c = d.cards.splice(i, 1)[0]; if (c.gsId) { s.flights = s.flights.filter(f => f.fcId !== c.gsId); localStorage.setItem(KEY_FLIGHT_SET, JSON.stringify(s)); } };
  (new Function('cards', 'retirer', geste))(d.cards, retirer); localStorage.setItem(KEY_STATE, JSON.stringify(d)); dgFollowDocNow(); return [curIdx, curCard().gsId || curCard().flight.callsign]; }"""


def ouvrir_sur(fr, rang):
    fr.evaluate("(i) => { curIdx = i; renderAll(); }", rang)
    if boutons(fr)['ouvert'] == 'false':
        basculer(fr)
    saisir(fr, 'ma-wspd', '33')


def reste_ouvert(fr):
    return boutons(fr)['ouvert'] == 'true' and boutons(fr)['form'] and fr.evaluate(CHAMPS)[3] == '33'


def ferme(fr):
    return boutons(fr)['ouvert'] == 'false' and not boutons(fr)['form']


@needs_pw
def test_l_assistant_ne_suit_que_la_meme_carte_quand_le_document_change_ailleurs(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    cartes = fr.evaluate(CINQ_CARTES)
    assert len(cartes) == 5 and cartes[1:] == ['banc-2', 'LIBRE 1', 'LIBRE 2', 'LIBRE 3'], cartes
    # une carte libre : le même contenu au même rang
    ouvrir_sur(fr, 3)
    assert fr.evaluate(AILLEURS, "cards[2].meta.mission = 'ailleurs';") == [3, 'LIBRE 2'] and reste_ouvert(fr)
    assert fr.evaluate(AILLEURS, "cards[3].meta.mission = 'changée';") == [3, 'LIBRE 2'] and ferme(fr)       # son contenu a changé
    ouvrir_sur(fr, 3)
    assert fr.evaluate(AILLEURS, "retirer(2);") == [3, 'LIBRE 3'] and ferme(fr)                              # une carte retirée avant : une autre prend le rang
    # une carte liée : elle se retrouve par son groupe, à un autre rang aussi
    ouvrir_sur(fr, 1)
    assert fr.evaluate(AILLEURS, "cards[1].meta.mission = 'ailleurs';") == [1, 'banc-2'] and reste_ouvert(fr)
    assert fr.evaluate(AILLEURS, "retirer(0);") == [0, 'banc-2'] and reste_ouvert(fr)
    # retirée elle-même : l'assistant se referme, jamais sur la carte qui prend sa place
    assert fr.evaluate(AILLEURS, "retirer(0);")[1] != 'banc-2' and ferme(fr)
    assert pg.errs == []


# --- « Insérer dans METAR » n'écrase rien sans « Restaurer » --------------------------------------------------------------------
@needs_pw
def test_inserer_n_ecrase_aucun_champ_saisi_sans_restaurer(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    for champ, valeur in (('wind', '270/30'), ('visibility', '2 km'), ('qnh', '990 hPa'), ('clouds', 'OVC 500 ft')):
        # METAR vide, un seul champ saisi à la main
        fr.evaluate("([k, v]) => { const c = curCard(); Object.keys(c.weather).forEach(x => { c.weather[x] = ''; }); c.weather[k] = v; renderEditor(); touch(); }", [champ, valeur])
        sans_toast(fr)
        avant, etat = fr.evaluate(CARTE), fr.evaluate(ETAT)
        basculer(fr)
        cliquer(fr, '#ma-insert')
        assert json.loads(fr.evaluate(CARTE))['weather'][champ] != valeur
        assert 'METAR remplacé' in fr.evaluate(TOAST), champ
        restaurer(fr)
        attendre(fr, "JSON.stringify(curCard()) === arg", 'la carte rendue à l’octet (%s)' % champ, arg=avant)
        assert fr.evaluate(ETAT) == etat
    # rien à perdre : les champs disent déjà ce que le METAR inséré dit, et le METAR manque
    basculer(fr)
    cliquer(fr, '#ma-insert')
    metar = json.loads(fr.evaluate(CARTE))['weather']['metar']
    fr.evaluate("() => { curCard().weather.metar = ''; renderEditor(); touch(); }")
    sans_toast(fr)
    basculer(fr)
    fr.evaluate("(m) => { _metarParams = parseMetarString(m); }", metar)
    cliquer(fr, '#ma-insert')
    assert fr.evaluate(TOAST) == '' and json.loads(fr.evaluate(CARTE))['weather']['metar'] == metar
    assert pg.errs == []


# --- le focus et « Plus » ---------------------------------------------------------------------------------------------------
FOCUS = """() => { const a = document.activeElement, m = document.querySelector('.dg-ma details.metar-more');
  return [a.id || (a.classList.contains('ma-phenom') ? 'ph-' + a.value : a.tagName === 'SUMMARY' ? 'plus' : a.getAttribute('aria-controls') || a.getAttribute('data-path') || a.tagName), !!m && m.open]; }"""


@needs_pw
def test_le_focus_et_plus_survivent_au_redessin_du_formulaire(browser):
    pg, fr = ouvrir(browser, 'dg', groupe='fl')
    basculer(fr)
    attendre(fr, "!!document.querySelector('.dg-ma .tbm-trigger')", 'la liste des nuages posée')
    fr.evaluate("() => { document.querySelector('.dg-ma details.metar-more').open = true; }")
    # Calme, VRB, CAVOK au clavier : chacun refait le formulaire
    for case in ('ma-calm', 'ma-vrb', 'ma-cavok'):
        for _ in range(2):
            fr.locator('#' + case).focus()
            fr.locator('#' + case).press('Space')
            assert fr.evaluate(FOCUS) == [case, True], case
    # un choix dans la liste Nuages, au clavier : le focus revient au bouton de la liste
    bouton = fr.locator('.dg-ma .tbm-trigger')
    bouton.focus()
    bouton.press('Enter')
    attendre(fr, "!!document.getElementById('tbm-list-ma-cloud')", 'la liste ouverte')
    pg.keyboard.press('ArrowDown')
    pg.keyboard.press('Enter')
    attendre(fr, "document.getElementById('ma-cloud').value === 'BKN'", 'le choix fait')
    assert fr.evaluate(FOCUS) == ['tbm-list-ma-cloud', True]
    assert fr.evaluate("() => document.activeElement.isConnected && document.activeElement.textContent") == 'BKN'
    # un redessin de la section : la case d'un phénomène, le résumé « Plus »
    fr.locator('.ma-phenom[value="BR"]').check()
    fr.locator('.ma-phenom[value="BR"]').focus()
    fr.evaluate("() => renderEditor()")
    assert fr.evaluate(FOCUS) == ['ph-BR', True] and fr.evaluate("() => document.querySelector('.ma-phenom[value=BR]').checked")
    fr.locator('.dg-ma details.metar-more > summary').focus()
    fr.evaluate("() => renderEditor()")
    assert fr.evaluate(FOCUS) == ['plus', True]
    # « Plus » refermé le reste ; le focus ailleurs n'est pas pris
    fr.evaluate("() => { document.querySelector('.dg-ma details.metar-more').open = false; }")
    fr.locator('#editor [data-path="weather.qnh"]').focus()
    fr.evaluate("() => renderEditor(true)")
    assert fr.evaluate(FOCUS) == ['weather.qnh', False]
    fr.evaluate("() => { document.activeElement.blur(); document.getElementById('ma-cavok').click(); }")
    assert fr.evaluate(FOCUS) == ['BODY', False]
    assert pg.errs == []


MESURES = """() => { const ed = document.getElementById('editor'), box = document.querySelector('.dg-ma'), bord = ed.getBoundingClientRect();
  const vus = [...box.querySelectorAll('button, input:not([type="checkbox"]), summary, label.metar-check-label')].filter(e => e.getClientRects().length);
  return { n: vus.length, bas: vus.map(e => [e.id || e.textContent.trim().slice(0, 20), e.getBoundingClientRect().height]).filter(x => x[1] < 43.99),
    dehors: [...box.querySelectorAll('*')].filter(e => e.getClientRects().length && (e.getBoundingClientRect().right > bord.right + .5 || e.getBoundingClientRect().left < bord.left - .5)).map(e => e.id || e.className || e.tagName),
    largeur: [ed.scrollWidth - ed.clientWidth, document.documentElement.scrollWidth - innerWidth] }; }"""


@needs_pw
def test_au_telephone_44_px_et_rien_ne_deborde(browser):
    pg, fr = ouvrir(browser, 'dg', 390, 844, groupe='fl', touch=True)
    fr.evaluate("() => { setActiveTab('weather'); document.querySelector('#ed-sections details[data-section=weather]').open = true; }")
    basculer(fr)
    fr.evaluate("() => { document.querySelector('.dg-ma details.metar-more').open = true; }")
    attendre(fr, "!!document.querySelector('.dg-ma .tbm-trigger') && document.getElementById('ma-insert').getClientRects().length > 0", "l'assistant ouvert, la liste des nuages posée")
    attendre_images(fr, 3)
    m = fr.evaluate(MESURES)
    assert m['n'] > 20 and m['bas'] == [] and m['dehors'] == [] and m['largeur'] == [0, 0], m
    assert pg.errs == []
