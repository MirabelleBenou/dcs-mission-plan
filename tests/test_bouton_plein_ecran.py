"""Le bouton « toute la fenêtre » du Briefing Generator et du Datacard Generator ne couvre jamais la première page : là où elle passerait sous lui, elle commence 8 px sous lui.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau), à 360 px au doigt et à 1 366 px à la souris ; les contrôles passent par le DOM."""
import pytest

from banc_attente import attendre, attendre_images
from test_lisibilite import browser, shell, ouvre, needs_pw  # noqa: F401

PAGE = {'bg': '#preview .page', 'dg': '#preview .dc-page'}
MESURE = """(sel) => { const id = document.getElementById('bg-full-btn') ? 'bg-full-btn' : 'dg-full-btn', w = document.getElementById('preview-wrap');
  w.scrollTop = 0; window.scrollTo(0, 0);
  const b = document.getElementById(id).getBoundingClientRect(), p = document.querySelector(sel).getBoundingClientRect();
  return { bouton: b.width, couvre: b.right > p.left && b.bottom > p.top && b.left < p.right, ecart: p.top - b.bottom, baissee: w.classList.contains('fb-clear'), marge: parseFloat(getComputedStyle(w).paddingTop) }; }"""
# la marge haute de l'aperçu, avec et sans la classe posée
MARGES = """() => { const w = document.getElementById('preview-wrap'), lue = () => parseFloat(getComputedStyle(w).paddingTop), avec = lue(), c = w.classList.contains('fb-clear');
  w.classList.remove('fb-clear'); const sans = lue(); w.classList.toggle('fb-clear', c); return { classe: c, avec: avec, sans: sans }; }"""


def degage(fr, tool, moment):
    """La première page affichée, le bouton ne la recouvre pas ; rend la mesure."""
    attendre(fr, """(sel) => { const b = document.querySelector('#bg-full-btn, #dg-full-btn').getBoundingClientRect(), e = document.querySelector(sel), w = document.getElementById('preview-wrap');
      if (!e || !b.width || !w.clientWidth) return false; w.scrollTop = 0; const p = e.getBoundingClientRect(); return p.width > 0 && !(b.right > p.left && b.bottom > p.top && b.left < p.right); }""",
             '%s %s : la première page dégagée du bouton' % (tool, moment), arg=PAGE[tool])
    m = fr.evaluate(MESURE, PAGE[tool])
    assert m['bouton'] > 0 and not m['couvre'], (tool, moment, m)
    if m['baissee']:
        assert m['ecart'] >= 7.5, (tool, moment, m)
    return m


def plein(fr, on):
    fr.evaluate("() => document.querySelector('#bg-full-btn, #dg-full-btn').click()")
    attendre(fr, "document.querySelector('#bg-full-btn, #dg-full-btn').getAttribute('aria-pressed') === arg", 'le plein écran basculé', arg='true' if on else 'false')
    attendre_images(fr, 3)


@needs_pw
@pytest.mark.parametrize('tool', ['bg', 'dg'])
@pytest.mark.parametrize('w,h,touch', [(360, 740, True), (1366, 900, False)])
def test_the_button_never_covers_the_first_page_and_print_keeps_its_margin(browser, tool, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    try:
        fr = ouvre(pg, [tool])[tool]
        if w < 1024:
            fr.evaluate("() => [...document.querySelectorAll('[data-tab=preview]')].find(e => e.offsetWidth).click()")
        hors = degage(fr, tool, 'hors plein écran')
        if touch:
            assert hors['baissee'] and hors['marge'] == 64, hors
        elif tool == 'bg':
            assert not hors['baissee'] and hors['marge'] < 54, hors       # à 1 366 px, la page du BG garde sa marge
        plein(fr, True)
        if touch:       # sous 720 px la sortie est dans la barre du bas : ni bouton sur la page ni bande vide
            m = fr.evaluate(MESURE, PAGE[tool])
            assert m['bouton'] == 0 and not m['baissee'] and m['marge'] == 16, m
        else:
            degage(fr, tool, 'en plein écran')
        plein(fr, False)
        degage(fr, tool, 'au retour du plein écran')
        if not touch:
            for largeur in (1100, 1366):                                  # un changement de largeur refait la marge
                pg.set_viewport_size({'width': largeur, 'height': h})
                attendre_images(fr, 3)
                degage(fr, tool, 'à %d px' % largeur)
        pg.emulate_media(media='print')
        m = fr.evaluate(MARGES)
        assert m['avec'] == m['sans'], m                                  # la classe ne change rien à l'impression
        if touch:
            assert m['classe'], m
        pg.emulate_media(media='screen')
        assert pg.errs == []
    finally:
        pg.context.close()
