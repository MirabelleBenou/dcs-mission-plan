"""Les cases dessinées, la saisie refusée au Route Planner, le message d'erreur qui se ferme et les lignes à remplir de la datacard sous Archives.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) à 1 366 x 820 à la souris et à 390 x 844 au doigt, les deux exemples chargés ; les contrôles passent par le DOM
(styles calculés, rectangles, contraste WCAG 2 sur les couleurs calculées), jamais par une capture."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_outil, attendre_style_pose, attendre_toast_parti  # noqa: E402
from test_lisibilite import CSS_FIGE, CONTRASTE_JS, browser, montre, needs_pw, shell, theme  # noqa: E402,F401
from test_echelle_tailles import ONGLETS_JS, ONGLET_JS, OUVRIR_TOUT_JS  # noqa: E402
from test_hq_dyn_activation import make_miz  # noqa: E402

TAILLES = [(1366, 820, False), (390, 844, True)]
IDS = ['bureau', 'telephone']
THEMES_CASES = ('cw-nato', 'cartes-jour', 'archives-jour')
THEMES_TOUS = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-nuit', 'archives-jour')

# Chaque case visible, dans ses trois états (vide, cochée, désactivée), posés sur elle le temps de la lecture ; les couleurs attendues sont celles des jetons, lues là où elle est
CASES_JS = r"""() => {
  const faux = []; let n = 0;
  document.querySelectorAll('input[type=checkbox], input[type=radio]').forEach(c => {
    if (c.matches('.cartouche-point-cb, .amorce-cb') || !c.checkVisibility({ visibilityProperty: true }) || !c.getBoundingClientRect().width) return;
    n++;
    const nom = (c.id || c.className || c.name || '?') + ' < ' + ((c.closest('label') || c.parentElement).className || '');
    const sonde = document.createElement('span'); c.after(sonde);
    const jeton = (v) => { sonde.style.color = 'var(' + v + ')'; return getComputedStyle(sonde).color; };
    const fond = jeton('--mp-field-bg'), filet = jeton('--mp-text-2'), action = jeton('--mp-action'), sur = jeton('--mp-on-action');
    sonde.remove();
    const r = c.getBoundingClientRect(), s = getComputedStyle(c);
    const veut = (ok, quoi) => { if (!ok) faux.push(nom + ' : ' + quoi); };
    veut(Math.abs(r.width - 24) < 0.1 && Math.abs(r.height - 24) < 0.1, 'taille ' + r.width + ' x ' + r.height);
    veut(s.appearance === 'none' && s.boxSizing === 'border-box' && s.marginTop === '0px' && s.marginLeft === '0px', 'appearance ' + s.appearance + ', marge ' + s.margin);
    veut(s.borderTopLeftRadius === (c.type === 'radio' ? '50%' : '2px') && s.borderTopWidth === '1px', 'coin ' + s.borderTopLeftRadius + ', filet ' + s.borderTopWidth);
    const avant = [c.checked, c.disabled], coches = c.type === 'radio' ? [...document.querySelectorAll('input[type=radio][name="' + c.name + '"]')].filter(x => x.checked) : [];
    c.disabled = false; c.checked = false;
    let cs = getComputedStyle(c);
    veut(cs.backgroundColor === fond && cs.borderTopColor === filet, 'vide ' + cs.backgroundColor + ' / ' + cs.borderTopColor);
    veut(getComputedStyle(c, '::before').content === 'none', 'vide : une marque');
    veut(cs.opacity === '1', 'opacité ' + cs.opacity);
    c.checked = true; cs = getComputedStyle(c);
    const b = getComputedStyle(c, '::before');
    veut(cs.backgroundColor === action && cs.borderTopColor === action, 'cochée ' + cs.backgroundColor + ' / ' + cs.borderTopColor);
    veut(b.content === '""' && b.backgroundColor === sur && b.clipPath !== 'none' && b.backgroundImage === 'none', 'la marque ' + b.content + ' ' + b.backgroundColor);
    c.disabled = true;
    const attenue = !!c.closest('.pk-chk.off, .imp-chk.off, .rt-row.off, .bi-src.off, .imp-flight.off') && !(document.body.dataset.theme.startsWith('archives-') && c.closest('.pk-chk.off'));
    veut(getComputedStyle(c).opacity === (attenue ? '1' : '0.55'), 'désactivée : opacité ' + getComputedStyle(c).opacity);
    c.disabled = avant[1]; c.checked = avant[0]; coches.forEach(x => { x.checked = true; });
  });
  return { n: n, faux: [...new Set(faux)] };
}"""
ACCENT_JS = r"""() => { const hors = [];
  const lire = (liste) => { for (const r of liste) { if (r.style && r.selectorText && r.style.getPropertyValue('accent-color') && !/range|\.prof-sli/.test(r.selectorText)) hors.push(r.selectorText); if (r.cssRules) lire(r.cssRules); } };
  for (const s of document.styleSheets) lire(s.cssRules); return hors; }"""
FERMER_JS = "() => document.querySelectorAll('.ui-modal').forEach(m => { m.hidden = true; })"
PARTAGE_JS = r"""() => { SUITE.shareOcc = [{ at: Date.now(), title: 'Une mission', map: 'Syria', mine: true }, { at: Date.now(), title: 'Une autre', map: '' }]; suiteShareRows();
  for (let e = document.getElementById('mp-share-list'); e && e !== document.body; e = e.parentElement) e.hidden = false; }"""


def cases(echecs, fr, ou, mini=1):
    attendre_images(fr, 2)
    r = fr.evaluate(CASES_JS)
    echecs.extend('%s : %s' % (ou, f) for f in r['faux'])
    if r['n'] < mini:
        echecs.append('%s : %d case(s) vue(s), %d attendue(s) au moins' % (ou, r['n'], mini))
    return r['n']


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES, ids=IDS)
def test_une_seule_case_dans_chaque_outil(browser, tmp_path, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    echecs, vues = [], {}
    miz = tmp_path / 'essai.miz'
    make_miz(miz)
    for tid in ('bg', 'rs', 'rp', 'dg', 'fc', 'hq'):
        fr = montre(pg, tid)
        fr.add_style_tag(content=CSS_FIGE)
        if tid == 'hq':
            fr.set_input_files('#miz-file-input', str(miz))
            attendre(fr, "!!HQ_SNAPSHOT && HQ_SNAPSHOT.flights.length === 5 && !!_HQ_DYN", 'le .miz fabriqué lu', delai=30000)
        for th in THEMES_CASES:
            theme(pg, {tid: fr}, th)
            n = fr.evaluate(ONGLETS_JS)
            for i in range(max(n, 1)):
                if n:
                    fr.evaluate(ONGLET_JS, i)
                fr.evaluate(OUVRIR_TOUT_JS)
                vues[tid] = vues.get(tid, 0) + cases(echecs, fr, '%s %s onglet %d' % (tid, th, i), mini=0)
        echecs.extend('%s : accent-color %s' % (tid, s) for s in fr.evaluate(ACCENT_JS))
    echecs.extend('fm : accent-color %s' % s for s in montre(pg, 'fm').evaluate(ACCENT_JS))
    assert all(vues.get(t) for t in ('bg', 'rs', 'dg', 'fc', 'hq')), vues
    echecs.extend('shell : accent-color %s' % s for s in pg.evaluate(ACCENT_JS))
    assert not echecs, '\n'.join(echecs[:60])
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES, ids=IDS)
def test_une_seule_case_dans_les_fenetres(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    echecs = []
    fenetres = {'bg': [('les pages à exporter', "() => { openExportModal(); document.querySelectorAll('#export-modal .ui-seg-btn').forEach(b => { if (/Choisir/.test(b.textContent)) b.click(); }); }", 1)],
                'dg': [('importer du briefing', "() => { document.getElementById('bi-src-current').closest('.ui-modal').hidden = false; biRefresh(); }", 2),
                       ('une liste à cocher', "() => impPick({ title: 'T', file: 'f.json', count: '2', rows: [{ name: 'Une' }, { name: 'Deux' }], go: () => {} })", 2)],
                'fc': [('les pages de Charts', "() => kbAddAc()", 1)],
                'rp': [('les groupes de la route', "() => gaOpen()", 1), ('les bandes de carte', "() => bndOpen()", 2)],
                'hq': [('une liste à cocher', "() => impPick({ title: 'T', file: 'f.json', count: '1', rows: [{ name: 'Une' }], go: () => {} })", 1)]}
    for tid, liste in fenetres.items():
        if tid == 'hq':
            continue                       # HQ n'a pas la fenêtre commune des listes : ses cases sont dans son panneau (test précédent)
        fr = montre(pg, tid)
        fr.add_style_tag(content=CSS_FIGE)
        for th in THEMES_CASES:
            theme(pg, {tid: fr}, th)
            for nom, ouvrir, mini in liste:
                if tid == 'fc':
                    fr.evaluate("() => { const b = document.getElementById('chart-ac'); if (b) b.click(); else kbAddAc(); }")
                    attendre(fr, "!document.getElementById('ac-modal') || !document.getElementById('ac-modal').hidden", 'la fenêtre des pages de Charts')
                    cases(echecs, fr, '%s %s %s' % (tid, th, nom), mini=0)
                else:
                    fr.evaluate(ouvrir)
                    cases(echecs, fr, '%s %s %s' % (tid, th, nom), mini=mini)
                fr.evaluate(FERMER_JS)
    for th in THEMES_CASES:
        theme(pg, {}, th)
        pg.evaluate('() => MP_WORK_SAVE()')
        attendre_images(pg, 3)                       # la section du partage, hors Ready Room, se cache d'elle-même : la liste se pose ensuite
        pg.evaluate(PARTAGE_JS)
        cases(echecs, pg, 'shell %s le partage' % th, mini=2)
        pg.evaluate(FERMER_JS)
    assert not echecs, '\n'.join(echecs[:60])
    assert pg.errs == []


@needs_pw
def test_les_deux_bascules_de_recon_station_restent_invisibles(browser):
    pg = shell(browser, 1366, 820)
    fr = montre(pg, 'rs')
    r = fr.evaluate("""() => ['cartouche-point-toggle:cartouche-point-cb', 'amorce-toggle:amorce-cb'].map(k => { const [l, c] = k.split(':');
      const box = document.createElement('label'); box.className = l; box.innerHTML = '<input type="checkbox" class="' + c + '" checked><span>x</span>'; document.body.appendChild(box);
      const i = box.firstChild, s = getComputedStyle(i), r = i.getBoundingClientRect(), o = [r.width, r.height, s.opacity]; box.remove(); return o; })""")
    assert r == [[0, 0, '0'], [0, 0, '0']], r


# ---------------------------------------------------------------------------------------------------- la saisie refusée
FIELD = "(a) => { const e = document.querySelector(a); const id = e.getAttribute('aria-describedby'), m = id && document.getElementById(id); return { v: e.value, bad: e.getAttribute('aria-invalid'), why: m ? m.textContent : null, role: m ? m.getAttribute('role') : null, cls: m ? m.className : null, in: m ? m.parentElement === e.parentElement : null, focus: document.activeElement === e }; }"
WHY = "() => [...document.querySelectorAll('.pt-err')].map(e => e.textContent)"
POINT = "(a) => { const p = (a[0] === 'ref' ? S.refs : S.points)[a[1]]; return [p.lat, p.lon]; }"
CENTRE = "() => { const c = __RP.map.getCenter(); return [c.lat, c.lng]; }"
STOCK = "() => localStorage.getItem('route_state_v1')"
CAP = '⚠ Cap de 0 à 360.'
DIST = '⚠ Distance supérieure à 0.'


def sel(kind, i, pk):
    return '%s .pt-pos[data-i="%d"] [data-pk="%s"]' % ('#pts' if kind == 'wp' else '#refs', i, pk)


def taper(fr, pg, s, texte, entree=True):
    fr.locator(s).click()
    pg.keyboard.press('Control+A')
    if texte:
        pg.keyboard.type(texte)
    else:
        pg.keyboard.press('Delete')
    if entree:
        pg.keyboard.press('Enter')


def quitter(fr):
    fr.evaluate("() => document.activeElement && document.activeElement.blur()")


def coord_why(fr, kind, i):
    return fr.evaluate("(a) => { const p = (a[0] === 'ref' ? S.refs : S.points)[a[1]]; return '⚠ Coordonnées non reconnues. Exemple : ' + toMGRS(p.lat, p.lon); }", [kind, i])


def ouvre_rp(pg):
    fr = montre(pg, 'rp')
    fr.add_style_tag(content=CSS_FIGE)
    fr.evaluate(CONTRASTE_JS)
    fr.evaluate("() => { const t = document.querySelector('.ui-tabbar [data-tab=\"route\"]'); if (t && t.offsetWidth) t.click(); }")
    fr.evaluate(OUVRIR_TOUT_JS)
    attendre_images(fr, 2)
    return fr


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES, ids=IDS)
@pytest.mark.parametrize('kind,i', [('wp', 2), ('ref', 1)], ids=['point', 'reference'])
def test_une_coordonnee_refusee_reste_dans_son_champ(browser, w, h, touch, kind, i):
    pg = shell(browser, w, h, touch=touch)
    fr = ouvre_rp(pg)
    if kind == 'ref':
        fr.evaluate("() => { const t = document.querySelector('.ui-tabbar [data-tab=\"refs\"]'); if (t && t.offsetWidth) t.click(); }")
    s = sel(kind, i, 'coord')
    fr.locator(s).scroll_into_view_if_needed()
    p0, c0, st0 = fr.evaluate(POINT, [kind, i]), fr.evaluate(CENTRE), fr.evaluate(STOCK)
    avant = fr.evaluate(FIELD, s)['v']
    fr.evaluate("() => { window.__t = 0; const o = showToast; showToast = function () { window.__t++; return o.apply(this, arguments); }; }")
    raison = coord_why(fr, kind, i)
    # 1 à 3 : la saisie reste, le champ marqué, la raison dans la ligne ; rien ne bouge ; Entrée garde le focus
    taper(fr, pg, s, 'xyz')
    f = fr.evaluate(FIELD, s)
    assert f == {'v': 'xyz', 'bad': 'true', 'why': raison, 'role': 'alert', 'cls': 'ui-avert pt-err', 'in': True, 'focus': True}, f
    assert (fr.evaluate(POINT, [kind, i]), fr.evaluate(CENTRE), fr.evaluate(STOCK), fr.evaluate('window.__t')) == (p0, c0, st0, 0)
    geo = fr.evaluate("""(a) => { const e = document.querySelector(a), row = e.parentElement, m = row.querySelector('.pt-err'), n = row.querySelector('.pt-tm-n'), R = x => x.getBoundingClientRect(), s = getComputedStyle(m);
      return { gauche: R(m).left - R(e).left, droite: R(row).right - R(m).right, dessous: R(m).top - R(row.querySelector('[data-pk="dist"]')).bottom, cellule: R(n).bottom - R(m).bottom, haut: R(n).top - R(row).top,
        police: [s.fontSize, s.fontWeight, s.lineHeight], coupe: m.scrollWidth - m.clientWidth }; }""", s)
    assert abs(geo['gauche']) < 1 and abs(geo['droite']) < 1 and geo['dessous'] >= 0 and abs(geo['cellule']) < 1 and abs(geo['haut']) < 1, geo
    assert geo['police'] == ['12px', '500', '16px'] and geo['coupe'] <= 0, geo
    quitter(fr)
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why'], f['focus']) == ('xyz', 'true', raison, False), f
    # 4 : la première frappe efface la marque et la raison ; la même saisie retapée puis quittée les fait revenir
    fr.locator(s).click()
    pg.keyboard.press('End')
    pg.keyboard.type('w')
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why']) == ('xyzw', None, None) and fr.evaluate(WHY) == [], f
    pg.keyboard.press('Backspace')
    assert fr.evaluate(FIELD, s)['bad'] is None
    quitter(fr)
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why']) == ('xyz', 'true', raison), f
    # 7 : un autre point bouge, le champ refusé reste
    fr.evaluate("(a) => { const L = a[0] === 'ref' ? S.refs : S.points; L[0].lat += 0.01; syncRows(); }", [kind])
    assert (fr.evaluate(FIELD, s)['v'], fr.evaluate(FIELD, s)['bad']) == ('xyz', 'true')
    # 5 : Échap rend la valeur du point, sur un champ marqué puis sur un champ retouché ; la touche ne fait rien d'autre
    fr.evaluate("() => { window.__esc = 0; document.addEventListener('keydown', e => { if (e.key === 'Escape') window.__esc++; }); }")
    fr.locator(s).click()
    pg.keyboard.press('Escape')
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why'], f['focus']) == (avant, None, None, True) and fr.evaluate('window.__esc') == 0, f
    pg.keyboard.press('Escape')
    assert fr.evaluate('window.__esc') == 1                                   # un champ qui n'est pas refusé : Échap a son effet d'avant
    taper(fr, pg, s, 'xyz')
    pg.keyboard.type('1')
    pg.keyboard.press('Escape')
    assert (fr.evaluate(FIELD, s)['v'], fr.evaluate(FIELD, s)['bad'], fr.evaluate('window.__esc')) == (avant, None, 1)
    # 6 : un champ vidé, validé ou quitté, reprend la valeur du point sans message
    taper(fr, pg, s, '')
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why']) == (avant, None, None), f
    taper(fr, pg, s, 'xyz')
    taper(fr, pg, s, '', entree=False)
    quitter(fr)
    f = fr.evaluate(FIELD, s)
    assert (f['v'], f['bad'], f['why']) == (avant, None, None) and fr.evaluate('window.__t') == 0, f
    # 7 (suite) : une saisie acceptée sur la même ligne, et les rangées refaites, ôtent la marque
    taper(fr, pg, s, 'xyz')
    taper(fr, pg, s, '35.3, 33.4')
    attendre(fr, "(a) => { const p = (a[0] === 'ref' ? S.refs : S.points)[a[1]]; return p.lat === 35.3 && p.lon === 33.4; }", 'la position acceptée', arg=[kind, i])
    assert fr.evaluate(FIELD, s)['bad'] is None and fr.evaluate(WHY) == []
    taper(fr, pg, s, 'xyz')
    fr.evaluate("(a) => { (a[0] === 'ref' ? S.refs : S.points)[a[1]].lat += 0.01; syncRows(); }", [kind, i])
    f = fr.evaluate(FIELD, s)
    assert (f['bad'], f['why']) == (None, None) and f['v'] == fr.evaluate("(a) => { const p = (a[0] === 'ref' ? S.refs : S.points)[a[1]]; return toMGRS(p.lat, p.lon); }", [kind, i]), f
    taper(fr, pg, s, 'xyz')
    fr.evaluate("() => renderAll()")
    assert fr.evaluate(WHY) == [] and fr.evaluate(FIELD, s)['bad'] is None
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES, ids=IDS)
def test_cap_et_distance_refuses_et_la_branche_nulle(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    fr = ouvre_rp(pg)
    cap, dist = sel('wp', 2, 'cap'), sel('wp', 2, 'dist')
    fr.locator(cap).scroll_into_view_if_needed()
    p0 = fr.evaluate(POINT, ['wp', 2])
    taper(fr, pg, cap, '400')
    taper(fr, pg, dist, '0')                                                  # deux champs refusés, deux raisons, dans l'ordre des champs
    assert fr.evaluate(WHY) == [CAP, DIST] and fr.evaluate(POINT, ['wp', 2]) == p0
    cel = fr.evaluate("() => { const row = document.querySelector('#pts .pt-pos[data-i=\"2\"]'), e = row.querySelectorAll('.pt-err'); return row.querySelector('.pt-tm-n').getBoundingClientRect().bottom - e[e.length - 1].getBoundingClientRect().bottom; }")
    assert abs(cel) < 1, cel
    taper(fr, pg, dist, '30')                                                 # branche non nulle : la Dist. est acceptée, le Cap reprend la valeur du point
    assert fr.evaluate(POINT, ['wp', 2]) != p0 and fr.evaluate(WHY) == []
    assert fr.evaluate(FIELD, cap)['v'] == fr.evaluate("() => legInfo(S.points[1], S.points[2]).cap")
    # la branche nulle : un champ refusé laisse attendre la valeur lisible du voisin
    fr.evaluate("() => { sel = -1; selR = -1; }")
    fr.evaluate("() => addPointFromButton()")
    attendre(fr, "S.points.length === 7", 'un point de plus, au même endroit')
    cap, dist = sel('wp', 6, 'cap'), sel('wp', 6, 'dist')
    p6 = fr.evaluate(POINT, ['wp', 6])
    taper(fr, pg, cap, '400')
    taper(fr, pg, dist, '30')
    assert fr.evaluate(WHY) == [CAP] and fr.evaluate(FIELD, dist) ['v'] == '30' and fr.evaluate(FIELD, dist)['bad'] is None and fr.evaluate(POINT, ['wp', 6]) == p6
    taper(fr, pg, cap, '')                                                    # vidé : il reste vide
    assert (fr.evaluate(FIELD, cap)['v'], fr.evaluate(FIELD, cap)['bad'], fr.evaluate(FIELD, dist)['v']) == ('', None, '30') and fr.evaluate(WHY) == []
    taper(fr, pg, cap, '045')
    attendre(fr, "legCalc(S.points[5], S.points[6]).km > 29", 'la branche posée')
    assert pg.errs == []


@needs_pw
def test_la_raison_et_le_filet_se_lisent_sous_les_huit_themes(browser):
    pg = shell(browser, 1366, 820)
    fr = ouvre_rp(pg)
    taper(fr, pg, sel('wp', 1, 'cap'), 'abc')
    quitter(fr)
    faux = []
    for th in THEMES_TOUS:
        theme(pg, {'rp': fr}, th)
        attendre_style_pose(fr)
        t = fr.evaluate("() => window.__contraste(document.querySelector('.pt-err')).ratio")
        # le filet que le thème dessine : --mp-warn ; sous Salle des cartes · jour, #8a4503 ; sous Archives, le filet du bas du formulaire, en --ar-rouge
        f = fr.evaluate("""(v) => { const e = document.querySelector('[aria-invalid="true"]'), s = getComputedStyle(e), sonde = document.createElement('span'); e.after(sonde); sonde.style.color = v;
          const w = getComputedStyle(sonde).color; sonde.remove(); const c = window.__contraste(e, s.borderBottomColor);
          return { bon: s.borderBottomColor === w, ratio: c.ratio, dehors: window.__contraste(e.parentElement, s.borderBottomColor).ratio, style: s.borderBottomStyle, filet: s.borderBottomColor }; }""",
                        '#8a4503' if th == 'cartes-jour' else 'var(--ar-rouge)' if th.startswith('archives-') else 'var(--mp-warn)')
        if t < 4.5 or not f['bon'] or f['style'] == 'none' or f['ratio'] < 3 or f['dehors'] < 3:
            faux.append((th, t, f))
    assert not faux, faux


# ---------------------------------------------------------------------------------------------------- le message bref
@needs_pw
@pytest.mark.parametrize('w,h,touch', TAILLES, ids=IDS)
def test_une_erreur_se_ferme_d_un_toucher(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch)
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    fr = attendre_outil(pg, 'rp', delai=60000)
    fr.add_style_tag(content='.toast { transition: none !important; }')        # le test_lisibilite cache les messages de la page du shell, pas ceux des outils
    attendre_toast_parti(fr)
    geste = (lambda loc: loc.tap()) if touch else (lambda loc: loc.click())
    etat = "() => { const t = document.getElementById('toast'); return [t.classList.contains('show'), getComputedStyle(t).pointerEvents]; }"
    fr.evaluate("() => showToast('⚠ une erreur', { type: 'err' })")
    assert fr.evaluate(etat) == [True, 'auto']
    geste(fr.locator('#toast'))
    attendre(fr, "!document.getElementById('toast').classList.contains('show')", "l'erreur fermée")
    fr.evaluate("() => { window.__a = 0; showToast('⚠ une erreur', { type: 'err', action: { label: 'Agir', fn: () => { window.__a++; } } }); }")
    geste(fr.locator('#toast .toast-action'))
    attendre(fr, "window.__a === 1 && !document.getElementById('toast').classList.contains('show')", "l'action faite, le message fermé")
    fr.evaluate("() => { window.__a = 0; showToast('⚠ une erreur', { type: 'err', action: { label: 'Agir', fn: () => { window.__a++; } } }); }")
    geste(fr.locator('#toast > span'))
    attendre(fr, "!document.getElementById('toast').classList.contains('show')", "l'erreur à action fermée hors du bouton")
    assert fr.evaluate('window.__a') == 0
    for opts, pe in (("{ type: 'ok' }", 'none'), ('{}', 'none'), ("{ action: { label: 'Agir', fn: () => {} } }", 'auto')):
        fr.evaluate("() => showToast('un message', %s)" % opts)
        assert fr.evaluate(etat) == [True, pe], opts
    geste(fr.locator('#toast > span'))                                        # un message à action sans erreur ne se ferme pas d'un toucher
    assert fr.evaluate(etat)[0] is True
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------- la datacard sous Archives
LIGNES = """() => { const p = document.querySelector('#preview .dc-page'); const sonde = document.createElement('span'); p.appendChild(sonde); sonde.style.color = 'var(--dc-ink)'; const encre = getComputedStyle(sonde).color; sonde.remove();
  const lire = q => [...document.querySelectorAll('#preview .dc-page ' + q)].map(e => { const s = getComputedStyle(e); return s.borderBottomWidth + ' ' + s.borderBottomStyle + ' ' + (s.borderBottomColor === encre ? 'encre' : s.borderBottomColor); });
  return { rangees: lire('.dc-trow.dc-bl'), tableaux: lire('.dc-tab tr.dc-bl td'), pages: document.querySelectorAll('#preview .dc-page').length,
    hauteurs: [...document.querySelectorAll('#preview .dc-page .dc-bl')].map(e => e.offsetHeight) }; }"""


@needs_pw
def test_les_lignes_a_remplir_sont_pointillees_sous_archives(browser):
    pg = shell(browser, 1366, 820)
    fr = montre(pg, 'dg')
    fr.add_style_tag(content=CSS_FIGE)
    fr.evaluate("() => setDoc({ format: doc.format, cards: [newCard()] })")       # une datacard vide : ses lignes sont à remplir

    def lire(th):
        theme(pg, {'dg': fr}, th)
        attendre_style_pose(fr)
        attendre(fr, "dgMeasurable() && !DG_UI.needLayout", "l'aperçu mesuré", delai=30000)
        attendre_images(fr, 3)
        return fr.evaluate(LIGNES)
    base = lire('cw-nato')
    assert base['rangees'] or base['tableaux'], base
    for th in ('archives-jour', 'archives-nuit'):
        r = lire(th)
        assert set(r['rangees'] + r['tableaux']) == {'1px dotted encre'}, (th, r)
        assert (len(r['rangees']), len(r['tableaux']), r['pages']) == (len(base['rangees']), len(base['tableaux']), base['pages']), (th, r, base)
