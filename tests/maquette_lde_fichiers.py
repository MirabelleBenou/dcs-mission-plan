"""La maquette du lot lde-fichiers (étape 1) : « Ouvrir… » et « Sauvegarder » de la barre ne font plus que le travail entier ; les imports d'un fichier ou d'un autre outil sont dans la section qui s'en sert.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium), sans réseau (toute requête qui n'est pas file:, data: ou blob: est bloquée).
Ce n'est pas un test (pas de test_ au début du nom) : python3 -B tests/maquette_lde_fichiers.py <dossier de sortie> écrit les captures PNG et rend la mesure de la barre de chacune."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')


def contexte(br, w, h, lang='fr', touch=False):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    c = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), timezone_id='Europe/Paris', accept_downloads=True, **kw)
    c.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '%s'); } catch (e) {} })();" % lang)
    c.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    return c


def ouvrir(br, outil, w, h, lang='fr', touch=False, travail=True, theme=None):
    """Le shell, l'exemple du Mission Commander et du Flight Leader (ou rien : l'outil vide), l'outil ouvert et au repos."""
    c = contexte(br, w, h, lang, touch)
    pg = c.new_page()
    pg.goto(SHELL)
    attendre_shell(pg, 60000)
    if travail:
        exemple(pg, 'fl')
        exemple(pg, 'mc')
    if theme:
        pg.evaluate('(t) => setTheme(t)', theme)
    pg.evaluate('(t) => openModule(t)', outil)
    fr = attendre_rp(pg) if outil == 'rp' else attendre_outil(pg, outil)
    pg.wait_for_timeout(500)
    pg.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('show'); }")
    return c, pg, fr


def amener(fr, sel, haut=False):
    """Fait défiler le panneau jusqu'à l'élément, de façon qu'il soit entier à l'écran."""
    fr.evaluate("([s, h]) => { const e = document.querySelector(s); e.scrollIntoView({ block: h ? 'start' : 'center' }); }", [sel, haut])
    fr.wait_for_timeout(250)


def barre(fr):
    """La mesure de la barre : les boutons de fichier (texte, largeur), l'étape de C5 (tb-stN), le défilement."""
    return fr.evaluate("""() => { const tb = document.querySelector('.toolbar'), r = e => e ? [Math.round(e.getBoundingClientRect().left), Math.round(e.getBoundingClientRect().width), Math.round(e.getBoundingClientRect().height)] : null;
      const st = (tb.className.match(/tb-st\\d+/g) || []).join(' ');
      const o = document.getElementById('btn-open') || document.getElementById('btn-json-import') || document.getElementById('btn-load');
      return { etape: st, deborde: tb.scrollWidth > tb.clientWidth, ouvrir: { id: o.id, menu: o.hasAttribute('aria-haspopup'), texte: o.textContent.trim(), titre: o.title, boite: r(o) },
        sauvegarder: r(document.getElementById('btn-save') || document.getElementById('btn-json-export')), exporter: r(document.getElementById('btn-export-menu') || document.getElementById('btn-export') || document.getElementById('btn-print')) }; }""")


def main(sortie):
    from playwright.sync_api import sync_playwright
    out = Path(sortie)
    out.mkdir(parents=True, exist_ok=True)
    mes = {}
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        for (w, h, touch) in [(1280, 800, False), (390, 844, True)]:
            k = str(w)
            # ---------------------------------------------------------------- RP
            c, pg, fr = ouvrir(br, 'rp', w, h, touch=touch, travail=False)
            mes['rp_%s' % k] = barre(fr)
            pg.screenshot(path=str(out / ('rp_%s_01_barre_et_route_vide.png' % k)))
            c.close()
            c, pg, fr = ouvrir(br, 'rp', w, h, touch=touch)
            fr.evaluate("() => { document.getElementById('imp-route').open = true; }")
            amener(fr, '#imp-route')
            pg.screenshot(path=str(out / ('rp_%s_02_section_route_imports.png' % k)))
            fr.evaluate("() => { document.getElementById('imp-route').open = false; }")
            amener(fr, '#imp-route')
            pg.screenshot(path=str(out / ('rp_%s_03_section_route_repliee.png' % k)))
            if touch:
                fr.tap('#tab-bar [data-tab="layers"]')
            else:
                fr.evaluate("() => { const d = document.querySelector('.ed-section[data-section=\"layers\"]'); const b = d.querySelector('.ed-head'); if (d.getAttribute('data-open') !== 'true') b.click(); }")
            fr.wait_for_timeout(300)
            amener(fr, '#imp-layers')
            pg.screenshot(path=str(out / ('rp_%s_04_section_calques_imports.png' % k)))
            fr.evaluate('() => window.scrollTo(0, 0)')
            fr.click('#btn-export-menu') if not touch else fr.tap('#btn-export-menu')
            fr.wait_for_timeout(300)
            pg.screenshot(path=str(out / ('rp_%s_05_menu_exporter.png' % k)))
            c.close()
            # ---------------------------------------------------------------- FC
            c, pg, fr = ouvrir(br, 'fc', w, h, touch=touch, travail=False)
            mes['fc_%s' % k] = barre(fr)
            pg.screenshot(path=str(out / ('fc_%s_01_barre_et_groupes_vide.png' % k)))
            amener(fr, '#fc-imp')
            pg.screenshot(path=str(out / ('fc_%s_02_section_groupes_imports.png' % k)))
            c.close()
            c, pg, fr = ouvrir(br, 'fc', w, h, touch=touch)
            amener(fr, '#fc-imp')
            pg.screenshot(path=str(out / ('fc_%s_03_section_groupes_travail_en_cours.png' % k)))
            fr.evaluate('() => window.scrollTo(0, 0)')
            fr.click('#btn-export') if not touch else fr.tap('#btn-export')
            attendre(fr, "!document.getElementById('fn-modal').hidden", 'la fenêtre du nom ouverte')
            fr.wait_for_timeout(300)
            pg.screenshot(path=str(out / ('fc_%s_04_fenetre_exporter.png' % k)))
            c.close()
            # ---------------------------------------------------------------- DG
            c, pg, fr = ouvrir(br, 'dg', w, h, touch=touch, travail=False)
            mes['dg_%s' % k] = barre(fr)
            pg.screenshot(path=str(out / ('dg_%s_01_barre_et_datacards_vide.png' % k)))
            c.close()
            c, pg, fr = ouvrir(br, 'dg', w, h, touch=touch)
            fr.evaluate("() => { document.getElementById('pk-imp').open = true; }")
            amener(fr, '#pack-bar', haut=True)
            pg.screenshot(path=str(out / ('dg_%s_02_section_datacards_imports.png' % k)))
            fr.evaluate('() => window.scrollTo(0, 0)')
            fr.click('#btn-print') if not touch else fr.tap('#btn-print')
            attendre(fr, "!document.getElementById('export-modal').hidden", 'la fenêtre Exporter ouverte')
            fr.wait_for_timeout(300)
            pg.screenshot(path=str(out / ('dg_%s_04_fenetre_exporter.png' % k)))
            c.close()
        # l'anglais, puis « Salle des cartes · jour », à 1 280 : la section qui porte les imports, outil par outil
        for (lang, theme, nom) in [('en', None, 'en'), ('fr', 'cartes-jour', 'cartes_jour')]:
            c, pg, fr = ouvrir(br, 'rp', 1280, 800, lang=lang, theme=theme)
            fr.evaluate("() => { document.getElementById('imp-route').open = true; }")
            amener(fr, '#imp-route')
            mes['rp_1280_%s' % nom] = barre(fr)
            pg.screenshot(path=str(out / ('rp_1280_06_%s_section_route_imports.png' % nom)))
            c.close()
            c, pg, fr = ouvrir(br, 'fc', 1280, 800, lang=lang, theme=theme, travail=False)
            amener(fr, '#fc-imp')
            mes['fc_1280_%s' % nom] = barre(fr)
            pg.screenshot(path=str(out / ('fc_1280_05_%s_section_groupes_imports.png' % nom)))
            c.close()
            c, pg, fr = ouvrir(br, 'dg', 1280, 800, lang=lang, theme=theme, travail=False)
            mes['dg_1280_%s' % nom] = barre(fr)
            pg.screenshot(path=str(out / ('dg_1280_05_%s_section_datacards_imports.png' % nom)))
            c.close()
        # étape 2 : le Briefing Generator (section 01 EN-TÊTE : Importer, rangée Gabarits) et la Recon Station (Ouvrir… simple, l'image dans « Image source »)
        for w, h, touch in ((1280, 800, False), (390, 844, True)):
            k = str(w)
            c, pg, fr = ouvrir(br, 'bg', w, h, touch=touch, travail=False)
            fr.evaluate("() => { const d = document.querySelector('#editor > details.ed-section[data-section=\"header\"]'); d.open = true; document.getElementById('bg-imp').open = true; }")
            if touch:
                fr.evaluate("() => { const b = document.querySelector('.ui-tabbar [data-tab]'); if (b) b.click(); }")
            amener(fr, '#bg-imp', haut=True)
            mes['bg_%s' % k] = barre(fr)
            pg.screenshot(path=str(out / ('bg_%s_01_section_en_tete_imports.png' % k)))
            c.close()
            c, pg, fr = ouvrir(br, 'rs', w, h, touch=touch, travail=False)
            mes['rs_%s' % k] = barre(fr)
            pg.screenshot(path=str(out / ('rs_%s_01_barre_et_image_source.png' % k)))
            c.close()
        br.close()
    print(json.dumps(mes, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])
