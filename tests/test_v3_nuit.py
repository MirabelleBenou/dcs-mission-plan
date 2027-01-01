"""La nuit : les champs sombres dans toute la suite, l'aperçu Jour | Nuit du Briefing Generator, exporté comme choisi, la légende de la planche du Field Manual.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) à deux tailles de fenêtre, 1 366 x 820 (souris) et 390 x 844 (toucher) ; les contrôles passent par le DOM et le calcul
(contraste WCAG 2 sur les couleurs calculées), jamais par une capture comparée au pixel.
MP_NUIT_OUT=<fichier> : les contrastes mesurés y sont écrits (JSON)."""
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre, attendre_lecture_stable  # noqa: E402
from test_lisibilite import browser, shell, ouvre, montre, theme, THEMES, SEUIL, needs_pw, note, CONTRASTE_JS  # noqa: E402,F401

STATE_KEY = 'briefing_state_v2'
# les valeurs imposées des trois jetons, par thème : fond, texte, indice
JETONS = {'cw-nato': ('#17140d', '#e6dcc4', '#b3a789'), 'cw-soviet': ('#14150f', '#e6dcc4', '#b3a789'),
          'modern-nato': ('#0f1216', '#e6dcc4', '#b3a789'), 'modern-east': ('#15110c', '#e6dcc4', '#b3a789')}
# l'aperçu de la base (MP-V2.4.0+4), exemples « mc » et « fl », jour, 1 366 px, français : l'empreinte de #preview, celle de l'état écrit et le nombre de pages
# 'bg_simple', 'bg_full' : refaites au lot mp-bg-saisie-comme-dg ; seuls les repères de la date et de l'heure ont changé (leur nature passe de ed à t : elles s'écrivent sur place)
# 'dg' : refaite au lot mp-dg-point-comme-rp ; seul le tableau de navigation a changé (la colonne VIT entre l'altitude et le TOS, la colonne NOTE partie, le nom qui prend le reste)
# les trois : refaites quand l'heure de la mission est devenue locale ; seuls ont changé « 08:00Z » en « 08:00L » et, au format Avancé, l'appareil d'un vol sans escadron dans sa puce
BASE_JOUR = {'bg_simple': 'b75bb271e4c028d65fc129a4e52e5337b0fada9c44e777c39052242ba65a0631', 'bg_simple_state': '61216240d34a9651df8f8709a6aa2cf99e85aff96e55817934016d6dce1d02ac', 'bg_simple_pages': 4,
             'bg_full': 'baf7e7c4e9bc932be01deb48a76d68e1449f3cbcbe92bab5b3c3187cd4441779', 'bg_full_state': '2fcc1ee2aaf15cf09e8d341b29ee8b2ccbb4312605351d5d9aca7dfea800b458', 'bg_full_pages': 9,
             'dg': '76cfd4cea161ada1c379f3373de9955b0760d1fb2f3c1723da70edb6db469764', 'dg_pages': 2}
MESURES = []                                            # { taille, outil, thème, quoi, ratio }
PAGE_NUIT = 'rgb(28, 25, 18)'                            # #1c1912
APERCU_PRET = "document.querySelectorAll('#preview .page').length >= 1 && !previewTimer"
APERCU_LECTURE = "() => [document.getElementById('preview').innerHTML.length, document.querySelectorAll('#preview .page, #preview .dc-page').length, document.fonts.status]"


def apercu_repos(fr):
    """L'aperçu ne change plus : deux lectures égales à 100 ms d'écart (contenu, pages, polices) après qu'il est affiché."""
    attendre_lecture_stable(fr, APERCU_LECTURE, "l'aperçu au repos (contenu, nombre de pages, polices)")

# Tout champ visible hors aperçu, carte et barre (un champ désactivé n'est pas une saisie : il garde son trait pointillé) : le fond, le texte peint, l'indice, le chevron
CHAMPS_JS = r"""() => {
  const SEL = 'input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=hidden]):not([type=file]):not([type=color]):not([type=button]):not([type=submit]):not([type=image]), select, textarea, .tbm-trigger.tbm-field, .tbm-q, .ui-in';
  document.querySelectorAll('.ed-section[data-open="false"]').forEach(s => s.setAttribute('data-open', 'true'));
  document.querySelectorAll('details').forEach(d => { d.open = true; });
  const out = [];
  document.querySelectorAll(SEL).forEach(e => {
    if (e.disabled || e.closest('#preview, .toolbar, .rail, .leaflet-container') || !e.checkVisibility() || !e.getClientRects().length) return;
    const cs = getComputedStyle(e), r = e.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return;
    const o = { k: e.tagName.toLowerCase() + '.' + String(e.className || '').split(' ').slice(0, 3).join('.'), bg: cs.backgroundColor, fg: cs.webkitTextFillColor || cs.color, img: cs.backgroundImage !== 'none',
      w: r.width, h: r.height, ff: cs.fontFamily.split(',')[0], hint: null, chev: null };
    if ((e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') && e.placeholder) o.hint = getComputedStyle(e, '::placeholder').color;
    if (e.classList.contains('tbm-trigger') && e.classList.contains('tbm-field')) {
      const a = getComputedStyle(e, '::after');
      o.chev = a.content !== 'none' && a.content !== 'normal' ? a.backgroundColor : (cs.backgroundImage.indexOf('b3a789') >= 0 ? 'rgb(179, 167, 137)' : 'aucun');
    }
    out.push(o);
  });
  return out;
}"""


def rgb(h):
    h = h.lstrip('#')
    return 'rgb(%d, %d, %d)' % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def triplet(s):
    m = re.search(r'rgba?\(([^)]+)\)', s)
    p = [float(x) for x in re.split(r'[ ,/]+', m.group(1).strip()) if x]
    return p[:3], (p[3] if len(p) > 3 else 1.0)


def lum(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def ratio(fg, bg):
    a, b = lum(triplet(fg)[0]), lum(triplet(bg)[0])
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def lit(nom):
    return (ROOT / nom).read_text(encoding='utf-8')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Les sources (sans navigateur)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_les_sources():
    """Les trois jetons, aucun kraft de champ en dur ; les textes du segment ; la phrase de la légende ; le CHANGELOG."""
    ui = lit('ui_block.py')
    for th, (bg, fg, hint) in JETONS.items():
        assert re.search(r'data-theme="%s"\]\) \{ --mp-field-bg: %s; --mp-field-fg: %s; --mp-field-hint: %s; \}' % (th, bg, fg, hint), ui), th
    assert ':where(:root), :where(body[data-theme="cw-nato"]) { --mp-field-bg: #17140d;' in ui            # le repli : un outil sans thème posé prend cw-nato
    kraft = re.compile(r'rgba\(\s*216\s*,\s*201\s*,\s*165\s*,\s*\.?(?:0?\.)?(?:92|7)\s*\)')
    for n in ('build_briefing_generator.py', 'build_datacard_generator.py', 'build_flight_configurator.py', 'build_hq.py', 'build_route_planner.py', 'build_recon_station.py', 'build_mission_plan.py', 'ui_block.py', 'import_block.py'):
        assert not kraft.findall(lit(n)), n
    bg = lit('build_briefing_generator.py')
    for k, fr, en in (('dsp.mode', 'Aperçu et export', 'Preview and export'), ('dsp.mode.day', 'Jour', 'Day'), ('dsp.mode.night', 'Nuit', 'Night')):
        assert re.search(r"'%s':\s*'%s'" % (re.escape(k), re.escape(fr)), bg) and re.search(r"'%s':\s*'%s'" % (re.escape(k), re.escape(en)), bg), k
    assert '**Easier on the eyes at night**' in lit('CHANGELOG.md')


def test_planche_la_legende_de_la_planche():
    """La légende 4 du BG (Affichage) se termine par la phrase, en français puis en anglais ; le dessin de la planche ne change pas."""
    fm = lit('dist/dcs_field_manual.html')
    fr = 'Jour ou Nuit règle l’aperçu et ce qui en sort : la nuit, les pages sont sombres à l’encre crème, et le PDF, les PNG et les pages de kneeboard sortent comme vous les voyez.</span>'
    en = 'Day or Night sets the preview and what comes out of it: at night the pages are dark with cream ink, and the PDF, the PNG pages and the kneeboard pages come out as you see them.</span>'
    assert fm.count(fr) == 1 and fm.count(en) == 1
    i = fm.index(fr)
    assert 'revient quand vous y retournez. ' + fr in fm and 'comes back when you return to it. ' + en in fm
    assert fm[i - 400:i].count('<b>Affichage ▾</b>') == 1


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Les champs sombres, partout
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def verifie_champs(champs, tid, th, taille, echecs, ou=''):
    """Chaque champ : fond calculé = --mp-field-bg du thème ; texte et indice à 4,5 : 1 au moins ; police Roboto Mono ou la machine à écrire de l'outil (jamais changée ici) ; le chevron des listes en #b3a789 ; rend le nombre de champs."""
    bg, fg, hint = JETONS[th]
    pire_t = pire_i = 99.0
    for c in champs:
        if c['bg'] != rgb(bg):
            echecs.append('%s %s %s %s : fond %s, attendu %s (%s)' % (taille, tid, th, ou, c['bg'], rgb(bg), c['k']))
            continue
        r = ratio(c['fg'], c['bg'])
        pire_t = min(pire_t, r)
        if r < SEUIL:
            echecs.append('%s %s %s : texte %s sur %s = %.2f : 1 (%s)' % (taille, tid, th, c['fg'], c['bg'], r, c['k']))
        if c['hint'] is not None:
            r = ratio(c['hint'], c['bg'])
            pire_i = min(pire_i, r)
            if r < SEUIL:
                echecs.append('%s %s %s : indice %s sur %s = %.2f : 1 (%s)' % (taille, tid, th, c['hint'], c['bg'], r, c['k']))
        if c['chev'] is not None and c['chev'] != rgb('#b3a789'):
            echecs.append('%s %s %s : chevron %s (%s)' % (taille, tid, th, c['chev'], c['k']))
    if champs and pire_t < 99:
        MESURES.append({'taille': taille, 'outil': tid + ou, 'theme': th, 'quoi': 'texte', 'ratio': round(pire_t, 2)})
    if pire_i < 99:
        MESURES.append({'taille': taille, 'outil': tid + ou, 'theme': th, 'quoi': 'indice', 'ratio': round(pire_i, 2)})
    return len(champs)


def un_etat(fr, sel):
    """Le fond calculé d'un champ au focus (la mise au point ne change que l'ombre, jamais le fond)."""
    return fr.evaluate("""(s) => { const e = [...document.querySelectorAll(s)].find(x => x.checkVisibility() && !x.disabled); if (!e) return null; e.focus({ preventScroll: true }); const cs = getComputedStyle(e); const r = { bg: cs.backgroundColor, fg: cs.webkitTextFillColor, sh: cs.boxShadow }; e.blur(); return r; }""", sel)


def passe_champs(br, w, h, touch, taille, tmp_path):
    pg = shell(br, w, h, touch=touch)
    frs = ouvre(pg, ['bg', 'dg', 'rp', 'fc', 'rs', 'hq'])
    hq = montre(pg, 'hq')                                  # HQ avec une mission chargée : les filtres de la liste des vols
    miz = tmp_path / 'essai.miz'
    miz_fixture.make(str(miz))
    hq.set_input_files('#miz-file-input', str(miz))
    hq.wait_for_function('typeof HQ_SNAPSHOT !== "undefined" && HQ_SNAPSHOT && HQ_SNAPSHOT.sourceMission', timeout=30000)
    echecs, vus = [], {}
    for th in THEMES:
        theme(pg, frs, th)
        for tid in ('bg', 'dg', 'rp', 'fc', 'rs', 'hq'):
            fr = montre(pg, tid)
            if tid == 'rp':                                   # au téléphone, les champs du panneau sont dans ses onglets (l'outil s'ouvre sur Carte)
                fr.evaluate("() => { const t = document.querySelector('#tab-bar [data-tab=\"route\"]'); if (t && t.offsetWidth) t.click(); }")
            vus[tid] = max(vus.get(tid, 0), verifie_champs(fr.evaluate(CHAMPS_JS), tid, th, taille, echecs))
        # les fenêtres et les listes : la fenêtre d'export du BG (.ui-in), la liste des types d'appareil du BG (recherche .tbm-q), la fenêtre du Wing d'HQ
        fr = montre(pg, 'bg')
        fr.click('#btn-print')
        attendre(fr, "!!document.querySelector('.ui-in') && document.querySelector('.ui-in').checkVisibility()", 'la fenêtre d\'export', delai=15000)
        verifie_champs([c for c in fr.evaluate(CHAMPS_JS) if c['k'].startswith('input.ui-in')], 'bg', th, taille, echecs, ou=' (fenêtre d\'export)')
        fr.evaluate("() => { const c = document.querySelector('.ui-modal:not([hidden]) .ui-close'); if (c) c.click(); }")
        attendre(fr, "![...document.querySelectorAll('.ui-in')].some(e => e.checkVisibility())", 'la fenêtre fermée', delai=15000)
        fr.evaluate("() => { const b = document.querySelector('.fl-ac-sel'); const sec = b.closest('.ed-section').dataset.section, tab = BG_TABS[state.meta.format === 'simple' ? 'simple' : 'full'].find(x => x[1].indexOf(sec) >= 0)[0]; setActiveTab(tab); }")
        fr.locator('.fl-ac-sel:visible').first.click()
        attendre(fr, "!!document.querySelector('.tbm-q') && document.querySelector('.tbm-q').checkVisibility()", 'la recherche d\'une liste', delai=15000)
        n = verifie_champs([c for c in fr.evaluate(CHAMPS_JS) if c['k'].startswith('input.tbm-q')], 'bg', th, taille, echecs, ou=' (recherche des listes)')
        ouvert = fr.evaluate("() => { const e = document.querySelector('.tbm-trigger.tbm-trigger-open'); return e ? getComputedStyle(e).backgroundColor : null; }")          # la liste ouverte : son bouton garde le fond du jeton
        if ouvert != rgb(JETONS[th][0]):
            echecs.append('%s bg %s : bouton de liste ouverte, fond %s' % (taille, th, ouvert))
        vus['tbm-q'] = max(vus.get('tbm-q', 0), n)
        pg.keyboard.press('Escape')
        attendre(fr, "!document.querySelector('.tbm-trigger-open')", 'la liste fermée', delai=15000)
        hq = montre(pg, 'hq')
        hq.evaluate("() => document.getElementById('btn-wing').click()")       # au toucher, à 390 px, Wing est dans « ⋯ » (le sigle et la case ▾ prennent la place) : le menu fait ce que fait le bouton
        attendre(hq, "!![...document.querySelectorAll('.wing-ac-sel, .ed-field input[type=text]')].find(e => e.checkVisibility())", 'la fenêtre du Wing', delai=15000)
        verifie_champs(hq.evaluate(CHAMPS_JS), 'hq', th, taille, echecs, ou=' (Wing)')
        hq.evaluate("() => { const c = document.querySelector('.ui-modal:not([hidden]) .ui-close'); if (c) c.click(); }")
        for tid in ('dg', 'fc'):                              # la fenêtre d'import commune, source « briefing en cours » : ses trois listes et son champ de nom
            fr = montre(pg, tid)
            fr.evaluate("""() => { impOpen({}); IMP.I.src = 'bg'; impRender(); }""")
            attendre(fr, "!!document.querySelector('#imp-name') && document.querySelector('#imp-name').checkVisibility() && document.querySelectorAll('.imp-sel.tbm-trigger').length === 3", 'la fenêtre d\'import', delai=15000)
            ch = [c for c in fr.evaluate(CHAMPS_JS) if c['k'].startswith(('input.imp-in', 'button.imp-sel'))]
            if sorted(c['k'][:12] for c in ch) != ['button.imp-s', 'button.imp-s', 'button.imp-s', 'input.imp-in']:
                echecs.append('%s %s %s : la fenêtre d\'import montre %s' % (taille, tid, th, [c['k'] for c in ch]))
            vus['imp'] = max(vus.get('imp', 0), verifie_champs(ch, tid, th, taille, echecs, ou=' (fenêtre d\'import)'))
            r = un_etat(fr, '#imp-name')                      # sa mise au point garde le fond du jeton
            if r is None or r['bg'] != rgb(JETONS[th][0]):
                echecs.append('%s %s %s : champ du nom d\'import au focus %s' % (taille, tid, th, r))
            fr.locator('.imp-sel.tbm-trigger:visible').first.click()
            attendre(fr, "!!document.querySelector('.imp-sel.tbm-trigger-open')", 'la liste d\'import ouverte', delai=15000)
            o = fr.evaluate("() => getComputedStyle(document.querySelector('.imp-sel.tbm-trigger-open')).backgroundColor")
            if o != rgb(JETONS[th][0]):
                echecs.append('%s %s %s : liste d\'import ouverte, fond %s' % (taille, tid, th, o))
            pg.keyboard.press('Escape')
            attendre(fr, "!document.querySelector('.tbm-trigger-open')", 'la liste fermée', delai=15000)
            fr.evaluate("() => impClose()")
        rp = montre(pg, 'rp')                                 # la recherche de la carte : dans le conteneur de la carte, donc hors du balayage général
        rp.evaluate("() => { const t = document.querySelector('#tab-bar [data-tab=\"map\"]'); if (t && t.offsetWidth) t.click(); }")       # au téléphone, la carte a son onglet
        rp.locator('.rp-search-btn').click()
        attendre(rp, "!!document.querySelector('#sr-in') && document.querySelector('#sr-in').checkVisibility()", 'la recherche de la carte', delai=15000)
        m = rp.evaluate("""() => { const e = document.querySelector('#sr-in'); e.focus({ preventScroll: true }); const cs = getComputedStyle(e), ph = getComputedStyle(e, '::placeholder');
          return { bg: cs.backgroundColor, fg: cs.color, hint: ph.color, ph: e.placeholder, op: ph.opacity }; }""")
        vus['sr'] = 1
        verifie_champs([{'k': 'input.sr-in', 'bg': m['bg'], 'fg': m['fg'], 'hint': m['hint'] if m['ph'] else None, 'chev': None}], 'rp', th, taille, echecs, ou=' (recherche de la carte)')
        if m['ph'] and m['op'] != '1':
            echecs.append('%s rp %s : indice de la recherche, opacité %s' % (taille, th, m['op']))
        rp.evaluate("() => srClose()")
    assert all(vus.get(t, 0) > 0 for t in ('bg', 'dg', 'rp', 'fc', 'rs', 'hq')), 'un outil sans champ visible : %s' % vus
    assert vus['tbm-q'] > 0, 'aucune recherche de liste vue'
    assert vus.get('imp', 0) > 0 and vus.get('sr') == 1, 'ni fenêtre d\'import ni recherche de la carte vues : %s' % vus
    rp = montre(pg, 'rp')                                  # une liste du Route Planner ouverte (référence d'altitude) : son bouton garde le fond du jeton, et son chevron est en #b3a789
    rp.evaluate("() => { const t = document.querySelector('#tab-bar [data-tab=\"route\"]'); if (t && t.offsetWidth) t.click(); }")       # au téléphone, la liste est dans l'onglet Route
    for th in ('cw-nato', 'modern-nato'):
        theme(pg, frs, th)
        rp.locator('.in.tbm-trigger:visible').first.click()
        attendre(rp, "!!document.querySelector('.tbm-trigger-open')", 'la liste ouverte', delai=15000)
        o = rp.evaluate("() => { const e = document.querySelector('.tbm-trigger-open'); return [getComputedStyle(e).backgroundColor, getComputedStyle(e).backgroundImage.indexOf('b3a789') >= 0]; }")
        if o != [rgb(JETONS[th][0]), True]:
            echecs.append('%s rp %s : liste ouverte %s' % (taille, th, o))
        pg.keyboard.press('Escape')
        attendre(rp, "!document.querySelector('.tbm-trigger-open')", 'la liste fermée', delai=15000)
    # la mise au point : le fond reste celui du jeton, l'ombre ambre s'ajoute
    theme(pg, frs, 'cw-nato')
    for tid, sel in (('bg', '.ed-field input[type=text]'), ('bg', '.ed-field textarea'), ('dg', '.ed-field input[type=text]'), ('fc', '.ed-field input[type=text]'), ('rp', 'input.in'), ('rs', 'input.ed-input'), ('hq', '.ed-field input[type=text]')):
        fr = montre(pg, tid)
        r = un_etat(fr, sel)
        if r is None:
            continue
        if r['bg'] != rgb('#17140d'):
            echecs.append('%s %s : au focus, fond %s' % (taille, tid, r['bg']))
    assert pg.errs == [], pg.errs
    return echecs


@needs_pw
def test_champs_champs_bureau(browser, tmp_path):
    echecs = passe_champs(browser, 1366, 820, False, '1366', tmp_path)
    ecrit_mesures()
    assert not echecs, '\n'.join(echecs[:40])


@needs_pw
def test_champs_champs_toucher(browser, tmp_path):
    echecs = passe_champs(browser, 390, 844, True, '390', tmp_path)
    ecrit_mesures()
    assert not echecs, '\n'.join(echecs[:40])


def ecrit_mesures():
    out = os.environ.get('MP_NUIT_OUT')
    if out:
        Path(out).write_text(json.dumps(MESURES, indent=1, ensure_ascii=False), encoding='utf-8')


@needs_pw
def test_champs_le_cadenas_de_vitesse_suit_les_jetons(browser):
    """Un signe posé dans un champ passé aux jetons le suit : le cadenas de vitesse du Route Planner a l'indice pour encre, le texte une fois verrouillé, et se voit (3 : 1 au moins, opacité comprise) sur le fond du champ, dans les quatre thèmes."""
    from test_route_heures import open_rp
    from test_route_vitesses import route_tab
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    route_tab(fr)
    mesure = """() => { const r = document.querySelectorAll('#pts .pt-row.pts')[2], b = r.querySelector('.gs-lock'), i = r.querySelector('[data-k=gs]');
      const rgb = c => c.match(/[\\d.]+/g).map(Number), fg = rgb(getComputedStyle(b).color), bg = rgb(getComputedStyle(i).backgroundColor), o = parseFloat(getComputedStyle(b).opacity);
      const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
      const mix = [0, 1, 2].map(k => o * fg[k] + (1 - o) * bg[k]), L1 = lum(mix), L2 = lum(bg);
      return { color: getComputedStyle(b).color, bg: getComputedStyle(i).backgroundColor, o: o, ratio: (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05) }; }"""
    echecs = []
    for th in THEMES:
        theme(pg, {'rp': fr}, th)
        for etat in ('ouvert', 'verrouille'):
            if etat == 'verrouille':
                fr.evaluate("() => { const b = document.querySelectorAll('#pts .pt-row.pts')[2].querySelector('.gs-lock'); if (!b.classList.contains('on')) b.click(); }")
                attendre(fr, "document.querySelectorAll('#pts .pt-row.pts')[2].querySelector('.gs-lock').classList.contains('on')", 'le cadenas verrouillé', delai=15000)
            m = fr.evaluate(mesure)
            attendu = rgb(JETONS[th][2] if etat == 'ouvert' else JETONS[th][1])
            if m['color'] != attendu or m['bg'] != rgb(JETONS[th][0]) or m['ratio'] < 3 or m['o'] < 0.62:
                echecs.append('%s %s : %s' % (th, etat, m))
        fr.evaluate("() => { const b = document.querySelectorAll('#pts .pt-row.pts')[2].querySelector('.gs-lock'); if (b.classList.contains('on')) b.click(); }")
        attendre(fr, "!document.querySelectorAll('#pts .pt-row.pts')[2].querySelector('.gs-lock').classList.contains('on')", 'le cadenas ouvert', delai=15000)
    assert not echecs, echecs
    assert pg.errs == [], pg.errs


@needs_pw
def test_champs_un_outil_sans_theme_prend_cw_nato(browser):
    """Un outil ouvert sans thème posé prend les valeurs de cw-nato (repli sur :root)."""
    pg = shell(browser, 1366, 820, exemples=False)
    frs = ouvre(pg, ['bg'])
    fr = frs['bg']
    r = fr.evaluate("""() => { document.body.removeAttribute('data-theme'); const cs = getComputedStyle(document.body);
      return { bg: cs.getPropertyValue('--mp-field-bg').trim(), fg: cs.getPropertyValue('--mp-field-fg').trim(), hint: cs.getPropertyValue('--mp-field-hint').trim() }; }""")
    assert r == {'bg': '#17140d', 'fg': '#e6dcc4', 'hint': '#b3a789'}, r


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# L'aperçu du Briefing Generator, Jour | Nuit
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def ouvre_bg(br, w=1366, h=820, touch=False, seed=None, lang='fr'):
    pg = shell(br, w, h, lang=lang, touch=touch, seed=seed, exemples=seed is None)       # un briefing posé au stockage n'est pas écrasé par l'exemple
    frs = ouvre(pg, ['bg'])
    fr = montre(pg, 'bg')
    attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
    return pg, fr


def empreinte(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def ouvre_affichage(fr):
    fr.click('#btn-display')
    attendre(fr, "!!document.querySelector('.dsp-panel [data-mode]')", 'le panneau Affichage ouvert', delai=15000)


ETAT_NUIT = "() => ({ attr: document.getElementById('preview').getAttribute('data-mode'), mode: state.meta.mode, has: 'mode' in state.meta, bg: getComputedStyle(document.querySelector('#preview .page')).backgroundColor })"


def etat_nuit(fr):
    return fr.evaluate(ETAT_NUIT)


@needs_pw
def test_nuit_le_segment_et_le_clic(browser):
    pg, fr = ouvre_bg(browser)
    exemple_mc = fr.evaluate("() => state.meta.operation")
    assert exemple_mc
    ouvre_affichage(fr)
    d = fr.evaluate("""() => { const p = document.querySelector('.dsp-panel'), kids = [...p.children].map(e => e.className.split(' ')[0] + ':' + (e.textContent || '').trim().slice(0, 40));
      const seg = [...p.querySelectorAll('.dsp-seg')].map(s => ({ role: s.getAttribute('role'), label: s.getAttribute('aria-label'), n: s.children.length,
        btns: [...s.children].map(b => ({ role: b.getAttribute('role'), tab: b.tabIndex, cls: b.className, d: b.getAttribute('data-mode') || b.getAttribute('data-format'), txt: b.textContent, chk: b.getAttribute('aria-checked'), on: b.classList.contains('on') })) }));
      return { kids, seg }; }""")
    assert len(d['seg']) == 2 and d['seg'][0]['btns'][0]['d'] == 'simple', d
    fmt, mode = d['seg']
    assert [b['d'] for b in mode['btns']] == ['day', 'night'] and [b['txt'] for b in mode['btns']] == ['Jour', 'Nuit'], mode
    assert mode['role'] == 'radiogroup' and mode['label'] == 'Aperçu et export' and mode['n'] == 2
    assert all(b['role'] == 'radio' and b['tab'] == -1 and b['cls'].split()[0] == 'tb-btn' for b in mode['btns'] + fmt['btns']), d        # la même construction que le segment du format
    assert [b['chk'] for b in mode['btns']] == ['true', 'false'] and [b['on'] for b in mode['btns']] == [True, False]
    kinds = [k.split(':')[0] for k in d['kids']]
    assert kinds.index('ui-note') < kinds.index('tbm-head', kinds.index('ui-note')) and d['kids'][kinds.index('ui-note') + 1].endswith('Aperçu et export'), d['kids']     # sous le format et sa note
    assert fr.evaluate("() => document.querySelector('#dsp-dot').hidden") is True                    # aucun point pour la nuit (le format Standard n'en a pas non plus)
    # un clic sur Nuit
    fr.click('.dsp-panel [data-mode="night"]')
    attendre(fr, "document.getElementById('preview').getAttribute('data-mode') === 'night'", "#preview en nuit", delai=15000)
    e = etat_nuit(fr)
    assert e == {'attr': 'night', 'mode': 'night', 'has': True, 'bg': PAGE_NUIT}, e
    assert fr.evaluate("() => !!document.querySelector('.dsp-panel') && document.querySelector('.dsp-panel').checkVisibility()") is True        # le panneau reste ouvert
    assert fr.evaluate("() => [...document.querySelectorAll('.dsp-panel [data-mode]')].map(b => b.getAttribute('aria-checked'))") == ['false', 'true']
    assert fr.evaluate("() => document.querySelector('#dsp-dot').hidden") is True
    assert json.loads(fr.evaluate("(k) => localStorage.getItem(k)", STATE_KEY))['meta']['mode'] == 'night'
    assert fr.evaluate("() => document.querySelectorAll('.page[data-mode]').length") == 0         # le mode est sur #preview, jamais sur chaque page
    # un clic sur Jour
    fr.click('.dsp-panel [data-mode="day"]')
    attendre(fr, "!document.getElementById('preview').hasAttribute('data-mode')", "#preview en jour", delai=15000)
    e = etat_nuit(fr)
    assert e['attr'] is None and e['mode'] is None and e['has'] is False and e['bg'] != PAGE_NUIT, e
    assert 'mode' not in json.loads(fr.evaluate("(k) => localStorage.getItem(k)", STATE_KEY))['meta']
    assert pg.errs == [], pg.errs


@needs_pw
def test_nuit_en_jour_rien_ne_change_a_l_octet(browser):
    """En jour, l'innerHTML de #preview (BG, deux formats ; DG) et l'état écrit du BG sont ceux de la base ; après un aller-retour Nuit puis Jour aussi."""
    pg, fr = ouvre_bg(browser)
    ouvre(pg, ['dg'])
    for fmt in ('simple', 'full'):
        fr = montre(pg, 'bg')
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
        apercu_repos(fr)
        for passe in ('base', 'aller-retour'):
            if passe == 'aller-retour':
                fr.evaluate("() => setMode('night')")
                attendre(fr, "document.getElementById('preview').getAttribute('data-mode') === 'night'", 'nuit', delai=15000)
                fr.evaluate("() => setMode('day')")
                attendre(fr, "!document.getElementById('preview').hasAttribute('data-mode')", 'jour', delai=15000)
                fr.evaluate("() => schedulePreview()")
                attendre(fr, APERCU_PRET, "l'aperçu refait", delai=30000)
                apercu_repos(fr)
            assert empreinte(fr.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['bg_' + fmt], (fmt, passe)
            assert empreinte(fr.evaluate("(k) => localStorage.getItem(k)", STATE_KEY)) == BASE_JOUR['bg_%s_state' % fmt], (fmt, passe)
            assert fr.evaluate("() => document.querySelectorAll('#preview .page').length") == BASE_JOUR['bg_%s_pages' % fmt]
    dg = montre(pg, 'dg')
    attendre(dg, "document.querySelectorAll('#preview .dc-page').length >= 1", 'DG', delai=30000)
    apercu_repos(dg)
    assert empreinte(dg.evaluate("() => document.getElementById('preview').innerHTML")) == BASE_JOUR['dg']
    assert dg.evaluate("() => document.querySelectorAll('#preview .dc-page').length") == BASE_JOUR['dg_pages']


def briefing_json(mode, **meta):
    m = {'operation': 'NUIT', 'mission': 'N1', 'date': '1989-03-22', 'time': '08:00', 'format': 'simple', 'classification': 'confidential', 'docRef': ''}
    m.update(meta)
    if mode is not None:
        m['mode'] = mode
    return json.dumps({'meta': m, 'phases': [], 'sitac': {'points': ['un point'], 'date': '', 'metar': '', 'mapImage': ''}})


@needs_pw
@pytest.mark.parametrize('valeur,nuit', [('night', True), ('day', False), ('Night', False), ('dark', False), (True, False), (1, False), (None, False)])
def test_nuit_la_lecture(browser, valeur, nuit):
    """Un briefing relu avec meta.mode: 'night' s'ouvre en nuit, toute autre valeur en jour (la clé disparaît) : au stockage, à l'ouverture d'un ancien fichier de briefing."""
    seed = {STATE_KEY: briefing_json(valeur)}
    pg, fr = ouvre_bg(browser, seed=seed)
    e = etat_nuit(fr)
    garde = nuit or valeur == 'day'                                # 'day' se garde à la lecture comme 'night' ; toute autre valeur disparaît
    assert (e['attr'] == 'night') is nuit and (e['mode'] == 'night') is nuit and e['has'] is garde, e
    assert (e['mode'] == 'day') is (valeur == 'day'), e
    assert (e['bg'] == PAGE_NUIT) is nuit
    # un ancien fichier de briefing : loadJsonFile
    pg, fr = ouvre_bg(browser)
    for contenu, attendu in ((briefing_json(valeur), nuit), (briefing_json('night'), True), (briefing_json('dark'), False)):
        fr.evaluate("""(txt) => { window.__ouvert = false; loadJsonFile(new File([txt], 'b.json', { type: 'application/json' })); }""", contenu)
        attendre(fr, "state.meta.operation === 'NUIT' && !previewTimer", 'le briefing relu', delai=30000)
        attendre_lecture_stable(fr, ETAT_NUIT, 'le mode nuit du briefing relu (attribut, état, fond de la page)')
        e = etat_nuit(fr)
        assert (e['attr'] == 'night') is attendu and e['has'] is (attendu or contenu == briefing_json('day')), (valeur, contenu[:60], e)
        fr.evaluate("() => { state = structuredClone(DEFAULTS); renderEditorBindings(); schedulePreview(); }")
        attendre(fr, "state.meta.operation === '' && !previewTimer", 'remis à zéro', delai=30000)
        apercu_repos(fr)


@needs_pw
def test_nuit_gabarit_et_effacer(browser):
    """Un gabarit fait en nuit applique la nuit ; un gabarit fait en jour ne porte pas la clé ; Effacer remet le jour."""
    pg, fr = ouvre_bg(browser)
    g = fr.evaluate("() => { const d = bgTemplateFrom(state); state.meta.mode = 'night'; const n = bgTemplateFrom(state); delete state.meta.mode; return { jour: 'mode' in d.meta, nuit: n.meta.mode, ordre: Object.keys(n.meta) }; }")
    assert g['jour'] is False and g['nuit'] == 'night', g
    # le geste : Nuit, « Enregistrer comme gabarit », Jour, « Utiliser »
    ouvre_affichage(fr)
    fr.click('.dsp-panel [data-mode="night"]')
    attendre(fr, "document.getElementById('preview').getAttribute('data-mode') === 'night'", 'nuit', delai=15000)
    fr.page.keyboard.press('Escape')                                    # le menu Affichage se ferme (un contenu ne fait que le fermer) ; la rangée Gabarits est dans 01 EN-TÊTE
    fr.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open = true; }")
    fr.click('#bg-tpl-save')
    attendre(fr, "!document.getElementById('tpl-modal').hidden", 'la fenêtre des gabarits ouverte')
    fr.fill('#tpl-name', 'Nuit')
    fr.click('#tpl-save')
    attendre(fr, "JSON.parse(localStorage.getItem('bg_templates_v1') || '{\"items\":[]}').items.length === 1", 'le gabarit gardé', delai=15000)
    assert fr.evaluate("() => JSON.parse(localStorage.getItem('bg_templates_v1')).items[0].data.meta.mode") == 'night'
    fr.click('#tpl-close')
    # Jour, puis le gabarit
    fr.evaluate("() => setMode('day')")
    attendre(fr, "!document.getElementById('preview').hasAttribute('data-mode')", 'jour', delai=15000)
    fr.evaluate("() => { window.__tpl = tplUse(JSON.parse(localStorage.getItem('bg_templates_v1')).items[0].id); }")
    attendre(fr, "(() => { const c = document.getElementById('ui-confirm'); return !!c && !c.hidden; })()", 'la confirmation ouverte')
    fr.click('#ui-confirm-ok')
    attendre(fr, "document.getElementById('preview').getAttribute('data-mode') === 'night' && !previewTimer", 'le gabarit en nuit', delai=30000)
    e = etat_nuit(fr)
    assert e['mode'] == 'night' and e['bg'] == PAGE_NUIT, e
    # Effacer remet le jour
    fr.click('#btn-reset')
    attendre(fr, "(() => { const c = document.getElementById('ui-confirm'); return !!c && !c.hidden; })()", 'la confirmation ouverte')
    fr.click('#ui-confirm-ok')
    attendre(fr, "!document.getElementById('preview').hasAttribute('data-mode') && !previewTimer", 'jour après Effacer', delai=30000)
    e = etat_nuit(fr)
    assert e['attr'] is None and e['mode'] is None and e['has'] is False, e
    assert 'mode' not in json.loads(fr.evaluate("(k) => localStorage.getItem(k)", STATE_KEY))['meta']
    assert pg.errs == [], pg.errs


@needs_pw
def test_nuit_le_clone_d_export(browser):
    """Le clone de renderPageToPng porte data-mode="night" en nuit et rien en jour ; le PNG est bien rendu (A4, 2 000 px) ; le kneeboard rend par la même fonction."""
    pg, fr = ouvre_bg(browser)
    assert "renderPageToPng(" in fr.evaluate("() => exportKbSend.toString()")                           # le kneeboard : le même rendu que le PNG
    fr.evaluate("""() => { const orig = window.html2canvas; window.__clones = []; window.html2canvas = (el, o) => { window.__clones.push({ mode: el.getAttribute('data-mode'), cls: el.className, inbody: el.parentNode === document.body }); return orig(el, o); }; }""")
    for mode, attendu in (('day', None), ('night', 'night')):
        fr.evaluate("(m) => setMode(m)", mode)
        r = fr.evaluate("""async () => { const b = await renderPageToPng(document.querySelector('#preview .page')); const bm = await createImageBitmap(b); return { w: bm.width, h: bm.height, size: b.size, left: document.querySelectorAll('body > .page').length }; }""")
        assert r['w'] == 2000 and r['h'] == 2828 and r['left'] == 0, r
        c = fr.evaluate("() => window.__clones[window.__clones.length - 1]")
        assert c['mode'] == attendu and c['inbody'] is True and 'page--for-png' in c['cls'], (mode, c)
    # le clone de nuit rend le fond de nuit (calcul sur le DOM du clone, pas une capture)
    r = fr.evaluate("""() => { const pv = document.querySelector('#preview .page'), c = pv.cloneNode(true); c.setAttribute('data-mode', 'night'); c.classList.add('page--for-png'); document.getElementById('preview').removeAttribute('data-mode'); document.body.appendChild(c);
      const o = { bg: getComputedStyle(c).backgroundColor, img: getComputedStyle(c).backgroundImage, ink: getComputedStyle(c.querySelector('.p-body, .p-footer')).color }; c.remove(); return o; }""")
    assert r['bg'] == PAGE_NUIT and r['img'] == 'none', r


def balayage(fr, taille, fmt):
    """Tout texte des pages de nuit contre son fond réel : le contraste le plus bas par classe d'élément."""
    res = fr.evaluate("""() => { const out = [];
      document.querySelectorAll('#preview .page').forEach((pg, pi) => { const w = document.createTreeWalker(pg, NodeFilter.SHOW_TEXT); let n;
        while ((n = w.nextNode())) { if (!n.nodeValue.trim()) continue; const e = n.parentElement; if (!e || e.closest('.p-overflow-warning')) continue;
          const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
          const r = window.__contraste(e); out.push({ page: pi, cls: e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0], txt: n.nodeValue.trim().slice(0, 24), ratio: r.ratio, fg: r.fg, bg: r.fond }); } });
      return out; }""")
    assert len(res) > 40, len(res)
    pire = {}
    for r in res:
        k = r['cls']
        if k not in pire or r['ratio'] < pire[k]['ratio']:
            pire[k] = r
    for k, r in sorted(pire.items()):
        MESURES.append({'taille': taille, 'outil': 'bg nuit (%s)' % fmt, 'theme': 'tous', 'quoi': k, 'ratio': r['ratio'], 'fond': r['bg'], 'couleur': r['fg']})
    return [r for r in res if r['ratio'] < SEUIL]


@needs_pw
def test_nuit_la_page_de_nuit(browser):
    """La page de nuit : le fond #1c1912 sans texture, l'encre #d9cfb4, le titre #e6dcc4, les bandeaux, les rangées, les traits, le tampon ; tout texte à 4,5 : 1 au moins, dans les quatre thèmes et les deux formats ; les images ne changent pas."""
    pg, fr = ouvre_bg(browser)
    frs = {'bg': fr}
    for th in THEMES:
        theme(pg, frs, th)
        for fmt in ('simple', 'full'):
            fr.evaluate("(f) => setFormat(f)", fmt)
            fr.evaluate("() => setMode('night')")
            attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
            apercu_repos(fr)
            mauvais = balayage(fr, '1366', fmt) if th == 'cw-nato' else None
            if mauvais is None:
                res = fr.evaluate("""() => { const o = []; document.querySelectorAll('#preview .page').forEach(pg => { const w = document.createTreeWalker(pg, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { if (!n.nodeValue.trim()) continue; const e = n.parentElement; if (e.closest('.p-overflow-warning')) continue; const r = window.__contraste(e); if (r.ratio < 4.5) o.push([e.className, r.ratio]); } }); return o; }""")
                mauvais = res
            assert not mauvais, (th, fmt, mauvais[:5])
            p = fr.evaluate("""() => { const pg = document.querySelector('#preview .page'), cs = getComputedStyle(pg), q = (s, p) => { const e = document.querySelector('#preview ' + s); return e ? getComputedStyle(e)[p] : null; };
              return { bg: cs.backgroundColor, img: cs.backgroundImage, ink: cs.color, h1: q('.p-title h1', 'color'), classif: q('.p-classif', 'color'), classifFoot: q('.p-classif-foot', 'color'), footer: q('.p-footer', 'color'),
                       sec: [q('.p-section', 'backgroundColor'), q('.p-section', 'color'), q('.p-section', 'borderTopColor')], sub: [q('.p-subsection', 'backgroundColor'), q('.p-subsection', 'color')],
                       th: [q('th', 'backgroundColor'), q('th', 'color')], bullet: q('.p-bullets li::before', 'backgroundColor'), liBorder: q('.p-bullets li', 'borderBottomColor'), frame: q('.p-imgframe', 'borderTopColor'),
                       imgs: [...document.querySelectorAll('#preview img')].map(i => getComputedStyle(i).filter) }; }""")
            assert p['bg'] == PAGE_NUIT and p['img'] == 'none' and p['ink'] == 'rgb(217, 207, 180)', (th, p)
            assert p['h1'] == 'rgb(230, 220, 196)' and p['classif'] == 'rgb(232, 128, 106)' and p['classifFoot'] == 'rgb(232, 128, 106)' and p['footer'] == 'rgb(154, 147, 120)', (th, p)
            assert p['sec'] == ['rgb(38, 39, 31)', 'rgb(201, 164, 90)', 'rgb(201, 164, 90)'], (th, p)
            if p['sub'][0] is not None:
                assert p['sub'] == ['rgb(42, 43, 34)', 'rgb(226, 217, 191)'], (th, p)
            if p['th'][0] is not None:
                assert p['th'] == ['rgb(42, 43, 34)', 'rgb(201, 164, 90)'], (th, p)
            assert all(f in ('none', 'contrast(1.05)') for f in p['imgs']), ('une image filtrée en nuit', p['imgs'])        # le seul filtre est celui du jour (le logo : contrast(1.05))
    # les rangées alternées (le tableau des vols), les traits et les cadres : calcul sur les couleurs
    fr.evaluate("(f) => setFormat(f)", 'simple')
    attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
    r = fr.evaluate("""() => { const e = document.querySelector('#preview .p-flights tr:nth-child(even) td'), o = document.querySelector('#preview .p-flights tr:nth-child(odd) td');
      return { even: e ? getComputedStyle(e).backgroundColor : null, odd: o ? getComputedStyle(o).backgroundColor : null, frame: getComputedStyle(document.querySelector('#preview .p-imgframe, .p-flights')).borderTopColor,
               head: getComputedStyle(document.querySelector('#preview .p-header')).borderBottomColor, li: getComputedStyle(document.querySelector('#preview .p-bullets li')).borderBottomColor }; }""")
    assert r['head'] == 'rgb(74, 74, 62)' and r['even'] == 'rgb(32, 33, 25)' and r['odd'] == 'rgba(0, 0, 0, 0)' and r['li'] == 'rgb(62, 63, 51)', r
    fr.evaluate("(f) => setFormat(f)", 'full')
    attendre(fr, APERCU_PRET, "l'aperçu affiché", delai=30000)
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#preview .p-imgframe')).borderTopColor") == 'rgb(74, 74, 62)'
    ecrit_mesures()


@needs_pw
def test_nuit_la_saisie_sur_place_de_nuit(browser):
    """La saisie sur place : en nuit, la boîte et le crayon #c9a45a, le champ #2a2b22 / #e2d9bf, l'infobulle #26271f ; en jour, les couleurs d'avant."""
    pg, fr = ouvre_bg(browser)
    lu = {}
    for mode in ('night', 'day'):
        fr.evaluate("(m) => setMode(m)", mode)
        fr.evaluate("() => { const a = document.querySelector('#preview [data-bgk=\"t\"][data-bgp]'); bgeEdit(a, false); }")
        attendre(fr, "!!document.querySelector('.bge-ed input, .bge-ed textarea')", 'le champ sur place', delai=15000)
        lu[mode] = fr.evaluate("""() => { const c = (s, p) => { const e = document.querySelector(s); return e ? getComputedStyle(e)[p] : null; };
          const r = { box: c('.bge-box', 'borderTopColor'), cls: [...document.querySelectorAll('.bge-box, .bge-tip, .bge-ed')].map(e => e.className), inBg: c('.bge-ed input, .bge-ed textarea', 'backgroundColor'), inFg: c('.bge-ed input, .bge-ed textarea', 'color'), tipBg: c('.bge-tip', 'backgroundColor'), tipFg: c('.bge-tip', 'color'), tipBd: c('.bge-tip', 'borderTopColor') };
          bgeClose(false); return r; }""")
    n, j = lu['night'], lu['day']
    assert n['box'] == 'rgb(201, 164, 90)' and n['inBg'] == 'rgb(42, 43, 34)' and n['inFg'] == 'rgb(226, 217, 191)', n
    assert n['tipBg'] == 'rgb(38, 39, 31)' and n['tipFg'] == 'rgb(226, 217, 191)' and n['tipBd'] == 'rgb(201, 164, 90)', n
    assert all('night' in c for c in n['cls']), n
    assert j['box'] == 'rgb(192, 137, 42)' and j['inBg'] == 'rgb(251, 241, 210)' and j['inFg'] == 'rgb(20, 19, 15)' and all('night' not in c for c in j['cls']), j


@needs_pw
def test_nuit_au_toucher(browser):
    """À 390 x 844 au toucher : le segment est là, un toucher sur Nuit pose la nuit."""
    pg, fr = ouvre_bg(browser, 390, 844, touch=True)
    fr.evaluate("() => bgDisplayOpen(document.getElementById('btn-display'))")       # le bouton Affichage est dans le menu « ⋯ » sur un téléphone : le panneau s'ouvre par la fonction de la barre
    attendre(fr, "!!document.querySelector('.dsp-panel [data-mode]')", 'le panneau Affichage', delai=15000)
    r = fr.evaluate("() => [...document.querySelectorAll('.dsp-panel [data-mode]')].map(b => { const r = b.getBoundingClientRect(); return [b.getAttribute('data-mode'), r.width >= 44 && r.height >= 44]; })")
    assert r == [['day', True], ['night', True]], r
    fr.tap('.dsp-panel [data-mode="night"]')
    attendre(fr, "document.getElementById('preview').getAttribute('data-mode') === 'night'", '#preview en nuit', delai=15000)
    assert etat_nuit(fr)['mode'] == 'night'
    assert pg.errs == [], pg.errs
