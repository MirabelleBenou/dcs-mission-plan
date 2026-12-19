"""Recon Station → Briefing Generator : « Exporter ▾ › Vers le briefing » envoie la photo sans fichier (lot rs-photo-vers-bg).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), fr et en ; les contrôles passent par le DOM, jamais par une capture.
Les libellés sont lus dans les dictionnaires des pages (t(...)), jamais écrits ici."""
import base64
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _navigateur import CHROMIUM  # noqa: E402
from banc_attente import attendre_etat, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
LANGS = ['fr', 'en']

MODAL_OPEN = "() => !!iframes.bg && !iframes.bg.contentDocument.getElementById('rpmap-modal').hidden"
SEND_SPY = """() => { const o = window.MP_SEND_MAP; window.__sent = [];
  window.MP_SEND_MAP = p => { window.__sent.push({ from: p.from, name: p.name, width: p.width, height: p.height, len: p.dataUrl.length, prefix: p.dataUrl.slice(0, 23) }); return o(p); }; }"""
RP_SEND = """() => { const c = document.createElement('canvas'); c.width = c.height = 8; c.getContext('2d').fillRect(0, 0, 8, 8);
  MP_SEND_MAP({ dataUrl: c.toDataURL('image/jpeg'), name: 'carte', theatre: 'caucasus', width: 8, height: 8 }); }"""
CHOICES = "() => Array.from(document.querySelectorAll('input[name=\"rpmap-dest\"]')).map(i => [i.value, i.parentNode.textContent])"
CHECKED = "() => { const c = document.querySelector('input[name=\"rpmap-dest\"]:checked'); return c ? [c.value, c.parentNode.textContent] : null; }"
RS_KEYS = ['recon_state_v1', 'theme_v1', 'lang_v1']
RS_STORE = "(ks) => JSON.stringify(ks.map(k => [k, localStorage.getItem(k)]))"
TOAST = "() => { const e = document.querySelector('.toast.show'); return e ? e.textContent : null; }"

# la place cochée attendue : (format, missions) → (valeur, clé du libellé dans le dictionnaire du BG)
CASES = {
    'simple': ('photo', 'rpmap.simplePhoto'),
    'full+mission': ('phase:0', 'rpmap.fullPhase'),
    'full': ('annex', 'rpmap.fullAnnex'),
}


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


def start(br, lang='fr', w=1280, h=800, touch=False, bg=None):
    """Le shell, les exemples, puis (si `bg`) le Briefing Generator réglé, puis la Recon Station ouverte avec son image. Rend (page, cadre de la RS)."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    if bg:
        pg.evaluate("() => openModule('bg')")
        fb = attendre_outil(pg, 'bg')
        fb.evaluate("(f) => setFormat(f)", 'simple' if bg == 'simple' else 'full')
        if bg == 'full':
            fb.evaluate("() => { state.phases = []; renderPhaseEditor(); }")
        else:
            assert bg == 'simple' or fb.evaluate("() => state.phases.length") >= 1
    pg.evaluate("() => openModule('rs')")
    fr = attendre_outil(pg, 'rs')
    attendre_etat(fr, "() => !document.getElementById('btn-export').disabled && SOURCE_READY", "la photo d'exemple chargée, Exporter dégrisé",
                  lecture="() => [document.getElementById('btn-export').disabled, typeof SOURCE_READY !== 'undefined' && SOURCE_READY]")
    pg.evaluate(SEND_SPY)
    return pg, fr


def pick(fr, k):
    """Ouvre « Exporter ▾ » à la souris et choisit la ligne k."""
    fr.locator('#btn-export').click()
    fr.wait_for_selector('#ex-panel .mn-opt[data-k="%s"]' % k)
    fr.locator('#ex-panel .mn-opt[data-k="%s"]' % k).click()


def bg_frame(pg):
    attendre_etat(pg, MODAL_OPEN, 'la fenêtre « Placer » ouverte dans le Briefing Generator', lecture="() => [!!iframes.bg, activeModule]", delai=30000)
    return pg.query_selector('#iframe-bg').content_frame()


def img_size(fb):
    return fb.evaluate("""() => new Promise(res => { const i = document.getElementById('rpmap-img');
      const f = () => res([i.naturalWidth, i.naturalHeight, i.src.slice(0, 23), i.src.length]); if (i.complete && i.naturalWidth) f(); else i.addEventListener('load', f); })""")


# ----- le menu -----

@needs_pw
@pytest.mark.parametrize('lang', LANGS)
def test_the_export_button_opens_a_menu_of_two_rows_that_the_keyboard_drives(browser, lang):
    pg, fr = start(browser, lang)
    labels = fr.evaluate("() => [t('export.bg'), t('export.png'), t('export.bg.hint'), t('export.png.hint')]")
    assert fr.evaluate("() => document.getElementById('btn-export').getAttribute('aria-haspopup')") == 'menu'
    assert fr.evaluate("() => !document.getElementById('btn-export').hasAttribute('data-tb-direct')")
    fr.locator('#btn-export').focus()
    pg.keyboard.press('Enter')
    fr.wait_for_selector('#ex-panel')
    assert fr.evaluate("() => document.getElementById('btn-export').getAttribute('aria-expanded')") == 'true'
    rows = fr.evaluate("() => Array.from(document.querySelectorAll('#ex-panel .mn-opt')).map(r => [r.getAttribute('data-k'), r.querySelector('.tbm-txt').textContent, r.querySelector('.mn-hint').textContent])")
    assert rows == [['bg', labels[0], labels[2]], ['png', labels[1], labels[3]]]
    assert fr.evaluate("() => document.getElementById('ex-panel').getAttribute('aria-label')") == fr.evaluate("() => t('toolbar.export')")
    # flèches : la première ligne, la deuxième, retour à la première
    focus = "() => document.activeElement.getAttribute('data-k')"
    pg.keyboard.press('ArrowDown')
    assert fr.evaluate(focus) == 'bg'
    pg.keyboard.press('ArrowDown')
    assert fr.evaluate(focus) == 'png'
    pg.keyboard.press('ArrowUp')
    assert fr.evaluate(focus) == 'bg'
    # Échap ferme le menu et rend le focus au bouton
    pg.keyboard.press('Escape')
    assert fr.evaluate("() => !document.getElementById('ex-panel') && document.activeElement.id") == 'btn-export'
    assert fr.evaluate("() => document.getElementById('btn-export').getAttribute('aria-expanded')") == 'false'
    # un clic sur le bouton ouvert le ferme
    fr.locator('#btn-export').click()
    fr.wait_for_selector('#ex-panel')
    fr.locator('#btn-export').click()
    assert fr.evaluate("() => !document.getElementById('ex-panel')")
    # Entrée sur la ligne PNG, au clavier : la fenêtre du nom
    fr.locator('#btn-export').focus()
    pg.keyboard.press('Enter')
    pg.keyboard.press('ArrowDown')
    pg.keyboard.press('ArrowDown')
    pg.keyboard.press('Enter')
    assert fr.evaluate("() => !document.getElementById('fn-modal').hidden")
    assert pg.evaluate("() => window.__sent.length") == 0
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', LANGS)
def test_the_png_row_opens_the_file_name_window_as_before(browser, lang):
    pg, fr = start(browser, lang)
    pick(fr, 'png')
    assert fr.evaluate("() => !document.getElementById('fn-modal').hidden && !document.getElementById('ex-panel')")
    assert fr.evaluate("() => /^recon_/.test(document.getElementById('fn-name').value)")
    pg.keyboard.press('Escape')
    assert fr.evaluate("() => document.getElementById('fn-modal').hidden")
    assert pg.evaluate("() => window.__sent.length") == 0
    assert pg.errs == []


# ----- l'envoi -----

@needs_pw
@pytest.mark.parametrize('lang', LANGS)
@pytest.mark.parametrize('case', list(CASES))
def test_to_the_briefing_opens_the_window_with_the_right_place_and_places_the_photo(browser, lang, case):
    pg, fr = start(browser, lang, bg=case)
    target = fr.evaluate("() => document.getElementById('f-target').value.trim()")
    assert target
    store_rs = pg.evaluate(RS_STORE, RS_KEYS)
    fb0 = pg.query_selector('#iframe-bg').content_frame()
    before = fb0.evaluate("() => JSON.stringify(state)")
    keys_bg = fb0.evaluate("() => localStorage.getItem('briefing_state_v2')")
    pick(fr, 'bg')
    fb = bg_frame(pg)
    sent = pg.evaluate("() => window.__sent")
    assert len(sent) == 1 and sent[0]['from'] == 'rs' and sent[0]['name'] == target and sent[0]['prefix'] == 'data:image/jpeg;base64,'
    assert 0 < sent[0]['len'] < 4000000 and max(sent[0]['width'], sent[0]['height']) <= 2000
    # la fenêtre : titre de la RS, image JPEG, grand côté ≤ 2 000
    assert fb.evaluate("() => document.getElementById('rpmap-title').textContent") == fb.evaluate("() => t('rpmap.titleRs')")
    assert fb.evaluate("() => document.getElementById('rpmap-title').getAttribute('data-i18n')") == 'rpmap.titleRs'
    w, h, pre, n = img_size(fb)
    assert pre == 'data:image/jpeg;base64,' and max(w, h) <= 2000 and [w, h] == [sent[0]['width'], sent[0]['height']] and n == sent[0]['len']
    # la place cochée, et la liste : celle d'un envoi du RP dans le même état
    val, key = CASES[case]
    assert fb.evaluate(CHECKED) == [val, fb.evaluate("([k, n]) => t(k).replace('{n}', n)", [key, 1])]
    list_rs = fb.evaluate(CHOICES)
    # rien n'est écrit avant « Placer »
    assert fb.evaluate("() => JSON.stringify(state)") == before and fb.evaluate("() => localStorage.getItem('briefing_state_v2')") == keys_bg
    # « Placer » : la photo au bon endroit, titre = la cible, toast de la RS
    fb.locator('#rpmap-place').click()
    assert fb.evaluate("() => document.getElementById('rpmap-modal').hidden")
    where = {'photo': "state.photos", 'phase:0': "state.phases[0].images", 'annex': "state.annexes"}[val]
    field = 'data' if val == 'phase:0' else 'img'
    got = fb.evaluate("([w, f]) => { const a = eval(w), x = a[a.length - 1]; return [a.length, x.title, x[f].slice(0, 23), x[f].length]; }", [where, field])
    assert got[1] == target and got[2] == 'data:image/jpeg;base64,' and got[3] == n
    assert fb.evaluate(TOAST) == fb.evaluate("() => t('toast.rsPhotoPlaced')")
    # le stockage de la RS est resté tel quel
    assert pg.evaluate(RS_STORE, RS_KEYS) == store_rs
    # la liste d'un envoi du RP, dans le même état, est la même
    pg.evaluate(RP_SEND)
    bg_frame(pg)
    assert fb.evaluate(CHOICES) == list_rs
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('closer', ['cancel', 'close', 'backdrop', 'escape'])
def test_every_way_out_of_the_window_leaves_the_briefing_untouched(browser, closer):
    pg, fr = start(browser, 'fr', bg='simple')
    fb = pg.query_selector('#iframe-bg').content_frame()
    before = [fb.evaluate("() => JSON.stringify(state)"), fb.evaluate("() => localStorage.getItem('briefing_state_v2')")]
    pick(fr, 'bg')
    fb = bg_frame(pg)
    if closer == 'cancel':
        fb.locator('#rpmap-cancel').click()
    elif closer == 'close':
        fb.locator('#rpmap-close').click()
    elif closer == 'backdrop':
        fb.locator('#rpmap-backdrop').click(position={'x': 3, 'y': 3}, force=True)
    else:
        pg.keyboard.press('Escape')
    attendre_etat(pg, "() => iframes.bg.contentDocument.getElementById('rpmap-modal').hidden", 'la fenêtre fermée')
    assert [fb.evaluate("() => JSON.stringify(state)"), fb.evaluate("() => localStorage.getItem('briefing_state_v2')")] == before
    assert fb.evaluate(TOAST) in (None, '') or fb.evaluate(TOAST) != fb.evaluate("() => t('toast.rsPhotoPlaced')")
    assert pg.errs == []


@needs_pw
def test_a_language_change_with_the_window_open_keeps_the_photo_title(browser):
    pg, fr = start(browser, 'fr', bg='simple')
    pick(fr, 'bg')
    fb = bg_frame(pg)
    title = "() => document.getElementById('rpmap-title').textContent"
    t_fr = fb.evaluate(title)
    assert t_fr == fb.evaluate("() => t('rpmap.titleRs')")
    fb.evaluate("() => setLang('en')")
    t_en = fb.evaluate(title)
    assert t_en != t_fr and t_en == fb.evaluate("() => t('rpmap.titleRs')") and t_en != fb.evaluate("() => t('rpmap.title')")
    assert fb.evaluate("() => document.getElementById('rpmap-title').getAttribute('data-i18n')") == 'rpmap.titleRs'
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', LANGS)
def test_a_send_without_origin_keeps_the_route_planner_title_place_and_toast(browser, lang):
    pg, fr = start(browser, lang, bg='full')
    # d'abord un envoi de la RS, refusé : le suivant, sans origine, retrouve tout du RP
    pick(fr, 'bg')
    fb = bg_frame(pg)
    fb.locator('#rpmap-cancel').click()
    pg.evaluate(RP_SEND)
    fb = bg_frame(pg)
    assert fb.evaluate("() => document.getElementById('rpmap-title').textContent") == fb.evaluate("() => t('rpmap.title')")
    assert fb.evaluate("() => document.getElementById('rpmap-title').getAttribute('data-i18n')") == 'rpmap.title'
    choices = fb.evaluate(CHOICES)
    assert fb.evaluate(CHECKED) == choices[0]                       # la première place, comme avant
    n = fb.evaluate("() => state.annexes.length")
    fb.evaluate("() => { document.querySelector('input[name=\"rpmap-dest\"][value=\"annex\"]').checked = true; }")
    fb.locator('#rpmap-place').click()
    assert fb.evaluate("() => state.annexes.length") == n + 1
    assert fb.evaluate(TOAST) == fb.evaluate("() => t('toast.rpmapPlaced')")
    assert pg.errs == []


@needs_pw
def test_a_photo_too_heavy_for_the_briefing_sends_nothing_and_says_so(browser):
    pg, fr = start(browser, 'fr', bg='simple')
    store = pg.evaluate(RS_STORE, RS_KEYS)
    fr.evaluate("() => { HTMLCanvasElement.prototype.toDataURL = () => 'data:image/jpeg;base64,' + 'A'.repeat(4000000 - 23); }")
    pick(fr, 'bg')
    attendre_etat(fr, "() => { const e = document.querySelector('.toast.show'); return !!e && e.textContent === t('toast.bg.tooBig'); }", 'le toast « trop lourde »',
                  lecture="() => { const e = document.querySelector('.toast'); return e ? e.textContent : null; }")
    attendre_images(pg, 3)
    assert pg.evaluate("() => window.__sent.length") == 0
    assert pg.evaluate("() => iframes.bg.contentDocument.getElementById('rpmap-modal').hidden")
    assert pg.evaluate(RS_STORE, RS_KEYS) == store
    assert pg.errs == []


@needs_pw
def test_a_large_photo_goes_out_at_two_thousand_pixels_and_the_example_stays_whole(browser, tmp_path):
    pg, fr = start(browser, 'fr', bg='simple')
    b64 = fr.evaluate("""() => { const c = document.createElement('canvas'); c.width = 4000; c.height = 3000; const x = c.getContext('2d');
      const g = x.createLinearGradient(0, 0, 4000, 3000); g.addColorStop(0, '#345'); g.addColorStop(1, '#cb8'); x.fillStyle = g; x.fillRect(0, 0, 4000, 3000);
      x.fillStyle = '#222'; for (let i = 0; i < 40; i++) x.fillRect(i * 97, (i * 211) % 2800, 160, 90);
      return c.toDataURL('image/jpeg', 0.8).split(',')[1]; }""")
    f = tmp_path / 'grande.jpg'
    f.write_bytes(base64.b64decode(b64))
    fr.set_input_files('#file-source', str(f))
    attendre_etat(fr, "() => SOURCE_IMG && SOURCE_IMG.naturalWidth === 4000", "l'image de 4 000 × 3 000 importée", lecture="() => SOURCE_IMG && SOURCE_IMG.naturalWidth")
    pick(fr, 'bg')
    fb = bg_frame(pg)
    sent = pg.evaluate("() => window.__sent")[-1]
    assert [sent['width'], sent['height']] == [2000, 1500] and sent['len'] < 4000000
    w, h, pre, n = img_size(fb)
    assert [w, h] == [2000, 1500] and pre == 'data:image/jpeg;base64,' and n == sent['len']
    assert pg.errs == []


# ----- le doigt et la barre -----

@needs_pw
@pytest.mark.parametrize('lang', LANGS)
def test_the_two_rows_are_44_px_high_with_a_finger(browser, lang):
    pg, fr = start(browser, lang, w=345, h=590, touch=True)
    box = fr.locator('#btn-export').bounding_box()
    pg.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    fr.wait_for_selector('#ex-panel .mn-opt')
    hs = fr.evaluate("() => Array.from(document.querySelectorAll('#ex-panel .mn-opt')).map(r => Math.round(r.getBoundingClientRect().height))")
    assert len(hs) == 2 and min(hs) >= 44, hs
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', LANGS)
def test_the_toolbar_keeps_export_before_the_overflow_menu(browser, lang):
    JS = """() => { const q = s => document.querySelector(s), r = e => e.getBoundingClientRect();
      const more = q('#tb-more-btn'), vis = e => !!e && !e.closest('[data-mp-off]') && getComputedStyle(e).display !== 'none' && r(e).width > 0;
      const ids = ['btn-open', 'btn-save', 'btn-export', 'btn-reset'];
      return { more: vis(more) ? Math.round(r(more).left) : null, off: ids.filter(i => !vis(q('#' + i))), exportRight: Math.round(r(q('#btn-export')).right) }; }"""
    pg, fr = start(browser, lang, w=412, h=800, touch=True)
    m = fr.evaluate(JS)
    assert set(m['off']) <= {'btn-reset'} and 'btn-export' not in m['off'] and (m['more'] is None or m['exportRight'] <= m['more']), m       # à 412 px, au plus le dernier bouton (Remettre à zéro) passe au « ⋯ » : la marque porte la case du ▾ ; Ouvrir, Sauvegarder et Exporter restent, Exporter avant « ⋯ »
    pg2, fr2 = start(browser, lang, w=345, h=590, touch=True)
    m2 = fr2.evaluate(JS)
    assert 'btn-export' not in m2['off'] and (m2['more'] is None or m2['exportRight'] <= m2['more']), m2
    assert pg.errs == [] and pg2.errs == []
