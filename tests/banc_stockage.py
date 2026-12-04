"""Le rechargement du shell dans le banc, à l'abri de la perte de localStorage (un seul endroit pour tous les fichiers de test).
Le contexte du banc est en mémoire : Chromium (sans tête) y perd parfois tout ou partie de localStorage à un rechargement (10 à 14 % des rechargements, quelle que soit l'attente, contexte persistant compris) ;
un vrai navigateur garde le stockage. Ce module n'a pas de `test_` dans son nom : pytest ne le collecte pas."""
import os
import warnings

# la perte : une clé de l'instantané pris avant le rechargement manque après (l'application n'en efface aucune au rechargement, sauf celles dont le test attend le retrait : `gone`)
LS_DUMP = "() => JSON.stringify(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))"
LS_PUT = "(d) => { JSON.parse(d).forEach(kv => localStorage.setItem(kv[0], kv[1])); }"
LS_LOST = "([d, gone]) => JSON.parse(d).some(kv => gone.indexOf(kv[0]) < 0 && localStorage.getItem(kv[0]) === null)"
RELOAD_RETRIES = 5


def reopen(pg, attente, gone=(), outil='-'):
    """Recharge le shell ; il rouvre l'outil par l'adresse. `attente(pg)`, donnée par l'appelant, rend quand la page rechargée est assez posée pour qu'on y relise le stockage.
    Dès qu'une clé de l'instantané manque (hors `gone`, les clés que l'application doit retirer), l'instantané entier est remis et le shell rechargé, jusqu'à 5 fois ;
    la sixième perte de suite fait échouer le test. Chaque perte rattrapée est un avertissement ;
    MP_ZR_LOSSLOG=<fichier> : une ligne « série <n> <outil> » y est ajoutée quand un rechargement a eu des pertes (n = les pertes de suite ; <outil> est `outil`, le nom que l'appelant donne à l'outil rouvert)."""
    snap = pg.evaluate(LS_DUMP)
    for essai in range(RELOAD_RETRIES + 1):
        pg.reload(wait_until='commit')
        attente(pg)
        if not pg.evaluate(LS_LOST, [snap, list(gone)]):
            break
        assert essai < RELOAD_RETRIES, 'bench: localStorage lost on %d reloads in a row (a key of the snapshot is still missing after %d restores)' % (RELOAD_RETRIES + 1, RELOAD_RETRIES)
        pg.evaluate(LS_PUT, snap)
        warnings.warn('bench: localStorage lost across a reload, restored (%d in a row)' % (essai + 1))
    if essai:
        log = os.environ.get('MP_ZR_LOSSLOG')
        if log:
            with open(log, 'a') as f:
                f.write('serie %d %s\n' % (essai, outil))
