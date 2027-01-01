"""Aide commune d'attente du banc : attendre un état, jamais une durée.
Chaque attente a un délai maximal (DELAI, 15 s par défaut ; un appel peut en demander plus pour un calcul long) et, à l'échec, lève une AssertionError qui dit l'état attendu et l'état lu.
Les états sont ceux que l'application pose déjà (`S.theatre`, `__RP.thr`, `__RP.prof`, `SP`, le cadre chargé et sa barre) ; aucun drapeau n'est ajouté à l'application.
`cible` est une page (le shell) ou un cadre (un outil)."""
from playwright.sync_api import TimeoutError as PWTimeout

DELAI = 15000

# --- les expressions d'état (des fonctions : elles reçoivent un argument au besoin) ---
OUTIL = """(tid) => { const f = document.getElementById('iframe-' + tid), ld = document.getElementById('module-loading');
  if (!f || f.style.display === 'none' || activeModule !== tid || !ld || !ld.classList.contains('hidden')) return false;
  const d = f.contentDocument;
  return !!d && d.readyState === 'complete' && (!d.querySelector('.toolbar') || !!d.querySelector('.toolbar .mp-back-injected')); }"""
OUTIL_LU = """(tid) => { const f = document.getElementById('iframe-' + tid), ld = document.getElementById('module-loading'), d = f && f.contentDocument;
  return { iframe: !!f, display: f ? f.style.display : null, actif: activeModule, charge: ld ? ld.className : null, ready: d ? d.readyState : null,
    toolbar: d ? !!d.querySelector('.toolbar') : null, retour: d ? !!d.querySelector('.toolbar .mp-back-injected') : null }; }"""
# au téléphone, un onglet du panneau cache la carte : créée, elle n'a pas de taille
RP_PRET = """() => typeof window.__RP !== 'undefined' && typeof mapCreated !== 'undefined' && mapCreated === true
  && ((!!SP.ph && SP.ph.matches && document.body.dataset.activeTab !== 'map') || (__RP.map.getSize().x > 0 && __RP.map.getSize().y > 0))"""
RP_PRET_LU = """() => ({ rp: typeof window.__RP !== 'undefined', creee: typeof mapCreated !== 'undefined' ? mapCreated : null, taille: typeof window.__RP !== 'undefined' ? __RP.map.getSize() : null })"""
THEATRE = "(n) => typeof S !== 'undefined' && !!S && S.theatre === n"
THEATRE_LU = "() => typeof S !== 'undefined' && S ? S.theatre : '(S absent)'"
VUE = """() => { const m = __RP.map, s = m.getSize(); if (!(s.x > 0 && s.y > 0)) return false; const c = m.getCenter(), k = c.lat + '|' + c.lng + '|' + m.getZoom() + '|' + s.x + 'x' + s.y;
  const avant = window.__banc_vue; window.__banc_vue = k; return avant === k; }"""
VUE_LU = "() => { const m = __RP.map, c = m.getCenter(), s = m.getSize(); return { centre: [c.lat, c.lng], zoom: m.getZoom(), taille: [s.x, s.y], derniere_lecture: window.__banc_vue }; }"
MENACES = "() => { const T = __RP.thr; return T.state === 'ok' && T.jobs.size === 0 && T.act.length > 0 && T.grids.size === T.act.length; }"
MENACES_LU = "() => { const T = __RP.thr; return { state: T.state, jobs: T.jobs.size, actives: T.act.length, grilles: T.grids.size }; }"
PROFIL = "() => { const P = __RP.prof; return !!P.data && !P.data.fail && P.data.key === profKey() && !!P.view; }"
PROFIL_LU = "() => { const P = __RP.prof; return { data: !!P.data, fail: P.data ? !!P.data.fail : null, cle_lue: P.data ? P.data.key : null, cle_attendue: profKey(), vue: !!P.view }; }"
IMAGES = "(n) => { window.__banc_img = (window.__banc_img || 0) + 1; return window.__banc_img > n; }"


def _lire(cible, lecture, arg=None):
    try:
        return cible.evaluate(lecture, arg)
    except Exception as e:                       # la page est partie, ou plantée : on le dit au lieu de masquer l'échec
        return '(illisible : %s)' % str(e).split('\n')[0][:120]


def attendre_etat(cible, expr, etat, lecture=None, arg=None, delai=DELAI, polling='raf'):
    """Attend que `expr` (une fonction JavaScript qui rend vrai) le soit dans `cible`. À l'échec : l'état attendu (`etat`) et l'état lu (`lecture`, une fonction JavaScript ; à défaut, la valeur de `expr`)."""
    try:
        cible.wait_for_function(expr, arg=arg, timeout=delai, polling=polling)
    except PWTimeout:
        raise AssertionError('état attendu : %s ; état lu : %s (délai %d ms)' % (etat, _lire(cible, lecture or expr, arg), delai)) from None


def attendre_images(cible, n=2, delai=DELAI):
    """Attend n images de rendu de la page ou du cadre (les ResizeObserver et la mise en page ont passé) ; un cadre caché n'en reçoit pas : l'échec le dit."""
    cible.evaluate('() => { window.__banc_img = 0; }')
    attendre_etat(cible, IMAGES, '%d images de rendu écoulées' % n, lecture='() => window.__banc_img', arg=n, delai=delai)


SHELL_PRET = """() => document.readyState === 'complete' && typeof NAV !== 'undefined' && typeof openModule === 'function' && typeof window.MP_WORK_EXAMPLE === 'function' && !!document.getElementById('card-hq')"""
SHELL_PRET_LU = """() => ({ ready: document.readyState, nav: typeof NAV, openModule: typeof openModule, exemple: typeof window.MP_WORK_EXAMPLE, carte_hq: !!document.getElementById('card-hq') })"""


def attendre_shell(pg, delai=30000):
    """Le shell est chargé (page complète, navigation, exemples de travail, cartes de l'accueil) ; le premier chargement d'un fichier de 17 Mo peut passer 15 s sur une machine chargée."""
    attendre_etat(pg, SHELL_PRET, "le shell chargé (page complète, NAV, openModule, MP_WORK_EXAMPLE, cartes de l'accueil)", lecture=SHELL_PRET_LU, delai=delai)


def exemple(pg, groupe):
    """Pose l'exemple d'un groupe (MP_WORK_EXAMPLE rend vrai quand les clés du groupe sont écrites)."""
    ok = pg.evaluate('(g) => window.MP_WORK_EXAMPLE(g)', groupe)
    assert ok is True, "l'exemple du groupe %s n'a pas été posé (MP_WORK_EXAMPLE a rendu %r)" % (groupe, ok)


def attendre_outil(pg, tid, delai=DELAI):
    """L'outil `tid` est ouvert dans le shell : son cadre est chargé et affiché, sa barre posée (bouton retour injecté). Rend le cadre."""
    attendre_etat(pg, OUTIL, "l'outil %s ouvert (cadre chargé et affiché, barre posée)" % tid, lecture=OUTIL_LU, arg=tid, delai=delai)
    return pg.query_selector('#iframe-' + tid).content_frame()


def attendre_rp(pg, delai=DELAI):
    """Le Route Planner est ouvert et sa carte créée, à une taille non nulle. Rend le cadre."""
    fr = attendre_outil(pg, 'rp', delai)
    attendre_etat(fr, RP_PRET, 'le Route Planner prêt (window.__RP posé, carte créée à une taille non nulle)', lecture=RP_PRET_LU, delai=delai)
    attendre_images(fr, 2, delai)
    return fr


def attendre_theatre(fr, nom, delai=DELAI, polling='raf'):
    """S.theatre vaut `nom` ; polling=100 pour un outil caché par le shell (un cadre caché ne reçoit pas d'images de rendu)."""
    attendre_etat(fr, THEATRE, "S.theatre === '%s'" % nom, lecture=THEATRE_LU, arg=nom, delai=delai, polling=polling)


def attendre_vue_stable(fr, delai=DELAI):
    """La vue de la carte du RP est stable : deux lectures égales (centre, zoom, taille) à 100 ms d'écart."""
    fr.evaluate('() => { window.__banc_vue = null; }')
    attendre_etat(fr, VUE, 'la vue de la carte stable (deux lectures égales du centre et du zoom à 100 ms)', lecture=VUE_LU, delai=delai, polling=100)


def attendre_menaces(fr, delai=30000):
    attendre_etat(fr, MENACES, 'les menaces prêtes (état ok, aucun calcul en cours, une grille par menace active)', lecture=MENACES_LU, delai=delai)


ROUTE_MENACES = "() => { const T = __RP.thr; return !!T.spans && T.spans.pk === JSON.stringify(S.points.map(p => [p.lat, p.lon, p.alt, p.altRef])) && T.routeSig === thrRouteSig(); }"
ROUTE_MENACES_LU = "() => { const T = __RP.thr; return { spans: T.spans && T.spans.pk, points: JSON.stringify(S.points.map(p => [p.lat, p.lon, p.alt, p.altRef])), signature_lue: T.routeSig === thrRouteSig(), etat: T.state, jobs: T.jobs.size }; }"


def attendre_route_menaces(fr, delai=30000):
    """La route courante est jugée par les menaces : les suites vues (THR.spans) sont celles des points d'aujourd'hui et la signature de la route est à jour ; puis des images de rendu."""
    attendre_etat(fr, ROUTE_MENACES, 'la route jugée par les menaces (suites vues calculées pour les points courants)', lecture=ROUTE_MENACES_LU, delai=delai)
    attendre_images(fr, 2, delai)


def attendre_profil(fr, delai=60000):
    attendre_etat(fr, PROFIL, 'le profil prêt (données de la clé courante, vue posée)', lecture=PROFIL_LU, delai=delai)


# --- attentes courtes : une expression JavaScript (pas une fonction), `arg` y est lu comme `arg` ---
def attendre(cible, expr, etat=None, lu=None, arg=None, delai=DELAI, polling='raf'):
    """Attend que l'expression JavaScript `expr` soit vraie dans `cible` ; `etat` la dit en clair (par défaut `expr`), `lu` est une expression JavaScript qui décrit ce que l'application montre à l'échec (par défaut la valeur de `expr`)."""
    attendre_etat(cible, '(arg) => (%s)' % expr, etat or expr, lecture='(arg) => (%s)' % (lu or expr), arg=arg, delai=delai, polling=polling)


# --- l'état de mise en page du Route Planner : ce que l'application pose elle-même (SP) ---
# au téléphone, un onglet du panneau cache la carte : sa vue reste de côté, c'est son repos
# la carte en grand (cadre d'export, dessin) : jusqu'à 1 100 px, la classe rp-mapfull suit SP.full ; la dernière vue vue (SP.view) est rafraîchie à chaque moveend tant que la carte a une taille
MISE_EN_PAGE = """!SP.mq.matches || (!!SP.ph && SP.ph.matches && document.body.dataset.activeTab !== 'map') || (document.body.classList.contains('rp-mapfull') === !!(SP.full.exp || SP.full.dr) && !SP.away && SP.hold === null
  && (!SP.view || (SP.view.z === __RP.map.getZoom() && __RP.map.project(SP.view.c, SP.view.z).distanceTo(__RP.map.project(__RP.map.getCenter(), SP.view.z)) < 2)))"""        # à moins de 2 px : le centre se relit au pixel près quand la carte est redimensionnée
MISE_EN_PAGE_LU = """({ mq: SP.mq.matches, mapfull: document.body.classList.contains('rp-mapfull'), full: SP.full, away: SP.away, hold: SP.hold && { z: SP.hold.z }, view: SP.view && { z: SP.view.z, lat: SP.view.c.lat },
  carte: { z: __RP.map.getZoom(), lat: __RP.map.getCenter().lat } })"""


CARTE_CACHEE = "() => !!SP.ph && SP.ph.matches && document.body.dataset.activeTab !== 'map'"


def attendre_mise_en_page(fr, delai=DELAI):
    """Le Route Planner a fini de se mettre en page après un geste : des images de rendu sont passées, SP est au repos (pas d'absence en cours, la classe de la carte en grand suit SP.full, la dernière vue vue est celle de la carte) et la vue est stable."""
    attendre_images(fr, 3, delai)
    attendre(fr, MISE_EN_PAGE, "la mise en page du Route Planner au repos (SP : carte en grand, absence, dernière vue vue)", lu=MISE_EN_PAGE_LU, delai=delai)
    if not fr.evaluate(CARTE_CACHEE):       # au téléphone, un onglet du panneau : la carte n'a pas de taille, pas de vue à attendre
        attendre_vue_stable(fr, delai)


def viser(fr, lat, lon, zoom, delai=DELAI):
    """Pose la vue sans animation et attend qu'elle soit celle de la carte, retenue et stable."""
    fr.evaluate('([la, lo, z]) => __RP.map.setView([la, lo], z, { animate: false })', [lat, lon, zoom])
    attendre(fr, '__RP.map.getZoom() === arg[2] && __RP.map.project({ lat: arg[0], lng: arg[1] }, arg[2]).distanceTo(__RP.map.project(__RP.map.getCenter(), arg[2])) < 2', 'la vue posée : centre et zoom (à moins de 2 px)',
             lu='({ z: __RP.map.getZoom(), lat: __RP.map.getCenter().lat, lng: __RP.map.getCenter().lng })', arg=[lat, lon, zoom], delai=delai)
    attendre_mise_en_page(fr, delai)


def poser_mode(fr, mode, delai=DELAI):
    """Change le mode de toucher du Route Planner (lire, dessin, règle...) et attend l'état : le mode posé, la carte remise en page."""
    fr.evaluate('(m) => setTapMode(m)', mode)
    attendre(fr, 'tapMode === arg', "le mode de toucher '%s'" % mode, lu='tapMode', arg=mode, delai=delai)
    attendre_mise_en_page(fr, delai)


def cadre_export(fr, ouvert, delai=DELAI):
    """Ouvre ou ferme le cadre d'export et attend l'état : EXP.on posé, la carte remise en page."""
    fr.evaluate('expOpen()' if ouvert else 'expClose()')
    attendre(fr, 'EXP.on === arg', "le cadre d'export %s (EXP.on === %s)" % ('ouvert' if ouvert else 'fermé', 'true' if ouvert else 'false'), lu='EXP.on', arg=ouvert, delai=delai)
    attendre_mise_en_page(fr, delai)


def quitter_rp(pg, autre, delai=DELAI):
    """Le shell montre un autre outil : celui-ci est ouvert (chargé, affiché, barre posée) et le Route Planner est caché. Rend le cadre de l'autre outil."""
    pg.evaluate('(o) => openModule(o)', autre)
    fr2 = attendre_outil(pg, autre, delai)
    attendre(pg, "document.getElementById('iframe-rp').style.display === 'none'", "le cadre du Route Planner caché", delai=delai)
    return fr2


def revenir_rp(pg, fr, delai=DELAI):
    """Le shell réaffiche le Route Planner : son cadre est affiché, ses ResizeObserver ont passé, SP est au repos, la vue est stable."""
    pg.evaluate("openModule('rp')")
    attendre_outil(pg, 'rp', delai)
    attendre_mise_en_page(fr, delai)


def attendre_fenetre(cible, w, h, delai=DELAI):
    """La page (ou le cadre) a la taille de fenêtre demandée et des images de rendu sont passées (après set_viewport_size)."""
    attendre(cible, 'innerWidth === arg[0] && innerHeight === arg[1]', 'la fenêtre à %d × %d' % (w, h), lu='[innerWidth, innerHeight]', arg=[w, h], delai=delai)
    attendre_images(cible, 3, delai)


# --- le Route Planner au repos : le profil et les menaces ont fini de se dessiner ---
# lecture comparée à la précédente (polling 100 ms) : la signature du dernier dessin du profil (PROF.rsig), la hauteur du bandeau, la longueur de son SVG, sa boîte et celle de la carte, la version et l'état des menaces
REPOS = """() => { const P = __RP.prof, T = __RP.thr, s = document.querySelector('#rp-prof .prof-svg'), p = document.getElementById('rp-prof'), r = p ? p.getBoundingClientRect() : null, m = __RP.map.getSize();
  if (DISP.threats && T.state === 'ok' && T.jobs.size > 0) return false;
  const k = JSON.stringify([P.rsig, P.shown, P.h, s ? s.innerHTML.length : -1, r && [r.x, r.y, r.width, r.height], m.x, m.y, T.ver, T.state, T.jobs.size, S.points.length, S.theatre]);
  const avant = window.__banc_repos; window.__banc_repos = k; return avant === k; }"""
REPOS_LU = """() => { const P = __RP.prof, T = __RP.thr; return { rsig_court: String(P.rsig).slice(0, 60), shown: P.shown, h: P.h, menaces: [T.state, T.jobs.size, T.ver], derniere_lecture: String(window.__banc_repos).slice(0, 120) }; }"""


def attendre_repos(fr, delai=DELAI):
    """Le Route Planner est au repos après un geste : des images de rendu sont passées, aucun calcul de menaces n'est en cours, et deux lectures du dernier dessin du profil, des boîtes de la carte et du bandeau, à 100 ms d'écart, sont égales."""
    attendre_images(fr, 2, delai)
    fr.evaluate('() => { window.__banc_repos = null; }')
    attendre_etat(fr, REPOS, 'le Route Planner au repos (dessin du profil, boîtes, menaces : deux lectures égales à 100 ms)', lecture=REPOS_LU, delai=delai, polling=100)


def attendre_profil_repos(fr, zones=False, delai=60000):
    """Le profil est prêt (clé courante, vue posée) et dessiné : le Route Planner est au repos ; zones=True attend en plus qu'au moins une zone de menace soit dessinée."""
    attendre_profil(fr, delai)
    if zones:
        attendre(fr, '__RP.prof.zones.length > 0 && document.querySelectorAll("path.prof-zone").length > 0', 'au moins une zone de menace dessinée dans le profil', lu='[__RP.prof.zones.length, document.querySelectorAll("path.prof-zone").length]', delai=delai)
    attendre_repos(fr, delai)


# --- la barre d'outils « ⋯ » (UIMORE) dans un DOM fabriqué (test_barre_plus) ---
BARRE_PRETE = "() => typeof UIMORE !== 'undefined' && UIMORE.sig !== '' && !!document.querySelector('.tb-more-btn') && document.querySelector('.tb-more-btn').getBoundingClientRect().width > 0"
BARRE_PRETE_LU = "() => ({ uimore: typeof UIMORE, sig: typeof UIMORE !== 'undefined' ? UIMORE.sig : null, bouton: !!document.querySelector('.tb-more-btn') })"
BARRE = """() => { const tb = document.querySelector('.toolbar'); if (!tb) return false; const m = tb.querySelector('.tb-more-btn'), r = m ? m.getBoundingClientRect() : null, p = document.querySelector('.tb-more-panel');
  const k = JSON.stringify([UIMORE.sig, tb.className, tb.scrollWidth, tb.clientWidth, r && [r.x, r.right], !!p, p ? p.getAttribute('data-key') : null, tb.querySelectorAll('[data-mp-off]').length]);
  const avant = window.__banc_barre; window.__banc_barre = k; return avant === k; }"""


def attendre_barre_prete(pg, delai=DELAI):
    """La barre fabriquée a pris sa décision (UIMORE.sig posé, « ⋯ » affiché) et ne bouge plus."""
    attendre_etat(pg, BARRE_PRETE, 'la barre prête (UIMORE.sig posé, « ⋯ » affiché)', lecture=BARRE_PRETE_LU, delai=delai)
    attendre_barre_stable(pg, delai)


def attendre_barre_stable(pg, delai=DELAI):
    """La barre au repos après un geste ou une mutation : des images de rendu sont passées et deux lectures (décision, classes, largeurs, « ⋯ », menu ouvert) à 100 ms d'écart sont égales."""
    attendre_images(pg, 2, delai)
    pg.evaluate('() => { window.__banc_barre = null; }')
    attendre_etat(pg, BARRE, 'la barre au repos (décision, classes, largeurs, « ⋯ », menu : deux lectures égales à 100 ms)',
                  lecture='() => ({ sig: UIMORE.sig, classes: document.querySelector(".toolbar").className, derniere_lecture: String(window.__banc_barre).slice(0, 160) })', delai=delai, polling=100)


SUITE_A_JOUR = "SUITE_KEYS.map(suiteGet).join('|') === (SUITE.sv.last || []).join('|') && document.fonts.status === 'loaded'"
SUITE_A_JOUR_LU = "[SUITE_KEYS.map(suiteGet).join('|') === (SUITE.sv.last || []).join('|'), document.fonts.status]"


def attendre_suite_a_jour(pg, fr=None, delai=DELAI):
    """Le shell a relu le travail que l'outil ouvert vient d'écrire (trame, listes des outils : la relecture, sinon, vient seule, au plus 2 s plus tard, et réécrit la barre de l'outil), les polices sont chargées,
    puis la barre de l'outil `fr` est au repos : plus rien ne doit écrire dans la barre sans geste."""
    pg.evaluate('() => suiteSaveRecalc()')
    attendre(pg, SUITE_A_JOUR, 'le shell a relu les clés du travail (sa dernière relecture est celle du stockage), polices chargées', lu=SUITE_A_JOUR_LU, delai=delai)
    if fr is not None:
        attendre_barre_stable(fr, delai)


# --- la barre de l'accueil du shell (.rail .ctrl) : elle se place (étapes de réduction, ligne de l'indicateur de sauvegarde) après le chargement, les polices et chaque changement de largeur ---
ACCUEIL = """() => { const c = document.querySelector('.rail .ctrl'), l = document.getElementById('mp-sv-hub'); if (!c || !l) return false; const b = e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const k = JSON.stringify([c.className, c.scrollWidth, c.clientWidth, l.hidden, b(l), b(document.querySelector('.rail')), b(document.getElementById('dir-wall')), document.fonts.status]);
  const avant = window.__banc_accueil; window.__banc_accueil = k; return avant === k; }"""
ACCUEIL_LU = "() => ({ classes: document.querySelector('.rail .ctrl') ? document.querySelector('.rail .ctrl').className : null, derniere_lecture: String(window.__banc_accueil).slice(0, 200) })"


def attendre_accueil_stable(pg, delai=DELAI):
    """La barre de l'accueil au repos : des images de rendu sont passées et deux lectures (classes de réduction, largeurs, ligne de l'indicateur, positions de la barre et du mur) à 100 ms d'écart sont égales."""
    attendre_images(pg, 2, delai)
    pg.evaluate('() => { window.__banc_accueil = null; }')
    attendre_etat(pg, ACCUEIL, "la barre de l'accueil au repos (réduction, ligne de l'indicateur, positions : deux lectures égales à 100 ms)", lecture=ACCUEIL_LU, delai=delai, polling=100)


# --- le relief du Route Planner (case Relief, altitude du sol au pointeur) ---
# la couche suit la case et le théâtre : le théâtre voulu est posé (RE.key) et sa description est arrivée (couche posée) ou a échoué (toast une fois annoncé)
RELIEF_POSE = "RE.key === (DISP.relief && reliefTheatre(S.theatre) ? S.theatre : '') && (RE.key === '' || !!RE.layer || RE.toasted.has(RE.key))"
RELIEF_POSE_LU = "[RE.key, DISP.relief, S.theatre, !!RE.layer, [...RE.toasted]]"
RELIEF_CLE = "RE.key === (DISP.relief && reliefTheatre(S.theatre) ? S.theatre : '')"
RELIEF_REPOS = """() => { if (RE.raf !== 0 || RE.dwell !== 0 || RE.pend !== '') return false; const b = document.getElementById('rp-alt'), x = document.getElementById('rp-alt-x');
  const k = JSON.stringify([!!b && !b.hidden, b ? b.textContent : '', !!x && !x.hidden, RE.tiles.size, RE.shown && RE.shown.kind]); const avant = window.__banc_relief; window.__banc_relief = k; return avant === k; }"""


def attendre_relief_cle(fr, delai=DELAI):
    """Ce que le geste produit tout de suite : RE.key suit la case et le théâtre (sans attendre la couche, que relief.json en retard peut retenir)."""
    attendre(fr, RELIEF_CLE, 'RE.key suit la case Relief et le théâtre', lu=RELIEF_POSE_LU, delai=delai)
    attendre_images(fr, 2, delai)


def attendre_relief_pose(fr, delai=DELAI):
    """La couche de relief suit l'état voulu (case, théâtre) : posée, absente, ou en échec annoncé ; puis des images de rendu."""
    attendre(fr, RELIEF_POSE, 'la couche de relief posée comme la case et le théâtre le veulent (RE)', lu=RELIEF_POSE_LU, delai=delai)
    attendre_images(fr, 2, delai)


def attendre_relief_repos(fr, delai=DELAI):
    """Le relief au repos après un mouvement du pointeur ou un toucher : l'image de lecture est passée, aucune attente de tuile (RE.dwell), aucune lecture en cours (RE.pend), le cartouche ne change plus."""
    attendre_images(fr, 2, delai)
    fr.evaluate('() => { window.__banc_relief = null; }')
    attendre_etat(fr, RELIEF_REPOS, 'le relief au repos (RE.raf, RE.dwell, RE.pend nuls, cartouche stable sur deux lectures à 100 ms)',
                  lecture="() => ({ raf: RE.raf, dwell: RE.dwell, pend: RE.pend, derniere_lecture: window.__banc_relief })", delai=delai, polling=100)


# --- la navigation du shell (historique, niveaux, mur) ---
NAV_REPOS = """() => { const k = JSON.stringify([history.state, location.hash, activeModule, navLevel(), navigation.currentEntry.index, navigation.entries().length, document.getElementById('landing').style.display]);
  const avant = window.__banc_nav; window.__banc_nav = k; return avant === k; }"""


def attendre_navigation_stable(pg, delai=DELAI):
    """La navigation du shell est au repos : des images de rendu sont passées et deux lectures (état d'historique, adresse, outil, niveau, entrée courante et leur nombre, mur) à 100 ms d'écart sont égales."""
    attendre_images(pg, 2, delai)
    pg.evaluate('() => { window.__banc_nav = null; }')
    attendre_etat(pg, NAV_REPOS, "la navigation au repos (historique, adresse, outil, niveau : deux lectures égales à 100 ms)",
                  lecture="() => ({ state: history.state, hash: location.hash, outil: activeModule, niveau: navLevel(), entree: navigation.currentEntry.index, nombre: navigation.entries().length })", delai=delai, polling=100)


ELEMENT_REPOS = """(sel) => { const e = document.querySelector(sel); if (!e) return false; const r = e.getBoundingClientRect();
  const k = JSON.stringify([Math.round(r.left * 10), Math.round(r.top * 10), Math.round(r.width * 10), Math.round(r.height * 10)]);
  const avant = window.__banc_elt; window.__banc_elt = k; return avant === k; }"""


def attendre_element_stable(cible, sel, delai=DELAI):
    """L'élément `sel` ne bouge plus à l'écran : des images de rendu sont passées et deux lectures de son rectangle à 100 ms d'écart sont égales (une carte qui se soulève sous le pointeur, une transition finie)."""
    attendre_images(cible, 2, delai)
    cible.evaluate('() => { window.__banc_elt = null; }')
    attendre_etat(cible, ELEMENT_REPOS, "l'élément %s au repos (deux lectures égales de son rectangle à 100 ms)" % sel,
                  lecture="(sel) => { const e = document.querySelector(sel); const r = e && e.getBoundingClientRect(); return r && [r.left, r.top, r.width, r.height]; }", arg=sel, delai=delai, polling=100)


def attendre_python(page, condition, etat, delai=DELAI):
    """Attend qu'une condition côté Python soit vraie en laissant la page traiter ses évènements (dialogues, fermeture) ; chaque tour est un aller-retour vers la page, jamais une durée fixe."""
    import time
    fin = time.monotonic() + delai / 1000.0
    while True:
        if condition():
            return
        if time.monotonic() > fin:
            raise AssertionError('état attendu : %s ; état lu : la condition est restée fausse (délai %d ms)' % (etat, delai))
        page.evaluate('() => new Promise(r => setTimeout(r, 25))')       # un tour de la boucle d'évènements de la page : les dialogues et la fermeture sont traités


def attendre_lecture_stable(cible, lecture, etat, delai=DELAI):
    """Deux lectures égales à 100 ms d'écart : `lecture` est une fonction JavaScript (chaîne « () => … ») dont le résultat est comparé, sérialisé, à la lecture précédente."""
    cible.evaluate('() => { window.__banc_lect = null; }')
    attendre_etat(cible, "() => { const k = JSON.stringify((%s)()); const avant = window.__banc_lect; window.__banc_lect = k; return avant === k; }" % lecture,
                  etat + ' (deux lectures égales à 100 ms)', lecture=lecture, delai=delai, polling=100)


def attendre_toast_parti(*cibles, delai=20000):
    """Plus aucun toast affiché dans la page ou le cadre ; le toast à bouton (« Restaurer ») dure 12 s par construction de l'application (showToast), d'où le délai."""
    for c in cibles:
        attendre(c, "!document.querySelector('.toast.show')", 'aucun toast affiché', lu="[...document.querySelectorAll('.toast')].map(e => e.className)", delai=delai)


def attendre_ecoute_storage(pg, fr, delai=3000):
    """Le cadre `fr` reçoit-il les évènements storage ? Une clé d'essai est écrite par la page du shell, puis retirée ; rend vrai si le cadre l'a entendue dans le délai.
    Mesuré au banc (chromium sans interface, contexte en mémoire) : une ouverture du Route Planner sur douze environ donne un cadre qui ne reçoit aucun évènement storage, ni du shell
    ni d'un autre outil, de bout en bout ; les tests qui attendent qu'un autre outil fasse suivre le théâtre ou la route à ce cadre ne peuvent alors pas tenir."""
    fr.evaluate("() => { window.__banc_storage = 0; window.addEventListener('storage', () => { window.__banc_storage++; }); }")
    pg.evaluate("localStorage.setItem('banc_ecoute', '1')")
    try:
        attendre(fr, 'window.__banc_storage > 0', 'le cadre a reçu un évènement storage', delai=delai, polling=100)
        entendu = True
    except AssertionError:
        entendu = False
    pg.evaluate("localStorage.removeItem('banc_ecoute')")
    return entendu


def attendre_lu(page, lire, accepte, etat, delai=DELAI):
    """Attend que ce que `lire()` rend (une lecture de l'application, côté Python) soit accepté par `accepte(valeur)` ; une lecture qui lève (page en cours de changement) ou un `accepte` qui lève (valeur pas encore posée) comptent comme « pas encore ».
    À l'échec : l'état attendu (`etat`) et la dernière valeur lue. Les tours de la page se font entre deux lectures (dialogues et fermeture traités), jamais une durée fixe."""
    import time
    fin = time.monotonic() + delai / 1000.0
    lu = '(rien lu)'
    while True:
        try:
            lu = lire()
            if accepte(lu):
                return lu
        except Exception as e:
            if isinstance(e, KeyboardInterrupt):
                raise
            lu = lu if lu != '(rien lu)' else '(illisible : %s)' % str(e).split('\n')[0][:120]
        if time.monotonic() > fin:
            raise AssertionError('état attendu : %s ; état lu : %r (délai %d ms)' % (etat, lu, delai))
        page.evaluate('() => new Promise(r => setTimeout(r, 25))')


def attendre_menu(cible, sel, ouvert=True, delai=DELAI):
    """Le menu `sel` (`.tb-more-panel` pour « ⋯ », `.tbm-panel` pour une liste) est ouvert, rempli de lignes et au repos (deux lectures égales de son rectangle à 100 ms), ou fermé (`ouvert=False`)."""
    if ouvert:
        attendre(cible, "!!document.querySelector(arg) && document.querySelectorAll(arg + ' .tbm-opt').length > 0", 'le menu %s ouvert et rempli' % sel, lu="[!!document.querySelector(arg), document.querySelectorAll(arg + ' .tbm-opt').length]", arg=sel, delai=delai)
        attendre_element_stable(cible, sel, delai)
    else:
        attendre(cible, '!document.querySelector(arg)', 'le menu %s fermé' % sel, lu='!!document.querySelector(arg)', arg=sel, delai=delai)


def attendre_onglet(fr, onglet, delai=DELAI):
    """L'onglet `onglet` de la barre du bas est le courant (aria-selected) et deux images de rendu sont passées (sections montrées ou cachées)."""
    attendre(fr, "(() => { const b = document.querySelector('.ui-tabbar > [data-tab=\"' + arg + '\"]'); return !!b && b.getAttribute('aria-selected') === 'true'; })()", "l'onglet %s courant" % onglet,
             lu="[...document.querySelectorAll('.ui-tabbar > [role=tab]')].map(b => b.dataset.tab + ':' + b.getAttribute('aria-selected'))", arg=onglet, delai=delai)
    attendre_images(fr, 2, delai)


def attendre_details_ouverts(fr, delai=DELAI):
    """Toutes les sections `details` de la page sont ouvertes et deux images de rendu sont passées."""
    attendre(fr, "[...document.querySelectorAll('details')].every(d => d.open)", 'toutes les sections details ouvertes', lu="[...document.querySelectorAll('details')].filter(d => !d.open).length", delai=delai)
    attendre_images(fr, 2, delai)


STYLE_POSE = "() => document.fonts.status === 'loaded' && document.getAnimations().filter(a => a.playState === 'running').length === 0"
STYLE_POSE_LU = "() => ({ polices: document.fonts.status, animations: document.getAnimations().filter(a => a.playState === 'running').map(a => (a.transitionProperty || a.animationName || a.constructor.name)) })"


def attendre_style_pose(cible, delai=DELAI):
    """Les styles calculés de la page ou du cadre sont posés : polices chargées, aucune transition ni animation en cours (document.getAnimations()), puis deux images de rendu."""
    attendre_etat(cible, STYLE_POSE, 'les polices chargées, aucune transition ni animation en cours', lecture=STYLE_POSE_LU, delai=delai)
    attendre_images(cible, 2, delai)


def attendre_theme(cible, theme, delai=DELAI):
    """Le thème `theme` est posé sur la page ou le cadre (body[data-theme]) et ses styles aussi : polices chargées, aucune transition en cours, deux images de rendu."""
    attendre(cible, "document.body.getAttribute('data-theme') === arg", 'le thème %s posé' % theme, lu="document.body.getAttribute('data-theme')", arg=theme, delai=delai)
    attendre_style_pose(cible, delai)


# --- HQ : la mission, les paquets, l'écriture du .miz (états de la page : _mizLoading, _PK_LIST, _PK_BUSY, _PK_REPORT, le bouton « Appliquer », la question du nom du fichier) ---
def attendre_miz(hq, delai=30000):
    """La mission (.miz) est lue par HQ : l'instantané et le contexte sont posés, plus aucun chargement ni application en cours."""
    attendre(hq, '!!HQ_SNAPSHOT && !!_HQ_MIZ_CONTEXT && !_mizLoading && !_PK_BUSY', 'la mission chargée dans HQ (instantané et contexte posés, plus de chargement)', lu='[!!HQ_SNAPSHOT, !!_HQ_MIZ_CONTEXT, _mizLoading, _PK_BUSY]', delai=delai)


def attendre_paquet(hq, delai=30000):
    """Le paquet est lu et listé : un paquet dans la liste, plus de lecture en cours, le bouton « Appliquer » actif."""
    attendre(hq, "_PK_LIST.length >= 1 && !_PK_BUSY && !document.getElementById('pk-apply-btn').disabled", 'le paquet lu et listé, « Appliquer » actif', lu="[_PK_LIST.length, _PK_BUSY, document.getElementById('pk-apply-btn').disabled]", delai=delai)


def attendre_creation(hq, delai=DELAI):
    """La case « créer le vol » du paquet est cochée, la liste redessinée."""
    attendre(hq, "!_PK_BUSY && !!document.querySelector('[data-pkc=create]') && document.querySelector('[data-pkc=create]').checked", 'le vol créé coché', lu="[_PK_BUSY, !!document.querySelector('[data-pkc=create]') && document.querySelector('[data-pkc=create]').checked]", delai=delai)


def attendre_application(hq, delai=60000):
    """Le paquet est appliqué : plus d'occupation, le compte rendu posé."""
    attendre(hq, '!_PK_BUSY && !!_PK_REPORT', 'le paquet appliqué (plus occupé, compte rendu posé)', lu='[_PK_BUSY, !!_PK_REPORT]', delai=delai)


def attendre_nom_fichier(hq, delai=DELAI):
    """La question du nom du fichier est ouverte et son bouton actif."""
    attendre(hq, "(() => { const g = document.getElementById('fn-go'); return !!g && !g.disabled && g.offsetParent !== null; })()", 'la question du nom du fichier ouverte, son bouton actif',
             lu="(() => { const g = document.getElementById('fn-go'); return g ? [g.disabled, g.offsetParent !== null] : null; })()", delai=delai)


# --- le toast de l'application (showToast) : un compteur posé par le test, sans rien changer à ce que l'application fait ---
def compter_toasts(cible):
    """Pose un compteur des appels de showToast dans la page ou le cadre (une seule fois) et le remet à zéro ; `attendre_toast` attend qu'un toast soit venu depuis."""
    cible.evaluate("() => { window.__banc_toasts = 0; if (!window.__banc_hook) { window.__banc_hook = true; const o = showToast; showToast = function () { window.__banc_toasts++; return o.apply(this, arguments); }; } }")


def attendre_toast(cible, delai=DELAI):
    """Un toast a été annoncé depuis `compter_toasts`."""
    attendre(cible, 'window.__banc_toasts > 0', 'un toast annoncé', lu='window.__banc_toasts', delai=delai)


def attendre_lu_stable(page, lire, etat, delai=DELAI):
    """Attend que deux lectures successives de `lire()` (côté Python, une valeur comparable) soient égales ; un tour de la page (25 ms) sépare deux lectures. À l'échec : l'état attendu et la dernière valeur lue."""
    precedent = []

    def egal(v):
        ok = bool(precedent) and precedent[-1] == v
        precedent.append(v)
        del precedent[:-1]
        return ok
    return attendre_lu(page, lire, egal, etat, delai)
