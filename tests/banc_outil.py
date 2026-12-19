"""Ouvrir un outil de la suite par son fichier (dist/dcs_<outil>.html), sans le shell : un test qui ne porte pas sur ce qui relie l'outil au shell (retour à l'accueil, trame, barre de l'accueil, Ctrl+S de l'accueil,
fichier de travail, partage) n'a pas à décoder les sept outils embarqués du shell (9 Mo de base64) ni à ouvrir l'outil dans un cadre : le fichier de l'outil se charge en 0,1 s au lieu de 1,5 à 2 s.
Le stockage que l'exemple du shell (MP_WORK_EXAMPLE) écrit est relevé une fois par processus et par (groupe, langue), puis posé avant le chargement de l'outil : l'outil lit les mêmes clés qu'à son ouverture par le shell.
L'outil est posé dans un iframe d'une page du banc (tests/fixtures/banc_cadre.html, une garde de l'outil seul l'exige) ; le cadre rendu s'emploie comme celui du shell (`fr.evaluate`, `fr.locator`…). Ce module n'a pas de `test_` dans son nom : pytest ne le collecte pas."""
import atexit
import json
import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
FICHIER = {'bg': 'dcs_briefing_generator.html', 'dg': 'dcs_datacard_generator.html', 'fc': 'dcs_flight_configurator.html', 'hq': 'dcs_hq.html', 'rp': 'dcs_route_planner.html',
           'rs': 'dcs_recon_station.html', 'fm': 'dcs_field_manual.html'}
_EXEMPLES = {}
# l'init : pose le stockage une seule fois par page (un rechargement ne le remet pas : un test qui recharge garde ce que l'outil a écrit)
_INIT = "(() => { if (window.parent !== window) return; try { if (sessionStorage.getItem('__banc_graine') === null) { sessionStorage.setItem('__banc_graine', '1'); const d = %s; Object.keys(d).forEach(k => localStorage.setItem(k, d[k])); } } catch (e) {} })();"
LS_SEULEMENT = "() => { const o = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); o[k] = localStorage.getItem(k); } return o; }"


_PAGES = {}


def url(outil):
    """L'adresse de la page du banc qui pose l'outil dans un iframe `srcdoc`, comme le fait le shell (même origine que la page ; la garde de l'outil seul veut une page dans un cadre).
    La page est un fichier du dossier temporaire, écrit une fois par processus et par outil : le test ne la voit que par son adresse de fichier."""
    if outil not in _PAGES:
        texte = (ROOT / 'dist' / FICHIER[outil]).read_text(encoding='utf-8')
        texte = texte.replace('&', '&amp;').replace('"', '&quot;')
        dossier = Path(tempfile.gettempdir()) / ('mp_banc_cadres_%d' % os.getpid())
        if not dossier.exists():
            dossier.mkdir()
            atexit.register(shutil.rmtree, str(dossier), True)
        f = dossier / ('cadre_%s.html' % outil)
        f.write_text('<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Cadre du banc</title>'
                     '<style>html,body{margin:0;height:100%%;overflow:hidden;background:#000}iframe{display:block;border:0;width:100%%;height:100%%}</style></head>'
                     '<body><iframe id="iframe-%s" title="%s" srcdoc="%s"></iframe></body></html>' % (outil, outil, texte), encoding='utf-8')
        _PAGES[outil] = 'file://' + str(f)
    return _PAGES[outil]


def stockage_exemple(br, groupe, lang='fr'):
    """Les clés de localStorage après MP_WORK_EXAMPLE(groupe) dans le shell de langue `lang` (relevé une fois par processus) ; `groupe` est un nom, ou un tuple de noms."""
    cle = (groupe, lang)
    if cle not in _EXEMPLES:
        from banc_attente import attendre_shell, exemple
        ctx = br.new_context(viewport={'width': 1280, 'height': 800}, locale=lang + '-' + lang.upper())
        ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '%s'); } catch (e) {} })();" % lang)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
        pg = ctx.new_page()
        pg.goto(SHELL, wait_until='commit')
        attendre_shell(pg, 60000)
        for g in ((groupe,) if isinstance(groupe, str) else (groupe or ())):       # un groupe, ou plusieurs (un tuple : ils se posent l'un après l'autre, comme le shell)
            exemple(pg, g)
        _EXEMPLES[cle] = pg.evaluate(LS_SEULEMENT)
        ctx.close()
    return _EXEMPLES[cle]


def ouvrir(br, outil, w, h, groupe='mc', lang='fr', touch=False, contextes=None, route=None, graine=None, init=(), avant=None, **kw):
    """Un contexte neuf, l'outil `outil` ouvert par son fichier, le stockage de l'exemple `groupe` posé (groupe=None : seulement la langue). Rend (page, cadre)."""
    from banc_attente import attendre_etat
    cles = dict(stockage_exemple(br, groupe, lang))
    cles['lang_v1'] = lang
    cles.update(graine or {})
    opts = dict(has_touch=True, is_mobile=True) if touch else {}
    opts.update(kw)
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **opts)
    ctx.add_init_script(_INIT % json.dumps(cles))
    for script in init:        # les scripts d'init du test, après le stockage de l'exemple
        ctx.add_init_script(script)
    if route is None:
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    if contextes is not None:
        contextes.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    if route is not None:
        pg.route('**/*', route)
    if avant is not None:
        avant(pg)
    pg.goto(url(outil), wait_until='commit')
    attendre_etat(pg, "(t) => { const f = document.getElementById('iframe-' + t), d = f && f.contentDocument; return !!d && d.readyState === 'complete' && d.body && d.body.children.length > 0 && f.contentWindow.location.href !== 'about:blank'; }",
                  "l'outil %s chargé par son fichier, dans le cadre du banc" % outil, arg=outil, lecture="(t) => { const f = document.getElementById('iframe-' + t); return f && f.contentDocument ? f.contentDocument.readyState : '(pas de cadre)'; }", delai=30000)
    return pg, pg.query_selector('#iframe-' + outil).content_frame()




def attendre_rp_ouvert(pg, fr, delai=15000):
    """Le Route Planner ouvert par son fichier est prêt, comme attendre_rp l'attend dans le shell (window.__RP posé, carte créée à une taille non nulle, deux images). Rend le cadre."""
    from banc_attente import RP_PRET, RP_PRET_LU, attendre_etat, attendre_images
    attendre_etat(fr, RP_PRET, 'le Route Planner prêt (window.__RP posé, carte créée à une taille non nulle)', lecture=RP_PRET_LU, delai=delai)
    attendre_images(fr, 2, delai)
    return fr


def ouvert(br, outil, w, h, groupe=None, lang='fr', touch=False, **kw):
    """ouvrir, puis l'attente de l'outil prêt : le Route Planner a sa carte créée (attendre_rp_ouvert). Rend (page, cadre)."""
    pg, fr = ouvrir(br, outil, w, h, groupe=groupe, lang=lang, touch=touch, **kw)
    if outil == 'rp':
        attendre_rp_ouvert(pg, fr)
    return pg, fr
