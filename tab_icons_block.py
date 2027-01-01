"""Les icônes au trait de la barre du bas (BG, DG, RP) et des planches du Field Manual : un seul jeu de quatorze tracés (24 x 24, `currentColor`),
posé dans chaque `.tab-ico` au build, sans script. Pas de dépendance : le module ne lit que des chaînes."""
import re

# les tracés (viewBox 24 x 24, trait 1,75, bouts et angles arrondis), identiques à ceux de la barre du haut (UIFA_SVG)
ICONS = {
    'doc': '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 11h6M9 15h6M9 19h3"/>',
    'carte': '<path d="M3 6.5l6-2.5 6 2.5 6-2.5v13.5l-6 2.5-6-2.5-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
    'cible': '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="1.5"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
    'radio': '<path d="M12 11v10"/><circle cx="12" cy="9" r="1.5"/><path d="M8.6 5.6a4.8 4.8 0 0 0 0 6.8M15.4 5.6a4.8 4.8 0 0 1 0 6.8M5.6 2.6a9 9 0 0 0 0 12.8M18.4 2.6a9 9 0 0 1 0 12.8"/>',
    'photo': '<rect x="3" y="5" width="18" height="14" rx="1"/><circle cx="8.5" cy="10" r="1.5"/><path d="M21 15l-5-5-9 9"/>',
    'trombone': '<path d="M20 11.5l-8.2 8.2a5 5 0 0 1-7.1-7.1l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4l7.8-7.8"/>',
    'avion': '<path d="M12 3c.9 0 1.4.8 1.4 2v4.6L21 14v1.8l-7.6-2.4v4.4l2.2 1.7V21L12 20l-3.6 1v-1.5l2.2-1.7v-4.4L3 15.8V14l7.6-4.4V5c0-1.2.5-2 1.4-2z"/>',
    'compas': '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2.2 4.8-4.8 2.2 2.2-4.8z"/>',
    'nuage': '<path d="M7 18.5h10.5a3.8 3.8 0 0 0 .3-7.6A6 6 0 0 0 6.2 10 4.3 4.3 0 0 0 7 18.5z"/>',
    'reglages': '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    'oeil': '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    'route': '<circle cx="5" cy="18" r="2"/><circle cx="11" cy="7" r="2"/><circle cx="19" cy="14" r="2"/><path d="M6 16.2l4-7.4M12.7 8.2l4.8 4.4"/>',
    'losange': '<path d="M12 3l7 9-7 9-7-9z"/><circle cx="12" cy="12" r="1.2"/>',
    'calques': '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 12.5l9 5 9-5M3 16.5l9 5 9-5"/>'
}

# l'onglet (data-tab) -> le tracé, par outil
MAP = {
    'bg': {'header': 'doc', 's-situation': 'carte', 'sitac': 'carte', 's-mission': 'cible', 'mission': 'cible', 's-coord': 'radio', 'radio': 'radio',
           's-photos': 'photo', 'annexes': 'trombone', 'meta': 'reglages', 'preview': 'oeil'},
    'dg': {'mission': 'doc', 'group': 'avion', 'nav': 'compas', 'radio': 'radio', 'weather': 'nuage', 'meta': 'reglages', 'preview': 'oeil'},
    'rp': {'map': 'carte', 'route': 'route', 'refs': 'losange', 'layers': 'calques', 'nav': 'compas'},
}

_ATTRS = 'fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"'


def tab_icon(nom):
    """Le SVG d'une icône, 20 px, dans la page."""
    return '<svg viewBox="0 0 24 24" width="20" height="20" ' + _ATTRS + ' aria-hidden="true">' + ICONS[nom] + '</svg>'


def tab_icon_group(nom, cx, y, taille):
    """Le même tracé pour une planche du Field Manual : un groupe SVG centré en cx, de haut y, de côté `taille`, trait `currentColor` mis à l'échelle."""
    return ('<g transform="translate(%s %s) scale(%s)" %s>%s</g>' % (_n(cx - taille / 2), _n(y), _n(taille / 24), _ATTRS, ICONS[nom]))


def _n(v):
    s = ('%.3f' % v).rstrip('0').rstrip('.')
    return s or '0'


_BTN = re.compile(r'(<button\b[^>]*\bdata-tab="([\w-]+)"[^>]*>)<span class="tab-ico">[^<]*</span>')


def add_tab_bar_icons(html, outil):
    """Remplace le signe de chaque `.tab-ico` de la barre du bas par son tracé ; le build s'arrête si un onglet n'a pas de tracé, ou si la barre n'en a aucun."""
    table = MAP[outil]
    vus = []

    def un(m):
        if m.group(2) not in table:
            raise SystemExit('[ERREUR] l\'onglet « %s » n\'a pas d\'icône — build arrêté' % m.group(2))
        vus.append(m.group(2))
        return m.group(1) + '<span class="tab-ico">' + tab_icon(table[m.group(2)]) + '</span>'
    out = _BTN.sub(un, html)
    if not vus:
        raise SystemExit('[ERREUR] aucun pictogramme de la barre du bas à remplacer — build arrêté')
    return out
