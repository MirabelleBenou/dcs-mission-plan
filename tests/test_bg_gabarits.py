"""Les gabarits du Briefing Generator : « Ouvrir ▾ › Enregistrer comme gabarit… » garde la trame du briefing (format, classification, terrains, plan radio, menaces, missions) sous un nom, « Nouveau depuis un gabarit… » en repart,
la même fenêtre renomme et supprime ; la clé bg_templates_v1 voyage dans le fichier de travail (Ouvrir ajoute sans retirer, ni Effacer ni un Exemple n'y touchent) et l'indicateur de sauvegarde la compte.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM et les fichiers, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py), jamais une durée.
C3 la règle du gabarit, C4 Utiliser, C5 la liste, C6 le fichier, C7 l'indicateur, C8 l'écran."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
KEY = 'bg_templates_v1'
STATE_KEY = 'briefing_state_v2'
IMG = 'data:image/png;base64,iVBORw0KGgo='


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


def shell(br, w, h, lang='fr', seed=None, touch=False):
    """Le shell, sans exemple ; seed : { clé: texte } posées avant le chargement (une seule fois par onglet)."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), accept_downloads=True, **kw)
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


def open_bg(pg):
    pg.evaluate("() => MP_OPEN_MODULE('bg')")
    fr = attendre_outil(pg, 'bg', delai=60000)
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 1 && !previewTimer", "l'aperçu affiché", delai=30000)
    return fr


def bg_example(br, w=1280, h=800, lang='fr', touch=False, seed=None):
    """Le shell, l'exemple « mc » chargé, le Briefing Generator ouvert."""
    pg = shell(br, w, h, lang, seed=seed, touch=touch)
    exemple(pg, 'mc')
    return pg, open_bg(pg)


def menu(fr, k):
    """La rangée « Gabarits » de la section 01 EN-TÊTE (lot mp-lde-fichiers), puis le bouton k : la fenêtre des gabarits s'ouvre."""
    fr.evaluate("() => { const d = document.querySelector('#editor > details.ed-section[data-section=\"header\"]'); d.open = true; }")
    fr.click('#bg-%s' % k)
    attendre(fr, "!document.getElementById('tpl-modal').hidden", 'la fenêtre des gabarits ouverte')


def confirm(fr, ok=True):
    """La confirmation (askConfirm) : rend { title, text, verb, danger } puis ferme par le verbe ou par Annuler."""
    attendre(fr, "(() => { const c = document.getElementById('ui-confirm'); return !!c && !c.hidden; })()", 'la confirmation ouverte')
    lu = fr.evaluate("""() => ({ title: document.getElementById('ui-confirm-title').textContent, text: document.getElementById('ui-confirm-text').textContent,
        verb: document.getElementById('ui-confirm-ok').textContent, danger: document.getElementById('ui-confirm-ok').classList.contains('danger') })""")
    fr.click('#ui-confirm-ok' if ok else '#ui-confirm-cancel')
    attendre(fr, "document.getElementById('ui-confirm').hidden", 'la confirmation fermée')
    return lu


def stored(fr):
    raw = fr.evaluate("(k) => localStorage.getItem(k)", KEY)
    return raw, (json.loads(raw) if raw else None)


def names(fr):
    return [g['name'] for g in (stored(fr)[1] or {'items': []})['items']]


def after(fr, ms):
    """Le temps a passé : Date.now() dépasse ms (deux gabarits n'ont jamais le même at)."""
    attendre(fr, 'Date.now() > arg', "l'horloge a dépassé %d" % ms, arg=ms)


def save_as(fr, name, replace=None):
    """Enregistrer sous `name` ; replace = True / False : la confirmation de remplacement est attendue et répondue ; rend son contenu."""
    fr.fill('#tpl-name', name)
    n = fr.evaluate("() => showToast._n || 0")
    fr.click('#tpl-save')
    lu = None
    if replace is not None:
        lu = confirm(fr, replace)
    if replace is not False:
        attendre(fr, "(showToast._n || 0) > arg", 'le toast « enregistré »', arg=n)
    return lu


def toast(fr):
    return fr.evaluate("() => { const e = document.querySelector('.toast.show'); return e ? e.textContent : ''; }")


def rows(fr):
    return fr.evaluate("() => [...document.querySelectorAll('#tpl-list .tpl-row')].map(r => ({ id: r.dataset.id, name: r.querySelector('.tpl-name') ? r.querySelector('.tpl-name').textContent : null, sum: r.querySelector('.ui-note').textContent }))")


def save_work(pg):
    pg.evaluate('() => window.MP_WORK_SAVE()')
    with pg.expect_download(timeout=30000) as dl:
        pg.click('#mp-work-go')
    return Path(dl.value.path()).read_text(encoding='utf-8')


def forget(pg):
    """Le toast « Restaurer » d'un premier geste est encore vivant : l'oublier, pour que la portée du suivant soit la sienne seule."""
    pg.evaluate("() => { SUITE.restore = null; }")


def reopen_bg(pg):
    """Après un Ouvrir du shell : le Briefing Generator rouvert, calme."""
    fr = attendre_outil(pg, 'bg', delai=60000)
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 1 && !previewTimer", "l'aperçu affiché", delai=30000)
    return fr


def expected_template(defaults, s):
    """La règle 2 écrite à la main, sur l'état s (un dict lu en JSON) et les défauts."""
    e = copy.deepcopy(defaults)
    e['meta']['format'] = s['meta']['format']
    e['meta']['classification'] = s['meta']['classification']
    e['mission']['farp'] = copy.deepcopy(s['mission']['farp'])
    e['mission']['threats'] = copy.deepcopy(s['mission']['threats'])
    e['radioPlan'] = copy.deepcopy(s['radioPlan'])
    for p in e['radioPlan']['aircraftPlans']:
        p['image'] = ''
    e['phases'] = []
    for ph in s['phases']:
        ph = copy.deepcopy(ph)
        ph['objective'] = ''
        ph['flightPlan'] = ''
        ph['images'] = []
        ph.pop('mapImage', None)
        e['phases'].append(ph)
    return e


# ---------------------------------------------------------------------------------------------------------------------------
def test_c3_la_regle_du_gabarit(browser):
    """C3 : Exemple « mc », Enregistrer → un gabarit, `data` égal à la règle 2 écrite à la main ; ce qui date la mission est vide, aucune image dans la clé ; la clé est compacte."""
    pg, fr = bg_example(browser)
    # des images partout où elles peuvent être, pour que « aucune image » ait un sens
    fr.evaluate("""(img) => {
        state.sitac.mapImage = img; state.cover.mapImage = img; state.photos.push({ title: 'p', img: img, caption: '' });
        state.annexes.push({ title: 'a', img: img, caption: '' }); state.charts.push({ title: 'c', img: img, caption: '' });
        state.phases[0].images.push({ title: 'i', data: img, caption: '' }); state.phases[1].mapImage = img;
        state.radioPlan.aircraftPlans[0].image = img; state.cover.title = 'T'; state.sitac.metar = 'LCRA 221000Z 27010KT'; state.meta.docRef = 'REF';
        state.mission.objectives = ['x']; state.mission.targets = [{ num: '1', nature: 'n', position: 'p', remark: 'r' }]; state.roster.groups = [{ id: 'g' }];
        persistState(); }""", IMG)
    live = fr.evaluate("() => JSON.parse(JSON.stringify(state))")
    defaults = fr.evaluate("() => JSON.parse(JSON.stringify(DEFAULTS))")
    menu(fr, 'tpl-save')
    assert fr.input_value('#tpl-name') == 'STEPPE WIND — type'
    assert fr.evaluate("() => document.activeElement.id") == 'tpl-name'
    fr.click('#tpl-save')
    attendre(fr, "tplList().length === 1", 'un gabarit écrit')
    raw, o = stored(fr)
    assert raw == json.dumps(o, separators=(',', ':'), ensure_ascii=False), 'la clé est une chaîne JSON compacte'
    assert list(o) == ['v', 'items'] and o['v'] == 1 and len(o['items']) == 1
    g = o['items'][0]
    assert list(g) == ['id', 'name', 'at', 'data'] and re.fullmatch(r'[0-9a-z]{10}', g['id']) and g['name'] == 'STEPPE WIND — type' and isinstance(g['at'], int)
    d = g['data']
    assert d == expected_template(defaults, live)
    assert len(d['phases']) == 3 and len(d['radioPlan']['items']) == 5 and len(d['mission']['farp']) == 2 and d['mission']['threats'] == live['mission']['threats'] and d['mission']['threats']['tanks'] != ''
    assert d['meta']['operation'] == d['meta']['date'] == d['meta']['mission'] == d['meta']['time'] == d['meta']['docRef'] == '' and d['sitac']['metar'] == '' and d['sitac']['mapImage'] == ''
    assert d['mission']['objectives'] == [] and d['mission']['targets'] == [] and d['charts'] == [] and d['annexes'] == [] and d['photos'] == [] and d['roster']['groups'] == []
    assert d['cover'] == {'title': '', 'narrative': '', 'mapImage': ''}
    assert all(ph['objective'] == '' and ph['flightPlan'] == '' and ph['images'] == [] and 'mapImage' not in ph for ph in d['phases'])
    assert all(ph['title'] and ph['aircraft'] and ph['subgroup'] for ph in d['phases']) and any(ph['execution'] for ph in d['phases'])
    assert all(p['image'] == '' for p in d['radioPlan']['aircraftPlans'])
    assert 'data:image' not in raw
    assert toast(fr) == 'Gabarit « STEPPE WIND — type » enregistré.'
    # sans opération : « type » seul ; en anglais : « standard »
    fr.evaluate("() => { state.meta.operation = '  '; }")
    fr.click('#tpl-close')
    menu(fr, 'tpl-save')
    assert fr.input_value('#tpl-name') == 'type'
    assert pg.errs == []


def test_c3_nom_anglais(browser):
    pg, fr = bg_example(browser, lang='en')
    menu(fr, 'tpl-save')
    assert fr.input_value('#tpl-name') == 'STEPPE WIND — standard'
    fr.fill('#tpl-name', '   ')
    fr.press('#tpl-name', 'Enter')
    attendre(fr, "tplList().length === 1", 'un gabarit écrit par Entrée')
    assert names(fr) == ['Template'] and toast(fr) == 'Template “Template” saved.'
    fr.click('#tpl-close')
    fr.evaluate("() => { state.meta.operation = ''; }")
    menu(fr, 'tpl-save')
    assert fr.input_value('#tpl-name') == 'standard'
    assert pg.errs == []


def test_c3_nom_vide_en_francais(browser):
    pg, fr = bg_example(browser)
    menu(fr, 'tpl-save')
    fr.fill('#tpl-name', '')
    fr.click('#tpl-save')
    attendre(fr, "tplList().length === 1", 'un gabarit écrit')
    assert names(fr) == ['Gabarit']


# ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('fmt', ['simple', 'full'])
def test_c4_utiliser(browser, fmt):
    """C4 : un briefing modifié, « Utiliser » → confirmation ; Annuler ne change rien ; le verbe → l'état de la règle 3, l'aperçu redessiné, briefing_state_v2 écrit, le format suivi."""
    pg, fr = bg_example(browser)
    if fr.evaluate("() => state.meta.format") != fmt:
        fr.evaluate("(f) => setFormat(f)", fmt)
    menu(fr, 'tpl-save')
    save_as(fr, 'Trame')
    g = stored(fr)[1]['items'][0]
    # le briefing change : opération, une mission de plus, un autre format, un autre numéro de mission courante
    other = 'full' if fmt == 'simple' else 'simple'
    fr.evaluate("(o) => { setFormat(o); state.meta.operation = 'AUTRE'; state.meta.date = '2001-01-01'; state.sitac.metar = 'M'; currentPhaseIdx = 2; renderEditorBindings(); renderPreview(); persistState(); }", other)
    attendre(fr, '!previewTimer', "l'aperçu refait")
    avant = fr.evaluate("() => JSON.stringify(state)")
    fr.click('#tpl-list [data-a="use"]')
    lu = confirm(fr, False)
    assert lu == {'title': 'Nouveau briefing depuis « Trame » ?', 'text': 'Le briefing en cours est remplacé. Sauvegardez le travail d’abord pour le garder.', 'verb': 'Utiliser', 'danger': False}
    assert fr.evaluate("() => JSON.stringify(state)") == avant and fr.evaluate("() => !document.getElementById('tpl-modal').hidden")
    fr.click('#tpl-list [data-a="use"]')
    confirm(fr, True)
    attendre(fr, "document.getElementById('tpl-modal').hidden && !previewTimer", 'la fenêtre fermée, le briefing remplacé')
    fait = fr.evaluate("""(data) => { const e = stateFromParsed(data); return { same: JSON.stringify(e) === JSON.stringify(state), state: JSON.parse(JSON.stringify(state)), idx: currentPhaseIdx,
        body: document.body.dataset.format, dot: document.getElementById('dsp-dot').hidden, stored: localStorage.getItem('briefing_state_v2') === JSON.stringify(state),
        prev: document.getElementById('preview').textContent, op: document.querySelector('[data-bind="meta.operation"]').value }; }""", g['data'])
    assert fait['same'] and fait['stored'] and fait['idx'] == 0
    assert fait['state']['meta']['operation'] == '' and fait['state']['meta']['date'] == '' and fait['state']['sitac']['metar'] == '' and fait['state']['meta']['format'] == fmt == fait['body']
    assert len(fait['state']['phases']) == 3 and [p['title'] for p in fait['state']['phases']] == [p['title'] for p in g['data']['phases']]
    assert fait['dot'] == (fmt == 'simple')                     # le point ambre de « Affichage » : format Avancé
    assert 'AUTRE' not in fait['prev'] and fait['op'] == ''
    assert toast(fr) == 'Nouveau briefing depuis « Trame ».'
    assert fr.evaluate("() => document.getElementById('preview').querySelectorAll('.page').length") >= 1
    assert pg.errs == []


def test_c4_les_normalisations_de_loadstate_sont_partagees(browser):
    """Règle 3 : un gabarit d'avant (classification d'un ancien nom, exécution en texte, format absent) passe par les mêmes normalisations que la lecture du stockage."""
    pg, fr = bg_example(browser)
    r = fr.evaluate("""() => {
        const parsed = { meta: { classification: 'CONFIDENTIEL DÉFENSE' }, phases: [{ title: 'M', execution: 'a\\nb', mapImage: 'data:image/png;base64,AA', threatLevel: 'Élevé' }], photos: [{ title: 'x' }], mission: { targets: [{ num: 3 }] } };
        const a = stateFromParsed(JSON.parse(JSON.stringify(parsed)));
        localStorage.setItem(STORAGE_KEY, JSON.stringify(parsed)); const keep = state; loadState(); const b = state; state = keep;
        return { eq: JSON.stringify(a) === JSON.stringify(b), fmt: a.meta.format, ph: a.phases[0], cls: a.meta.classification, photo: a.photos[0], tg: a.mission.targets[0] }; }""")
    assert r['eq'] and r['fmt'] == 'full' and r['ph']['threatLevel'] == 'high' and 'mapImage' not in r['ph'] and r['ph']['images'][0]['data'] == 'data:image/png;base64,AA'
    assert r['photo'] == {'title': 'x', 'img': '', 'caption': ''} and r['tg'] == {'num': '3', 'nature': '', 'position': '', 'remark': ''}
    assert isinstance(r['ph']['execution'], list)


# ---------------------------------------------------------------------------------------------------------------------------
def test_c5_la_liste(browser):
    """C5 : remplacer (même id, at neuf, en tête ; Annuler : rien), renommer (Entrée valide, Échap annule, nom pris refusé), supprimer (confirmation, la clé retirée au dernier), stockage plein."""
    pg, fr = bg_example(browser)
    menu(fr, 'tpl-save')
    save_as(fr, 'Alpha')
    a0 = stored(fr)[1]['items'][0]
    after(fr, a0['at'])
    save_as(fr, 'Beta')
    assert names(fr) == ['Beta', 'Alpha']
    assert [r['name'] for r in rows(fr)] == ['Beta', 'Alpha']
    # remplacer : même nom à la casse et aux espaces près
    raw0 = stored(fr)[0]
    fr.evaluate("() => { state.meta.classification = 'secret'; }")
    lu = save_as(fr, '  aLPHA ', replace=False)
    assert lu == {'title': 'Remplacer le gabarit « Alpha » ?', 'text': 'Sa trame devient celle du briefing en cours.', 'verb': 'Remplacer', 'danger': False}
    assert stored(fr)[0] == raw0
    after(fr, stored(fr)[1]['items'][0]['at'])
    save_as(fr, '  aLPHA ', replace=True)
    o = stored(fr)[1]
    assert [g['name'] for g in o['items']] == ['Alpha', 'Beta'] and o['items'][0]['id'] == a0['id'] and o['items'][0]['at'] > a0['at'] and len(o['items']) == 2
    assert o['items'][0]['data']['meta']['classification'] == 'secret' and a0['data']['meta']['classification'] != 'secret'
    assert toast(fr) == 'Gabarit « Alpha » enregistré.'
    assert [r['name'] for r in rows(fr)] == ['Alpha', 'Beta']
    # renommer : le champ en place, sélectionné
    alpha = o['items'][0]
    fr.click('#tpl-list [data-id="%s"] [data-a="ren"]' % alpha['id'])
    attendre(fr, "document.activeElement.matches('#tpl-list input.ui-in')", 'le nom devient un champ, le focus dedans')
    sel = fr.evaluate("() => { const i = document.activeElement; return [i.selectionStart, i.selectionEnd, i.value.length, i.value]; }")
    assert sel == [0, 5, 5, 'Alpha']
    fr.page.keyboard.type('Zeta')
    fr.page.keyboard.press('Escape')
    attendre(fr, "!document.querySelector('#tpl-list input')", 'Échap annule le renommage')
    assert names(fr) == ['Alpha', 'Beta'] and fr.evaluate("() => !document.getElementById('tpl-modal').hidden")
    fr.click('#tpl-list [data-id="%s"] [data-a="ren"]' % alpha['id'])
    attendre(fr, "document.activeElement.matches('#tpl-list input.ui-in')", 'le champ')
    n = fr.evaluate("() => showToast._n || 0")
    fr.page.keyboard.type(' bETA ')
    fr.page.keyboard.press('Enter')
    attendre(fr, "document.querySelector('#tpl-list input').getAttribute('aria-invalid') === 'true'", 'un nom pris est refusé (aria-invalid)')
    assert names(fr) == ['Alpha', 'Beta'] and (fr.evaluate("() => showToast._n || 0") == n)
    fr.page.keyboard.press('Control+A')
    fr.page.keyboard.type('Gamma')
    assert fr.evaluate("() => document.querySelector('#tpl-list input').hasAttribute('aria-invalid')") is False
    fr.page.keyboard.press('Enter')
    attendre(fr, "!document.querySelector('#tpl-list input') && tplList()[0].name === 'Gamma'", 'Entrée valide')
    g = stored(fr)[1]['items'][0]
    assert g['id'] == alpha['id'] and g['at'] == alpha['at'] and names(fr) == ['Gamma', 'Beta']
    # vide ou inchangé : rien ; la perte du focus valide
    fr.click('#tpl-list [data-id="%s"] [data-a="ren"]' % alpha['id'])
    attendre(fr, "document.activeElement.matches('#tpl-list input.ui-in')", 'le champ')
    fr.page.keyboard.press('Control+A')
    fr.page.keyboard.press('Backspace')
    fr.page.keyboard.press('Enter')
    attendre(fr, "!document.querySelector('#tpl-list input')", 'un nom vide ne change rien')
    assert names(fr) == ['Gamma', 'Beta']
    fr.click('#tpl-list [data-id="%s"] [data-a="ren"]' % alpha['id'])
    attendre(fr, "document.activeElement.matches('#tpl-list input.ui-in')", 'le champ')
    fr.page.keyboard.type('Delta')
    fr.focus('#tpl-name')
    attendre(fr, "!document.querySelector('#tpl-list input') && tplList()[0].name === 'Delta'", 'la perte du focus valide')
    # supprimer : Annuler ne retire rien, le verbe retire la ligne ; la dernière retire la clé
    fr.click('#tpl-list [data-id="%s"] [data-a="del"]' % alpha['id'])
    lu = confirm(fr, False)
    assert lu == {'title': 'Supprimer le gabarit « Delta » ?', 'text': 'Il disparaît de ce navigateur ; un fichier de travail sauvegardé le garde.', 'verb': 'Supprimer', 'danger': True}
    assert names(fr) == ['Delta', 'Beta']
    fr.click('#tpl-list [data-id="%s"] [data-a="del"]' % alpha['id'])
    confirm(fr, True)
    attendre(fr, "tplList().length === 1", 'la ligne est partie')
    assert names(fr) == ['Beta'] and toast(fr) == 'Gabarit supprimé.' and [r['name'] for r in rows(fr)] == ['Beta']
    # stockage plein : toast d'erreur, clé inchangée
    raw = stored(fr)[0]
    fr.evaluate("() => { window.__setItem = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'bg_templates_v1') throw new DOMException('full', 'QuotaExceededError'); return window.__setItem.apply(this, arguments); }; }")
    n = fr.evaluate("() => showToast._n || 0")
    save_as(fr, 'Plein', replace=None)
    attendre(fr, "(showToast._n || 0) > arg", 'le toast', arg=n)
    assert toast(fr) == 'Gabarit non enregistré : le stockage du navigateur est plein.' and stored(fr)[0] == raw
    assert [r['name'] for r in rows(fr)] == ['Beta']
    fr.evaluate("() => { Storage.prototype.setItem = window.__setItem; }")
    fr.click('#tpl-list [data-a="del"]')
    confirm(fr, True)
    attendre(fr, "tplList().length === 0", 'la dernière ligne est partie')
    assert fr.evaluate("(k) => localStorage.getItem(k)", KEY) is None
    assert fr.evaluate("() => document.querySelector('#tpl-list .ui-note').textContent") == 'Aucun gabarit. Préparez un briefing type, puis « Enregistrer ».'
    assert pg.errs == []


def test_c5_le_nom_est_du_texte(browser):
    """Un nom n'est jamais du HTML ni un motif de remplacement : la ligne, le toast et la confirmation le montrent tel quel."""
    pg, fr = bg_example(browser)
    menu(fr, 'tpl-save')
    nom = '<b>x</b> $& {0}'
    save_as(fr, nom)
    assert names(fr) == [nom] and [r['name'] for r in rows(fr)] == [nom] and toast(fr) == 'Gabarit « %s » enregistré.' % nom
    assert fr.evaluate("() => document.querySelectorAll('#tpl-list b').length") == 0
    fr.click('#tpl-list [data-a="use"]')
    assert confirm(fr, False)['title'] == 'Nouveau briefing depuis « %s » ?' % nom


# ---------------------------------------------------------------------------------------------------------------------------
def test_c6_le_fichier(browser):
    """C6 : deux gabarits A, B → Sauvegarder les porte ; A remplacé, B supprimé, un C nommé B ; Ouvrir → C, A (le mien), B (2) ; un fichier sans la clé : rien ; Restaurer ; Effacer, Exemple et Tout effacer n'y touchent pas ; une clé illisible : la mienne."""
    pg, fr = bg_example(browser)
    menu(fr, 'tpl-save')
    save_as(fr, 'A')
    a = stored(fr)[1]['items'][0]
    after(fr, a['at'])
    save_as(fr, 'B')
    b = stored(fr)[1]['items'][0]
    after(fr, b['at'])
    texte = save_work(pg)
    f = json.loads(texte)
    assert f['keys'][KEY] == stored(fr)[0] and list(f['keys'])[-1] == KEY
    # A réenregistré (plus récent), B supprimé, un C neuf nommé B
    save_as(fr, 'A', replace=True)
    a2 = stored(fr)[1]['items'][0]
    assert a2['id'] == a['id'] and a2['at'] > b['at']
    fr.click('#tpl-list [data-id="%s"] [data-a="del"]' % b['id'])
    confirm(fr, True)
    attendre(fr, "tplList().length === 1", 'B est parti')
    after(fr, a2['at'])
    save_as(fr, 'B')
    c = stored(fr)[1]['items'][0]
    assert c['id'] not in (a['id'], b['id']) and names(fr) == ['B', 'A']
    avant = stored(fr)[0]
    fr.click('#tpl-close')
    # Ouvrir ce fichier
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    fr = reopen_bg(pg)
    o = stored(fr)[1]
    assert [g['name'] for g in o['items']] == ['B', 'A', 'B (2)']
    assert [g['id'] for g in o['items']] == [c['id'], a['id'], b['id']]
    assert o['items'][1]['at'] == a2['at'] and o['items'][2]['at'] == b['at'] and o['items'][2]['data'] == b['data']
    raw_fusion = stored(fr)[0]
    assert raw_fusion == json.dumps(o, separators=(',', ':'), ensure_ascii=False)
    # « Restaurer » juste après l'ouverture : la clé d'avant
    attendre(pg, "(() => { const r = SUITE.restore; return !!r && r.keys.indexOf('bg_templates_v1') >= 0 && r.ref !== null && !r.pending; })()", 'la restauration prête, la clé dans sa portée', delai=30000)
    pg.evaluate("() => document.querySelector('.toast-action').click()")
    attendre(pg, "localStorage.getItem('bg_templates_v1') === arg", 'la clé d\'avant', arg=avant, delai=30000)
    # le même fichier encore : de nouveau fusionné ; une seconde ouverture ne change plus rien (la clé sort de la portée)
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    attendre(pg, "localStorage.getItem('bg_templates_v1') === arg", 'la fusion', arg=raw_fusion, delai=30000)
    reopen_bg(pg)
    forget(pg)
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    assert pg.evaluate("() => SUITE.restore.keys.indexOf('bg_templates_v1')") == -1 and pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    fr = reopen_bg(pg)
    # un fichier sans la clé : les gabarits restent, hors de la portée
    sans = json.loads(texte)
    del sans['keys'][KEY]
    forget(pg)
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "sans.json")', json.dumps(sans)) is True
    assert pg.evaluate("() => SUITE.restore.keys.indexOf('bg_templates_v1')") == -1 and pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    fr = reopen_bg(pg)
    # un fichier dont la clé est illisible : la mienne, le toast nomme le Briefing Generator
    mauvais = json.loads(texte)
    mauvais['keys'][KEY] = 'pas du json'
    forget(pg)
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "mauvais.json")', json.dumps(mauvais)) is True
    assert pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    assert 'Briefing Generator' in pg.evaluate("() => document.getElementById('toast').textContent")
    assert pg.evaluate("() => SUITE.restore.keys.indexOf('bg_templates_v1')") == -1
    fr = reopen_bg(pg)
    # un autre Exemple, « Effacer » du BG : inchangés
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    assert pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    fr = reopen_bg(pg)
    fr.click('#btn-reset')
    confirm(fr, True)
    attendre(fr, "state.meta.operation === '' && state.phases.length === 0", 'le briefing effacé')
    assert pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    # « Tout effacer » du Flight Configurator
    pg.evaluate("() => MP_OPEN_MODULE('fc')")
    fc = attendre_outil(pg, 'fc', delai=60000)
    fc.click('#btn-clear')
    attendre(fc, "(() => { const c = document.getElementById('ui-confirm'); return !!c && !c.hidden; })()", 'la fenêtre « Tout effacer »')
    fc.click('#ui-confirm-ok')
    attendre(fc, "document.getElementById('ui-confirm').hidden", 'la fenêtre fermée')
    assert pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == raw_fusion
    assert pg.errs == []


def test_c6_la_fusion(browser):
    """La règle 12, une seule fonction du shell : cas limites (illisible, égalité, noms pris, suffixes, tri, clé retirée)."""
    pg = shell(browser, 1280, 800)

    def L(*items):
        return json.dumps({'v': 1, 'items': [{'id': i, 'name': n, 'at': at, 'data': {'k': n}} for (i, n, at) in items]}, separators=(',', ':'), ensure_ascii=False)

    def m(mine, theirs):
        return pg.evaluate("([a, b]) => suiteLibMerge(a, b)", [mine, theirs])

    def ns(raw):
        return None if raw is None else [(g['id'], g['name']) for g in json.loads(raw)['items']]
    assert m(None, None) is None
    assert m(None, 'pas du json') is None and m('pas du json', 'pas du json') == 'pas du json'
    assert m(L(('a', 'A', 5)), 'pas du json') == L(('a', 'A', 5)) and m(L(('a', 'A', 5)), '{"v":2,"items":[]}') == L(('a', 'A', 5)) and m(L(('a', 'A', 5)), '{"v":1}') == L(('a', 'A', 5))
    assert m(None, L(('a', 'A', 5))) == L(('a', 'A', 5))
    assert m('{"v":1,"items":[]}', '{"v":1,"items":[]}') is None
    assert ns(m('pas du json', L(('a', 'A', 5)))) == [('a', 'A')]
    # même id : le plus récent prend sa place ; à égalité, le mien
    r = json.loads(m(L(('a', 'A', 5)), L(('a', 'A2', 6))))
    assert [(g['name'], g['at']) for g in r['items']] == [('A2', 6)]
    r = json.loads(m(L(('a', 'A', 5)), L(('a', 'A2', 5))))
    assert [(g['name'], g['at']) for g in r['items']] == [('A', 5)]
    r = json.loads(m(L(('a', 'A', 7)), L(('a', 'A2', 6))))
    assert [(g['name'], g['at']) for g in r['items']] == [('A', 7)]
    # un autre id, un nom pris (sans casse, espaces de bord retirés) : le premier suffixe libre, après les miens
    assert ns(m(L(('a', 'B', 5), ('c', 'B (2)', 4)), L(('b', 'b', 9)))) == [('b', 'b (3)'), ('a', 'B'), ('c', 'B (2)')]
    assert ns(m(L(('a', 'B', 5)), L(('b', '  B', 9), ('c', 'b', 8)))) == [('b', 'B (2)'), ('c', 'b (3)'), ('a', 'B')]
    # le tri : at décroissant, à égalité l'ordre d'arrivée (les miens d'abord, puis ceux du fichier dans son ordre)
    assert ns(m(L(('a', 'A', 3), ('b', 'B', 1)), L(('c', 'C', 3), ('d', 'D', 2), ('e', 'E', 1)))) == [('a', 'A'), ('c', 'C'), ('d', 'D'), ('b', 'B'), ('e', 'E')]
    # idempotence : le même fichier deux fois
    once = m(L(('a', 'A', 3)), L(('b', 'B', 1)))
    assert m(once, L(('b', 'B', 1))) == once
    # la forme des gabarits : un élément mal formé est laissé
    assert ns(m(None, json.dumps({'v': 1, 'items': [{'id': 'a', 'name': 'A', 'at': 1, 'data': {}}, {'id': 'b'}, 5, None]}))) == [('a', 'A')]


def test_c6_aucun_nom_deux_fois(browser):
    """Règle 12 complétée : le nom du fichier est nettoyé (vide : Gabarit) ; un gabarit du fichier qui en remplace un des miens avec un nom pris par un AUTRE prend un suffixe ; aucun nom deux fois (sans casse)."""
    pg = shell(browser, 1280, 800)

    def L(*items):
        return json.dumps({'v': 1, 'items': [{'id': i, 'name': n, 'at': at, 'data': {'k': n}} for (i, n, at) in items]}, separators=(',', ':'), ensure_ascii=False)

    def m(a, b):
        return [(g['id'], g['name']) for g in json.loads(pg.evaluate("([a, b]) => suiteLibMerge(a, b)", [a, b]))['items']]
    # a remplacé par une version plus récente dont le nom est celui de b : suffixe
    assert m(L(('a', 'A', 1), ('b', 'B', 2)), L(('a', ' b ', 5))) == [('a', 'b (2)'), ('b', 'B')]
    # un nom vide devient Gabarit, le suivant (2)
    assert m(None, L(('a', '   ', 3), ('b', '', 2))) == [('a', 'Gabarit'), ('b', 'Gabarit (2)')]
    # une version plus récente qui garde son propre nom : pas de suffixe
    assert m(L(('a', 'A', 1)), L(('a', 'a', 5))) == [('a', 'a')]
    res = m(L(('a', 'A', 1), ('b', 'B', 2), ('c', 'C', 3)), L(('a', 'c', 9), ('b', 'C', 8), ('d', 'a', 7), ('e', 'A (2)', 6)))
    noms = [n.strip().lower() for _, n in res]
    assert len(noms) == len(set(noms)), res


def test_c8_pluriel_et_zero(browser):
    """Règle 6 : en anglais seul 1 est singulier (0 missions, 0 frequencies) ; en français 0 et 1 sont singuliers."""
    pg, fr = bg_example(browser, lang='en')
    r = fr.evaluate("() => [0, 1, 2].map(n => tplSummary({ at: 0, data: { meta: { format: 'full' }, phases: new Array(n), radioPlan: { items: new Array(n) } } }))")
    assert [x.split(' · ')[1:3] for x in r] == [['0 missions', '0 frequencies'], ['1 mission', '1 frequency'], ['2 missions', '2 frequencies']]
    fr.evaluate("() => setLang('fr')")
    r = fr.evaluate("() => [0, 1, 2].map(n => tplSummary({ at: 0, data: { meta: { format: 'full' }, phases: new Array(n), radioPlan: { items: new Array(n) } } }))")
    assert [x.split(' · ')[1:3] for x in r] == [['0 mission', '0 fréquence'], ['1 mission', '1 fréquence'], ['2 missions', '2 fréquences']]


def test_c4_une_exception_laisse_l_etat(browser):
    """Règle 3 : « Utiliser » qui échoue laisse `state` intact et montre le toast d'échec."""
    pg, fr = bg_example(browser)
    menu(fr, 'tpl-save')
    save_as(fr, 'Trame')
    avant = fr.evaluate("() => JSON.stringify(state)")
    fr.evaluate("() => { window.__sfp = stateFromParsed; stateFromParsed = () => { throw new Error('boum'); }; }")
    fr.click('#tpl-list [data-a="use"]')
    confirm(fr, True)
    attendre(fr, "document.querySelector('.toast.show') && document.querySelector('.toast.show').textContent.indexOf('échoué') >= 0", 'le toast d\'échec')
    assert fr.evaluate("() => JSON.stringify(state)") == avant and fr.evaluate("() => !document.getElementById('tpl-modal').hidden")
    fr.evaluate("() => { stateFromParsed = window.__sfp; }")


def test_c6_hors_de_la_portee_des_groupes(browser):
    """Règle 10 : la clé est une bibliothèque (SUITE_LIBS, les dernières de SUITE_KEYS), d'aucun groupe ni de GS_CONTENT_KEYS ; un Exemple ne la retire pas ; la table des outils la dit au BG."""
    pg = shell(browser, 1280, 800)
    lu = pg.evaluate("""() => ({ keys: SUITE_KEYS, libs: SUITE_LIBS, tool: SUITE_KEY_TOOL.bg_templates_v1, groups: [SUITE_GROUPS.mc.keys, SUITE_GROUPS.fl.keys], settings: SUITE_SETTINGS,
        gs: typeof GS_CONTENT_KEYS !== 'undefined' ? GS_CONTENT_KEYS : null })""")
    assert KEY in lu['libs'] and lu['libs'] == ['bg_templates_v1', 'fc_presets_v1'] and lu['tool'] == 'bg' and all(KEY not in g for g in lu['groups']) and KEY not in lu['settings'] and (lu['gs'] is None or KEY not in lu['gs'])
    if lu['gs']:
        assert lu['keys'] == lu['gs'] + ['briefing_state_v2', 'recon_state_v1'] + lu['libs']


# ---------------------------------------------------------------------------------------------------------------------------
def tpl_json(n=2, at0=1699963200000):
    """Un gabarit minimal mais lisible (la clé telle que le BG l'écrit)."""
    items = [{'id': 'seed%06d' % i, 'name': 'Graine %d' % (i + 1), 'at': at0 - i * 1000, 'data': {'meta': {'format': 'simple'}, 'phases': [{'title': 'M'}], 'radioPlan': {'items': [{}, {}]}}} for i in range(n)]
    return json.dumps({'v': 1, 'items': items}, separators=(',', ':'), ensure_ascii=False)


def test_c7_l_indicateur(browser):
    """C7 : stockage vierge, un gabarit seul → vide ; un travail sauvegardé (s) puis un gabarit ajouté → u ; rouvrir le même fichier sans changement des gabarits → s."""
    pg = shell(browser, 1280, 800, seed={KEY: tpl_json(1)})
    attendre(pg, "!!document.querySelector('#btn-work-save .mp-sv-word') && document.querySelector('#btn-work-save .mp-sv-word').hidden && SUITE.sv.st === 'vide'", 'un gabarit seul : vide (aucun mot sous « Sauvegarder »)', lu="[SUITE.sv.st, (document.querySelector('#btn-work-save .mp-sv-word') || {}).outerHTML]", delai=15000, polling=100)
    assert pg.evaluate("() => suiteSaveState()") == 'vide'
    # un travail, sauvegardé : s ; le gabarit est dans le fichier
    exemple(pg, 'mc')
    attendre(pg, "SUITE.sv.st === 'n'", 'jamais sauvegardé', delai=15000, polling=100)
    texte = save_work(pg)
    assert KEY in json.loads(texte)['keys']
    attendre(pg, "SUITE.sv.st === 's'", 'sauvegardé', delai=15000, polling=100)
    # un gabarit de plus, enregistré par le Briefing Generator : u
    fr = open_bg(pg)
    menu(fr, 'tpl-save')
    save_as(fr, 'Nouveau')
    attendre(pg, "SUITE.sv.st === 'u'", 'un gabarit ajouté : non sauvegardé', lu='SUITE.sv.st', delai=15000, polling=100)
    # le fichier d'avant, sans changement des gabarits (celui-ci en porte un de moins : la fusion ne retire rien et ajoute ce qu'il porte) : s une fois calme
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai.json")', texte) is True
    reopen_bg(pg)
    attendre(pg, "SUITE.sv.st === 's'", 'le fichier rouvert sans changement des gabarits : sauvegardé', lu='SUITE.sv.st', delai=30000, polling=100)
    # sauvegarder de nouveau puis rouvrir ce fichier-là : les gabarits n'ont pas changé, s
    texte2 = save_work(pg)
    attendre(pg, "SUITE.sv.st === 's'", 'sauvegardé', delai=15000, polling=100)
    assert pg.evaluate('(t) => window.MP_WORK_OPEN_TEXT(t, "essai2.json")', texte2) is True
    reopen_bg(pg)
    attendre(pg, "SUITE.sv.st === 's' && document.querySelector('#btn-work-save .mp-sv-word').dataset.st === 's' && !document.querySelector('#btn-work-save .mp-sv-word').hidden", 'rouvert sans changement : sauvegardé', lu="[SUITE.sv.st, document.querySelector('#btn-work-save .mp-sv-word').dataset.st]", delai=30000, polling=100)
    assert pg.evaluate("() => localStorage.getItem('bg_templates_v1')") == json.loads(texte2)['keys'][KEY]
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('w,h,touch', [(1280, 800, False), (390, 844, True)])
def test_c8_l_ecran(browser, w, h, touch):
    """C8 : la barre (Ouvrir… simple) et la rangée Gabarits de la section 01 EN-TÊTE (le titre, deux boutons ; Tab les parcourt), la fenêtre sans débord, la ligne (trois boutons sur la ligne du nom à 1 280, sous le nom à 390) ; en anglais les textes et la date."""
    pg, fr = bg_example(browser, w, h, touch=touch, seed={KEY: tpl_json(2)})
    # « Ouvrir… » de la barre est un bouton simple (le travail entier) : plus de menu, plus de gabarits dedans
    bar = fr.evaluate("() => { const b = document.getElementById('btn-load'); return [b.getAttribute('aria-haspopup'), !!b.querySelector('.dsp-chev'), b.textContent.trim(), !!document.getElementById('op-panel')]; }")
    assert bar == [None, False, 'Ouvrir…', False], bar
    # la rangée « Gabarits » de la section 01 EN-TÊTE : le titre, deux boutons neufs
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open = true; }")
    lu = fr.evaluate("() => [...document.querySelectorAll('#bg-tpl-row > *')].map(e => [e.tagName, e.id, e.textContent.trim()])")
    assert [(x[0], x[1]) for x in lu] == [('DIV', ''), ('BUTTON', 'bg-tpl-new'), ('BUTTON', 'bg-tpl-save')], lu
    assert [x[2] for x in lu] == ['Gabarits', 'Nouveau depuis un gabarit…', 'Enregistrer comme gabarit…'] and not any('.json' in x[2] for x in lu)
    # la rangée tient à l'écran
    box = fr.evaluate("() => { const r = document.getElementById('bg-tpl-row').getBoundingClientRect(); return [r.left, r.right, innerWidth]; }")
    assert box[0] >= 0 and box[1] <= box[2]
    fr.focus('#bg-tpl-new')
    fr.page.keyboard.press('Tab')
    assert fr.evaluate("() => document.activeElement.id") == 'bg-tpl-save'
    fr.page.keyboard.press('Shift+Tab')
    assert fr.evaluate("() => document.activeElement.id") == 'bg-tpl-new'
    fr.page.keyboard.press('Enter')                                  # tpl-new : le focus sur le premier « Utiliser »
    attendre(fr, "!document.getElementById('tpl-modal').hidden", 'la fenêtre ouverte')
    assert fr.evaluate("() => document.activeElement.getAttribute('data-a') + '/' + document.activeElement.closest('[data-id]').dataset.id") == 'use/seed000000'
    sans = fr.evaluate("() => { const p = document.querySelector('#tpl-modal .ui-panel'); return [p.scrollWidth, p.clientWidth, document.documentElement.scrollWidth, document.documentElement.clientWidth]; }")
    assert sans[0] <= sans[1] and sans[2] <= sans[3]
    g = fr.evaluate("""() => [...document.querySelectorAll('#tpl-list .tpl-row')].map(r => { const q = s => r.querySelector(s).getBoundingClientRect(), b = [...r.querySelectorAll('button')].map(x => x.getBoundingClientRect());
        return { name: [q('.tpl-name').top, q('.tpl-name').bottom], txt: [q('.tpl-txt').top, q('.tpl-txt').bottom], tops: b.map(x => x.top), bottoms: b.map(x => x.bottom), n: b.length, row: r.getBoundingClientRect().width }; })""")
    assert len(g) == 2
    for r in g:
        assert r['n'] == 3 and max(r['tops']) - min(r['tops']) <= 2
        if w >= 1000:
            assert r['tops'][0] < r['name'][1] and r['bottoms'][0] > r['name'][0], r          # sur la même ligne que le nom
        else:
            assert min(r['tops']) >= r['txt'][1] - 2, r                                         # sous le nom
    rs = rows(fr)
    assert rs[0]['name'] == 'Graine 1' and re.fullmatch(r'Standard · 1 mission · 2 fréquences · 14 nov\. 2023', rs[0]['sum']), rs
    # le focus rend au bouton de la rangée à la fermeture
    fr.page.keyboard.press('Escape')
    attendre(fr, "document.getElementById('tpl-modal').hidden", 'Échap ferme la fenêtre')
    assert fr.evaluate("() => document.activeElement.id") == 'bg-tpl-new'
    # le piège du focus : Tab depuis le dernier bouton revient à la croix
    menu(fr, 'tpl-new')
    fr.evaluate("() => { const b = [...document.querySelectorAll('#tpl-modal button')].filter(x => x.getClientRects().length); b[b.length - 1].focus(); }")
    fr.page.keyboard.press('Tab')
    assert fr.evaluate("() => document.activeElement.id") == 'tpl-close'
    fr.page.keyboard.press('Escape')
    # la fenêtre vide : le focus sur la croix
    fr.evaluate("() => localStorage.removeItem('bg_templates_v1')")
    menu(fr, 'tpl-new')
    assert fr.evaluate("() => document.activeElement.id") == 'tpl-close'
    fr.page.keyboard.press('Escape')
    # anglais : la langue change menu et fenêtre ouverts
    fr.evaluate("(v) => localStorage.setItem('bg_templates_v1', v)", tpl_json(1))
    fr.evaluate("(y) => { const o = JSON.parse(localStorage.getItem('bg_templates_v1')); o.items[0].at = new Date(y, 11, 7, 12).getTime(); o.items.push({ id: 'old0000000', name: 'Vieux', at: new Date(y - 1, 11, 7, 12).getTime(), data: o.items[0].data }); localStorage.setItem('bg_templates_v1', JSON.stringify(o)); }",
                datetime_year())
    fr.evaluate("() => setLang('en')")
    attendre(fr, "document.querySelector('#bg-tpl-row .ui-impbox-t').textContent.trim() === 'Templates'", 'la rangée se recompose en anglais')
    assert fr.evaluate("() => [...document.querySelectorAll('#bg-tpl-row button')].map(e => e.textContent.trim())") == ['New from a template…', 'Save as template…']
    assert fr.evaluate("() => document.getElementById('btn-load').textContent.trim()") == 'Open…'
    fr.click('#bg-tpl-new')
    attendre(fr, "!document.getElementById('tpl-modal').hidden", 'la fenêtre ouverte')
    tx = fr.evaluate("() => [...document.querySelectorAll('#tpl-modal .ui-title, #tpl-modal .ui-lbl, #tpl-modal .ui-note:not(.tpl-row .ui-note), #tpl-save, #tpl-modal [data-a=\"use\"]')].map(e => e.textContent)")
    assert tx[0] == 'Templates' and 'Save this briefing as a template' in tx and 'Keeps: format, classification, airfields, radio plan, threats, missions (title, aircraft, subgroup, execution, notes).' in tx
    assert 'Empties: operation, no., date, time, reference, cover, SITAC, METAR, objectives, targets, crews, images.' in tx and 'My templates' in tx and 'Save' in tx and 'Use' in tx
    assert 'Templates go with “Save”. “Open…” adds a file’s templates without removing yours; “Clear” and “Example” leave them alone.' in tx
    rs = rows(fr)
    assert [r['sum'] for r in rs] == ['Standard · 1 mission · 2 frequencies · Dec 7', 'Standard · 1 mission · 2 frequencies · Dec 7, %d' % (datetime_year() - 1)], rs
    assert fr.evaluate("() => document.querySelector('#tpl-modal [data-a=\"ren\"]').getAttribute('aria-label')") == 'Rename' and fr.evaluate("() => document.querySelector('#tpl-modal [data-a=\"del\"]').title") == 'Delete'
    assert fr.evaluate("() => document.getElementById('tpl-close').getAttribute('aria-label')") == 'Close'
    fr.click('#tpl-list [data-a="use"]')
    lu = confirm(fr, False)
    assert lu == {'title': 'New briefing from “Graine 1”?', 'text': 'The current briefing is replaced. Save the work first to keep it.', 'verb': 'Use', 'danger': False}
    fr.click('#tpl-list [data-a="del"]')
    lu = confirm(fr, False)
    assert lu == {'title': 'Delete the template “Graine 1”?', 'text': 'It is removed from this browser; a saved work file keeps it.', 'verb': 'Delete', 'danger': True}
    fr.fill('#tpl-name', 'graine 1')
    fr.click('#tpl-save')
    lu = confirm(fr, False)
    assert lu == {'title': 'Replace the template “Graine 1”?', 'text': 'Its frame becomes that of the current briefing.', 'verb': 'Replace', 'danger': False}
    fr.fill('#tpl-name', 'New one')
    fr.click('#tpl-save')
    attendre(fr, "tplList().length === 3", 'un gabarit de plus')
    assert toast(fr) == 'Template “New one” saved.'
    fr.click('#tpl-list [data-a="use"]')
    confirm(fr, True)
    attendre(fr, "document.getElementById('tpl-modal').hidden", 'la fenêtre fermée')
    assert toast(fr) == 'New briefing from “New one”.'
    fr.evaluate("() => localStorage.removeItem('bg_templates_v1')")
    menu(fr, 'tpl-new')
    fr.evaluate("() => setLang('fr')")
    attendre(fr, "document.querySelector('#tpl-list .ui-note').textContent === 'Aucun gabarit. Préparez un briefing type, puis « Enregistrer ».' && document.getElementById('tpl-title').textContent === 'Gabarits'", 'la fenêtre ouverte se recompose en français')
    assert pg.errs == []


def datetime_year():
    import datetime
    return datetime.date.today().year


def test_c8_le_pied_de_l_editeur(browser):
    """Règle 8 : le pied de l'éditeur parle du travail et des gabarits, dans les deux langues."""
    pg, fr = bg_example(browser)
    assert fr.evaluate("() => document.querySelector('[data-i18n=\"editor.exportTip\"]').textContent") == 'Sauvegardez le travail pour garder le briefing et vos gabarits'
    fr.evaluate("() => setLang('en')")
    assert fr.evaluate("() => document.querySelector('[data-i18n=\"editor.exportTip\"]').textContent") == 'Save the work to keep the briefing and your templates'


def test_c9_field_manual_et_legende():
    """Règles 15 et 16 : le paragraphe du chapitre du BG et les deux lignes de la légende de « Par où commencer », dans les deux langues."""
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    mp = (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8')
    for frag in ('<h4 class="lang-block" data-lang="fr">Les gabarits</h4>', '<h4 class="lang-block" data-lang="en">Templates</h4>'):
        assert fm.count(frag) == 1, frag
    for frag in ('garde la trame du briefing en cours sous un nom', 'format, classification, terrains, plan radio, menaces et missions (titre, appareil, sous-groupe, déroulé, notes).',
                 'ni <strong>Effacer</strong> ni un exemple n’y touchent.',
                 'keeps the frame of the current briefing under a name', 'format, classification, airfields, radio plan, threats and missions (title, aircraft, subgroup, execution, notes).',
                 'neither <strong>Clear</strong> nor an example touches them.'):
        assert frag in fm, frag
    for frag in ('vos presets d’emport et vos gabarits de briefing (ceux du fichier s’y ajoutent), le Wing', 'briefing, gabarits, composition de RS',
                 'your loadout presets and your briefing templates (the file’s are added to them), the Wing', 'briefing, templates, RS composition'):
        assert frag in fm or frag in mp, frag
