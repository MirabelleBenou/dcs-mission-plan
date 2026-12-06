"""Le CHANGELOG des tests : un seul endroit pour trouver la section courante.
La section courante est celle du premier titre `## ` qui suit le bloc `### Version numbers` : `## Unreleased` entre deux releases,
`## MP-V<x.y.z> — AAAA-MM-JJ` au commit d'une release. Un test qui cherche les lignes d'un lot dans le CHANGELOG passe par là, et ne dépend plus du titre."""


def section_courante(log):
    """Le texte de la section courante du CHANGELOG `log` : de la ligne qui suit son titre `## ` jusqu'au titre `## ` suivant exclu (sans le saut de ligne qui le précède)."""
    apres = log.split('\n### Version numbers\n', 1)[1]
    titre = apres.index('\n## ') + 1                                                    # le premier titre `## ` après le bloc
    corps = apres[titre:].split('\n', 1)[1]                                             # sans la ligne du titre
    return corps.split('\n## ', 1)[0]
