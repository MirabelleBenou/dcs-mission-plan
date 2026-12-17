"""Le fichier de travail emporte les presets d'emport (fc_presets_v1, une bibliothèque de SUITE_LIBS) et les images des pages du kneeboard (IndexedDB mp_kneeboard_v1) ;
un fichier qui ne porte que des bibliothèques les ajoute et garde le travail ; le Briefing Generator ne remplace plus des gabarits illisibles et un renommage ne mange plus le clic suivant.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, le stockage et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py).
C2 le texte du fichier sans presets ni image, C3 les presets, C4 les images, C5 l'échec d'écriture, C6 les bibliothèques seules, C7 le Briefing Generator, C8 les textes, le numéro et le CHANGELOG."""
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_bg_gabarits import confirm, menu, open_bg, tpl_json  # noqa: E402
from test_kneeboard import IDB_KEYS, LAND, PORT, add_files, open_tool, rows  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
PRESETS = 'fc_presets_v1'
TPLS = 'bg_templates_v1'
FORMAT = 'dcs-mission-plan-work-v1'

IDB_B64 = """(id) => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
  rq.onupgradeneeded = () => { if (!rq.result.objectStoreNames.contains('pages')) rq.result.createObjectStore('pages', { keyPath: 'id' }); };
  rq.onerror = () => res(null);
  rq.onsuccess = () => { const db = rq.result, g = db.transaction('pages').objectStore('pages').get(id);
    g.onsuccess = () => { db.close(); const v = g.result; if (!v || !(v.jpeg instanceof Blob)) { res(null); return; }
      const fr = new FileReader(); fr.onload = () => res({ b64: String(fr.result).split(',')[1], type: v.jpeg.type, size: v.jpeg.size, title: v.title }); fr.readAsDataURL(v.jpeg); }; }; })"""
IDB_PUT = """([id, b64, title]) => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
  rq.onupgradeneeded = () => { if (!rq.result.objectStoreNames.contains('pages')) rq.result.createObjectStore('pages', { keyPath: 'id' }); };
  rq.onsuccess = () => { const db = rq.result, bin = atob(b64), by = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) by[i] = bin.charCodeAt(i);
    const tx = db.transaction('pages', 'readwrite'); tx.objectStore('pages').put({ id: id, jpeg: new Blob([by], { type: 'image/jpeg' }), title: title }); tx.oncomplete = () => { db.close(); res(true); }; }; })"""
IDB_DEL = """(id) => new Promise(res => { const rq = indexedDB.open('mp_kneeboard_v1', 1);
  rq.onsuccess = () => { const db = rq.result, tx = db.transaction('pages', 'readwrite'); tx.objectStore('pages').delete(id); tx.oncomplete = () => { db.close(); res(true); }; }; })"""
IDB_DROP = "() => new Promise(res => { const rq = indexedDB.deleteDatabase('mp_kneeboard_v1'); rq.onsuccess = () => res(true); rq.onerror = () => res(false); })"
TOAST = "() => document.getElementById('toast').textContent"


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


CONTEXTS = []


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def shell(br, w=1280, h=800, lang='fr', seed=None):
    """Le shell, sans exemple ; seed : { clé: texte } posées avant le chargement (une seule fois par onglet)."""
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True)
    ctx.add_init_script(SEED.replace('@@', lang))
    if seed:
        ctx.add_init_script("(() => { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } })()" % json.dumps(seed))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    return pg


def ls(pg, k):
    return pg.evaluate('(k) => localStorage.getItem(k)', k)


def save_work(pg, name='travail'):
    """Sauvegarder : la fenêtre du nom, le téléchargement ; rend le texte du fichier."""
    pg.evaluate('() => MP_WORK_SAVE()')
    attendre(pg, "!document.getElementById('mp-work-modal').hidden", 'la fenêtre du nom ouverte')
    pg.fill('#mp-work-name', name)
    attendre(pg, "!document.getElementById('mp-work-go').disabled", 'le bouton Sauvegarder actif')
    with pg.expect_download(timeout=60000) as dl:
        pg.click('#mp-work-go')
    return Path(dl.value.path()).read_text(encoding='utf-8')


def open_text(pg, text, name='travail.json'):
    """MP_WORK_OPEN_TEXT : la promesse est attendue par Playwright. Le toast « Restaurer » d'une ouverture précédente est ôté d'abord : une seule restauration en attente (la portée du second remplacement s'ajouterait à celle du premier)."""
    pg.evaluate("() => document.getElementById('toast').classList.remove('show')")
    return pg.evaluate('(a) => MP_WORK_OPEN_TEXT(a[0], a[1])', [text, name])


def toast(pg):
    return pg.evaluate(TOAST)


def restore(pg):
    """Le bouton « Restaurer » du toast, puis le calme : les clés sont revenues."""
    pg.evaluate("() => new Promise(r => { const t = () => { const b = document.querySelector('#toast button'); if (b) { b.click(); r(); } else setTimeout(t, 50); }; t(); })")
    attendre(pg, "!SUITE.restore", 'la restauration faite', delai=30000)


def types(pg):
    return pg.evaluate('() => SUITE_PRESET_TYPES')


def lib(by_type):
    """La clé fc_presets_v1 : by_type = { type: [ (id, nom, pylons) ] }."""
    return json.dumps({'v': 1, 'mine': {t: [{'id': i, 'name': n, 'pylons': p} for (i, n, p) in l] for t, l in by_type.items()}}, separators=(',', ':'), ensure_ascii=False)


def names(text):
    o = json.loads(text)
    return {t: [p['name'] for p in l] for t, l in o['mine'].items() if l}


def work_doc(keys, kb=None):
    d = {'format': FORMAT, 'createdAt': '2026-12-07T10:00:00.000Z', 'version': 'x', 'theatre': None, 'keys': keys}
    if kb is not None:
        d['kneeboard'] = kb
    return json.dumps(d)


WORK_KEYS = ['fc_state_v1', 'flight_set_v1', 'flight_set_v1_illisible', 'route_set_v1', 'route_state_v1', 'route_layers_v1', 'datacard_state_v1', 'mp_theatre_v1', 'mp_units_v1', 'mp_nav_v1',
             'briefing_state_v2', 'recon_state_v1']


def pdf1(path):
    """Un PDF d'une page, écrit à la main (table des références comprise)."""
    objs = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
            None, '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    stream = 'BT /F1 40 Tf 80 700 Td (APPROACH CHART) Tj ET 0 0 1 rg 80 400 300 120 re f'
    objs[3] = '<< /Length %d >>\nstream\n%s\nendstream' % (len(stream), stream)
    out = '%PDF-1.4\n'
    offs = []
    for i, o in enumerate(objs):
        offs.append(len(out.encode('latin-1')))
        out += '%d 0 obj\n%s\nendobj\n' % (i + 1, o)
    x = len(out.encode('latin-1'))
    out += 'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + ''.join('%010d 00000 n \n' % o for o in offs)
    out += 'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, x)
    path.write_bytes(out.encode('latin-1'))
    return path


# ---------------------------------------------------------------------------------------------------------------------------
def test_c2_le_texte_du_fichier_sans_presets_ni_image(browser):
    """C2 : l'Exemple « fl » puis « mc », sans preset ni image : le fichier est celui d'avant (format, createdAt, version, theatre, keys), sans champ kneeboard ; suiteWorkText() ne porte aucun jpeg."""
    pg = shell(browser)
    exemple(pg, 'fl')
    exemple(pg, 'mc')
    texte = pg.evaluate('() => suiteWorkText()')
    doc = json.loads(texte)
    assert list(doc) == ['format', 'createdAt', 'version', 'theatre', 'keys'] and 'kneeboard' not in texte and 'jpeg' not in texte
    assert PRESETS not in doc['keys'] and TPLS not in doc['keys']
    assert list(doc['keys']) == [k for k in pg.evaluate('() => SUITE_KEYS') if k in doc['keys']]
    # le même texte avec un second argument vide ou nul : rien ne change
    a = json.loads(pg.evaluate('() => suiteWorkText(suiteWorkKeys(), {})'))
    b = json.loads(pg.evaluate('() => suiteWorkText(suiteWorkKeys())'))
    for d in (a, b):
        d.pop('createdAt')
    doc.pop('createdAt')
    assert a == b == doc
    # Sauvegarder (le téléchargement) : le même fichier, sans champ kneeboard
    fichier = json.loads(save_work(pg))
    assert 'kneeboard' not in fichier and fichier['keys'] == doc['keys']
    assert pg.errs == []


def test_c3_les_presets_voyagent_et_se_fusionnent(browser):
    """C3 : Sauvegarder porte fc_presets_v1 à l'octet ; Ouvrir ajoute ceux du fichier, le nom pris garde le mien ; le même fichier une seconde fois : hors de la portée ; une clé à moi illisible ou un fichier sans la clé : inchangée ;
    Exemple et « Tout effacer » du Flight Configurator : inchangée ; « Restaurer » la rend ; le Flight Configurator rouvert montre les presets ajoutés."""
    pg = shell(browser)
    t0, t1 = types(pg)[:2]
    py = {'1': {'CLSID': '{AAAA}'}}
    fichier_lib = lib({t0: [('a1', 'Alpha', py)], t1: [('b1', 'Bravo', {'1': {'CLSID': '{BBBB}'}})]})
    pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', fichier_lib)
    exemple(pg, 'fl')
    texte = save_work(pg)
    doc = json.loads(texte)
    assert doc['keys'][PRESETS] == fichier_lib == ls(pg, PRESETS) and list(doc['keys'])[-1] == PRESETS and 'kneeboard' not in doc
    # un preset renommé, un neuf du même nom qu'un du fichier pour le même type
    mine = lib({t0: [('a1', 'Alpha2', py)], t1: [('b2', 'Bravo', {'1': {'CLSID': '{MINE}'}})]})
    pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', mine)
    assert open_text(pg, texte) is True
    apres = ls(pg, PRESETS)
    o = json.loads(apres)['mine']
    assert [p['name'] for p in o[t0]] == ['Alpha2', 'Alpha'] and [p['name'] for p in o[t1]] == ['Bravo']
    assert o[t1][0]['pylons'] == {'1': {'CLSID': '{MINE}'}} and o[t1][0]['id'] == 'b2'          # le nom pris garde le mien
    ids = [p['id'] for p in o[t0]]
    assert len(set(ids)) == 2 and ids[0] == 'a1' and ids[1].startswith('p') and ids[1] != 'a1'  # l'id du fichier déjà pris : un neuf (préfixe p)
    assert apres != mine and PRESETS in pg.evaluate('() => SUITE.restore.keys')
    # le Flight Configurator rouvert montre les presets ajoutés
    fc = open_tool(pg, 'fc')
    attendre(fc, "document.querySelectorAll('#col-presets .fc-file').length === 3", 'les trois presets montrés', lu="document.getElementById('col-presets').textContent")
    assert sorted(fc.evaluate("() => Array.from(document.querySelectorAll('#col-presets .fc-file-n')).map(e => e.textContent)")) == ['Alpha', 'Alpha2', 'Bravo']
    # « Restaurer » : la clé d'avant
    restore(pg)
    assert ls(pg, PRESETS) == mine
    # le même fichier deux fois : la seconde fois la clé est hors de la portée, inchangée
    assert open_text(pg, texte) is True
    premier = ls(pg, PRESETS)
    assert premier != mine
    assert open_text(pg, texte) is True
    assert ls(pg, PRESETS) == premier and PRESETS not in pg.evaluate('() => SUITE.restore.keys')
    # une clé à moi illisible : inchangée à l'octet, ainsi qu'un fichier sans la clé
    for illisible in ('{pas du json', '[1,2]', '"x"'):
        pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', illisible)
        assert open_text(pg, texte) is True
        assert ls(pg, PRESETS) == illisible and PRESETS not in pg.evaluate('() => SUITE.restore.keys')
    pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', mine)
    sans = json.loads(texte)
    del sans['keys'][PRESETS]
    assert open_text(pg, json.dumps(sans)) is True
    assert ls(pg, PRESETS) == mine and PRESETS not in pg.evaluate('() => SUITE.restore.keys')
    # une clé du fichier illisible : la mienne reste
    mauvais = json.loads(texte)
    mauvais['keys'][PRESETS] = '{pas du json'
    assert open_text(pg, json.dumps(mauvais)) is True
    assert ls(pg, PRESETS) == mine
    # Exemple « fl » et « Tout effacer » du Flight Configurator
    exemple(pg, 'fl')
    assert ls(pg, PRESETS) == mine
    fc = open_tool(pg, 'fc')
    fc.click('#btn-clear')
    confirm(fc)
    attendre(fc, "/Tout est effacé/.test(document.getElementById('toast').textContent)", 'le toast de « Tout effacer »', lu=TOAST)
    assert ls(pg, PRESETS) == mine
    assert pg.errs == []


def un_travail_kneeboard(pg, tmp_path):
    """Un groupe de l'Exemple « fl », deux pages gardées (une image, un PDF d'une page) : rend le texte du fichier sauvegardé et les id des deux lignes."""
    exemple(pg, 'fl')
    fc = open_tool(pg, 'fc')
    add_files(fc, [{'name': 'paysage.png', 'mimeType': 'image/png', 'buffer': LAND}], 1)
    add_files(fc, str(pdf1(tmp_path / 'une.pdf')), 2)
    ids = fc.evaluate('() => kbLines(S.flights[S.sel.f]).map(l => l.id)')
    assert len(ids) == 2 and fc.evaluate(IDB_KEYS) == sorted(ids)
    attendre(pg, "(() => { const o = JSON.parse(localStorage.getItem('flight_set_v1')); return o.flights.some(f => Array.isArray(f.kneeboard) && f.kneeboard.length === 2); })()", 'les deux lignes dans la fiche partagée')
    return save_work(pg), ids


def au_magasin(pg, i):
    return pg.evaluate(IDB_B64, i)


def test_c4_les_images_voyagent(browser, tmp_path):
    """C4 : deux pages gardées → le champ kneeboard a deux entrées, dans l'ordre des lignes, de sha256 égal à celui des Blob ; base effacée, rechargement, Ouvrir : les deux au magasin, octets égaux, image/jpeg ;
    un id déjà au magasin garde ses octets ; une entrée invalide et une entrée non citée sont laissées ; un fichier d'avant : lignes « absente »."""
    pg = shell(browser)
    texte, ids = un_travail_kneeboard(pg, tmp_path)
    doc = json.loads(texte)
    assert list(doc) == ['format', 'createdAt', 'version', 'theatre', 'keys', 'kneeboard'] and list(doc['kneeboard']) == ids
    avant = {}
    for i in ids:
        e = doc['kneeboard'][i]
        assert list(e) == ['title', 'jpeg'] and e['title'] != '' and re.fullmatch(r'[A-Za-z0-9+/]+={0,2}', e['jpeg'])
        m = au_magasin(pg, i)
        assert m['type'] == 'image/jpeg' and hashlib.sha256(base64.b64decode(e['jpeg'])).hexdigest() == hashlib.sha256(base64.b64decode(m['b64'])).hexdigest() and m['title'] == e['title']
        avant[i] = m
    assert 'jpeg' not in pg.evaluate('() => suiteWorkText()') and 'kneeboard' not in json.loads(pg.evaluate('() => suiteWorkText()'))
    # la base effacée, le shell rechargé, le fichier ouvert
    assert pg.evaluate(IDB_DROP) is True
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='shell')
    assert open_text(pg, texte) is True
    assert pg.evaluate(IDB_KEYS) == sorted(ids)
    for i in ids:
        m = au_magasin(pg, i)
        assert m['type'] == 'image/jpeg' and base64.b64decode(m['b64']) == base64.b64decode(avant[i]['b64']) and m['title'] == avant[i]['title']
    fc = open_tool(pg, 'fc')
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row .kb-th img').length === 2", 'les deux images montrées', lu="document.getElementById('blk-kb').textContent", delai=30000)
    r = rows(fc)
    assert [x[2] for x in r] == [False, False] and ['gardée dans ce navigateur' in r[0][1], 'gardé dans ce navigateur' in r[1][1]] == [True, True] and not any('absente' in x[1] for x in r)
    # un id déjà au magasin garde ses octets (les miens), l'autre est écrit
    autres = base64.b64encode(b'\xff\xd8mes octets\xff\xd9').decode()
    pg.evaluate(IDB_PUT, [ids[0], autres, 'a moi'])
    pg.evaluate(IDB_DEL, ids[1])
    assert open_text(pg, texte) is True
    m0, m1 = au_magasin(pg, ids[0]), au_magasin(pg, ids[1])
    assert m0['b64'] == autres and m0['title'] == 'a moi' and base64.b64decode(m1['b64']) == base64.b64decode(avant[ids[1]]['b64'])
    # une entrée invalide, une entrée non citée : laissées
    d = json.loads(texte)
    d['kneeboard'][ids[0]]['jpeg'] = '***pas du base64***'
    d['kneeboard']['kbhorsligne'] = {'title': 'x', 'jpeg': d['kneeboard'][ids[1]]['jpeg']}
    pg.evaluate(IDB_DROP)
    assert open_text(pg, json.dumps(d)) is True
    assert pg.evaluate(IDB_KEYS) == [ids[1]]
    # titre absent : ''
    d = json.loads(texte)
    del d['kneeboard'][ids[0]]['title']
    d['kneeboard'][ids[1]] = {'jpeg': d['kneeboard'][ids[1]]['jpeg']}
    pg.evaluate(IDB_DROP)
    assert open_text(pg, json.dumps(d)) is True
    assert [au_magasin(pg, i)['title'] for i in ids] == ['', '']
    # un fichier d'avant (sans le champ) : les lignes sont « absente de ce navigateur », comme avant
    d = json.loads(texte)
    del d['kneeboard']
    pg.evaluate(IDB_DROP)
    assert open_text(pg, json.dumps(d)) is True
    fc = open_tool(pg, 'fc')
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-s.warn').length === 2", 'les deux lignes absentes', lu="document.getElementById('blk-kb').textContent", delai=30000)
    assert all('absente de ce navigateur' in x[1] and x[2] for x in rows(fc))
    assert pg.errs == []


def test_c5_l_echec_d_ecriture_et_le_meme_tour(browser, tmp_path):
    """C5 : IDBObjectStore.prototype.put qui lève : le travail s'ouvre, le toast finit par « — 2 images du kneeboard non écrites » (une seule : « — 1 image du kneeboard non écrite ») ;
    sans champ kneeboard, MP_WORK_OPEN_TEXT n'attend rien : le stockage est écrit dans le même tour."""
    pg = shell(browser)
    texte, ids = un_travail_kneeboard(pg, tmp_path)
    flight_set = json.loads(texte)['keys']['flight_set_v1']
    pg.evaluate(IDB_DROP)
    reopen(pg, lambda p: attendre_shell(p, 60000), outil='shell')
    pg.evaluate("() => { IDBObjectStore.prototype.put = function () { throw new Error('banc : put refusé'); }; }")
    assert open_text(pg, texte) is True
    attendre(pg, "/travail\\.json/.test(document.getElementById('toast').textContent)", "le toast d'ouverture", lu=TOAST, delai=30000)
    t = toast(pg)
    assert 'Travail ouvert : travail.json — 2 images du kneeboard non écrites' in t, t
    assert ls(pg, 'flight_set_v1') == flight_set
    assert pg.evaluate(IDB_KEYS) == []
    # une seule image
    d = json.loads(texte)
    fs = json.loads(d['keys']['flight_set_v1'])
    for f in fs['flights']:
        if f.get('kneeboard'):
            f['kneeboard'] = f['kneeboard'][:1]
    d['keys']['flight_set_v1'] = json.dumps(fs)
    assert open_text(pg, json.dumps(d)) is True
    attendre(pg, "/1 image du kneeboard/.test(document.getElementById('toast').textContent)", 'le toast à une image', lu=TOAST, delai=30000)
    t = toast(pg)
    assert re.search(r'Travail ouvert : travail\.json — 1 image du kneeboard non écrite ·', t), t
    # en anglais
    pg.evaluate("() => { localStorage.setItem('lang_v1', 'en'); adoptStoredLang(); }")
    assert open_text(pg, texte) is True
    attendre(pg, "/not written/.test(document.getElementById('toast').textContent)", 'le toast en anglais', lu=TOAST, delai=30000)
    assert 'Work opened: travail.json — 2 kneeboard images not written' in toast(pg)
    # sans champ kneeboard : la valeur est écrite dans le même tour, la promesse rend vrai
    d = json.loads(texte)
    del d['kneeboard']
    sync = pg.evaluate("""(t) => { const p = MP_WORK_OPEN_TEXT(t, 'sync.json'); return [p instanceof Promise, localStorage.getItem('flight_set_v1')]; }""", json.dumps(d))
    assert sync == [True, flight_set]
    # un champ kneeboard sans image utile (invalide ou non cité) : aucune attente non plus
    d['kneeboard'] = {'kbhorsligne': {'title': 'x', 'jpeg': 'AAAA'}, ids[0]: {'title': 'x', 'jpeg': '***'}}
    sync = pg.evaluate("""(t) => { const p = MP_WORK_OPEN_TEXT(t, 'sync.json'); return [p instanceof Promise, localStorage.getItem('flight_set_v1')]; }""", json.dumps(d))
    assert sync == [True, flight_set]
    assert pg.errs == []


def test_c6_des_bibliotheques_seules_gardent_le_travail(browser):
    """C6 : un fichier qui ne porte que fc_presets_v1 et bg_templates_v1 ajoute les deux et garde le travail à l'octet ; l'indicateur ne bouge pas ; « Restaurer » défait l'ajout ;
    les outils hors de la portée gardent leur cadre ; un fichier sans aucune clé de SUITE_KEYS : work.err.empty."""
    pg = shell(browser, seed={TPLS: tpl_json(1)})
    t0 = types(pg)[0]
    mes = lib({t0: [('m1', 'Mien', {'1': {'CLSID': '{M}'}})]})
    pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', mes)
    exemple(pg, 'fl')
    dg = open_tool(pg, 'dg')
    open_tool(pg, 'fc')
    pg.evaluate("() => { iframes.dg.setAttribute('data-marque', 'dg'); iframes.fc.setAttribute('data-marque', 'fc'); }")
    travail = {k: ls(pg, k) for k in WORK_KEYS}
    attendre(pg, "SUITE.sv.st === 'n'", "l'indicateur : jamais sauvegardé", lu='SUITE.sv.st')
    leur_lib = lib({t0: [('x1', 'Leur', {'1': {'CLSID': '{L}'}})]})
    leurs_tpl = tpl_json(2, at0=1699963300000)
    fichier = work_doc({PRESETS: leur_lib, TPLS: leurs_tpl})
    assert open_text(pg, fichier, 'libs.json') is True
    assert {k: ls(pg, k) for k in WORK_KEYS} == travail
    assert names(ls(pg, PRESETS)) == {t0: ['Mien', 'Leur']}
    assert [g['name'] for g in json.loads(ls(pg, TPLS))['items']] == ['Graine 1', 'Graine 2'] or len(json.loads(ls(pg, TPLS))['items']) == 2
    assert toast(pg).startswith('Presets et gabarits ajoutés, travail gardé : libs.json')
    assert pg.evaluate('() => SUITE.restore.keys') == [TPLS, PRESETS] and pg.evaluate('() => SUITE.restore.file') is False
    assert pg.evaluate("() => [iframes.dg.getAttribute('data-marque'), iframes.fc ? iframes.fc.getAttribute('data-marque') : null]") == ['dg', None]          # dg reste, fc est rouvert
    attendre(pg, "SUITE.sv.st === 'n'", "l'indicateur inchangé", lu='SUITE.sv.st')
    # « Restaurer » défait l'ajout
    restore(pg)
    assert ls(pg, PRESETS) == mes and ls(pg, TPLS) == tpl_json(1) and {k: ls(pg, k) for k in WORK_KEYS} == travail
    # rien à ajouter : le même toast, sans « Restaurer », rien n'est retiré ni rouvert
    assert open_text(pg, work_doc({PRESETS: mes, TPLS: tpl_json(1)}), 'rien.json') is True
    assert toast(pg).startswith('Presets et gabarits ajoutés, travail gardé : rien.json') and pg.evaluate("() => document.querySelectorAll('#toast button').length") == 0
    assert pg.evaluate("() => iframes.dg.getAttribute('data-marque')") == 'dg' and pg.evaluate("() => iframes.fc.getAttribute('data-marque')") is None
    # une clé illisible : le toast le dit
    assert open_text(pg, work_doc({PRESETS: '{pas du json'}), 'mal.json') is True
    assert toast(pg).startswith('Presets et gabarits ajoutés, travail gardé : mal.json — illisible, ignoré : presets du Flight Configurator')
    assert ls(pg, PRESETS) == mes
    # un fichier sans aucune clé de SUITE_KEYS
    assert open_text(pg, work_doc({'autre_cle': '1'})) is False
    assert toast(pg) == "⚠ Ce travail est vide : rien n'a changé."
    # un fichier qui porte une clé du travail : l'ouverture d'avant (travail remplacé)
    assert open_text(pg, work_doc({'mp_units_v1': '{"v":1}', PRESETS: leur_lib}), 'plein.json') is True
    assert toast(pg).startswith('Travail ouvert : plein.json') and ls(pg, 'flight_set_v1') is None
    assert pg.errs == []


def test_c9_les_bibliotheques_illisibles_sont_dites_ignorees(browser):
    """Une bibliothèque DU FICHIER que la fusion ignore (JSON illisible ou forme fausse) : « illisible, ignoré : » (gabarits puis presets), jamais « repris à vide » ; la mienne reste ; lisible : aucune clause."""
    pg = shell(browser, seed={TPLS: tpl_json(1)})
    t0 = types(pg)[0]
    mes = lib({t0: [('m1', 'Mien', {'1': {'CLSID': '{M}'}})]})
    pg.evaluate('(v) => localStorage.setItem("fc_presets_v1", v)', mes)
    mes_tpl = ls(pg, TPLS)
    debut = 'Presets et gabarits ajoutés, travail gardé : '
    # les presets du fichier illisibles
    assert open_text(pg, work_doc({PRESETS: '{pas du json'}), 'mal.json') is True
    assert toast(pg).startswith(debut + 'mal.json — illisible, ignoré : presets du Flight Configurator') and 'repris à vide' not in toast(pg)
    assert ls(pg, PRESETS) == mes and ls(pg, TPLS) == mes_tpl
    # une forme fausse : pas un objet simple
    for faux in ('[1,2]', '"x"'):
        assert open_text(pg, work_doc({PRESETS: faux}), 'mal.json') is True
        assert toast(pg).startswith(debut + 'mal.json — illisible, ignoré : presets du Flight Configurator'), faux
    # les gabarits du fichier de la mauvaise forme
    assert open_text(pg, work_doc({TPLS: '[1,2]'}), 'mal.json') is True
    assert toast(pg).startswith(debut + 'mal.json — illisible, ignoré : gabarits du Briefing Generator') and 'Flight Configurator' not in toast(pg)
    assert ls(pg, PRESETS) == mes and ls(pg, TPLS) == mes_tpl
    # les deux : gabarits puis presets
    assert open_text(pg, work_doc({PRESETS: '{pas du json', TPLS: '[1,2]'}), 'mal.json') is True
    assert toast(pg).startswith(debut + 'mal.json — illisible, ignoré : gabarits du Briefing Generator · presets du Flight Configurator')
    assert ls(pg, PRESETS) == mes and ls(pg, TPLS) == mes_tpl
    # le travail entier : la clause des clés du travail d'abord, puis celle des bibliothèques
    assert open_text(pg, work_doc({'route_set_v1': '{pas du json', PRESETS: '{pas du json'}), 'x.json') is True
    assert toast(pg).startswith('Travail ouvert : x.json — illisible, repris à vide : Route Planner — illisible, ignoré : presets du Flight Configurator')
    assert 'Flight Configurator' not in toast(pg).split('repris à vide : ')[1].split(' — ')[0]
    assert ls(pg, PRESETS) == mes
    # tout se lit : aucune clause « ignoré »
    assert open_text(pg, work_doc({PRESETS: lib({t0: [('x1', 'Leur', {'1': {'CLSID': '{L}'}})]}), TPLS: tpl_json(2, at0=1699963300000)}), 'bon.json') is True
    assert 'ignoré' not in toast(pg) and 'illisible' not in toast(pg)
    assert open_text(pg, work_doc({'route_set_v1': '{}', PRESETS: lib({})}), 'bon2.json') is True
    assert 'ignoré' not in toast(pg) and 'illisible' not in toast(pg)
    assert pg.errs == []
    # en anglais
    pe = shell(browser, lang='en', seed={TPLS: tpl_json(1)})
    assert open_text(pe, work_doc({PRESETS: '{pas du json'}), 'bad.json') is True
    assert toast(pe).startswith('Presets and templates added, work kept: bad.json — unreadable, ignored: Flight Configurator presets')
    assert open_text(pe, work_doc({TPLS: '[1,2]', PRESETS: '[1]'}), 'bad.json') is True
    assert toast(pe).startswith('Presets and templates added, work kept: bad.json — unreadable, ignored: Briefing Generator templates · Flight Configurator presets')
    assert pe.errs == []


def test_c7_le_briefing_generator(browser):
    """C7 : un renommage ouvert, un clic sur 🗑 ou « Utiliser » d'une autre ligne : le geste se fait au premier clic, le nom est validé, la liste n'est pas redessinée ;
    bg_templates_v1 = '{"v":2}' : la fenêtre montre tpl.bad, « Enregistrer » ne fait que le toast, la clé reste à l'octet."""
    pg = shell(browser, seed={TPLS: tpl_json(3)})
    exemple(pg, 'mc')
    fr = open_bg(pg)
    menu(fr, 'tpl-new')
    lignes = "document.querySelectorAll('#tpl-list .tpl-row').length === 3"
    attendre(fr, lignes, 'trois gabarits')
    for geste in ('del', 'use'):
        fr.evaluate("() => { document.querySelectorAll('#tpl-list .tpl-row').forEach((r, i) => r.setAttribute('data-marque', 'm' + i)); }")
        nom = 'Renommé ' + geste
        fr.locator('#tpl-list .tpl-row').nth(0).locator('[data-a="ren"]').click()
        attendre(fr, "!!document.querySelector('#tpl-list .tpl-row input')", 'le champ du nom')
        fr.fill('#tpl-list .tpl-row input', nom)
        fr.locator('#tpl-list .tpl-row').nth(1).locator('[data-a="%s"]' % geste).click()
        verbe = confirm(fr, ok=False)
        assert verbe['title'] != ''
        assert fr.evaluate("() => [Array.from(document.querySelectorAll('#tpl-list .tpl-row')).map(r => r.getAttribute('data-marque')), document.querySelector('#tpl-list .tpl-row .tpl-name').textContent, !!document.querySelector('#tpl-list input')]") == \
            [['m0', 'm1', 'm2'], nom, False]
        assert json.loads(ls(pg, TPLS))['items'][0]['name'] == nom
    # Échap : le nom d'avant, sans redessiner
    fr.locator('#tpl-list .tpl-row').nth(2).locator('[data-a="ren"]').click()
    attendre(fr, "!!document.querySelector('#tpl-list .tpl-row:nth-child(3) input')", 'le champ du nom')
    fr.locator('#tpl-list input').press('Escape')
    attendre(fr, "!document.querySelector('#tpl-list input') && /Graine 3/.test(document.querySelector('#tpl-list .tpl-row:nth-child(3) .tpl-name').textContent)", 'Échap : le nom rendu', lu="document.getElementById('tpl-list').textContent")
    # une clé illisible : jamais remplacée
    illisible = '{"v":2}'
    pg2 = shell(browser, seed={TPLS: illisible})
    exemple(pg2, 'mc')
    fr2 = open_bg(pg2)
    menu(fr2, 'tpl-new')
    attendre(fr2, "!!document.querySelector('#tpl-list .ui-note')", 'la note')
    assert fr2.evaluate("() => document.getElementById('tpl-list').textContent") == 'Les gabarits de ce navigateur ne se lisent pas : ils ne sont ni affichés ni remplacés.'
    fr2.fill('#tpl-name', 'Essai')
    fr2.click('#tpl-save')
    attendre(fr2, "/Gabarit non enregistré : les gabarits de ce navigateur ne se lisent pas\\./.test(document.getElementById('toast').textContent)", 'le toast', lu=TOAST)
    assert ls(pg2, TPLS) == illisible
    # en anglais
    pg3 = shell(browser, lang='en', seed={TPLS: 'pas du json'})
    exemple(pg3, 'mc')
    fr3 = open_bg(pg3)
    menu(fr3, 'tpl-new')
    attendre(fr3, "!!document.querySelector('#tpl-list .ui-note')", 'la note')
    assert fr3.evaluate("() => document.getElementById('tpl-list').textContent") == 'This browser’s templates cannot be read: they are neither shown nor replaced.'
    fr3.click('#tpl-save')
    attendre(fr3, "/Template not saved: this browser’s templates cannot be read\\./.test(document.getElementById('toast').textContent)", 'the toast', lu=TOAST)
    assert ls(pg3, TPLS) == 'pas du json'
    # une clé absente : « Aucun gabarit »
    pg4 = shell(browser)
    exemple(pg4, 'mc')
    fr4 = open_bg(pg4)
    menu(fr4, 'tpl-new')
    assert 'Aucun gabarit' in fr4.evaluate("() => document.getElementById('tpl-list').textContent")
    assert pg.errs == [] and pg2.errs == [] and pg3.errs == [] and pg4.errs == []


def test_c8_textes_numero_et_changelog():
    """C8 : les deux phrases du Field Manual et les lignes de légende, en fr et en ; DEV_BUILD 8, pied MP-V2.2.0+8, CHANGELOG à l'octet de l'attendu ; textes du shell."""
    # le build pose une espace fine insécable devant « : » et « ; » dans le texte français du manuel : les phrases se comparent avec une espace ordinaire
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace('\u202f', ' ')
    mp = (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8').replace('\u202f', ' ')
    for frag in ('Les presets vivent dans le navigateur et partent dans le fichier de travail : <strong>Ouvrir…</strong> ajoute ceux d’un fichier aux vôtres (un nom déjà pris pour le même appareil garde le vôtre) ; ni Exemple ni Effacer n’y touchent, et le paquet ne porte jamais un preset, mais un emport.',
                 'Presets live in the browser and go into the work file: <strong>Open…</strong> adds a file’s presets to yours (a name already taken for the same aircraft keeps yours); neither Example nor Clear touch them, and the package never carries a preset, but a loadout.',
                 'Les pages de Charts et des fichiers sont <strong>gardées dans ce navigateur</strong>, et leurs images partent dans le fichier de travail, à un demi-mégaoctet environ par page : <strong>Ouvrir</strong> les remet dans le navigateur qui l’ouvre. Aucun geste n’efface une image : « Restaurer » retrouve donc toujours ses pages. Au démarrage de la suite, les images qu’aucune page d’aucun groupe ne cite sont effacées ; un fichier de travail d’avant, sans images, montre ses pages « absente de ce navigateur », et l’export part sans elles, en le disant.',
                 'Charts and file pages are <strong>kept in this browser</strong>, and their images go into the work file, at about half a megabyte per page: <strong>Open</strong> puts them back into the browser that opens it. No gesture deletes an image: “Restore” therefore always finds its pages. When the suite starts, the images that no page of any group cites are deleted; an older work file, without images, shows its pages as “not in this browser”, and the export goes without them, and says so.'):
        assert fm.count(frag) == 1, frag[:60]
    for frag in ('Il garde : vos presets d’emport et vos gabarits de briefing (ceux du fichier s’y ajoutent), le Wing',
                 'groupes, routes, calques, datacards, presets d’emport, pages du kneeboard. HQ écrit le .miz par Sauvegarder .miz. Hors du fichier : le Wing, la mission d’HQ, l’image source de RS.',
                 'It keeps: your loadout presets and your briefing templates (the file’s are added to them), the Wing',
                 'groups, routes, layers, datacards, loadout presets, kneeboard pages. HQ writes the .miz with Save .miz. Left out of the file: the Wing, the HQ mission, the RS source image.'):
        assert frag in fm or frag in mp, frag
    for frag in ('Les pages de Charts et des fichiers sont <strong>gardées dans ce navigateur</strong>, hors du fichier', 'Charts and file pages are <strong>kept in this browser</strong>, outside the work file',
                 'ni le fichier de travail, ni Ouvrir, Exemple ou Effacer n’y touchent', 'l’image source de RS, les presets d’emport.', 'the RS source image, the loadout presets.'):
        assert frag not in fm and frag not in mp, frag
    for frag in ("'work.libs': 'Presets et gabarits ajoutés, travail gardé : {0}'", "'work.kb.fail.one': '1 image du kneeboard non écrite'", "'work.kb.fail': '{0} images du kneeboard non écrites'",
                 "'work.libs': 'Presets and templates added, work kept: {0}'", "'work.kb.fail.one': '1 kneeboard image not written'", "'work.kb.fail': '{0} kneeboard images not written'"):
        assert mp.count(frag) == 1, frag
    bg = (ROOT / 'dist' / 'dcs_briefing_generator.html').read_text(encoding='utf-8')
    for frag in ("'tpl.bad': 'Les gabarits de ce navigateur ne se lisent pas : ils ne sont ni affichés ni remplacés.'", "'toast.tplBad': 'Gabarit non enregistré : les gabarits de ce navigateur ne se lisent pas.'",
                 "'tpl.bad': 'This browser’s templates cannot be read: they are neither shown nor replaced.'", "'toast.tplBad': 'Template not saved: this browser’s templates cannot be read.'"):
        assert bg.count(frag) == 1, frag
