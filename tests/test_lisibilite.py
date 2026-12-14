"""Lisibilité : l'état de sauvegarde en mots, les contrastes, la police des champs du Briefing Generator, les × en filet, les indices, les textes.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) à deux tailles de fenêtre, 1 366 x 820 (bureau) et 390 x 844 (téléphone) ; les contrôles passent par le DOM et le calcul
(contraste WCAG 2 sur les couleurs calculées et sur chaque arrêt de couleur du fond réel, le dégradé de la barre compris), jamais par une capture comparée au pixel.
MP_LISIBILITE_OUT=<fichier> : le tableau des contrastes mesurés y est écrit (JSON)."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _navigateur import CHROMIUM  # noqa: E402
from _changelog import section_contenant  # noqa: E402
from banc_attente import attendre, attendre_barre_stable, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
REF_KEY = 'mp_work_saved_v1'
THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east')
NOMS = {'fr': ['Cold War OTAN', 'Cold War soviétique', 'OTAN moderne', "Bloc de l’Est moderne"], 'en': ['Cold War NATO', 'Cold War Soviet', 'Modern NATO', 'Modern Eastern Bloc']}
OUTILS = ('bg', 'rs', 'rp', 'dg', 'fc')                  # ceux qui sauvegardent le travail
SEUIL = 4.5
CSS_FIGE = '*, *::before, *::after { transition: none !important; animation: none !important; } .toast, #toast, [class*="toast"] { display: none !important; }'

# Le contraste WCAG 2 d'un élément : sa couleur calculée contre chaque arrêt de couleur de son fond réel (couleurs unies et arrêts des dégradés, composés par le dessus, de la couche la plus proche à la plus lointaine) ; le plus défavorable compte.
CONTRASTE_JS = """(() => {
  const parse = (s) => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const over = (top, bot) => { const a = top.a; return { r: top.r * a + bot.r * (1 - a), g: top.g * a + bot.g * (1 - a), b: top.b * a + bot.b * (1 - a), a: 1 }; };
  const ratio = (f, b) => { const L1 = lum(f), L2 = lum(b); return (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05); };
  const hex = (c) => '#' + [c.r, c.g, c.b].map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const layers = (el) => {
    const out = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e), bc = parse(cs.backgroundColor), bi = cs.backgroundImage;
      const stops = (bi && bi !== 'none') ? (bi.match(/rgba?\\([^)]+\\)/g) || []).map(parse) : [];
      if (stops.length) out.push({ stops: stops, base: bc && bc.a > 0 ? bc : null });
      else if (bc && bc.a > 0) out.push({ stops: [bc], base: null });
      if (bc && bc.a === 1 && !stops.length) break;
    }
    return out;
  };
  window.__contraste = (el, couleur) => {
    const fg = parse(couleur || getComputedStyle(el).color), ls = layers(el);
    let combos = [[]];
    ls.forEach(L => { const nc = []; combos.forEach(c => L.stops.forEach(s => nc.push(c.concat([{ s: s, base: L.base }])))); combos = nc; });
    let pire = 99, fond = null;
    combos.forEach(c => {
      let bg = { r: 0, g: 0, b: 0, a: 1 };
      for (let i = c.length - 1; i >= 0; i--) { if (c[i].base) bg = over(c[i].base, bg); bg = over(c[i].s, bg); }
      const r = ratio(fg.a < 1 ? over(fg, bg) : fg, bg);
      if (r < pire) { pire = r; fond = hex(bg); }
    });
    return { ratio: Math.round(pire * 100) / 100, fond: fond, fg: hex(fg), n: combos.length };
  };
})()"""
MESURES = []                                            # { où, thème, quoi, ratio, fond, fg }


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w, h, lang='fr', touch=False, seed=None, exemples=True):
    """Le shell avec les deux exemples (mc, fl) ; seed : { clé: texte } posées avant le chargement, une fois par onglet."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    if seed:
        ctx.add_init_script("(() => { if (!sessionStorage.getItem('seeded')) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.setItem('seeded', '1'); } })()" % json.dumps(seed))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    pg.add_style_tag(content=CSS_FIGE)
    pg.evaluate(CONTRASTE_JS)
    for g in (('mc', 'fl') if exemples else ()):
        exemple(pg, g)
    return pg


def ouvre(pg, ids):
    """Ouvre chaque outil de ids, la barre au repos ; rend { id: cadre } (les cadres restent chargés, un seul est affiché)."""
    frs = {}
    for tid in ids:
        pg.evaluate("(t) => MP_OPEN_MODULE(t)", tid)
        fr = attendre_outil(pg, tid, delai=60000)
        attendre_images(fr, 2)
        fr.add_style_tag(content=CSS_FIGE)
        fr.evaluate(CONTRASTE_JS)
        attendre_barre_stable(fr)
        frs[tid] = fr
    return frs


def montre(pg, tid):
    """Affiche l'outil tid (un outil caché n'a pas de boîte à mesurer) et rend son cadre, la barre au repos."""
    pg.evaluate("(t) => MP_OPEN_MODULE(t)", tid)
    fr = attendre_outil(pg, tid, delai=60000)
    attendre_barre_stable(fr)
    return fr


def theme(pg, frs, th):
    pg.evaluate("(t) => setTheme(t)", th)
    for fr in frs.values():
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + th, arg=th, delai=15000, polling=100)


def note(echecs, ok, msg):
    if not ok:
        echecs.append(msg)


def mesure(echecs, fr, tid, th, nom, sel, genre='text', seuil=SEUIL, attendu=None, exige=True):
    """Le contraste de `sel` (texte ou bordure) ; consigné dans MESURES ; exige : sous le seuil, un échec. attendu : la couleur écrite par le lot (hexadécimal minuscule)."""
    r = fr.evaluate("([s, g]) => { const e = document.querySelector(s); if (!e) return null; const cs = getComputedStyle(e); return window.__contraste(e, g === 'border' ? cs.borderTopColor : cs.color); }", [sel, genre])
    if r is None:
        echecs.append('%s %s : %s (%s) absent' % (tid, th, nom, sel))
        return None
    MESURES.append({'ou': tid, 'theme': th, 'quoi': nom + ('' if genre == 'text' else ' (bordure)'), 'ratio': r['ratio'], 'fond': r['fond'], 'couleur': r['fg']})
    if exige and r['ratio'] < seuil:
        echecs.append('%s %s : %s %s sur %s = %s : 1 (< %s)' % (tid, th, nom, r['fg'], r['fond'], r['ratio'], seuil))
    if attendu is not None and r['fg'] != attendu:
        echecs.append('%s %s : %s vaut %s, attendu %s' % (tid, th, nom, r['fg'], attendu))
    return r


def ecrit_mesures():
    out = os.environ.get('MP_LISIBILITE_OUT')
    if out:
        Path(out).write_text(json.dumps(MESURES, indent=1, ensure_ascii=False), encoding='utf-8')


def etat_sauvegarde(pg, st):
    """Pose l'état de sauvegarde st (vide, n, u, s) au shell et rend sa phrase."""
    if st == 'vide':
        pg.evaluate("() => { SUITE_KEYS.forEach(k => localStorage.removeItem(k)); localStorage.removeItem('%s'); suiteSaveRecalc(); }" % REF_KEY)
    elif st == 'n':
        pg.evaluate("() => { localStorage.removeItem('%s'); suiteSaveRecalc(); }" % REF_KEY)
    elif st == 'u':
        pg.evaluate("() => { localStorage.setItem('%s', JSON.stringify({ sig: '00000000:0', at: 1, dirtyAt: null })); suiteSaveRecalc(); }" % REF_KEY)
    elif st == 's':
        pg.evaluate("() => { localStorage.setItem('%s', JSON.stringify({ sig: suiteSig(suiteWorkKeys()), at: Date.now(), dirtyAt: null })); suiteSaveRecalc(); }" % REF_KEY)
    attendre(pg, "SUITE.sv.st === arg", "l'état " + st, lu="SUITE.sv.st", arg=st, delai=15000, polling=100)
    return pg.evaluate("(s) => suiteSavePhrase(s)", st)


MOT = """() => { const b = document.getElementById('btn-save') || document.getElementById('btn-json-export'), w = b && b.querySelector('.mp-sv-word'), l = document.querySelector('.mp-sv-line'), bar = document.querySelector('.toolbar'),
  app = document.querySelector('.app'), r = e => e.getBoundingClientRect();
  return { mot: w ? w.textContent : null, st: w ? w.dataset.st : null, motW: w ? r(w).width : 0, couleur: w ? getComputedStyle(w).color : null, police: w ? getComputedStyle(w).fontFamily : null, taille: w ? getComputedStyle(w).fontSize : null,
           poids: w ? getComputedStyle(w).fontWeight : null, casse: w ? getComputedStyle(w).textTransform : null,
           ligne: l ? l.textContent : null, ligneCachee: l ? l.hidden : null, ligneRect: l && !l.hidden ? [r(l).top, r(l).bottom, r(l).left, r(l).right] : null, ligneSt: l ? l.dataset.st : null,
           st5: bar.classList.contains('tb-st5'), appTop: app ? r(app).top : null, mpTop: getComputedStyle(document.body).getPropertyValue('--mp-top').trim(), actif: document.body.classList.contains('mp-sv-on'),
           aria: b ? b.getAttribute('aria-label') : null, titre: b ? b.title : null, points: document.querySelectorAll('.mp-dirty-dot').length }; }"""
RGB = {'#f0a24a': 'rgb(240, 162, 74)', '#b9ad8c': 'rgb(185, 173, 140)'}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Les textes et les sources (sans navigateur)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
CHANGELOG_BLOC = """**Easier to read**
- The save state is written in words under *Save*: *Never saved*, *Unsaved since 14:32* or *Saved at 14:32*; when the bar has no room left for the button names, it moves to a line below the bar. The orange dot and the home screen's stamp are gone.
- Texts that were too faint now read at 4.5:1 or more: the tool titles in the bar, the active tab of the bottom bar, the subtitles and stamps of the Soviet and Modern Eastern Bloc themes, and the section bands of the briefing preview.
- The Briefing Generator's fields and lists use Roboto Mono; the typewriter face stays in the briefing itself.
- The × buttons of the Briefing and Datacard Generators are outlined, rust only on hover.
- A field that takes a default value when left empty says so: *default: CAESAR-1*, *default: 220*.
- In English, the home screen's footer, the package file names and an unlinked datacard's tag are in English, and the fourth theme is *Modern Eastern Bloc* everywhere; in French, the themes read *Cold War soviétique* and *Bloc de l'Est moderne*.
- Without a wing set in HQ, the briefing's title reads *BRIEFING*, with no placeholder wing name; an operation name that already starts with "Operation" is no longer doubled.
"""
FM_FR = ('Sous **Sauvegarder**, une ligne dit l’état du travail depuis le dernier fichier de travail sauvegardé ou ouvert : « Non sauvegardé depuis 14 h 32 », « Sauvegardé à 14 h 32 » ou « Jamais sauvegardé » ; '
         'quand la barre n’a plus la place d’écrire le nom des boutons, cette ligne passe sous la barre. Un Exemple chargé n’est pas sauvegardé. HQ n’a pas cette ligne : son Sauvegarder écrit le .miz.')
FM_EN = ('Under **Save**, a line tells the state of the work since the last work file saved or opened: “Unsaved since 14:32”, “Saved at 14:32” or “Never saved”; '
         'when the bar has no room left for the button names, this line moves below the bar. A loaded Example is not saved. HQ has no such line: its Save writes the .miz.')
BUILDS = ['briefing_generator', 'datacard_generator', 'field_manual', 'flight_configurator', 'hq', 'mission_plan', 'recon_station', 'route_planner']


def lit(nom):
    return (ROOT / nom).read_text(encoding='utf-8')


def test_les_textes_et_les_sources():
    """C2 : le numéro, le CHANGELOG, le paragraphe du Field Manual, les planches, les noms de thèmes, les textes d'indice, le point et le tampon disparus, les 14 px de l'interface."""
    assert re.search(r'^DEV_BUILD = 3$', lit('version_block.py'), re.M)
    log = lit('CHANGELOG.md')
    u = section_contenant(log, '**Easier to read**')
    t = u.split('### All tools\n', 1)[1].split('\n### ', 1)[0]
    assert t == '\n**Build number on the hosted version**\n- Between two releases, the bottom of the home screen shows the build number, `MP-V2.4.0+3` for this one; a downloaded release shows none.\n\n' + CHANGELOG_BLOC, t
    fm = lit('build_field_manual.py')
    assert fm.count(FM_FR) == 1 and fm.count(FM_EN) == 1 and 'point orange' not in fm and 'orange dot' not in fm
    pl = lit('fm_planches_block.py')
    assert pl.count("D('paquet_CAESAR.zip', 'package_CAESAR.zip')") == 2 and pl.count("D('paquet_CAESAR.zip')") == 0
    # les noms de thèmes : dans les huit builds et leurs commentaires, plus aucune ancienne forme ; HQ garde ses échappements
    for b in BUILDS:
        src = lit('build_%s.py' % b)
        for vieux in ('Cold War Soviétique', 'Cold War Sovi\\u00e9tique', 'Bloc Est moderne', 'Modern East Bloc'):
            assert vieux not in src, (b, vieux)
    for b in ('briefing_generator', 'datacard_generator', 'flight_configurator', 'hq', 'mission_plan', 'recon_station', 'route_planner'):
        src = lit('build_%s.py' % b)
        assert src.count("Bloc de l’Est moderne") >= 2 and src.count('Modern Eastern Bloc') >= 1, b
    assert 'Cold War sovi\\u00e9tique' in lit('build_hq.py')
    # R5 : plus de 14 px dans l'interface, aux sélecteurs mesurés (les documents n'y sont pas)
    sels = {'build_datacard_generator.py': [r'\.pk-trig \{', r'\.tm-redw \.tm-warn', r'\.dge-go \{'], 'build_briefing_generator.py': [r'\.bge-go \{'],
            'build_route_planner.py': [r'\.sr-nm \{', r'\.cf-f-nm \{'], 'build_flight_configurator.py': [r'\.kb-t \{'], 'charts_pick_block.py': [r'\.kb-acf \{', r'\.kb-acx \{']}
    for f, lst in sels.items():
        src = lit(f)
        for sel in lst:
            m = re.search(r'^' + sel + r'[^}]*\}', src, re.M) or re.search(sel + r'[^}]*\}', src)
            tailles = re.findall(r'(?:font-size:\s*|font:\s*(?:italic |bold )?\d*\s*)(\d+)px', m.group(0)) if m else []
            assert tailles and '14' not in tailles and '13' in tailles, (f, sel, tailles)
    rp = lit('build_route_planner.py')
    m = re.search(r'^\.rs-pick \.tbm-trigger \{[^}]*\}', rp, re.M)
    tailles = re.findall(r'font-size:\s*(\d+)px', m.group(0)) if m else []
    assert tailles and '14' not in tailles and '13' in tailles, tailles
    # R2 : le point et le tampon n'existent plus nulle part
    for f in ('ui_block.py', 'suite_file_block.py', 'build_mission_plan.py'):
        src = lit(f)
        assert 'mp-dirty-dot' not in src and 'mp-has-dot' not in src and 'mp-savestamp' not in src, f
    for f in sorted((ROOT / 'dist').glob('*.html')):
        txt = f.read_text(encoding='utf-8')
        assert 'mp-dirty-dot' not in txt and 'mp-savestamp' not in txt and 'mp-has-dot' not in txt, f.name


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Le bureau, 1 366 x 820
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
def test_bureau_contrastes_police_croix_indices_textes(browser):
    """R1 a, c, d, e dans les quatre thèmes ; R2 (le mot sous Sauvegarder à 1 366, ses trois états, vide) ; R3 ; R4 ; R6 ; R7 a, d, f."""
    pg = shell(browser, 1366, 820)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'fm', 'hq'])
    echecs = []

    # ---- R1 a, c, d, e : par thème, par outil ----
    for th in THEMES:
        theme(pg, frs, th)
        soviet, est = th == 'cw-soviet', th == 'modern-east'
        sub = '#9aac85' if soviet else ('#97a081' if est else None)
        classif = {'cw-nato': '#d4847b', 'cw-soviet': '#d59595', 'modern-nato': '#898989', 'modern-east': '#d08a8a'}[th]       # A2.1 : NATO et OTAN moderne y entrent (éclaircis en luminosité seule)
        for tid, fr in frs.items():
            mesure(echecs, fr, tid, th, 'sous-titre de la barre', '.tb-brand-sub', attendu=sub)
            mesure(echecs, fr, tid, th, 'tampon de la barre', '.tb-classif', attendu=classif)
            mesure(echecs, fr, tid, th, 'tampon de la barre', '.tb-classif', 'border', attendu=classif)
        for tid, hexa in (('rs', '#d47db1'), ('fm', '#8c9baf'), ('fc', '#d5865c'), ('bg', '#c88f2c')):
            mesure(echecs, frs[tid], tid, th, 'titre de la barre', '.tb-brand-main', attendu=hexa)
        mesure(echecs, frs['dg'], 'dg', th, 'coordonnée valide', '.ed-coord.ok', attendu=sub)
        mesure(echecs, frs['fc'], 'fc', th, 'numéro de tronçon', '.rt-tab .rt-n', attendu=sub)
        mesure(echecs, frs['bg'], 'bg', th, 'bandeau de l\'aperçu', '.p-subsection', attendu='#f0e8d6' if th == 'cw-nato' else None)
        if th == 'cw-nato':
            fond = frs['bg'].evaluate("() => getComputedStyle(document.querySelector('.p-subsection')).backgroundColor")
            note(echecs, fond == 'rgb(58, 58, 34)', 'bandeau NATO : fond %s, attendu #3a3a22' % fond)
        # les couleurs d'outil de l'accueil (--a-*) ne bougent pas
        a = pg.evaluate("() => ['rs', 'fm', 'fc', 'bg'].map(k => getComputedStyle(document.documentElement).getPropertyValue('--a-' + k).trim().toLowerCase())")
        note(echecs, a == ['#c95a9c', '#7e8fa6', '#d0784a', '#c0892a'], 'couleurs d\'outil de l\'accueil : %s' % a)

    # ---- R7 a (pied de l'accueil) et b (noms de thèmes) en français ----
    for th, nom in zip(THEMES, NOMS['fr']):
        pg.evaluate("(t) => setTheme(t)", th)
        pied = pg.evaluate("() => document.getElementById('foot-info').textContent")
        note(echecs, pied == nom, 'pied de l\'accueil %s : %r, attendu %r' % (th, pied, nom))
    theme(pg, frs, 'cw-nato')
    for tid, fr in frs.items():
        if tid == 'fm':
            continue
        opts = fr.evaluate("() => [...document.querySelectorAll('option[data-i18n^=\"theme.\"]')].map(o => o.textContent)")
        note(echecs, opts == NOMS['fr'], '%s : noms de thèmes %s' % (tid, opts))
    shell_opts = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.textContent)")
    note(echecs, shell_opts == NOMS['fr'], 'accueil : noms de thèmes %s' % shell_opts)

    # ---- R2 : le mot sous « Sauvegarder », les trois états puis « vide » ----
    for st in ('n', 'u', 's'):
        phrase = etat_sauvegarde(pg, st)
        couleur = RGB['#b9ad8c'] if st == 's' else RGB['#f0a24a']
        for tid in OUTILS:
            fr = montre(pg, tid)
            attendre(fr, "(() => { const w = document.querySelector('.mp-sv-word'); return !!w && (arg ? !w.hidden && w.textContent === arg : w.hidden); })()", '%s : le mot de l\'état %s' % (tid, st), arg=phrase, lu="document.documentElement.outerHTML.length", delai=15000, polling=100)
            d = fr.evaluate(MOT)
            note(echecs, d['mot'] == phrase and d['st'] == st and d['motW'] > 0 and not d['st5'] and d['ligneCachee'] is True and not d['actif'], '%s %s : %s' % (tid, st, d))
            note(echecs, d['couleur'] == couleur and d['taille'] == '11px' and d['poids'] == '500' and d['casse'] == 'none' and 'Oswald' in d['police'], '%s %s : mise en forme %s' % (tid, st, d))
            note(echecs, d['points'] == 0 and (d['titre'] or '').startswith(phrase + ' — ') and d['aria'] == d['titre'], '%s %s : infobulle %s' % (tid, st, d))
            if st in ('u', 's'):
                for th in THEMES:
                    theme(pg, frs, th)
                    mesure(echecs, fr, tid, th, 'mot de l\'état ' + st, '.mp-sv-word')
                theme(pg, frs, 'cw-nato')
    note(echecs, frs['hq'].evaluate("() => !document.querySelector('.mp-sv-word') && !document.querySelector('.mp-sv-line')"), 'HQ n\'a ni mot ni ligne')
    for st in ('u', 's'):                                  # l'accueil : le mot, sur chaque thème (l'accueil est caché derrière l'outil ouvert : les couleurs calculées suffisent)
        etat_sauvegarde(pg, st)
        for th in THEMES:
            pg.evaluate("(t) => setTheme(t)", th)
            r = pg.evaluate("() => window.__contraste(document.querySelector('#btn-work-save .mp-sv-word'))")
            MESURES.append({'ou': 'accueil', 'theme': th, 'quoi': 'mot de l\'état ' + st, 'ratio': r['ratio'], 'fond': r['fond'], 'couleur': r['fg']})
            note(echecs, r['ratio'] >= SEUIL, 'accueil %s %s : mot %s' % (th, st, r))
    pg.evaluate("() => setTheme('cw-nato')")
    etat_sauvegarde(pg, 'u')

    # ---- R3 : Roboto Mono dans les champs du Briefing Generator, la machine à écrire dans l'aperçu ----
    fr = montre(pg, 'bg')
    fr.evaluate("() => { document.querySelectorAll('#editor details').forEach(d => { d.open = true; }); renderPreview(); }")
    fr.evaluate("() => document.fonts.ready")
    attendre(fr, "!previewTimer && !!document.querySelector('.p-sub')", "l'aperçu", delai=15000, polling=100)
    for th in THEMES:
        theme(pg, frs, th)
        r = fr.evaluate("""() => { const f = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).fontFamily : null; };
          return { input: f('.ed-field input[type=text]'), select: f('.ed-field select'), trigger: f('.ed-field .tbm-trigger.tbm-field'), liste: f('.ed-list-item textarea'), apercu: f('.p-bullets li') }; }""")
        for k in ('input', 'select', 'trigger', 'liste'):
            note(echecs, r[k] is not None and r[k].startswith('"Roboto Mono"'), 'BG %s : champ %s en %s' % (th, k, r[k]))
        if th in ('cw-nato', 'cw-soviet'):
            note(echecs, r['apercu'] is not None and 'Special Elite' in r['apercu'], 'BG %s : l\'aperçu garde sa police (%s)' % (th, r['apercu']))
    theme(pg, frs, 'cw-nato')
    coupes = fr.evaluate("""() => [...document.querySelectorAll('.ed-list-item textarea')].filter(t => t.clientWidth > 0 && t.rows < 6 && t.scrollHeight > t.clientHeight + 1).map(t => [t.value.slice(0, 30), t.rows, t.scrollHeight, t.clientHeight])""")
    note(echecs, coupes == [], 'BG : zones de texte coupées %s' % coupes)

    # ---- R4 : × en filet (BG, DG) ----
    for tid in ('bg', 'dg'):
        fr = montre(pg, tid)
        for th in THEMES:
            theme(pg, frs, th)
            r = fr.evaluate("""() => { const e = [...document.querySelectorAll('.ed-btn-icon:not(.neutral)')].find(x => x.offsetWidth > 0) || document.querySelector('.ed-btn-icon:not(.neutral)'); if (!e) return null;
              const cs = getComputedStyle(e), v = n => { const p = document.createElement('i'); p.style.color = 'var(--' + n + ')'; document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; }, b = e.getBoundingClientRect();
              return { bg: cs.backgroundColor, bord: cs.borderTopColor, ep: cs.borderTopWidth, col: cs.color, khaki: v('khaki-light'), paper: v('paper-light'), w: b.width, h: b.height, vu: e.offsetWidth > 0 }; }""")
            ok = r is not None and r['bg'] == 'rgba(0, 0, 0, 0)' and r['bord'] == r['khaki'] and r['ep'] == '1px' and r['col'] == r['paper']
            note(echecs, ok, '%s %s : × en filet %s' % (tid, th, r))
            if r and r['vu']:
                note(echecs, r['w'] >= 44 and r['h'] >= 44, '%s %s : × de %sx%s' % (tid, th, r['w'], r['h']))
        theme(pg, frs, 'cw-nato')
        loc = fr.locator('.ed-btn-icon:not(.neutral):visible').first
        loc.scroll_into_view_if_needed()
        loc.hover()
        r = fr.evaluate("""() => { const e = [...document.querySelectorAll('.ed-btn-icon:not(.neutral)')].find(x => x.matches(':hover')); if (!e) return null; const cs = getComputedStyle(e), v = n => { const p = document.createElement('i'); p.style.color = 'var(--' + n + ')'; document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; };
          return { bg: cs.backgroundColor, bord: cs.borderTopColor, rust: v('rust'), faded: v('red-faded') }; }""")
        note(echecs, r is not None and r['bg'] == r['rust'] and r['bord'] == r['faded'], '%s : × au survol %s' % (tid, r))
        pg.mouse.move(0, 0)

    # ---- R6 : les indices ----
    r = frs['dg'].evaluate("""() => ({ cs: [...document.querySelectorAll('#editor [data-gs$=".callsign"]')].map(e => e.placeholder), freq: [...document.querySelectorAll('.rc-freq input')].map(e => e.placeholder) })""")
    note(echecs, r['cs'][:2] == ['par défaut : CAESAR-1', 'par défaut : CAESAR-2'] and r['freq'] and set(r['freq']) == {'fréquence'}, 'DG : indices %s' % r)
    r = frs['fc'].evaluate("""() => ({ un: [...document.querySelectorAll('input[data-k="uname"]')].map(e => e.placeholder), ch: [...document.querySelectorAll('input[data-k="chan"]')].map(e => e.placeholder) })""")
    note(echecs, r['un'][:2] == ['par défaut : CAESAR-1', 'par défaut : CAESAR-2'] and r['ch'] and set(r['ch']) == {'fréquence'}, 'FC : indices %s' % r)
    attendre(frs['rp'], """document.querySelectorAll('#pts input[data-k="gs"]:not(:disabled)').length > 0""", 'les points de la route', delai=15000, polling=100)
    r = frs['rp'].evaluate("""() => ({ gs: [...document.querySelectorAll('#pts input[data-k="gs"]:not(:disabled)')].map(e => e.placeholder), attendu: 'déf. ' + speedDisp(S.groundSpeed), km: S.units.distance })""")
    note(echecs, r['gs'] and set(r['gs']) == {r['attendu']} and (r['km'] != 'km' or r['attendu'] == 'déf. 220'), 'RP : indices %s' % r)
    r = frs['bg'].evaluate("() => { openMetarAssistant(); const g = document.getElementById('ma-gust'); return g ? g.placeholder : null; }")
    note(echecs, r == 'facultatif', 'BG : indice des rafales %r' % r)

    # ---- R7 d : « OPÉRATION » et « MISSION » ne se doublent pas dans l'aperçu ----
    fr = montre(pg, 'bg')

    def apercu(fmt, op, mi, titre=''):
        fr.evaluate("([f, o, m, t]) => { state.meta.format = f; state.meta.operation = o; state.meta.mission = m; state.cover.title = t; applyFormatUi(); renderPreview(); }", [fmt, op, mi, titre])
        attendre(fr, "!previewTimer && !!document.querySelector('.p-sub') && document.querySelector('.p-sub').textContent.indexOf(arg) >= 0", "l'aperçu à jour", arg=op, lu="document.querySelector('.p-sub') && document.querySelector('.p-sub').textContent", delai=15000, polling=100)
        return fr.evaluate("() => ({ sub: document.querySelector('.p-sub').textContent, couv: (document.querySelector('.p-section') || {}).textContent })")
    for fmt in ('full', 'simple'):
        r = apercu(fmt, 'STEPPE WIND', 'M3')
        attendu = 'OPÉRATION STEPPE WIND • MISSION M3' if fmt == 'full' else 'OPÉRATION STEPPE WIND • MISSION M3'
        note(echecs, r['sub'] == attendu, '%s : sous-titre %r' % (fmt, r['sub']))
        for op, mi in (('Opération STEPPE WIND', 'Mission M3'), ('OPERATION STEPPE WIND', 'MISSION M3'), ('Operation STEPPE WIND', 'mission M3'), ('opération STEPPE WIND', 'Mission M3')):
            r = apercu(fmt, op, mi)
            note(echecs, r['sub'] == '%s • %s' % (op, mi), '%s : sous-titre %r pour %r / %r' % (fmt, r['sub'], op, mi))
            if fmt == 'simple':                            # A2.2 : le bandeau du format simple ne préfixe pas « MISSION » un champ qui commence déjà par ce mot
                ban = fr.evaluate("() => simpleBannerText().replace(/<[^>]*>/g, '')")
                note(echecs, ban.split(' ░ ')[0] == mi, 'bandeau simple : %r pour %r' % (ban, mi))
    r = apercu('simple', 'STEPPE WIND', 'Mission M3')
    ban = fr.evaluate("() => [simpleBannerText().replace(/<[^>]*>/g, '').split(' ░ ')[0], document.querySelector('.p-section').textContent.split(' ░ ')[0]]")
    note(echecs, ban == ['Mission M3', 'Mission M3'], 'bandeau simple affiché : %r' % ban)
    for mi in ('M3', 'MISSIONNAIRE', 'Missionnaire X'):
        r = apercu('simple', 'STEPPE WIND', mi)
        ban = fr.evaluate("() => simpleBannerText().replace(/<[^>]*>/g, '').split(' ░ ')[0]")
        note(echecs, ban == 'MISSION ' + mi, 'bandeau simple : %r pour %r' % (ban, mi))
    r = apercu('simple', 'STEPPE WIND', '')
    note(echecs, fr.evaluate("() => simpleBannerText().replace(/<[^>]*>/g, '').split(' ░ ')[0]") == 'MISSION', 'bandeau simple sans mission')
    r = apercu('full', 'Opération STEPPE WIND', 'M3')
    note(echecs, r['couv'] == 'Opération STEPPE WIND', 'couverture %r' % r['couv'])
    r = apercu('full', 'STEPPE WIND', 'M3')
    note(echecs, r['couv'] == 'OPÉRATION STEPPE WIND', 'couverture %r' % r['couv'])
    r = apercu('full', 'OPERATIONAL X', 'M3')
    note(echecs, r['sub'] == 'OPÉRATION OPERATIONAL X • MISSION M3', 'un autre mot n\'est pas « Operation » : %r' % r['sub'])

    # ---- R7 f : Wing non réglé, puis réglé ----
    def wing():
        fr.evaluate("() => { state.meta.format = 'full'; state.meta.operation = 'STEPPE WIND'; state.meta.mission = 'M3'; state.cover.title = ''; applyFormatUi(); applyWingBranding(); renderPreview(); }")
        attendre(fr, "!previewTimer && !!document.querySelector('.p-header h1')", "l'aperçu à jour", delai=15000, polling=100)
        return fr.evaluate("""() => ({ h1: document.querySelector('.p-header h1').textContent, stamp: document.querySelector('.mp-wing-stamp').hidden ? 0 : 1, aide: (() => { const l = document.querySelector('[data-wing-line]'); return l.hidden ? '' : l.textContent; })(),
          recu: document.querySelector('.stamp-receipt').textContent, points: [...document.querySelectorAll('.p-header h1, .stamp-receipt')].some(e => e.textContent.indexOf('MY WING') >= 0) })""")
    r = wing()
    note(echecs, r['h1'] == 'BRIEFING' and r['stamp'] == 0 and r['aide'] == '' and r['recu'].endswith('HQ') and 'MY WING' not in r['recu'] and not r['points'], 'Wing non réglé : %s' % r)
    fr.evaluate("""() => { const c = structuredClone(DEFAULT_WING_CONFIG); c.wing.shortName = 'ALPHA-1'; c.wing.hqStamp = 'HQ ░ ALPHA-1'; wingConfig = c; }""")
    r = wing()
    note(echecs, r['h1'] == 'ALPHA-1 ░ BRIEFING' and r['stamp'] > 0 and r['aide'].startswith('◆ ALPHA-1 ◆') and 'HQ ░ ALPHA-1' in r['recu'], 'Wing réglé : %s' % r)
    note(echecs, pg.errs == [], 'erreurs de page : %s' % pg.errs)
    ecrit_mesures()
    assert not echecs, '\n'.join(echecs)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Le téléphone, 390 x 844
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
def test_telephone_ligne_sous_la_barre_et_onglet_actif(browser):
    """R2 : à 390 px, la phrase sur une ligne de 26 px sous la barre, le contenu descend d'autant, rien dessous, rien pour « vide » ; R1 b : l'onglet actif du bas à 4,5 : 1 dans les quatre thèmes."""
    pg = shell(browser, 390, 844, touch=True)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    echecs = []
    for st in ('n', 'u', 's'):
        phrase = etat_sauvegarde(pg, st)
        for tid in OUTILS:
            fr = montre(pg, tid)
            attendre(fr, "(() => { const l = document.querySelector('.mp-sv-line'); return !!l && (arg ? !l.hidden && l.textContent === arg : l.hidden); })()", '%s : la ligne de l\'état %s' % (tid, st), arg=phrase, lu="document.documentElement.outerHTML.length", delai=15000, polling=100)
            fr.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            d = fr.evaluate(MOT)
            note(echecs, d['st5'] and d['motW'] == 0 and d['ligneCachee'] is False and d['ligne'] == phrase and d['ligneSt'] == st and d['actif'], '%s %s : %s' % (tid, st, d))
            if d['ligneRect']:
                top, bottom, left, right = d['ligneRect']
                note(echecs, abs(top - 60) < .5 and abs(bottom - top - 26) < .5 and left == 0 and right == 390, '%s %s : ligne %s' % (tid, st, d['ligneRect']))
                note(echecs, d['appTop'] is not None and d['appTop'] >= bottom - .5 and d['mpTop'] == '86px', '%s %s : le contenu (%s) passe sous la ligne (%s), --mp-top %s' % (tid, st, d['appTop'], bottom, d['mpTop']))
            if st in ('u', 's'):
                for th in THEMES:
                    theme(pg, frs, th)
                    r = fr.evaluate("() => window.__contraste(document.querySelector('.mp-sv-line'))")
                    MESURES.append({'ou': tid + ' (ligne, 390)', 'theme': th, 'quoi': 'ligne de l\'état ' + st, 'ratio': r['ratio'], 'fond': r['fond'], 'couleur': r['fg']})
                    note(echecs, r['ratio'] >= SEUIL, '%s %s %s : ligne %s' % (tid, th, st, r))
                theme(pg, frs, 'cw-nato')
        if st == 'u':                                      # sous la ligne de la mission d'HQ, s'il y en a une : 112 px
            for tid in ('bg', 'dg', 'fc', 'rp'):
                d = montre(pg, tid).evaluate("() => { document.body.classList.add('mp-ml-on'); const l = document.querySelector('.mp-sv-line'); const r = [l.getBoundingClientRect().top, getComputedStyle(document.body).getPropertyValue('--mp-top').trim()]; document.body.classList.remove('mp-ml-on'); return r; }")
                note(echecs, d[0] == 86 and d[1] == '112px', '%s : sous la ligne de la mission d\'HQ %s' % (tid, d))
    note(echecs, frs['hq'].evaluate("() => !document.querySelector('.mp-sv-word') && !document.querySelector('.mp-sv-line')"), 'HQ n\'a ni mot ni ligne')
    # R1 b : l'onglet actif du bas (BG, DG)
    etat_sauvegarde(pg, 'u')
    for tid in ('bg', 'dg'):
        fr = montre(pg, tid)
        for th in THEMES:
            theme(pg, frs, th)
            r = fr.evaluate("""() => { const e = document.querySelector('.ui-tabbar > [role="tab"].current'); if (!e) return null; const cs = getComputedStyle(e), v = n => { const p = document.createElement('i'); p.style.color = 'var(--' + n + ')'; document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; };
              return { bg: cs.backgroundColor, bord: cs.borderTopColor, col: cs.color, amber: v('amber'), ink: v('ink'), c: window.__contraste(e) }; }""")
            if r is None:
                echecs.append('%s %s : pas d\'onglet courant' % (tid, th))
                continue
            MESURES.append({'ou': tid + ' (onglet actif)', 'theme': th, 'quoi': 'onglet actif', 'ratio': r['c']['ratio'], 'fond': r['c']['fond'], 'couleur': r['c']['fg']})
            note(echecs, r['bg'] == r['amber'] and r['col'] == r['ink'] and r['bord'] == r['amber'] and r['c']['ratio'] >= SEUIL, '%s %s : onglet actif %s' % (tid, th, r))
    note(echecs, pg.errs == [], 'erreurs de page : %s' % pg.errs)
    ecrit_mesures()
    assert not echecs, '\n'.join(echecs)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# L'anglais, 1 366 x 820
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@needs_pw
def test_anglais_pied_noms_fichiers_indices(browser):
    """R7 a, b, c, d, e et R6 en anglais : le pied de l'accueil, les noms de thèmes, les noms de fichier du paquet, « OPERATION », l'étiquette d'une datacard libre ; en français, ces deux dernières ne changent pas."""
    pg = shell(browser, 1366, 820, lang='en')
    frs = ouvre(pg, ['bg', 'dg', 'fc', 'rp', 'hq', 'rs'])
    echecs = []
    for th, nom in zip(THEMES, NOMS['en']):
        pg.evaluate("(t) => setTheme(t)", th)
        pied = pg.evaluate("() => document.getElementById('foot-info').textContent")
        note(echecs, pied == nom, 'foot of the home screen %s : %r, expected %r' % (th, pied, nom))
    shell_opts = pg.evaluate("() => [...document.querySelectorAll('#theme-sel option')].map(o => o.textContent)")
    note(echecs, shell_opts == NOMS['en'], 'home screen theme names %s' % shell_opts)
    for tid, fr in frs.items():
        opts = fr.evaluate("() => [...document.querySelectorAll('option[data-i18n^=\"theme.\"]')].map(o => o.textContent)")
        note(echecs, opts == NOMS['en'], '%s : theme names %s' % (tid, opts))
    nom = frs['fc'].evaluate("() => { const keep = S.flights, a = packageFileName(); S.flights = []; const b = packageFileName(); S.flights = keep; return [a, b, packageFileName('x')]; }")
    note(echecs, nom[0].startswith('package_CAESAR_') and nom[1].startswith('package_group_') and nom[2].startswith('x_CAESAR_') and 'paquet' not in ''.join(nom) and 'groupe' not in ''.join(nom), 'FC file names %s' % nom)
    r = frs['dg'].evaluate("() => [t('pack.group.free'), t('pack.tag.free'), t('pack.tag.linked'), t('pack.group.linked')]")
    note(echecs, r[:2] == ['Unlinked', 'unlinked'] and r[2] == 'linked', 'DG labels %s' % r)
    r = frs['dg'].evaluate("""() => ({ cs: [...document.querySelectorAll('#editor [data-gs$=".callsign"]')].map(e => e.placeholder), freq: [...document.querySelectorAll('.rc-freq input')].map(e => e.placeholder) })""")
    note(echecs, r['cs'][:2] == ['default: CAESAR-1', 'default: CAESAR-2'] and r['freq'] and set(r['freq']) == {'frequency'}, 'DG hints %s' % r)
    r = frs['fc'].evaluate("""() => ({ un: [...document.querySelectorAll('input[data-k="uname"]')].map(e => e.placeholder), ch: [...document.querySelectorAll('input[data-k="chan"]')].map(e => e.placeholder) })""")
    note(echecs, r['un'][:2] == ['default: CAESAR-1', 'default: CAESAR-2'] and r['ch'] and set(r['ch']) == {'frequency'}, 'FC hints %s' % r)
    attendre(frs['rp'], """document.querySelectorAll('#pts input[data-k="gs"]:not(:disabled)').length > 0""", 'les points de la route', delai=15000, polling=100)
    r = frs['rp'].evaluate("""() => ({ gs: [...document.querySelectorAll('#pts input[data-k="gs"]:not(:disabled)')].map(e => e.placeholder), attendu: 'def. ' + speedDisp(S.groundSpeed) })""")
    note(echecs, r['gs'] and set(r['gs']) == {r['attendu']} and r['attendu'] == 'def. 220', 'RP hints %s' % r)
    r = frs['bg'].evaluate("() => { openMetarAssistant(); const g = document.getElementById('ma-gust'); return g ? g.placeholder : null; }")
    note(echecs, r == 'optional', 'BG gust hint %r' % r)
    fr = frs['bg']
    fr.evaluate("([f, o, m]) => { state.meta.format = f; state.meta.operation = o; state.meta.mission = m; state.cover.title = ''; applyFormatUi(); renderPreview(); }", ['full', 'Operation STEPPE WIND', 'M3'])
    attendre(fr, "!previewTimer && !!document.querySelector('.p-sub')", "l'aperçu à jour", delai=15000, polling=100)
    sub = fr.evaluate("() => [document.querySelector('.p-sub').textContent, document.querySelector('.p-section').textContent]")
    note(echecs, sub == ['Operation STEPPE WIND • MISSION M3', 'Operation STEPPE WIND'], 'BG preview %s' % sub)
    fr.evaluate("([o]) => { state.meta.operation = o; renderPreview(); }", ['STEPPE WIND'])
    attendre(fr, "!previewTimer && document.querySelector('.p-sub').textContent.indexOf('STEPPE WIND') >= 0 && document.querySelector('.p-section').textContent === 'OPERATION STEPPE WIND'", "l'aperçu à jour", delai=15000, polling=100)
    note(echecs, pg.errs == [], 'page errors %s' % pg.errs)
    assert not echecs, '\n'.join(echecs)


@needs_pw
def test_barre_a_1280_sans_etape_5(browser):
    """R2 : à 1 280 px, aucun outil n'atteint tb-st5, même avec la phrase la plus longue (un autre jour, en français) ; à la base, aucun ne l'atteignait."""
    import time
    hier = int((time.time() - 3 * 86400) * 1000)
    seed = {REF_KEY: json.dumps({'sig': '00000000:0', 'at': 1, 'dirtyAt': hier})}
    pg = shell(browser, 1280, 800, seed=seed)
    frs = ouvre(pg, ['bg', 'rs', 'rp', 'dg', 'fc', 'hq'])
    etat_sauvegarde(pg, 'u')
    pg.evaluate("() => { const o = JSON.parse(localStorage.getItem('%s')); o.dirtyAt = %d; localStorage.setItem('%s', JSON.stringify(o)); suiteSaveRecalc(); }" % (REF_KEY, hier, REF_KEY))
    echecs = []
    for tid in frs:
        fr = montre(pg, tid)
        cls = fr.evaluate("() => [...document.querySelector('.toolbar').classList].filter(c => /^tb-st\\d$/.test(c))")
        note(echecs, 'tb-st5' not in cls, '%s à 1280 px : %s' % (tid, cls))
        if tid in OUTILS:
            d = fr.evaluate(MOT)
            note(echecs, d['mot'] is not None and d['mot'].startswith('Non sauvegardé depuis le ') and d['motW'] > 0 and d['ligneCachee'] is True, '%s : %s' % (tid, d))
    assert not echecs, '\n'.join(echecs)


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1366, 820, False), (390, 844, True)])
def test_rien_quand_le_travail_est_vide(browser, w, h, touch):
    """R2 : sans aucun travail (état « vide »), ni mot sous « Sauvegarder », ni ligne sous la barre, le contenu à sa place."""
    pg = shell(browser, w, h, touch=touch, exemples=False)
    vus = []
    for tid in OUTILS:
        fr = montre(pg, tid)
        if pg.evaluate("() => SUITE.sv.st") != 'vide':        # un outil qui écrit son état en s'ouvrant (RP) n'est plus « vide » : rien à lire
            continue
        d = fr.evaluate(MOT)
        assert d['motW'] == 0 and (d['mot'] or '') == '' and d['ligneCachee'] is True and not d['actif'] and d['points'] == 0, (tid, d)
        assert d['mpTop'] in ('60px', ''), (tid, d)
        vus.append(tid)
    assert 'bg' in vus, vus
    assert pg.errs == []


@needs_pw
def test_resize_seulement_quand_la_ligne_parait_ou_disparait(browser):
    """A2.3 : l'événement resize ne part que lorsque la ligne sous la barre paraît ou disparaît, jamais à un simple changement d'état (n -> u -> s garde la ligne : aucun événement)."""
    pg = shell(browser, 390, 844, touch=True, exemples=False)
    fr = montre(pg, 'dg')
    fr.evaluate("() => { window.__rz = 0; window.addEventListener('resize', () => { window.__rz++; }); }")

    def ligne(phrase):
        attendre(fr, "(() => { const l = document.querySelector('.mp-sv-line'); return !!l && (arg ? !l.hidden && l.textContent === arg : l.hidden); })()", 'la ligne %r' % phrase, arg=phrase, lu="document.documentElement.outerHTML.length", delai=15000, polling=100)
        fr.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        return fr.evaluate("() => window.__rz")
    sequence = []
    for st, attendu in (('n', 1), ('u', 0), ('s', 0), ('u', 0), ('vide', 1)):
        avant = fr.evaluate("() => window.__rz")
        phrase = etat_sauvegarde(pg, st)
        apres = ligne(phrase)
        sequence.append((st, apres - avant, attendu))
    echecs = ['état %s : %d événement(s) resize, attendu %d' % (st, n, a) for st, n, a in sequence if n != a]
    assert not echecs, '%s (suite : %s)' % (echecs, sequence)


@needs_pw
def test_rp_la_ligne_se_cache_avec_le_clavier_de_l_ecran(browser):
    """A1 : au Route Planner, la ligne d'état se cache tant que le clavier de l'écran est levé (la recherche de la carte a toute la hauteur) et revient à sa fermeture ; le contenu suit (60 px, puis 86)."""
    pg = shell(browser, 390, 844, touch=True)
    fr = montre(pg, 'rp')
    attendre(fr, "(() => { const l = document.querySelector('.mp-sv-line'); return !!l && !l.hidden; })()", 'la ligne affichée', delai=15000, polling=100)
    lit = "() => { const l = document.querySelector('.mp-sv-line'); return { cachee: l.hidden, app: document.getElementById('app').getBoundingClientRect().top, kb: document.documentElement.classList.contains('ui-kb') }; }"
    assert fr.evaluate(lit) == {'cachee': False, 'app': 86, 'kb': False}
    fr.evaluate("() => document.querySelector('.rp-search-btn').click()")
    attendre(fr, "!!document.getElementById('sr-in') && document.getElementById('sr-in').getClientRects().length > 0", 'la recherche ouverte', delai=15000, polling=100)
    assert fr.evaluate("() => document.querySelector('.mp-sv-line').hidden") is False        # la recherche ouverte sans clavier : la ligne reste
    pg.set_viewport_size({'width': 390, 'height': 560})
    attendre(fr, "document.documentElement.classList.contains('ui-kb') && document.querySelector('.mp-sv-line').hidden && Math.round(document.getElementById('app').getBoundingClientRect().top) === 60", 'le clavier levé : la ligne cachée, le contenu à 60 px', lu="[document.documentElement.classList.contains('ui-kb'), document.querySelector('.mp-sv-line').hidden]", delai=15000, polling=100)
    pg.set_viewport_size({'width': 390, 'height': 844})
    fr.evaluate("() => document.activeElement.blur()")
    attendre(fr, "!document.documentElement.classList.contains('ui-kb') && !document.querySelector('.mp-sv-line').hidden && Math.round(document.getElementById('app').getBoundingClientRect().top) === 86", 'le clavier fermé : la ligne revenue, le contenu à 86 px', lu="[document.documentElement.classList.contains('ui-kb'), document.querySelector('.mp-sv-line').hidden]", delai=15000, polling=100)
    assert pg.errs == []
