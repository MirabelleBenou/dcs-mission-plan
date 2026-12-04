"""Les retours à la ligne se voient dans les fiches (MP-V2.1.0+47). Briefing Generator : un retour à la ligne saisi dans une case de plusieurs lignes ou dans un élément de liste (points de situation, objectifs,
note des menaces, légende d'une photo, objectif et notes d'une phase, légende d'une image de phase, légende d'une annexe) donne deux lignes à l'aperçu, dans le clone de l'export PNG et à l'impression ; chaque élément
d'une liste est une case de plusieurs lignes (Entrée y insère une ligne, 1 à 6 lignes, qui grandit en tapant) ; l'aperçu de l'exemple, sans retour à la ligne, ne diffère de celui d'avant que par la classe.
Datacard Generator : l'Objectif et les Notes sur deux lignes dans le clone de l'export (PNG, kneeboard) et à l'impression.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
PNG_1PX = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082')

# la mesure d'un élément : ses lignes (les hauteurs distinctes des boîtes de son texte) et sa hauteur de mise en page (offsetHeight : sans l'échelle de l'aperçu)
MESURE = """(root) => { const out = {};
  root.querySelectorAll('.p-ml').forEach(el => { const m = /LIGNE UN (\\w+)/.exec(el.textContent); if (!m) return;
    const r = document.createRange(); r.selectNodeContents(el);
    out[m[1]] = { lignes: new Set(Array.from(r.getClientRects()).filter(q => q.width > 0).map(q => Math.round(q.top))).size, h: el.offsetHeight, lh: parseFloat(getComputedStyle(el).lineHeight), texte: el.textContent.replace(/\\n/g, '|') }; });
  return out; }"""
# le clone de l'export : html2canvas reçoit l'élément cloné, déjà dans le document ; on le mesure à cet instant
HOOK = """(mesure) => { window.__clones = []; if (!window.__h2c) window.__h2c = window.html2canvas;
  window.html2canvas = function (el) { window.__clones.push(el.querySelector('.p-ml') || el.querySelector('.dc-obj') ? mesure(el) : null); return window.__h2c.apply(this, arguments); }; }"""


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def open_tool(br, tid, group, lang='fr', w=1400, h=900):
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper())
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, delai=60000)
    exemple(pg, group)
    card = pg.locator('#card-' + tid)
    card.scroll_into_view_if_needed()
    card.click()
    fr = attendre_outil(pg, tid, delai=30000)
    css = '.toast, #toast, [class*="toast"] { display: none !important; }'
    pg.add_style_tag(content=css)
    fr.add_style_tag(content=css)
    return pg, fr


def open_bg(br, fmt, lang='fr', w=1400, h=900):
    pg, fr = open_tool(br, 'bg', 'mc', lang, w, h)
    attendre(fr, "!!document.querySelector('#preview .page') && document.body.dataset.format === 'simple'", "l'aperçu de l'exemple (format simple)", delai=30000)
    if fmt == 'full':
        fr.evaluate("() => setFormat('full')")
        # un état propre au format complet : l'aperçu est refait (aucun rendu en attente) et porte le tampon de la couverture, que seul le format complet pose (l'aperçu simple, encore affiché un instant, n'en a pas)
        attendre(fr, "document.body.dataset.format === 'full' && state.meta.format === 'full' && previewTimer === null && !!document.querySelector('#preview .stamp-classif')", "l'aperçu du format complet refait (aucun rendu en attente, tampon de la couverture)",
                 lu="[document.body.dataset.format, state.meta.format, previewTimer, !!document.querySelector('#preview .stamp-classif'), document.querySelectorAll('#preview .page').length]")
    return pg, fr


def ouvrir(loc):
    """Ouvre les sections repliées qui portent le champ visé et l'amène à l'écran."""
    loc.evaluate("e => { let d = e.closest('details'); while (d) { if (!d.open) d.open = true; d = d.parentElement && d.parentElement.closest('details'); } }")
    loc.scroll_into_view_if_needed()


def taper(pg, loc, a, b):
    """Une vraie saisie au clavier : « LIGNE UN a », Entrée, « LIGNE DEUX a » (le champ est d'abord vidé)."""
    ouvrir(loc)
    loc.click()
    pg.keyboard.press('Control+a')
    pg.keyboard.press('Delete')
    pg.keyboard.type(a)
    pg.keyboard.press('Enter')
    pg.keyboard.type(b)


def ajouter_et_taper(pg, fr, chemin, tag):
    """+ Ajouter (point ou objectif) puis la saisie dans la case neuve : les éléments d'une liste sont des cases de plusieurs lignes."""
    sec = 'details[data-fmt="%s"] ' % fr.evaluate('() => bgFmt()')
    btn = fr.locator(sec + 'button[data-add="%s"]' % chemin)
    ouvrir(btn)
    n = fr.evaluate("(p) => getByPath(state, p).length", chemin)
    btn.click()
    attendre(fr, "getByPath(state, arg[0]).length === arg[1] + 1", 'un élément de plus à %s' % chemin, lu="getByPath(state, arg[0]).length", arg=[chemin, n])
    ta = fr.locator(sec + '[data-list="%s"] textarea' % chemin).last
    taper(pg, ta, 'LIGNE UN ' + tag, 'LIGNE DEUX ' + tag)
    attendre(fr, "getByPath(state, arg[0])[arg[1]] === arg[2]", '%s[%d] = les deux lignes' % (chemin, n), lu="getByPath(state, arg[0])[arg[1]]", arg=[chemin, n, 'LIGNE UN %s\nLIGNE DEUX %s' % (tag, tag)])


def saisir_champ(pg, fr, sel, chemin, tag):
    loc = fr.locator(sel).first
    taper(pg, loc, 'LIGNE UN ' + tag, 'LIGNE DEUX ' + tag)
    attendre(fr, "getByPath(state, arg[0]) === arg[1]", '%s = les deux lignes' % chemin, lu="getByPath(state, arg[0])", arg=[chemin, 'LIGNE UN %s\nLIGNE DEUX %s' % (tag, tag)])


def attendre_apercu(fr, tags):
    attendre(fr, "arg.every(t => Array.from(document.querySelectorAll('#preview .p-ml')).some(e => e.textContent.indexOf('LIGNE DEUX ' + t) >= 0))",
             "l'aperçu montre %s" % tags, lu="Array.from(document.querySelectorAll('#preview .p-ml')).map(e => e.textContent.slice(0, 30))", arg=tags)


def verifier(pg, fr, tags):
    """Chaque valeur : deux lignes à l'aperçu ; dans le clone de l'export PNG (même nombre de lignes, même hauteur de bloc que l'aperçu) ; à l'impression."""
    attendre_apercu(fr, tags)
    ape = fr.evaluate('() => (' + MESURE + ')(document.getElementById("preview"))')
    for t in tags:
        assert t in ape, (t, sorted(ape))
        assert ape[t]['lignes'] == 2, (t, ape[t])
        assert ape[t]['h'] >= 2 * ape[t]['lh'] - 1, (t, ape[t])        # la hauteur du bloc porte les deux lignes
    # le clone de l'export : chaque page qui porte une valeur est rendue par renderPageToPng (le code du PNG, du PDF d'image et du kneeboard)
    fr.evaluate('() => { const mesure = ' + MESURE + '; (' + HOOK + ')(mesure); }')
    pages = fr.evaluate("(tags) => Array.from(document.querySelectorAll('#preview .page')).map((p, i) => tags.some(t => p.textContent.indexOf('LIGNE DEUX ' + t) >= 0) ? i : -1).filter(i => i >= 0)", tags)
    assert pages
    for i in pages:
        png = fr.evaluate("async (i) => { const b = await renderPageToPng(document.querySelectorAll('#preview .page')[i]); const bm = await createImageBitmap(b); return [b.type, bm.width, bm.height]; }", i)
        assert png == ['image/png', 2000, 2828], png
    clones = {}
    for c in fr.evaluate('() => window.__clones'):
        clones.update(c or {})
    for t in tags:
        assert t in clones, (t, sorted(clones))
        assert clones[t]['lignes'] == 2, (t, clones[t])
        assert clones[t]['h'] == ape[t]['h'], (t, clones[t], ape[t])       # la hauteur du bloc du clone égale celle de l'aperçu
    # l'impression : les mêmes lignes
    pg.emulate_media(media='print')
    try:
        imp = fr.evaluate('() => (' + MESURE + ')(document.getElementById("preview"))')
        for t in tags:
            assert t in imp and imp[t]['lignes'] == 2, (t, imp.get(t))
            assert imp[t]['h'] >= 2 * imp[t]['lh'] - 1, (t, imp[t])
    finally:
        pg.emulate_media(media='screen')
    assert not pg.errs, pg.errs


# ---------- BG : chaque valeur de la règle 1, format simple puis format complet ----------
def test_bg_simple_chaque_valeur_deux_lignes_apercu_export_impression(browser):
    FMT = 'simple'
    pg, fr = open_bg(browser, FMT)
    ajouter_et_taper(pg, fr, 'sitac.points', 'pt')
    ajouter_et_taper(pg, fr, 'mission.objectives', 'ob')
    saisir_champ(pg, fr, 'details[data-fmt="%s"] [data-bind="mission.threats.note"]' % FMT, 'mission.threats.note', 'mn')
    btn = fr.locator('#s-photo-add')
    ouvrir(btn)
    n = fr.evaluate('() => state.photos.length')
    btn.click()
    attendre(fr, 'state.photos.length === arg + 1', 'une photo de plus', lu='state.photos.length', arg=n)
    taper(pg, fr.locator('#s-photos-list .ph-caption').last, 'LIGNE UN ph', 'LIGNE DEUX ph')
    attendre(fr, "state.photos[arg].caption === 'LIGNE UN ph\\nLIGNE DEUX ph'", 'la légende de la photo', lu='state.photos[arg].caption', arg=n)
    verifier(pg, fr, ['pt', 'ob', 'mn', 'ph'])


def test_bg_complet_chaque_valeur_deux_lignes_apercu_export_impression(browser):
    FMT = 'full'
    pg, fr = open_bg(browser, FMT)
    ajouter_et_taper(pg, fr, 'sitac.points', 'pt')
    ajouter_et_taper(pg, fr, 'mission.objectives', 'ob')
    saisir_champ(pg, fr, 'details[data-fmt="%s"] [data-bind="mission.threats.note"]' % FMT, 'mission.threats.note', 'mn')
    # une phase : l'objectif, les notes, la légende d'une image
    fr.evaluate('() => { currentPhaseIdx = 0; renderPhaseEditor(); }')
    taper(pg, fr.locator('#pf-objective'), 'LIGNE UN po', 'LIGNE DEUX po')
    attendre(fr, "state.phases[0].objective === 'LIGNE UN po\\nLIGNE DEUX po'", "l'objectif de la phase", lu='state.phases[0].objective')
    taper(pg, fr.locator('#pf-notes'), 'LIGNE UN pn', 'LIGNE DEUX pn')
    attendre(fr, "state.phases[0].notes === 'LIGNE UN pn\\nLIGNE DEUX pn'", 'les notes de la phase', lu='state.phases[0].notes')
    btn = fr.locator('#phase-img-add')
    ouvrir(btn)
    btn.click()
    attendre(fr, 'state.phases[0].images.length === 1', 'une image de phase', lu='state.phases[0].images.length')
    fr.locator('[data-phase-img-zone="0-0"] input[type=file]').set_input_files({'name': 'p.png', 'mimeType': 'image/png', 'buffer': PNG_1PX})
    attendre(fr, '!!state.phases[0].images[0].data', "l'image de la phase chargée", lu='JSON.stringify(state.phases[0].images[0]).slice(0, 80)', delai=30000)
    taper(pg, fr.locator('.img-caption-inp').first, 'LIGNE UN pi', 'LIGNE DEUX pi')
    attendre(fr, "state.phases[0].images[0].caption === 'LIGNE UN pi\\nLIGNE DEUX pi'", "la légende de l'image de la phase", lu='state.phases[0].images[0].caption')
    # une annexe : sa légende
    btn = fr.locator('#annexe-add')
    ouvrir(btn)
    btn.click()
    attendre(fr, 'state.annexes.length === 1', 'une annexe', lu='state.annexes.length')
    taper(pg, fr.locator('.annexe-caption-inp').first, 'LIGNE UN an', 'LIGNE DEUX an')
    attendre(fr, "state.annexes[0].caption === 'LIGNE UN an\\nLIGNE DEUX an'", "la légende de l'annexe", lu='state.annexes[0].caption')
    verifier(pg, fr, ['pt', 'ob', 'mn', 'po', 'pn', 'pi', 'an'])


# ---------- BG : l'éditeur des listes ----------
LISTE = "() => Array.from(document.querySelectorAll('[data-list=\"sitac.points\"] textarea')).filter(t => t.offsetParent !== null).map(t => ({ tag: t.tagName, rows: t.rows, h: t.offsetHeight, sh: t.scrollHeight, ch: t.clientHeight, v: t.value }))"


def test_bg_liste_chaque_element_est_une_case_de_plusieurs_lignes(browser):
    pg, fr = open_bg(browser, 'simple')
    fr.locator('details[data-section="s-situation"]').evaluate('d => { d.open = true; }')
    attendre(fr, "document.querySelectorAll('[data-list=\"sitac.points\"] textarea').length > 0 && document.querySelector('[data-list=\"sitac.points\"] textarea').offsetParent !== null", 'les points affichés', lu="document.querySelectorAll('[data-list=\"sitac.points\"] textarea').length")
    # aucun input : tous des textarea, y compris l'élément court
    assert fr.evaluate("() => document.querySelectorAll('[data-list] .ed-list-item input').length") == 0
    cases = fr.evaluate(LISTE)
    assert len(cases) == fr.evaluate('() => state.sitac.points.length')
    assert all(c['tag'] == 'TEXTAREA' for c in cases)
    # les lignes suivent le texte : 1 au moins ; la hauteur contient le texte sans défilement
    for c in cases:
        assert c['sh'] <= c['ch'] + 1 or c['rows'] == 6, c
    # un point court : une ligne ; Entrée y insère une ligne (ni nouvel élément, ni perte du focus), la case grandit en tapant
    btn = fr.locator('button[data-add="sitac.points"]:visible')
    btn.click()
    n = fr.evaluate('() => state.sitac.points.length')
    ta = fr.locator('[data-list="sitac.points"] textarea:visible').last
    ta.click()
    pg.keyboard.type('court')
    attendre(fr, "state.sitac.points[state.sitac.points.length - 1] === 'court'", 'le point court écrit', lu='state.sitac.points.slice(-1)')
    h1 = ta.evaluate('e => [e.rows, e.offsetHeight]')
    assert h1[0] == 1, h1
    pg.keyboard.press('Enter')
    pg.keyboard.type('deux')
    attendre(fr, "state.sitac.points[state.sitac.points.length - 1] === 'court\\ndeux'", 'Entrée a inséré une ligne', lu='state.sitac.points.slice(-1)')
    assert fr.evaluate('() => state.sitac.points.length') == n                      # Entrée n'a pas ajouté d'élément
    assert ta.evaluate('e => e === document.activeElement')                          # ni quitté la case
    h2 = ta.evaluate('e => [e.rows, e.offsetHeight]')
    assert h2[0] == 2 and h2[1] > h1[1], (h1, h2)
    for k in range(3, 8):                                                            # 3 lignes, 4, ... : 6 au plus, puis défilement
        pg.keyboard.press('Enter')
        pg.keyboard.type('l%d' % k)
    attendre(fr, "state.sitac.points[state.sitac.points.length - 1].split('\\n').length === 7", 'sept lignes saisies', lu='state.sitac.points.slice(-1)')
    h7 = ta.evaluate('e => ({ rows: e.rows, h: e.offsetHeight, sh: e.scrollHeight, ch: e.clientHeight, ov: getComputedStyle(e).overflowY })')
    assert h7['rows'] == 6 and h7['sh'] > h7['ch'] and h7['ov'] == 'auto', h7
    # on retire des lignes : la case se rétrécit
    for _ in range(5):
        pg.keyboard.press('Control+Backspace')
        pg.keyboard.press('Backspace')
    attendre(fr, "state.sitac.points[state.sitac.points.length - 1].split('\\n').length < 7", 'des lignes retirées', lu='state.sitac.points.slice(-1)')
    assert ta.evaluate('e => e.rows') < 6
    # une ligne longue, coupée par la largeur, compte pour ses lignes
    ta.click()
    pg.keyboard.press('Control+a')
    pg.keyboard.press('Delete')
    pg.keyboard.type('mot ' * 60)
    attendre(fr, "document.querySelectorAll('[data-list=\"sitac.points\"] textarea')[state.sitac.points.length - 1] === document.activeElement && state.sitac.points[state.sitac.points.length - 1].length === 240", 'la ligne longue écrite', lu='state.sitac.points.slice(-1)')
    assert ta.evaluate('e => e.rows') >= 3
    assert ta.evaluate('e => e.scrollHeight <= e.clientHeight + 1 || e.rows === 6')
    # les objectifs : la même case
    assert fr.evaluate("() => document.querySelectorAll('[data-list=\"mission.objectives\"] input').length") == 0
    assert not pg.errs, pg.errs


def test_bg_liste_case_remesuree_quand_son_onglet_paraît_et_au_changement_de_format(browser):
    # sous 1 100 px, un onglet à la fois : la section hors onglet est cachée (display: none), ses cases sont comptées par les retours à la ligne ; l'onglet qui paraît les remesure (la largeur coupe les lignes)
    pg, fr = open_bg(browser, 'simple', w=900, h=900)
    sec = 'details[data-section="s-situation"]'
    attendre(fr, "getComputedStyle(document.querySelector(arg)).display === 'none'", 'la section Situation cachée (un autre onglet)', lu="getComputedStyle(document.querySelector(arg)).display", arg=sec)
    fr.evaluate("(s) => { state.sitac.points[0] = 'mot '.repeat(60); renderList(document.querySelector(s + ' [data-list=\"sitac.points\"]')); }", sec)
    assert fr.evaluate("(s) => document.querySelector(s + ' [data-list=\"sitac.points\"] textarea').rows", sec) == 1
    fr.evaluate("(s) => { document.querySelector(s).open = true; setActiveTab('s-situation'); }", sec)
    attendre(fr, "getComputedStyle(document.querySelector(arg)).display !== 'none' && document.querySelector(arg + ' [data-list=\"sitac.points\"] textarea').rows >= 3", "la case remesurée quand l'onglet paraît",
             lu="[getComputedStyle(document.querySelector(arg)).display, document.querySelector(arg + ' [data-list=\"sitac.points\"] textarea').rows]", arg=sec)
    assert fr.evaluate("(s) => { const t = document.querySelector(s + ' [data-list=\"sitac.points\"] textarea'); return t.scrollHeight <= t.clientHeight + 1; }", sec)
    # un <details> replié : Chromium mesure quand même une case repliée (rows >= 3 dès le rendu), ce n'est donc pas elle qui prouve l'écouteur d'ouverture ; on force le cas où la case n'a aucune largeur
    # (la section en display: none le temps du rendu) : avant l'ouverture 1 ligne (comptée) ; après open, remesurée par l'écouteur « toggle » (la largeur de l'éditeur, elle, n'a pas bougé)
    pg, fr = open_bg(browser, 'simple')
    lst = sec + ' [data-list="sitac.points"] textarea'
    fr.evaluate("(s) => { document.querySelector(s).open = false; state.sitac.points[0] = 'mot '.repeat(60); renderList(document.querySelector(s + ' [data-list=\"sitac.points\"]')); }", sec)
    assert fr.evaluate("(l) => document.querySelector(l).rows", lst) >= 3                  # replié mais affiché : mesuré dès le rendu
    fr.evaluate("(s) => { const d = document.querySelector(s); d.style.display = 'none'; renderList(d.querySelector('[data-list=\"sitac.points\"]')); }", sec)
    avant = fr.evaluate("(l) => [document.querySelector(l).rows, document.querySelector(l).clientWidth]", lst)
    assert avant == [1, 0], avant                                                         # sans largeur : comptée (1 ligne), pas mesurée
    fr.evaluate("(s) => { const d = document.querySelector(s); d.style.display = ''; d.open = true; }", sec)
    attendre(fr, "document.querySelector(arg).rows >= 3", "la case remesurée à l'ouverture de sa section (événement toggle)", lu="[document.querySelector(arg).rows, document.querySelector(arg).clientWidth]", arg=lst)
    # le format complet : la liste du mode qui paraît est mesurée
    fr.evaluate("() => { state.sitac.points[0] = 'mot '.repeat(60); setFormat('full'); }")
    attendre(fr, "(() => { const t = document.querySelector('details[data-section=\"sitac\"] [data-list=\"sitac.points\"] textarea'); return !!t && t.offsetParent !== null && t.rows >= 3 && t.scrollHeight <= t.clientHeight + 1; })()", 'la liste du format complet mesurée')
    assert not pg.errs, pg.errs


# ---------- BG : l'aperçu de l'exemple, aucun retour à la ligne : la classe ne change rien à l'affichage ----------
# les éléments de l'aperçu qui portent p-ml sont ceux de la règle 1 : les éléments des listes (points, objectifs), la note des menaces, l'objectif et les notes d'une phase, les légendes (photo, image de phase, annexe)
P_ML_SELECTEURS = 'ul.p-bullets > li, .txt-small, .phase-block > div:not(.phase-block-label), .p-img-block-caption, .p-annexe-caption, .p-photo-caption'
P_ML_EXEMPLE = """(sel) => { const tous = Array.from(document.querySelectorAll('#preview .p-ml'));
  const lignes = el => { const r = document.createRange(); r.selectNodeContents(el); return new Set(Array.from(r.getClientRects()).filter(q => q.width > 0).map(q => Math.round(q.top))).size; };
  return { n: tous.length, hors: tous.filter(e => !e.matches(sel)).map(e => e.outerHTML.slice(0, 80)), avecRetour: tous.filter(e => /\\n/.test(e.textContent.trim())).length,
    listes: tous.filter(e => e.matches('ul.p-bullets > li')).length,
    ecarts: tous.map((e, i) => { const a = [lignes(e), e.offsetHeight]; e.style.whiteSpace = 'normal'; const b = [lignes(e), e.offsetHeight]; e.style.whiteSpace = ''; return a[0] === b[0] && a[1] === b[1] ? null : [i, e.textContent.slice(0, 40), a, b]; }).filter(Boolean) }; }"""


@pytest.mark.parametrize('fmt', ['simple', 'full'])
def test_bg_apercu_de_l_exemple_la_classe_ne_change_rien_a_l_affichage(browser, fmt):
    """Le lot ne fige pas l'aperçu entier (le HTML de l'exemple bouge à chaque lot qui touche l'aperçu) : il prouve ce qui lui est propre. La comparaison du HTML à celui de la base se fait au banc du lot (RAPPORT_DEV_2)."""
    pg, fr = open_bg(browser, fmt)
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 2 && previewTimer === null", "l'aperçu de l'exemple", lu="[document.querySelectorAll('#preview .page').length, previewTimer]")
    r = fr.evaluate('(sel) => (' + P_ML_EXEMPLE + ')(sel)', P_ML_SELECTEURS)
    assert r['n'] > 0 and r['listes'] > 0, r                        # la classe est posée, au moins sur les éléments des listes
    assert r['hors'] == [], r['hors']                                # aucun élément hors de la règle 1 ne la porte
    assert r['avecRetour'] == 0, r                                   # aucune valeur de l'exemple n'a de retour à la ligne
    assert r['ecarts'] == [], r['ecarts']                            # white-space: normal posé à la volée : les mêmes lignes et la même hauteur pour chaque élément
    assert not pg.errs, pg.errs


# ---------- DG : l'Objectif et les Notes sur deux lignes dans les exports ----------
DG_MESURE = """(root) => { const out = {};
  [['.dc-obj', 'ob'], ['.dc-notes', 'nt']].forEach(([s, k]) => { const el = Array.from(root.querySelectorAll(s)).find(e => e.textContent.indexOf('LIGNE DEUX ' + k) >= 0); if (!el) return;
    const r = document.createRange(); r.selectNodeContents(el);
    out[k] = { lignes: new Set(Array.from(r.getClientRects()).filter(q => q.width > 0).map(q => Math.round(q.top))).size, h: el.offsetHeight, lh: parseFloat(getComputedStyle(el).lineHeight), ws: getComputedStyle(el).whiteSpace }; });
  return out; }"""


def test_dg_objectif_et_notes_deux_lignes_dans_les_exports(browser):
    pg, fr = open_tool(browser, 'dg', 'fl')
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout && curCard().times.some(x => hasText(x.value))", "l'aperçu de l'exemple mesuré", delai=30000)
    for chemin, tag in (('mission.objective', 'ob'), ('notes', 'nt')):
        sel = '#editor [data-path="%s"]' % chemin
        taper(pg, fr.locator(sel), 'LIGNE UN ' + tag, 'LIGNE DEUX ' + tag)
        pg.keyboard.press('Tab')
        attendre(fr, "getPath(curCard(), arg[0]) === arg[1]", '%s = les deux lignes' % chemin, lu='getPath(curCard(), arg[0])', arg=[chemin, 'LIGNE UN %s\nLIGNE DEUX %s' % (tag, tag)])
    attendre(fr, "!DG_UI.needLayout && dgMeasurable() && Array.from(document.querySelectorAll('#preview .dc-obj, #preview .dc-notes')).filter(e => /LIGNE DEUX/.test(e.textContent)).length === 2", "l'aperçu montre l'objectif et les notes", lu="Array.from(document.querySelectorAll('#preview .dc-obj, #preview .dc-notes')).map(e => e.textContent.slice(0, 20))")
    ape = fr.evaluate('() => (' + DG_MESURE + ')(document.getElementById("preview"))')
    assert set(ape) == {'ob', 'nt'} and all(v['lignes'] == 2 and v['ws'] == 'pre-line' for v in ape.values()), ape
    # le PNG et le kneeboard : renderPageToPng reçoit le HTML de la page, posé dans le document ; le clone est mesuré à l'appel de html2canvas
    fr.evaluate('() => { const mesure = ' + DG_MESURE + '; window.__clones = []; if (!window.__h2c) window.__h2c = window.html2canvas; window.html2canvas = function (el) { window.__clones.push(mesure(el)); return window.__h2c.apply(this, arguments); }; }')
    pages = fr.evaluate("() => allExportPages().map((p, i) => /LIGNE DEUX ob|LIGNE DEUX nt/.test(p.html) ? i : -1).filter(i => i >= 0)")
    assert pages
    for i in pages:
        png = fr.evaluate("async (i) => { const b = await renderPageToPng(allExportPages()[i].html); const bm = await createImageBitmap(b); return [b.type, bm.width, bm.height]; }", i)
        assert png == ['image/png', 2000, 2828], png
    clones = {}
    for c in fr.evaluate('() => window.__clones'):
        clones.update(c)
    assert set(clones) == {'ob', 'nt'}, clones
    assert all(v['lignes'] == 2 and v['h'] >= 2 * v['lh'] - 1 for v in clones.values()), clones
    # le kneeboard : la même fonction, par MP_KB_PAGES
    fr.evaluate('() => { window.__clones = []; }')
    res = fr.evaluate("""async () => { const c = curCard(), n = allExportPages().filter(p => p.card === doc.cards.indexOf(c)).length, items = [];
      for (let k = 1; k <= n; k++) items.push({ card: doc.cards.indexOf(c), cs: c.flight.callsign.trim(), page: k });
      const r = await MP_KB_PAGES({ op: 'render', items: items }); return r.res; }""")
    kb = {}
    for c in fr.evaluate('() => window.__clones'):
        kb.update(c)
    assert res and all(r is None for r in res), res
    assert kb and all(v['lignes'] == 2 for v in kb.values()), kb
    # l'impression : les feuilles de #print-root portent les deux lignes
    fr.evaluate('() => fillPrintRoot()')
    pg.emulate_media(media='print')
    try:
        imp = fr.evaluate('() => (' + DG_MESURE + ')(document.getElementById("print-root"))')
        assert set(imp) == {'ob', 'nt'} and all(v['lignes'] == 2 and v['h'] >= 2 * v['lh'] - 1 for v in imp.values()), imp
    finally:
        pg.emulate_media(media='screen')
        fr.evaluate('() => clearPrintRoot()')
    assert not pg.errs, pg.errs
