"""Le rechargement du shell dans le banc, à l'abri des défauts de localStorage (un seul endroit pour tous les fichiers de test).
Le contexte du banc est en mémoire : au rechargement, Chromium (sans tête) rend parfois un état plus ancien du stockage, avec des clés qui manquent et d'autres à leur valeur d'avant (ou revenues après leur retrait) ;
un vrai navigateur garde le stockage. `reopen` remet l'état exact d'avant le rechargement : l'appelant attend donc la fin des écritures différées avant de recharger, car ce que l'application écrirait en se fermant serait remplacé.
Ce module n'a pas de `test_` dans son nom : pytest ne le collecte pas."""
import os
import warnings

# la perte : une clé de l'instantané pris avant le rechargement manque après (l'application n'en efface aucune au rechargement, sauf celles dont le test attend le retrait : `gone`)
LS_DUMP = "() => JSON.stringify(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))"
LS_LOST = "([d, gone]) => JSON.parse(d).filter(kv => gone.indexOf(kv[0]) < 0 && localStorage.getItem(kv[0]) === null).map(kv => kv[0])"
# joué avant les scripts du shell, dans la fenêtre du haut seule : le stockage redevient l'instantané (%s), et les clés touchées sont comptées
LS_AVANT = """if (window === window.top) { const voulu = new Map(%s); let n = 0;
  Object.keys(localStorage).forEach(k => { if (!voulu.has(k)) { localStorage.removeItem(k); n++; } });
  voulu.forEach((v, k) => { if (localStorage.getItem(k) !== v) { localStorage.setItem(k, v); n++; } });
  window.__banc_remises = n; }"""


def reopen(pg, attente, gone=(), outil='-'):
    """Recharge le shell, une seule fois ; il rouvre l'outil par l'adresse. `attente(pg)`, donnée par l'appelant, rend quand la page rechargée est assez posée pour qu'on y relise le stockage.
    Avant que le shell démarre, un script posé pour ce seul rechargement remet le stockage à l'identique de l'instantané pris avant ; après l'attente, aucune clé de l'instantané ne doit manquer (hors `gone`,
    les clés que l'application doit retirer). Des clés touchées font un avertissement ;
    MP_ZR_LOSSLOG=<fichier> : une ligne « serie 1 <outil> » y est alors ajoutée (<outil> est `outil`, le nom que l'appelant donne à l'outil rouvert)."""
    snap = pg.evaluate(LS_DUMP)
    cdp = pg.context.new_cdp_session(pg)
    try:
        cdp.send('Page.enable')
        cdp.send('Page.addScriptToEvaluateOnNewDocument', {'source': LS_AVANT % snap})
        pg.reload(wait_until='commit')
        attente(pg)
    finally:
        cdp.detach()       # le script part avec la session : aucun rechargement suivant ne le revoit
    remises = pg.evaluate('() => window.__banc_remises')
    assert remises is not None, 'bench: the restore script did not run on this reload'
    manquantes = pg.evaluate(LS_LOST, [snap, list(gone)])
    assert not manquantes, 'bench: localStorage keys still missing after the reload: %s' % ', '.join(manquantes)
    if remises:
        warnings.warn('bench: localStorage changed across a reload, %d keys restored' % remises)
        log = os.environ.get('MP_ZR_LOSSLOG')
        if log:
            with open(log, 'a') as f:
                f.write('serie 1 %s\n' % outil)
