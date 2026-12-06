"""Le CHANGELOG des tests : un seul endroit pour trouver la section courante.
La section courante est celle du premier titre `## ` qui suit le bloc `### Version numbers` : `## Unreleased` entre deux releases,
`## MP-V<x.y.z> — AAAA-MM-JJ` au commit d'une release. Un test qui cherche les lignes d'un lot dans le CHANGELOG passe par là, et ne dépend plus du titre."""


def section_courante(log):
    """Le texte de la section courante du CHANGELOG `log` : de la ligne qui suit son titre `## ` jusqu'au titre `## ` suivant exclu (sans le saut de ligne qui le précède)."""
    apres = log.split('\n### Version numbers\n', 1)[1]
    titre = apres.index('\n## ') + 1                                                    # le premier titre `## ` après le bloc
    corps = apres[titre:].split('\n', 1)[1]                                             # sans la ligne du titre
    return corps.split('\n## ', 1)[0]


def section_contenant(log, texte):
    """Le texte de la section `## ` du CHANGELOG `log` dont le corps contient `texte` (Unreleased comme release, parmi celles qui suivent le bloc `### Version numbers`) : de la ligne qui suit son titre jusqu'au titre `## ` suivant exclu.
    Même découpage que section_courante. Lève une AssertionError claire si aucune section, ou plus d'une, ne contient `texte`."""
    apres = log.split('\n### Version numbers\n', 1)[1]
    sections = apres.split('\n## ')[1:]                                                 # chaque morceau commence par son titre
    corps = [s.split('\n', 1)[1] if '\n' in s else '' for s in sections]               # sans la ligne du titre
    trouvees = [c for c in corps if texte in c]
    assert len(trouvees) == 1, 'le repère %r est dans %d sections du CHANGELOG (une seule attendue)' % (texte, len(trouvees))
    return trouvees[0]
