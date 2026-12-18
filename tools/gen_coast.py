#!/usr/bin/env python3
"""Génère data/coast.json : le trait de côte embarqué par le Route Planner (grille seule, hors ligne).

Usage : python3 tools/gen_coast.py <ne_10m_coastline.geojson> <eau.geojson.gz> [sortie]

  ne_10m_coastline.geojson  la côte de Natural Earth 1:10m (domaine public)
  eau.geojson.gz            l'édition de couches de DCS de dcs-airfield-charts qui porte la mer de Syria (l'unique entité type "mer")
  sortie                    défaut : data/coast.json, à côté de ce dossier

Sortie : {"provenance": {théâtre: texte}, "lines": {théâtre: [[[lat, lon], ...], ...]}}, lat/lon à trois décimales,
simplifiées à 0,005° (Douglas-Peucker en degrés), morceaux de moins de trois points écartés.
Syria : le contour de la mer de DCS sans ses segments qui longent son cadre (à moins de 0,01° de son rectangle englobant :
c'est le bord du terrain du jeu, pas une côte). Les autres théâtres : la côte de Natural Earth découpée à un rectangle.
shapely n'est requis que par cet outil ; le build ne le lance pas."""
import gzip, hashlib, json, os, sys
from shapely.geometry import box, shape, LineString

TOL = 0.005          # simplification, en degrés
EDGE = 0.01          # un segment à moins de EDGE du cadre de la mer de Syria longe le bord du terrain
MIN_PTS = 3
LIMIT = 220000
NE_TEXT = 'Natural Earth 1:10m coastline, domaine public, v5.2.0-pre (nvkelso/natural-earth-vector ca96624)'
SYRIA_EDITION = 'syria-20261218'
# (sud, ouest, nord, est)
RECTS = {
    'Caucasus': (40, 36, 46.5, 46.5), 'GermanyCW': (47.5, 4.5, 56.5, 17.7), 'PersianGulf': (22.5, 50.5, 30.5, 60.5),
    'Normandy': (48, -3.5, 51.8, 3.5), 'TheChannel': (49.5, -0.5, 51.8, 3.5), 'MarianaIslands': (12.5, 143, 21, 147.5),
    'Kola': (64, 14, 71.5, 42), 'SinaiMap': (27, 29, 32.5, 36.5), 'Iraq': (28.5, 38, 38, 49), 'Falklands': (-56, -68, -48, -54),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def finish(coords):
    """Simplifie (degrés), arrondit à trois décimales, retire les doublons consécutifs ; [lat, lon] ; None si moins de trois points."""
    if len(coords) < 2:
        return None
    ls = LineString(coords).simplify(TOL, preserve_topology=False)
    out = []
    for x, y in ls.coords:
        p = [round(y, 3), round(x, 3)]
        if not out or out[-1] != p:
            out.append(p)
    return out if len(out) >= MIN_PTS else None


def lines_of(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == 'LineString':
        return [list(geom.coords)]
    if geom.geom_type in ('MultiLineString', 'GeometryCollection'):
        r = []
        for g in geom.geoms:
            r += lines_of(g)
        return r
    return []


def syria(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        fc = json.load(f)
    mers = [x for x in fc['features'] if (x.get('properties') or {}).get('type') == 'mer']
    if len(mers) != 1:
        raise SystemExit('attendu : une seule entité "mer", trouvé %d' % len(mers))
    g = shape(mers[0]['geometry'])
    x0, y0, x1, y1 = g.bounds
    polys = list(g.geoms) if g.geom_type == 'MultiPolygon' else [g]

    def side(p):
        s = set()
        if abs(p[0] - x0) < EDGE: s.add('w')
        if abs(p[0] - x1) < EDGE: s.add('e')
        if abs(p[1] - y0) < EDGE: s.add('s')
        if abs(p[1] - y1) < EDGE: s.add('n')
        return s

    out = []
    for poly in polys:
        for ring in [poly.exterior] + list(poly.interiors):
            pts = list(ring.coords)
            cur = [pts[0]]
            for a, b in zip(pts, pts[1:]):
                if side(a) & side(b):          # le segment longe le cadre : coupé
                    if len(cur) > 1:
                        out.append(cur)
                    cur = [b]
                else:
                    cur.append(b)
            if len(cur) > 1:
                out.append(cur)
    return [l for l in (finish(c) for c in out) if l]


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    ne_path, eau_path = sys.argv[1], sys.argv[2]
    dest = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'coast.json')
    with open(ne_path, encoding='utf-8') as f:
        ne = [shape(x['geometry']) for x in json.load(f)['features']]
    prov, lines = {}, {}
    prov['Syria'] = 'dcs-airfield-charts, couches de DCS, édition %s (eau.geojson.gz, sha256 %s)' % (SYRIA_EDITION, sha256(eau_path))
    lines['Syria'] = syria(eau_path)
    for th, (s, w, n, e) in sorted(RECTS.items()):
        r = box(w, s, e, n)
        parts = []
        for g in ne:
            if g.intersects(r):
                parts += lines_of(g.intersection(r))
        lines[th] = [l for l in (finish(c) for c in parts) if l]
        prov[th] = NE_TEXT
    doc = {'provenance': {k: prov[k] for k in sorted(prov)}, 'lines': {k: lines[k] for k in sorted(lines)}}
    data = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    if len(data.encode('utf-8')) > LIMIT:
        raise SystemExit('data/coast.json : %d octets, au-delà de %d' % (len(data.encode('utf-8')), LIMIT))
    with open(dest, 'w', encoding='utf-8', newline='\n') as f:
        f.write(data + '\n')
    print('%s : %d octets' % (dest, len(data.encode('utf-8'))))
    for k in doc['lines']:
        print('  %-15s %3d lignes, %6d points' % (k, len(doc['lines'][k]), sum(len(l) for l in doc['lines'][k])))


if __name__ == '__main__':
    main()
