"""HQ applique le départ du Flight Configurator (base et places) à un vol déjà dans la mission, avec la case Route ; un paquet sans base garde le départ de la mission ;
le dernier paquet chargé remplace sans message les vols de même nom des paquets déjà chargés ; un paquet dont tous les vols sont écrits sort de la liste ;
un vol créé ne change pas. Le .miz est fabriqué (tests/miz_fixture.py) puis modifié ici ; les paquets sont écrits ici ; HQ s'ouvre par le shell, sans réseau ;
le .miz sauvegardé est relu en texte. Deux lancements du navigateur : les vols existants (A), puis les vols créés et les paquets (B), le .miz rouvert entre deux scénarios."""
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# --- la base du paquet : Abu al-Duhur (Syrie), ses places de data/parkings.json ---
PARKINGS = json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres']['Syria']
BASE = next(a for a in PARKINGS if a[0] == 1)
BASE_ID, BASE_NAME, BASE_X, BASE_Y = BASE[0], BASE[1], BASE[2], BASE[3]


def stand(sid):
    s = next(p for p in BASE[4] if p[1] == sid)
    return {'parking': s[0], 'parking_id': s[1], 'x': s[2], 'y': s[3]}


S26, S25, S24, S23 = stand('26'), stand('25'), stand('24'), stand('23')
FOUR = [S26, S25, S24, S23]
MARK_TASK = 'MARQUE_TACHE'
LOAD = {'chaff': 0, 'flare': 128, 'fuel': '1929', 'gun': 100, 'pylons': {}}


def pt(x, y, name=None, **kw):
    p = {'type': 'Turning Point', 'action': 'Turning Point', 'x': x, 'y': y, 'alt': 500, 'alt_type': 'BARO', 'speed': 50, 'task': {'id': 'ComboTask', 'params': {'tasks': {}}}}
    if name:
        p['name'] = name
    p.update(kw)
    return p


def departure(start='parking', stands=FOUR):
    if start in ('air', 'ground'):
        return {'start': start, 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': []}
    return {'start': start, 'airdromeId': BASE_ID, 'airdrome': BASE_NAME, 'x': BASE_X, 'y': BASE_Y, 'stands': stands}


def flight(name='HIND', unit='HIND-1', route=None, dep=None, want=S26, fuel='1929', coalition='blue', utype='Mi-8MT'):
    return {'groupName': name, 'coalition': coalition, 'groupFrequency': None,
            'route': {'points': route or {'1': pt(100, 200), '2': pt(300, 500, 'WP2')}}, 'departure': dep or departure(),
            'units': [{'name': unit, 'type': utype, 'callsign': 'Enfield11', 'liveryId': 'standard', 'radios': None,
                       'payload': dict(LOAD, fuel=fuel), 'stand': want, 'AddPropAircraft': {}}]}


def package(*flights):
    return {'format': 'dcs-flight-package-v2', 'createdAt': '2026-12-19T00:00:00.000Z', 'createdBy': 'test', 'theatre': 'Syria', 'missionDate': '1985-06-15', 'flights': list(flights)}


# --- le .miz : celui de la fabrique, un repère sur le point 1 de HIND, des appareils posés sur des places ---
def make_miz(path, hind_on=None, caesar_on=None, hind_keys=False):
    """hind_on / caesar_on : une place {x, y} où poser l'unité de HIND / de CAESAR ; hind_keys : HIND-1 porte déjà heading, psi, parking, parking_id, alt_type et speed (valeurs d'ailleurs)."""
    miz_fixture.make(str(path))
    src = zipfile.ZipFile(path)
    items = {n: src.read(n) for n in src.namelist()}
    src.close()
    text = items['mission'].decode('utf-8')
    ind = ' ' * 44
    old = ind + '["speed"] = 50,\n'
    assert text.count(old) == 1
    text = text.replace(old, old + ind + '["ETA"] = 123,\n' + ind + '["ETA_locked"] = true,\n' + ind + '["name"] = "MARQUE_P1",\n', 1)
    task = '["task"] = { ["id"] = "ComboTask", ["params"] = { ["tasks"] = {}, }, },'
    mark = ('["task"] = { ["id"] = "ComboTask", ["params"] = { ["tasks"] = { [1] = { ["enabled"] = true, ["auto"] = false, ["id"] = "WrappedAction", ["number"] = 1, '
            '["params"] = { ["action"] = { ["id"] = "Script", ["params"] = { ["command"] = "%s", }, }, }, }, }, }, },' % MARK_TASK)
    i = text.index(task)       # le premier : le point 1 de HIND
    text = text[:i] + mark + text[i + len(task):]

    def move(name, sx, sy, place):
        nonlocal text
        k = text.index('["name"] = "%s"' % name)
        a = text.index('["x"] = %s,' % sx, k)
        text = text[:a] + '["x"] = %r,' % place['x'] + text[a + len('["x"] = %s,' % sx):]
        b = text.index('["y"] = %s,' % sy, k)
        text = text[:b] + '["y"] = %r,' % place['y'] + text[b + len('["y"] = %s,' % sy):]
    if hind_on:
        move('HIND-1', 100, 200, hind_on)
    if caesar_on:
        move('CAESAR-1', 300, 400, caesar_on)
    if hind_keys:
        k = text.index('["name"] = "HIND-1"')
        a = text.index('["onboard_num"]', k)
        pad = ' ' * 40
        extra = ''.join(pad + l + '\n' for l in ['["heading"] = 1.5,', '["psi"] = -1.5,', '["parking"] = 9,', '["parking_id"] = "9",', '["alt_type"] = "RADIO",', '["speed"] = 5,'])
        text = text[:a] + extra.lstrip() + pad + text[a:]
    items['mission'] = text.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


# --- une lecture du texte Lua de la mission (tables, nombres, chaînes, booléens) ---
def parse_lua(text):
    toks = re.findall(r'--[^\n]*|"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|[A-Za-z_]\w*|[{}\[\]=,;]', text)
    toks = [t for t in toks if not t.startswith('--')]
    pos = 0

    def value():
        nonlocal pos
        t = toks[pos]
        if t == '{':
            pos += 1
            d, n = {}, 0
            while toks[pos] != '}':
                if toks[pos] == '[':
                    pos += 1
                    k = value()
                    assert toks[pos] == ']'
                    pos += 2
                    d[k] = value()
                elif toks[pos + 1] == '=':
                    k = toks[pos]
                    pos += 2
                    d[k] = value()
                else:
                    n += 1
                    d[n] = value()
                if toks[pos] in (',', ';'):
                    pos += 1
            pos += 1
            return d
        pos += 1
        if t.startswith('"'):
            return json.loads(t)
        if t in ('true', 'false'):
            return t == 'true'
        return float(t) if re.search(r'[.eE]', t) else int(t)
    assert toks[0] == 'mission' and toks[1] == '='
    pos = 2
    return value()


def groups(mission):
    out = {}
    for side in mission['coalition'].values():
        for country in side['country'].values():
            for cat in ('helicopter', 'plane'):
                for g in country.get(cat, {}).get('group', {}).values():
                    out[g['name']] = g
    return out


def read_miz(path):
    text = zipfile.ZipFile(path).read('mission').decode('utf-8')
    return text, groups(parse_lua(text))


def unit_text(text, name):
    """Le texte de la table de l'unité `name` : de sa clé unitId à la fin de sa table."""
    i = text.index('["name"] = "%s"' % name)
    a = text.rfind('["unitId"]', 0, i)
    a = a if a >= 0 else i
    b = re.compile(r'-- end of \[\d+\]').search(text, i).start()      # la fin de la table de l'unité (celles de payload et d'AddPropAircraft portent un nom, pas un numéro)
    return text[a:b]


# --- le navigateur ---
def launch(p, tmp_path):
    shell = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
    br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
    ctx = br.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR', accept_downloads=True)
    pg = ctx.new_page()
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto(shell, wait_until='commit')
    pg.wait_for_selector('#card-hq', state='visible', timeout=20000)
    pg.click('#card-hq')
    pg.wait_for_selector('#iframe-hq', timeout=20000)
    hq = pg.query_selector('#iframe-hq').content_frame()
    hq.wait_for_selector('#miz-file-input', state='attached', timeout=20000)
    return br, pg, hq


def open_miz(hq, tmp_path, tag, **kw):
    """Efface la mission ouverte (les paquets et le compte rendu avec elle), puis ouvre un .miz neuf."""
    hq.evaluate("() => { if (_HQ_MIZ_CONTEXT) hqClearRun(true); setLang('fr'); }")
    attendre(hq, '!_HQ_MIZ_CONTEXT && _PK_LIST.length === 0 && CURRENT_LANG === "fr"', 'HQ sans mission, sans paquet, en français', lu='[!!_HQ_MIZ_CONTEXT, _PK_LIST.length, CURRENT_LANG]')
    miz = tmp_path / ('%s.miz' % tag)
    make_miz(miz, **kw)
    hq.set_input_files('#miz-file-input', str(miz))
    attendre(hq, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert', lu='[!!_HQ_MIZ_CONTEXT, !!HQ_SNAPSHOT, _mizLoading]')


def load_package(hq, tmp_path, name, pkg):
    f = tmp_path / name
    f.write_text(json.dumps(pkg), encoding='utf-8')
    n = hq.evaluate('_PK_LIST.length')
    hq.set_input_files('#pk-file-input', str(f))
    attendre(hq, '_PK_LIST.some(p => p.filename === arg)', 'le paquet %s dans la liste' % name, lu='_PK_LIST.map(p => p.filename)', arg=name)
    return n


def apply(hq):
    """Applique et rend les lignes du compte rendu : « classe|texte »."""
    attendre(hq, "(() => { const b = document.getElementById('pk-apply-btn'); return !!b && !b.disabled; })()", 'le bouton Appliquer actif', lu="document.getElementById('pk-apply-btn') ? document.getElementById('pk-apply-btn').disabled : 'absent'")
    hq.evaluate('_PK_REPORT = null')
    hq.evaluate("document.getElementById('pk-apply-btn').click()")
    attendre(hq, '_PK_REPORT !== null && !_PK_BUSY', 'le compte rendu posé, HQ au repos', lu='[_PK_REPORT !== null, _PK_BUSY]', delai=30000)
    return hq.evaluate('_PK_REPORT.lines.map(L => L.cls + "|" + L.text())')


def save(pg, hq, tmp_path, tag):
    hq.evaluate("document.getElementById('btn-save').click()")
    attendre(hq, "!!document.getElementById('fn-go')", 'la fenêtre du nom du fichier')
    out = tmp_path / ('sortie_%s.miz' % tag)
    with pg.expect_download(timeout=20000) as dl:
        hq.evaluate("document.getElementById('fn-go').click()")
    dl.value.save_as(str(out))
    return read_miz(out)


def run_one(pg, hq, tmp_path, tag, pkg, miz_kw=None, before=None):
    """Un scénario : .miz neuf, un paquet, éventuellement un geste avant d'appliquer ; rend (lignes du compte rendu, texte du .miz sauvegardé, groupes)."""
    open_miz(hq, tmp_path, tag, **(miz_kw or {}))
    load_package(hq, tmp_path, 'p.json', pkg)
    if before:
        before(hq)
    report = apply(hq)
    text, grp = save(pg, hq, tmp_path, tag)
    return report, text, grp


def points(g):
    return [g['route']['points'][k] for k in sorted(g['route']['points'])]


# ================= A : les vols déjà dans la mission =================
@needs_pw
def test_depart_vol_existant(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br, pg, hq = launch(p, tmp_path)
        try:
            # 1 — base ; le point 1 du paquet est celui de la mission (à plus de 3 km de la base)
            report, text, grp = run_one(pg, hq, tmp_path, 's1', package(flight()))
            pts = points(grp['HIND'])
            assert [q['type'] for q in pts] == ['TakeOffParking', 'Turning Point', 'Turning Point'], pts
            p1 = pts[0]
            assert (p1['action'], p1['airdromeId'], p1['x'], p1['y'], p1['alt'], p1['alt_type'], p1['speed']) == ('From Parking Area', BASE_ID, S26['x'], S26['y'], 0, 'BARO', 0)
            assert p1['name'] == 'MARQUE_P1' and p1['ETA'] == 123 and p1['ETA_locked'] is True      # le point 1 de la mission reste la base de l'entrée
            assert MARK_TASK in json.dumps(p1['task'])                                              # sa tâche aussi
            assert (pts[1]['x'], pts[1]['y']) == (100, 200) and pts[1]['action'] == 'Turning Point' and pts[2]['name'] == 'WP2'      # l'ancien point 1 : point 2, puis le point 2 du paquet
            u = grp['HIND']['units'][1]
            assert (u['x'], u['y'], u['parking'], u['parking_id'], u['alt'], u['alt_type'], u['speed']) == (S26['x'], S26['y'], S26['parking'], '26', 0, 'BARO', 0)
            assert u['psi'] == -u['heading'] and u['onboard_num'] == '011' and u['skill'] == 'Client'
            assert (grp['HIND']['x'], grp['HIND']['y']) == (S26['x'], S26['y'])
            ut = unit_text(text, 'HIND-1')
            for k in ('heading', 'psi', 'parking', 'parking_id', 'alt_type', 'speed'):
                assert ut.count('["%s"] =' % k) == 1, (k, ut)
            assert any(l.startswith('ok|') and 'départ %s, places 26, à froid' % BASE_NAME in l for l in report), report
            assert not any(l.startswith('w|') for l in report), report

            # 2 — le point 1 du paquet à moins de 3 km : il disparaît ; moteurs en route
            near = {'1': pt(BASE_X + 100, BASE_Y + 100, 'NEAR'), '2': pt(300, 500, 'WP2')}
            report, text, grp = run_one(pg, hq, tmp_path, 's2', package(flight(route=near, dep=departure('parkingHot'))))
            pts = points(grp['HIND'])
            assert [q['type'] for q in pts] == ['TakeOffParkingHot', 'Turning Point'] and pts[0]['action'] == 'From Parking Area Hot', pts
            assert pts[1]['name'] == 'WP2' and not any(q.get('name') == 'NEAR' for q in pts)
            assert any('moteurs en route' in l and l.startswith('ok|') for l in report), report

            # 3a — la place demandée est prise par un autre appareil : la plus proche des libres (25, à 41 m)
            report, text, grp = run_one(pg, hq, tmp_path, 's3a', package(flight()), miz_kw={'caesar_on': S26})
            u = grp['HIND']['units'][1]
            assert (u['parking'], u['parking_id'], u['x'], u['y']) == (S25['parking'], '25', S25['x'], S25['y'])
            assert points(grp['HIND'])[0]['x'] == S25['x']
            assert grp['CAESAR']['units'][1]['x'] == S26['x']          # l'autre groupe n'est pas touché
            # 3b — le groupe visé est déjà sur la place demandée : il la garde ; ses clés d'unité sont remplacées en place
            report, text, grp = run_one(pg, hq, tmp_path, 's3b', package(flight()), miz_kw={'hind_on': S26, 'hind_keys': True})
            u = grp['HIND']['units'][1]
            assert (u['parking'], u['parking_id'], u['alt_type'], u['speed']) == (S26['parking'], '26', 'BARO', 0) and u['heading'] != 1.5 and u['psi'] == -u['heading']
            ut = unit_text(text, 'HIND-1')
            for k in ('heading', 'psi', 'parking', 'parking_id', 'alt_type', 'speed', 'x', 'y'):
                assert ut.count('["%s"] =' % k) == 1, (k, ut)

            # 4 — aucune place libre (la seule place du paquet est prise) : le départ de la mission est gardé, le texte est celui-ci
            one = departure(stands=[S26])
            report, text, grp = run_one(pg, hq, tmp_path, 's4', package(flight(dep=one)), miz_kw={'caesar_on': S26})
            pts = points(grp['HIND'])
            assert pts[0]['type'] == 'Turning Point' and (pts[0]['x'], pts[0]['y']) == (100, 200) and pts[0]['name'] == 'MARQUE_P1'
            assert (grp['HIND']['units'][1]['x'], grp['HIND']['units'][1]['y']) == (100, 200) and 'parking' not in grp['HIND']['units'][1]
            assert 'w|⚠ HIND : aucune place libre à %s. Départ de la mission gardé (point 1 et places inchangés) ; libérez une place ou changez de base dans le Flight Configurator.' % BASE_NAME in report, report
            assert pts[-1]['name'] == 'WP2'      # la route, elle, s'applique

            # 5 — sans base (en vol), un point 1 différent : le point 1 de la mission reste ; le message est en anglais
            def english(h):
                h.evaluate("setLang('en')")
                attendre(h, 'CURRENT_LANG === "en"', 'HQ en anglais', lu='CURRENT_LANG')
            air = package(flight(dep=departure('air'), route={'1': pt(500, 600), '2': pt(300, 500, 'WP2')}, want=None))
            report, text, grp = run_one(pg, hq, tmp_path, 's5', air, before=english)
            pts = points(grp['HIND'])
            assert pts[0]['type'] == 'Turning Point' and (pts[0]['x'], pts[0]['y']) == (100, 200) and pts[0]['name'] == 'MARQUE_P1'
            assert 'w|⚠ HIND: the package has no departure base. Mission departure kept: waypoint 1 and stands unchanged.' in report, report
            assert 'parking' not in grp['HIND']['units'][1]

            # 6 — la case Route décochée : ni ligne « Départ », ni départ, ni route écrits ; le reste du paquet (l'emport) s'écrit
            seen = {}

            def sans_route(h):
                seen['avant'] = h.evaluate("document.querySelectorAll('#pk-list .pk-dep').length")
                h.evaluate("document.querySelector('#pk-list input[data-part=route]').click()")
                attendre(h, "!_PK_LIST[0].flights[0].chk.route && document.querySelectorAll('#pk-list .pk-dep').length === 0", 'la case Route décochée, plus de ligne Départ', lu="document.querySelectorAll('#pk-list .pk-dep').length")
            report, text, grp = run_one(pg, hq, tmp_path, 's6', package(flight(fuel='1111')), before=sans_route)
            assert seen['avant'] == 1
            assert len(points(grp['HIND'])) == 1 and points(grp['HIND'])[0]['type'] == 'Turning Point' and 'parking' not in grp['HIND']['units'][1]
            assert grp['HIND']['units'][1]['payload']['fuel'] == '1111'
            assert not any('départ' in l for l in report), report
        finally:
            br.close()


# ================= B : le vol créé, les paquets =================
@needs_pw
def test_vol_cree_paquets_et_places(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br, pg, hq = launch(p, tmp_path)
        try:
            def cocher(h):
                h.evaluate("document.querySelector('#pk-list input[data-pkc=create]').click()")
                attendre(h, '_PK_LIST[0].flights[0].create === true', 'la case Créer cochée', lu='_PK_LIST[0].flights[0].create')

            neuf = flight('NEUF', 'NEUF-1')
            # 7 — un vol créé : TakeOffParking, airdromeId, place ; l'ancien point 1 (à plus de 3 km) gardé en point 2 (comportement inchangé)
            report, text, grp = run_one(pg, hq, tmp_path, 's7', package(neuf), before=cocher)
            pts = points(grp['NEUF'])
            assert pts[0]['type'] == 'TakeOffParking' and pts[0]['airdromeId'] == BASE_ID and (pts[0]['x'], pts[0]['y']) == (S26['x'], S26['y'])
            assert [q['type'] for q in pts[1:]] == ['Turning Point', 'Turning Point'] and (pts[1]['x'], pts[1]['y']) == (100, 200)
            u = grp['NEUF']['units'][1]
            assert (u['parking'], u['parking_id'], u['alt'], u['speed']) == (S26['parking'], '26', 0, 0)
            assert any(l.startswith('ok|') and 'sur la place à %s (26)' % BASE_NAME in l for l in report), report

            # 8 — le scénario du constat : p1.json crée le vol et sort de la liste ; p2.json (base, autre carburant) s'applique sans conflit
            open_miz(hq, tmp_path, 's8')
            load_package(hq, tmp_path, 'p1.json', package(neuf))
            cocher(hq)
            rep1 = apply(hq)
            assert any(l.startswith('ok|') for l in rep1), rep1
            assert hq.evaluate('_PK_LIST.length') == 0                                                             # p1.json est sorti de la liste
            assert 'p1.json' in hq.evaluate("document.getElementById('pk-report').innerText")                      # le compte rendu reste affiché, liste vide
            load_package(hq, tmp_path, 'p2.json', package(flight('NEUF', 'NEUF-1', fuel='1500', want=S25)))
            assert hq.evaluate('document.querySelectorAll("#pk-list .ui-avert").length') == 0
            rep2 = apply(hq)
            assert not any('deux paquets' in l or 'visé par' in l or 'ignoré' in l for l in rep2), rep2
            assert any(l.startswith('ok|') and 'départ %s, places 25, à froid' % BASE_NAME in l for l in rep2), rep2
            assert hq.evaluate('_PK_LIST.length') == 0 and 'p2.json' in hq.evaluate("document.getElementById('pk-report').innerText")
            text, grp = save(pg, hq, tmp_path, 's8')
            u = grp['NEUF']['units'][1]
            assert u['payload']['fuel'] == '1500' and (u['parking'], u['parking_id']) == (S25['parking'], '25') and (u['x'], u['y']) == (S25['x'], S25['y'])
            assert points(grp['NEUF'])[0]['type'] == 'TakeOffParking' and (points(grp['NEUF'])[0]['x'], points(grp['NEUF'])[0]['y']) == (S25['x'], S25['y'])

            # 9 — deux paquets pour HIND, chargés l'un après l'autre : le premier sort, sans message ; c'est le second qui s'écrit
            open_miz(hq, tmp_path, 's9')
            load_package(hq, tmp_path, 'p1.json', package(flight(fuel='1000')))
            load_package(hq, tmp_path, 'p2.json', package(flight(fuel='2000'), flight('CAESAR', 'CAESAR-1', dep=departure('air'), route={'1': pt(300, 400), '2': pt(350, 450, 'WP2C')}, want=None, fuel='1701', utype='Mi-24P')))
            assert hq.evaluate('_PK_LIST.map(p => p.filename)') == ['p2.json']
            assert hq.evaluate('document.querySelectorAll("#pk-list .ui-avert").length') == 0
            report = apply(hq)
            assert not any(l.startswith('w|') for l in report) and not any('p1.json' in l for l in report), report
            text, grp = save(pg, hq, tmp_path, 's9')
            assert grp['HIND']['units'][1]['payload']['fuel'] == '2000'
            # variante : p1.json porte deux vols dont HIND ; il reste avec CAESAR seul
            open_miz(hq, tmp_path, 's9b')
            load_package(hq, tmp_path, 'p1.json', package(flight(fuel='1000'), flight('CAESAR', 'CAESAR-1', dep=departure('air'), route={'1': pt(300, 400), '2': pt(350, 450, 'WP2C')}, want=None, fuel='1701', utype='Mi-24P')))
            load_package(hq, tmp_path, 'p2.json', package(flight(fuel='2000')))
            assert hq.evaluate('_PK_LIST.map(p => [p.filename, p.flights.map(f => f.groupName)])') == [['p1.json', ['CAESAR']], ['p2.json', ['HIND']]]
            assert hq.evaluate('document.querySelectorAll("#pk-list .pk-flight").length') == 2
            report = apply(hq)
            assert not any(l.startswith('w|') for l in report), report
            assert hq.evaluate('_PK_LIST.length') == 0           # les deux paquets sont écrits : la liste est vide

            # 10 — un vol absent, « Créer » coché, la seule place du paquet prise dans la mission : pas créé, texte explicite, aucun « départ gardé »
            why = 'absent de la mission · aucune place libre à %s : vol non créé ; libérez une place dans la mission ou changez de base dans le Flight Configurator' % BASE_NAME
            open_miz(hq, tmp_path, 's10', caesar_on=S26)
            load_package(hq, tmp_path, 'p.json', package(flight('NEUF', 'NEUF-1', dep=departure(stands=[S26]))))
            cocher(hq)
            attendre(hq, "document.querySelector('#pk-list .pk-chint.pk-why')", 'la raison sous le vol', lu="document.getElementById('pk-list').innerText")
            assert hq.evaluate("document.querySelector('#pk-list .pk-chint.pk-why').textContent") == why
            report = apply(hq)
            assert any(l.startswith('a|') and why in l for l in report), report
            body = hq.evaluate('document.body.innerText')
            assert 'Départ de la mission gardé' not in body and 'Départ de la mission gardé' not in ' '.join(report)
            assert 'NEUF' not in hq.evaluate('_HQ_MIZ_CONTEXT.missionText') and hq.evaluate('_HQ_DIRTY') == 0
        finally:
            br.close()
