"""Le relief lu à l'octet (Route Planner) : le décodeur de tuile PNG sans canevas (relief_png_block.py), la règle « aucun sol sous 0 m », et ce que les trois lecteurs en font.
Sans navigateur (node, sur le bloc extrait de relief_png_block.build_block()) : les cinq tuiles de référence (tests/fixtures/relief/, écrites par l'encodeur de la chaîne des tuiles : filtres Sub, Up et Paeth,
plusieurs morceaux IDAT ; filtres_0_3.png, écrite selon la norme, ajoute None et Average) décodées octet pour octet comme les décode Python (zlib et la norme, recoupé par Pillow s'il est là), les cinq filtres sur des
données au hasard, tout fichier qui n'est pas du RGBA 8 bits non entrelacé de 256 × 256 lu comme illisible (null), reliefM.
Au navigateur (le shell construit, chromium, aucun réseau ; 1 280 × 800), un seul test : un navigateur qui brouille ce qu'une page lit d'un canevas (le défaut des navigateurs qui protègent contre le pistage)
est rejoué en ajoutant ±1 aux octets de getImageData, qui compte ses appels ; les mêmes valeurs sortent, et le compteur reste à 0, au cartouche « Alt. sol », au profil du sol et à la couche des menaces.
Les contrôles passent par le DOM et les données lues, jamais par une capture."""
import base64
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from relief_png_block import build_block  # noqa: E402
from test_rp_menaces import (T_LAT, T_LON, TX, TY, browser, needs_pw, open_rp, ready, setup, sym, tile_ll)  # noqa: E402,F401
from test_rp_profil import pt, route, tick, wait_prof  # noqa: E402
from test_relief_rp import tick_relief_pose  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_relief_repos, viser  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
FIX = Path(__file__).resolve().parent / 'fixtures' / 'relief'
NOMS = ('doux', 'bruit', 'cote', 'haut', 'filtres_0_3')
META = {'base': -10000.0, 'step': 0.1}


# ---------------------------------------------------------------------------------------------------- le décodage de référence, en Python
def chunks(data):
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    pos, out = 8, []
    while pos < len(data):
        n, t = struct.unpack('>I4s', data[pos:pos + 8])
        out.append((t, data[pos + 8:pos + 8 + n]))
        pos += 12 + n
    return out


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def decode(data):
    """Les 256 × 256 × 4 octets RGBA d'un PNG RGBA 8 bits non entrelacé, selon la norme (cinq filtres, IDAT concaténés)."""
    ch = chunks(data)
    w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', ch[0][1])
    assert (w, h, depth, ctype, inter) == (256, 256, 8, 6, 0)
    raw = zlib.decompress(b''.join(d for t, d in ch if t == b'IDAT'))
    stride, out = w * 4, bytearray()
    prev = bytearray(stride)
    for y in range(h):
        ft, row = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = row[x - 4] if x >= 4 else 0
            b, c = prev[x], (prev[x - 4] if x >= 4 else 0)
            row[x] = (row[x] + (0, a, b, (a + b) >> 1, paeth(a, b, c))[ft]) & 255
        out += row
        prev = row
    return bytes(out)


def encode(rgba, filters, split=None, ihdr=None, idat_raw=None, end=True):
    """Un PNG de 256 × 256 écrit ici : la ligne y est filtrée par filters[y % len(filters)] ; split : le nombre d'octets des morceaux IDAT ; ihdr : les champs de l'IHDR s'ils sont autres."""
    stride, rows, prev = 1024, bytearray(), bytes(1024)
    for y in range(256):
        cur, ft = rgba[y * stride:(y + 1) * stride], filters[y % len(filters)]
        flt = bytearray()
        for x in range(stride):
            a = cur[x - 4] if x >= 4 else 0
            b, c = prev[x], (prev[x - 4] if x >= 4 else 0)
            flt.append((cur[x] - (0, a, b, (a + b) >> 1, paeth(a, b, c))[ft]) & 255)
        rows += bytes([ft]) + flt
        prev = cur

    def ck(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    z = idat_raw if idat_raw is not None else zlib.compress(bytes(rows), 9)
    parts = [z] if not split else [z[i:i + split] for i in range(0, len(z), split)]
    f = ihdr or (256, 256, 8, 6, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + ck(b'IHDR', struct.pack('>IIBBBBB', *f)) + b''.join(ck(b'IDAT', p) for p in parts) + (ck(b'IEND', b'') if end else b'')


def heights(rgba):
    """Les mètres de chaque pixel selon la règle : None si l'alpha est 0, sinon max(0, base + valeur × pas)."""
    return [None if rgba[i + 3] == 0 else max(0.0, META['base'] + (rgba[i] * 65536 + rgba[i + 1] * 256 + rgba[i + 2]) * META['step']) for i in range(0, len(rgba), 4)]


def fixture(nom):
    return (FIX / (nom + '.png')).read_bytes()


# ---------------------------------------------------------------------------------------------------- node : le bloc seul
def node(js):
    """Exécute `js` (le bloc chargé) sous node ; rend ce que `out` a reçu, en JSON. Le programme passe par l'entrée standard (les tuiles sont trop grosses pour la ligne de commande)."""
    prog = ('const fs = require("fs");\n' + build_block() + '\nlet __o; const out = v => { __o = v; };\n(async () => {\n' + js +
            '\nprocess.stdout.write(JSON.stringify(__o));\n})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });\n')
    r = subprocess.run(['node', '-'], input=prog, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def node_decode(data_list):
    """reliefPng sur chaque fichier de data_list (des octets) ; chaque rendu : les octets RGBA en base64, ou None."""
    files = []
    d = tempfile.mkdtemp()
    for i, b in enumerate(data_list):
        f = Path(d) / ('t%d.bin' % i)
        f.write_bytes(b)
        files.append(str(f))
    js = ('const res = [];\nfor (const f of %s) { const b = fs.readFileSync(f); const r = await reliefPng(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));\n'
          '  res.push(r === null ? null : (r instanceof Uint8Array && r.length === 262144 ? Buffer.from(r).toString("base64") : "BAD")); }\nout(res);') % json.dumps(files)
    try:
        return [None if r is None else base64.b64decode(r) if r != 'BAD' else r for r in node(js)]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_five_reference_tiles_are_the_files_of_the_chain_with_the_filters_the_lot_names():
    for nom, filtres, idat in (('doux', {1, 2, 4}, 2), ('bruit', {1, 2, 4}, 3), ('cote', {1, 2, 4}, 1), ('haut', {1, 4}, 1), ('filtres_0_3', {0, 3}, 2)):
        data = fixture(nom)
        ch = chunks(data)
        assert len([1 for t, _ in ch if t == b'IDAT']) == idat, nom
        raw = zlib.decompress(b''.join(d for t, d in ch if t == b'IDAT'))
        assert {raw[y * 1025] for y in range(256)} == filtres, nom
    assert decode(fixture('cote')) == decode(fixture('filtres_0_3'))                       # la même image, écrite avec d'autres filtres
    try:
        from PIL import Image
    except ImportError:
        return
    for nom in NOMS:
        assert Image.open(FIX / (nom + '.png')).convert('RGBA').tobytes() == decode(fixture(nom)), nom       # le décodage de référence est celui de Pillow


@needs_node
def test_reliefPng_gives_every_byte_of_the_five_reference_tiles():
    got = node_decode([fixture(n) for n in NOMS])
    for nom, g in zip(NOMS, got):
        want = decode(fixture(nom))
        assert g is not None and g != 'BAD' and len(g) == len(want) == 262144, nom
        assert sum(1 for a, b in zip(g, want) if a != b) == 0, nom                         # zéro écart


@needs_node
def test_reliefPng_reads_all_five_filters_and_split_idat_on_data_written_here():
    import random
    rnd = random.Random(7)
    rgba = bytes(rnd.randrange(256) for _ in range(262144))
    cases = [encode(rgba, [f]) for f in range(5)] + [encode(rgba, [0, 1, 2, 3, 4], split=977), encode(rgba, [4, 3, 2, 1, 0], split=1), encode(rgba, [2], end=False)]
    for g in node_decode(cases):
        assert g == rgba


@needs_node
def test_reliefPng_gives_null_for_any_file_that_is_not_256_by_256_8_bit_rgba_not_interlaced_or_that_cannot_be_inflated():
    rgba = bytes((i * 7 + i // 5) & 255 for i in range(262144))
    good = encode(rgba, [1, 2, 4])
    cts = chunks(good)
    rows_ok = zlib.decompress(b''.join(d for t, d in cts if t == b'IDAT'))
    bad_filter = bytearray(rows_ok)
    bad_filter[1025 * 100] = 5                                                                # un type de filtre inconnu
    z = zlib.compress(bytes(rows_ok), 9)
    cases = {
        'signature': b'\x89PNG\r\n\x1a\x0b' + good[8:],
        'trop court': good[:5],
        'vide': b'',
        'largeur': encode(rgba, [0], ihdr=(255, 256, 8, 6, 0, 0, 0)),
        'hauteur': encode(rgba, [0], ihdr=(256, 255, 8, 6, 0, 0, 0)),
        'profondeur': encode(rgba, [0], ihdr=(256, 256, 16, 6, 0, 0, 0)),
        'type de couleur (RGB)': encode(rgba, [0], ihdr=(256, 256, 8, 2, 0, 0, 0)),
        'type de couleur (palette)': encode(rgba, [0], ihdr=(256, 256, 8, 3, 0, 0, 0)),
        'compression': encode(rgba, [0], ihdr=(256, 256, 8, 6, 1, 0, 0)),
        'filtre de l\'IHDR': encode(rgba, [0], ihdr=(256, 256, 8, 6, 0, 1, 0)),
        'entrelacé': encode(rgba, [0], ihdr=(256, 256, 8, 6, 0, 0, 1)),
        'flux trop court': encode(rgba, [0], idat_raw=zlib.compress(bytes(rows_ok[:len(rows_ok) // 2]), 9)),
        'flux coupé': encode(rgba, [0], idat_raw=z[:len(z) // 2]),
        'flux qui n\'est pas zlib': encode(rgba, [0], idat_raw=b'\x00' * 200),
        'filtre inconnu': encode(rgba, [0], idat_raw=zlib.compress(bytes(bad_filter), 9)),
        'sans IDAT': good[:good.index(b'IDAT') - 4] + good[-12:],
        'fichier coupé dans un morceau': good[:len(good) // 2],
        'IHDR absent en tête': good[:8] + good[33:],
    }
    got = node_decode(list(cases.values()))
    assert dict(zip(cases, got)) == {k: None for k in cases}
    assert node("out(await reliefPng(null)); ") is None and node("out(await reliefPng(new Uint8Array(10))); ") is None and node("out(await reliefPng('x'));") is None
    assert node_decode([good])[0] == rgba                                                    # et le même fichier, entier, se lit


@needs_node
def test_reliefPng_stops_inflating_as_soon_as_the_tile_is_complete_a_256_MB_stream_costs_next_to_nothing():
    """Un PNG de quelques centaines de Ko dont le flux zlib donnerait 256 Mo de zéros : seul ce qu'une tuile demande (256 × 1 025 octets) est inflaté, le reste est annulé."""
    co = zlib.compressobj(9)
    z = b''.join(co.compress(bytes(1 << 20)) for _ in range(256)) + co.flush()
    assert len(z) < 1 << 20
    bomb = encode(bytes(262144), [0], idat_raw=z)
    d = tempfile.mkdtemp()
    try:
        f = Path(d) / 'bomb.bin'
        f.write_bytes(bomb)
        g = Path(d) / 'good.bin'
        g.write_bytes(fixture('cote'))
        r = node("""const rd = f => { const b = fs.readFileSync(f); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
          const warm = await reliefPng(rd(%s)); const bomb = rd(%s);
          const r0 = process.memoryUsage().rss, t0 = performance.now(), got = await reliefPng(bomb), ms = performance.now() - t0;
          out({ ok: got instanceof Uint8Array && got.length === 262144 && got.every(v => v === 0), ms: ms, mb: (process.memoryUsage().rss - r0) / 1e6, warm: warm !== null });""" % (json.dumps(str(g)), json.dumps(str(f))))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert r['warm'] and r['ok'], r                                                          # les 256 premières lignes sont bonnes, la tuile est rendue
    assert r['ms'] < 100 and r['mb'] < 20, r                                                  # moins de 100 ms, et la mémoire ne grossit que de quelques Mo


@needs_node
def test_reliefM_alpha_zero_is_NaN_below_sea_level_is_0_and_above_is_base_plus_value_times_step():
    meta = json.dumps(META)
    px = lambda h: [int(round((h + 10000) / 0.1)) >> 16, (int(round((h + 10000) / 0.1)) >> 8) & 255, int(round((h + 10000) / 0.1)) & 255, 255]
    cases = [px(-6546.0), px(-1000.0), px(-3.0), px(-0.1), px(0.0), px(0.1), px(350.0), px(8830.5), [0, 0, 0, 0], [1, 2, 3, 0]]
    got = node("const m = %s; const c = %s; out(c.map(p => { const v = reliefM(Uint8Array.from(p), 0, m); return v !== v ? 'NaN' : v; }));" % (meta, json.dumps(cases)))
    assert got[:5] == [0, 0, 0, 0, 0] and got[8:] == ['NaN', 'NaN']
    for g, h in zip(got[5:8], (0.1, 350.0, 8830.5)):
        assert abs(g - h) < 1e-6
    # un autre pixel que le premier du tableau : l'indice est celui du premier octet du pixel
    got = node("const d = Uint8Array.from([0, 0, 0, 0].concat(%s)); out(reliefM(d, 4, %s));" % (json.dumps(px(350.0)), meta))
    assert abs(got - 350.0) < 1e-6


# ---------------------------------------------------------------------------------------------------- les sources
def source(nom):
    return (ROOT / nom).read_text(encoding='utf-8')


def body(src, nom):
    i = src.index('\nfunction ' + nom + '(')
    return src[i:src.index('\n}\n', i) + 3]


def test_the_three_readers_use_the_one_decoder_and_the_one_pixel_rule_and_no_canvas():
    rp, thr, blk = source('build_route_planner.py'), source('threats_block.py'), source('relief_png_block.py')
    for src, noms in ((rp, ('reliefTile', 'profTile', 'reliefAltAt')), (thr, ('thrTile',))):
        for n in noms:
            b = body(src, n)
            for banned in ('getImageData', 'createImageBitmap', 'drawImage', 'getContext', '65536', '.blob()'):
                assert banned not in b, (n, banned)
    assert 'reliefPng(buf)' in body(rp, 'reliefTile') and 'reliefPng(buf)' in body(rp, 'profTile') and 'reliefPng(buf)' in body(thr, 'thrTile')
    assert 'reliefM(' in body(rp, 'reliefAltAt') and 'reliefM(' in body(rp, 'profTile') and 'reliefM(' in body(thr, 'thrTile')
    assert 'arrayBuffer()' in body(rp, 'reliefTile') and 'arrayBuffer()' in body(rp, 'profTile') and 'arrayBuffer()' in body(thr, 'thrTile')
    for banned in ('getImageData', 'createImageBitmap', 'getContext', 'document', 'canvas'):
        assert banned not in blk.replace('canevas', ''), banned
    assert "DecompressionStream('deflate')" in blk and 'Math.max(0, meta.base' in blk
    for o, n in (('RE', 'canvas'), ('PROF', 'canvas'), ('THR', 'canvas')):
        assert o + '.' + n not in rp + thr, o
    assert 'hh < -1000' not in rp and 'Math.max(0, vlo - Math.max(20, (vhi - vlo) * 0.04))' in rp and 'vlo >= 0' not in rp


def test_20000_ft_is_6100_m_for_the_checked_height_and_the_field_manual_says_so_in_both_languages():
    thr, fm = source('threats_block.py'), source('build_field_manual.py')
    import re
    m = re.search(r"\n  m: \[([^\]]*)\]", thr)
    ranks = [int(x) for x in m.group(1).split(',')]
    assert ranks[12] == 6100 and ranks[11] == 4500 and ranks[13] == 8000
    assert '6 000 m' not in thr and '6,000 m' not in thr
    assert '20 000 ft (6 100 m)' in fm and '20,000 ft (6,100 m)' in fm and '(6 000 m)' not in fm and '(6,000 m)' not in fm


# ---------------------------------------------------------------------------------------------------- le navigateur qui brouille
NOISE = """(() => {
  window.__gid = 0;
  const blur = proto => {
    if (!proto || typeof proto.getImageData !== 'function') return;
    const o = proto.getImageData;
    proto.getImageData = function () {
      window.__gid++;
      const im = o.apply(this, arguments), d = im.data;
      for (let i = 0; i < d.length; i++) d[i] = Math.max(0, Math.min(255, d[i] + ((i * 2654435761 >>> 7) & 1 ? 1 : -1)));       /* +1 ou -1 sur chaque octet, alpha compris */
      return im;
    };
  };
  blur(window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype);
  blur(window.OffscreenCanvasRenderingContext2D && OffscreenCanvasRenderingContext2D.prototype);
})();
"""
BLUR_PROOF = """() => { const c = document.createElement('canvas'); c.width = 4; c.height = 1; const g = c.getContext('2d'); g.fillStyle = 'rgb(100, 100, 100)'; g.fillRect(0, 0, 4, 1);
  const d = g.getImageData(0, 0, 4, 1).data; const n = window.__gid; window.__gid = 0; return { gid: n, off: d[0] !== 100 || d[1] !== 100 || d[2] !== 100 || d[3] !== 255 }; }"""
SAME_BYTES = """async ([file, want]) => {
  const bin = s => Uint8Array.from(atob(s), ch => ch.charCodeAt(0));
  const got = await reliefPng(bin(file).buffer), w = bin(want);
  if (!got) return { ok: false, len: -1, diff: -1 };
  let diff = 0;
  for (let i = 0; i < w.length; i++) if (got[i] !== w[i]) diff++;
  return { ok: true, len: got.length, diff: diff };
}"""
# les pixels de cote.png (centre de la tuile : le point T) : un bloc de -3 m, -6 546 m, -1 000 m, un pixel hors carte (alpha 0), un pixel ordinaire
WIT = {'moins3': (152, 41), 'moins6546': (30, 200), 'moins1000': (31, 201), 'horscarte': (240, 10), 'ordinaire': (128, 128), 'coin': (255, 255)}
CORS = {'Access-Control-Allow-Origin': '*', 'Content-Type': 'image/png'}


def expected(rgba, nom):
    h = heights(rgba)
    return h[WIT[nom][1] * 256 + WIT[nom][0]]


def tile_point(tx, nom):
    x, y = WIT[nom]
    return tile_ll(tx, TY, (x + .5) / 256, (y + .5) / 256)


@needs_pw
def test_a_browser_that_blurs_canvas_reads_changes_nothing_the_relief_reads_exactly_and_never_below_sea_level(browser):
    cote, filtres = fixture('cote'), fixture('filtres_0_3')
    want = decode(cote)
    assert want == decode(filtres)
    pg, fr = open_rp(browser, w=1280, h=800, init=NOISE)
    blur = fr.evaluate(BLUR_PROOF)
    assert blur == {'gid': 1, 'off': True}, blur                                              # le brouillage est là : un canevas lu par getImageData n'est plus exact, et il est compté
    # C2 dans la page : chaque octet des cinq tuiles, le brouillage allumé
    for nom in NOMS:
        got = fr.evaluate(SAME_BYTES, [base64.b64encode(fixture(nom)).decode(), base64.b64encode(decode(fixture(nom))).decode()])
        assert got == {'ok': True, 'len': 262144, 'diff': 0}, (nom, got)
    # les tuiles servies : 1229 / 820 est cote.png, 1230 / 820 est filtres_0_3.png (la même image, d'autres filtres)
    pg.bench.elev = cote
    pg.route('**/Syria/elevation/11/%d/%d.png' % (TX + 1, TY), lambda r: r.fulfill(status=200, headers=CORS, body=filtres))
    setup(fr, [sym(0, 'sa-8')], [pt('A', 100 / 256, 41.5 / 256, alt=30, ref='MSL'), pt('B', 200 / 256, 41.5 / 256, alt=30, ref='MSL')])
    tick_relief_pose(fr, pg)
    ready(fr)
    # « Alt. sol », sur les deux tuiles : le sol sous 0 m lit 0 ; l'alpha 0 est vide
    for tx in (TX, TX + 1):
        for nom in WIT:
            la, lo = tile_point(tx, nom)
            got = fr.evaluate("([a, b]) => __RP.reliefAltAt(a, b)", [la, lo])
            w = expected(want, nom)
            assert (got is None) if w is None else abs(got - w) < 1e-6, (tx, nom, got, w)
    assert expected(want, 'moins3') == 0 and expected(want, 'moins6546') == 0 and expected(want, 'moins1000') == 0 and expected(want, 'horscarte') is None
    # le cartouche lui-même, au pointeur : un pixel à -3 m dit 0 m ; un pixel hors carte n'en dit rien
    box = fr.frame_element().bounding_box()
    for nom, txt in (('moins3', 'Alt. sol 0 m'), ('horscarte', None)):
        la, lo = tile_point(TX, nom)
        viser(fr, la, lo, 11)
        mb = fr.evaluate("(() => { const r = __RP.map.getContainer().getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height }; })()")
        pg.mouse.move(box['x'] + mb['l'] + mb['w'] / 2, box['y'] + mb['t'] + mb['h'] / 2)
        attendre_relief_repos(fr)
        r = fr.evaluate("(() => { const b = document.getElementById('rp-alt'); return b ? { hidden: b.hidden, text: b.textContent } : { hidden: true, text: '' }; })()")
        assert (r['hidden'] is True) if txt is None else (r['hidden'] is False and r['text'] == txt), (nom, r)
    # le profil du sol : la tuile lue, puis une route qui traverse le bloc à -3 m (le bas de l'échelle : 0)
    meta = fr.evaluate("RE.meta")
    for tx in (TX, TX + 1):
        url = fr.evaluate("([m, tx, ty]) => thrTileUrl('Syria', m, 11, tx, ty)", [meta, tx, TY])
        got = fr.evaluate("async ([u, m]) => { const a = await profTile(u, m); return a ? Array.from(a) : null; }", [url, meta])
        w = heights(want)
        assert got is not None and len(got) == 65536
        assert all((math.isnan(g) if x is None else abs(g - x) < 1e-3) for g, x in zip([float('nan') if v is None else v for v in got], w)), tx
    tick(fr, pg)
    wait_prof(fr)
    attendre(fr, "!!__RP.prof.view", 'le profil dessiné (vue posée)', lu='!!__RP.prof.view')
    sc = fr.evaluate("({ ulo: __RP.prof.view.ulo, min: Math.min(...__RP.prof.data.legs.filter(l => l).flatMap(l => Array.from(l.g).filter(v => v === v))) })")
    assert sc['ulo'] == 0 and sc['min'] >= 0, sc                                              # aucun sol sous 0 m : l'échelle commence à 0
    # la couche des menaces : le sol de la tuile lu par le lecteur des menaces, sans trou
    for tx in (TX, TX + 1):
        got = fr.evaluate("""async ([m, tx, ty]) => { const r = await thrReadGround('Syria', m, 11, tx * 256, ty * 256, 256); return Array.from(r.g); }""", [meta, tx, TY])
        w = heights(want)
        assert all(abs(g - (0 if x is None else x)) < 1e-3 for g, x in zip(got, w)), tx       # un pixel d'alpha 0 vaut 0 m, aucun pixel ne passe sous 0
        assert min(got) == 0
    assert fr.evaluate("__RP.thr.state") == 'ok' and fr.evaluate("__RP.thr.grids.size") >= 1
    # le compteur : aucune lecture de canevas pendant toute lecture du relief (cartouche, profil, menaces)
    assert fr.evaluate("window.__gid") == 0
    assert pg.errs == []
    pg.context.close()
