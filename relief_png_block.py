#!/usr/bin/env python3
"""Bloc « RELIEF LU À L'OCTET » : le décodage d'une tuile d'altitude PNG sans canevas, et la lecture d'un pixel Terrain-RGB qui pose la règle « aucun sol sous 0 m » ; le Route Planner seul.

Deux fonctions, communes aux trois lecteurs du relief (le cartouche « Alt. sol », le profil du sol, la couche des menaces) :
- reliefPng(buf) : l'ArrayBuffer d'un fichier PNG (256 × 256, 8 bits, RGBA, non entrelacé) → les 256 × 256 × 4 octets RGBA, ou null. Les morceaux se lisent par leur longueur, les IDAT se concatènent,
  le flux zlib est inflaté par DecompressionStream, lu par son lecteur et arrêté dès que la tuile est complète, les lignes sont défiltrées selon la norme (les cinq filtres). Ni la page, ni un canevas ne sont touchés : un navigateur qui brouille ce qu'une page lit
  d'une image (Brave, Firefox en navigation privée) ne change pas un octet. Pas de repli : sans DecompressionStream, null.
- reliefM(d, i, meta) : l'altitude (mètres) du pixel d'indice i du tableau RGBA d : NaN si l'alpha est 0, sinon base + (R × 65 536 + G × 256 + B) × pas, jamais sous 0 m.

Usage (par le build) : from relief_png_block import build_block ; texte = build_block()
"""

BLOCK_BEGIN = '/* ===== RELIEF LU À L\'OCTET (tuile PNG sans canevas, plancher à 0 m) ===== */'
BLOCK_END = '/* ===== FIN DU RELIEF LU À L\'OCTET ===== */'

_JS = r"""
const RELIEF_N = 256 * 256;       /* les pixels d'une tuile */
const RELIEF_PNG_SIG = [137, 80, 78, 71, 13, 10, 26, 10];
/* Les 256 × 256 × 4 octets RGBA d'un fichier PNG (ArrayBuffer), ou null : signature, IHDR (256 × 256, 8 bits, type 6, compression 0, filtre 0, non entrelacé) ou flux trop court, filtre inconnu, inflation en erreur.
   Le CRC ne se vérifie pas. Asynchrone ; sans DecompressionStream, null. */
async function reliefPng(buf) {
  try {
    if (!(buf instanceof ArrayBuffer) || typeof DecompressionStream !== 'function') return null;
    const f = new Uint8Array(buf), n = f.length, dv = new DataView(buf);
    if (n < 8) return null;
    for (let k = 0; k < 8; k++) if (f[k] !== RELIEF_PNG_SIG[k]) return null;
    let pos = 8, ihdr = false, total = 0;
    const idat = [];
    while (pos + 8 <= n) {
      const len = dv.getUint32(pos), type = String.fromCharCode(f[pos + 4], f[pos + 5], f[pos + 6], f[pos + 7]), a = pos + 8, b = a + len;
      if (b > n) return null;       /* un morceau qui dépasse le fichier : on ne lit pas au-delà */
      if (!ihdr) {
        if (type !== 'IHDR' || len !== 13) return null;
        if (dv.getUint32(a) !== 256 || dv.getUint32(a + 4) !== 256 || f[a + 8] !== 8 || f[a + 9] !== 6 || f[a + 10] !== 0 || f[a + 11] !== 0 || f[a + 12] !== 0) return null;
        ihdr = true;
      } else if (type === 'IDAT') { idat.push(f.subarray(a, b)); total += len; }
      else if (type === 'IEND') break;
      pos = b + 4;
    }
    if (!ihdr || !total) return null;
    const z = new Uint8Array(total);
    let o = 0;
    for (const c of idat) { z.set(c, o); o += c.length; }
    const stride = 256 * 4, need = 256 * (stride + 1), raw = new Uint8Array(need);
    /* Le flux inflaté se lit par morceaux et s'arrête dès que la tuile est complète : le reste est annulé, jamais inflaté (un fichier qui en voudrait plus est un fichier faux) */
    const rd = new Blob([z]).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
    let got = 0;
    while (got < need) {
      const r = await rd.read();
      if (r.done) break;
      const k = Math.min(r.value.length, need - got);
      raw.set(r.value.subarray(0, k), got);
      got += k;
    }
    if (got >= need) { try { await rd.cancel(); } catch (e) { /* le flux est déjà fermé */ } }
    if (got < need) return null;
    const out = new Uint8Array(RELIEF_N * 4);
    for (let y = 0; y < 256; y++) {
      const ft = raw[y * (stride + 1)], s = y * (stride + 1) + 1, d = y * stride;
      if (ft > 4) return null;
      for (let x = 0; x < stride; x++) {
        const r = raw[s + x];
        const A = x >= 4 ? out[d + x - 4] : 0, B = y > 0 ? out[d - stride + x] : 0, C = x >= 4 && y > 0 ? out[d - stride + x - 4] : 0;
        let v;
        if (ft === 0) v = r;
        else if (ft === 1) v = r + A;
        else if (ft === 2) v = r + B;
        else if (ft === 3) v = r + ((A + B) >> 1);
        else {
          const p = A + B - C, pa = Math.abs(p - A), pb = Math.abs(p - B), pc = Math.abs(p - C);
          v = r + (pa <= pb && pa <= pc ? A : (pb <= pc ? B : C));
        }
        out[d + x] = v & 255;
      }
    }
    return out;
  } catch (e) { return null; }
}
/* L'altitude (mètres) du pixel d'indice i (premier octet du pixel) du tableau RGBA d, d'après le relief meta ({ base, step }) : NaN si l'alpha est 0 (hors carte), sinon
   Terrain-RGB h = base + (R × 65 536 + G × 256 + B) × pas, jamais sous 0 m : aucun sol sous le niveau de la mer dans la suite. */
function reliefM(d, i, meta) {
  if (d[i + 3] === 0) return NaN;
  return Math.max(0, meta.base + (d[i] * 65536 + d[i + 1] * 256 + d[i + 2]) * meta.step);
}
"""


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    txt = build_block()
    print(f"[OK] bloc du relief lu à l'octet : {len(txt)} caractères")
