"""Les crédits sous un « i » qui ouvre une bulle (credits_block.py) : à l'accueil, et sur le dessin de l'emport du Flight Configurator.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucune requête externe), à 1 280 × 900 à la souris et à 390 × 844 au doigt."""
from pathlib import Path

import pytest

from _navigateur import CHROMIUM
from banc_attente import attendre, attendre_images, attendre_outil, attendre_shell, exemple

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit')
REPO = 'https://github.com/MirabelleBenou/dcs-mission-plan'
LINKS = [REPO, REPO + '/blob/main/LICENSE', 'https://github.com/pydcs/dcs', REPO + '/blob/main/fonts/LICENSES.md']
FIRST = ('Based on Mission Plan by MirabelleBenou and the 4th VEAW virtual wing — github.com/MirabelleBenou/dcs-mission-plan · AGPL-3.0-or-later')
FONTS = 'Oswald, Stardos Stencil, Caveat, Roboto Mono, B612, B612 Mono, Barlow Condensed, Courier Prime, Big Shoulders Stencil Display (SIL OFL 1.1), Special Elite (Apache 2.0)'
ALL = {
    'fr': ['Crédits', FIRST,
           'Appareils et terrains : pydcs (LGPL-3.0-or-later)',
           'Vues de face : Goldwolf, DCS Reference Guide, avec son accord',
           'Menaces : DCS World et pydcs ; plafond du Flak 38 : Goldwolf, DCS Threats Guide ; comparées au DCS SAM Threat Guide de [107th] Whiskey 188 et au DCS Threats Guide de Goldwolf',
           'Polices et bibliothèques : ' + FONTS + ' ; html2canvas, JSZip (MIT) ; fonts/LICENSES.md'],
    'en': ['Credits', FIRST,
           'Aircraft and airfields: pydcs (LGPL-3.0-or-later)',
           'Front views: Goldwolf, DCS Reference Guide, used with permission',
           "Threats: DCS World and pydcs; Flak 38 ceiling: Goldwolf, DCS Threats Guide; compared with [107th] Whiskey 188's DCS SAM Threat Guide and Goldwolf's DCS Threats Guide",
           'Fonts and libraries: ' + FONTS + '; html2canvas, JSZip (MIT); fonts/LICENSES.md'],
}
ART = {'fr': ['Crédits', 'Illustration : Goldwolf, DCS Reference Guide, avec son accord'],
       'en': ['Credits', 'Illustration: Goldwolf, DCS Reference Guide, used with permission']}

TEXTS_JS = "() => { const p = document.querySelector('.mpc-pop'); return p ? [...p.children].map(e => e.textContent) : null; }"
BOX_JS = """() => { const p = document.querySelector('.mpc-pop'), r = p.getBoundingClientRect(), d = document.documentElement;
  return { l: r.left, t: r.top, r: d.clientWidth - r.right, b: d.clientHeight - r.bottom, w: r.width, ib: document.querySelector('.mpc-i[aria-expanded="true"]').getBoundingClientRect().toJSON(), pt: r.top, pb: r.bottom }; }"""
# le pire contraste des textes de la bulle : couleur du texte contre le fond de la bulle (opaque)
CONTRAST_JS = """() => { const p = document.querySelector('.mpc-pop'), rgb = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * r + .7152 * g + .0722 * b; };
  const bg = rgb(getComputedStyle(p).backgroundColor); if (bg.length > 3 && bg[3] < 1) return { ratio: 0, why: 'fond transparent' };
  let worst = { ratio: 99 }, n = 0;
  p.querySelectorAll('*').forEach(e => { if (![...e.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) return; n++;
    const a = lum(rgb(getComputedStyle(e).color)), b = lum(bg), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < worst.ratio) worst = { ratio: r, why: e.textContent.slice(0, 30) }; });
  worst.n = n; return worst; }"""
# les points des traits du dessin (tous les 0,5 px environ) qui tombent sous le bouton « i »
UNDER_JS = """() => { const b = document.querySelector('.cmp-credit .mpc-i').getBoundingClientRect(); let hits = 0, n = 0, pts = 0;
  document.querySelectorAll('.cmp-svgbox svg :is(path, line, polyline, polygon, circle, ellipse, rect)').forEach(e => { if (e.closest('defs')) return;
    const m = e.getScreenCTM(), len = e.getTotalLength(), steps = Math.max(1, Math.ceil(len * Math.abs(m.a || 1) * 2)); n++;
    for (let i = 0; i <= steps; i++) { pts++; const q = e.getPointAtLength(len * i / steps), x = m.a * q.x + m.c * q.y + m.e, y = m.b * q.x + m.d * q.y + m.f;
      if (x > b.left && x < b.right && y > b.top && y < b.bottom) hits++; } });
  return { hits, n, pts, other: document.querySelectorAll('.cmp-svgbox svg :is(use, image, text)').length }; }"""


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def check_bubble(pg, fr, host, lang, want, links, below=False):
    """Ouvre la bulle du « i » de `host`, vérifie textes, liens, nom accessible et place dans la fenêtre. La laisse ouverte."""
    btn = fr.locator(host + ' .mpc-i')
    assert btn.get_attribute('title') == want[0] and btn.get_attribute('aria-label') == want[0]
    btn.click()
    attendre_images(fr, 2)
    assert fr.evaluate(TEXTS_JS) == want
    assert fr.evaluate("() => [...document.querySelectorAll('.mpc-pop a')].map(a => [a.href, a.target, a.rel])") == [[h, '_blank', 'noopener'] for h in links]
    assert fr.evaluate("() => document.querySelector('.mpc-pop').getAttribute('role')") == 'dialog'
    box = fr.evaluate(BOX_JS)
    assert min(box['l'], box['t'], box['r'], box['b']) >= 8 - .5 and box['w'] <= 460 + .5, box
    if below:
        assert box['pt'] >= box['ib']['bottom'], box
    else:
        assert box['pb'] <= box['ib']['top'] or box['t'] <= 8.5, box
    return btn


def is_open(fr):
    return fr.evaluate("() => !!document.querySelector('.mpc-pop')")


def close_gestures(pg, fr, btn, elsewhere):
    """La bulle ouverte : Échap la ferme et rend le focus ; puis un clic ailleurs la ferme."""
    pg.keyboard.press('Escape')
    assert not is_open(fr)
    assert btn.evaluate("e => e === document.activeElement && e.getAttribute('aria-expanded') === 'false'")
    btn.click()
    assert is_open(fr)
    btn.click()
    assert not is_open(fr)
    btn.click()
    fr.locator(elsewhere).first.click(position={'x': 2, 'y': 2})
    assert not is_open(fr)


def contrast_in_themes(fr, btn, set_theme):
    for th in THEMES:
        set_theme(th)
        attendre_images(fr, 2)
        btn.click()
        worst = fr.evaluate(CONTRAST_JS)
        assert worst['n'] >= 2 and worst['ratio'] >= 4.5, (th, worst)
        btn.click()
    set_theme('cw-nato')


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1280, 900, False), (390, 844, True)])
def test_credits_bubbles(browser, w, h, touch):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = browser.new_context(viewport={'width': w, 'height': h}, locale='fr-FR', **kw)
    ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();")
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)

    # l'accueil
    height = pg.evaluate("() => document.getElementById('credits').getBoundingClientRect().height")
    assert height <= 70, height
    size = pg.evaluate("() => { const r = document.querySelector('#credits .mpc-i').getBoundingClientRect(); return [r.width, r.height]; }")
    assert size == ([44, 44] if touch else [32, 32]), size
    assert pg.evaluate("() => document.querySelector('#credits').innerText.trim()") == 'SQUADRON READY ROOM FAMILY ↗'
    for lang in ('fr', 'en'):
        if lang == 'en':
            btn = check_bubble(pg, pg.main_frame, '#credits', 'fr', ALL['fr'], LINKS)
            pg.evaluate("() => document.getElementById('flag-btn').click()")
            attendre(pg, "!document.querySelector('.mpc-pop') && document.querySelector('#credits .mpc-i').title === 'Credits'", 'la bulle fermée et l’infobulle en anglais', lu="document.querySelector('#credits .mpc-i').title")
        btn = check_bubble(pg, pg.main_frame, '#credits', lang, ALL[lang], LINKS)
        close_gestures(pg, pg.main_frame, btn, '.foot')
    contrast_in_themes(pg.main_frame, pg.locator('#credits .mpc-i'),
                       lambda th: pg.evaluate("(t) => { const s = document.getElementById('theme-sel'); s.value = t; s.dispatchEvent(new Event('change', { bubbles: true })); }", th))
    pg.evaluate("() => document.getElementById('flag-btn').click()")       # retour au français

    # le Flight Configurator, sur le Mi-24P de l'exemple (posé ici : après lui, l'accueil se replace de lui-même un instant plus tard, ce qui fermerait la bulle)
    exemple(pg, 'fl')
    pg.evaluate("() => document.getElementById('card-fc').click()")
    fr = attendre_outil(pg, 'fc', delai=30000)
    fr.evaluate("() => { const b = document.getElementById('blk-cmp'); if (b && !b.open) b.open = true; }")
    fr.wait_for_selector('.cmp-credit .mpc-i')
    fr.locator('.cmp-credit .mpc-i').scroll_into_view_if_needed()
    attendre_images(fr, 3)
    assert 'MI-24P' in fr.locator('#blk-cmp').inner_text().upper()
    place = fr.evaluate("""() => { const v = document.querySelector('.cmp-view').getBoundingClientRect(), b = document.querySelector('.cmp-credit .mpc-i').getBoundingClientRect();
        return [b.top - v.top, v.right - b.right, b.width, b.height]; }""")
    assert place == pytest.approx([4, 4, 44, 44] if touch else [4, 4, 32, 32], abs=.6), place
    under = fr.evaluate(UNDER_JS)
    assert under['pts'] > 5000 and under['other'] == 0 and under['hits'] == 0, under
    for lang in ('fr', 'en'):
        if lang == 'en':
            btn = check_bubble(pg, fr, '.cmp-credit', 'fr', ART['fr'], [], below=True)
            fr.evaluate("() => setLang('en')")
            attendre(fr, "!document.querySelector('.mpc-pop') && !!document.querySelector('.cmp-credit .mpc-i') && document.querySelector('.cmp-credit .mpc-i').title === 'Credits'", 'la bulle fermée et l’infobulle en anglais')
        btn = fr.locator('.cmp-credit .mpc-i')
        btn.scroll_into_view_if_needed()
        attendre_images(fr, 2)
        check_bubble(pg, fr, '.cmp-credit', lang, ART[lang], [], below=True)
        close_gestures(pg, fr, btn, '.cmp-strip')
        assert fr.evaluate("() => document.getElementById('blk-cmp').open")       # Échap n'a fermé que la bulle
    contrast_in_themes(fr, fr.locator('.cmp-credit .mpc-i'), lambda th: fr.evaluate("(t) => document.body.setAttribute('data-theme', t)", th))
    assert errs == []
    ctx.close()
