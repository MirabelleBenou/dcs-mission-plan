"""Les silhouettes des symboles : 22 dessins originaux sur une grille de 48 × 48, en une couleur, et leur pastille par camp ; module commun, sans DOM.

La clé d'un dessin est le code du symbole (caractères 3 à 10 du SIDC, les codes du catalogue du Route Planner). Quatre aéronefs et l'unité d'hélicoptères changent
avec le camp : ami AH-64, CH-47, A-10, F-15 ; ennemi Hind, Mi-8, Su-25, MiG-29 ; neutre et inconnu panachés (Hind, CH-47, A-10, MiG-29).
La pastille dit le camp : ronde (ami), en losange (ennemi), carrée (neutre), ronde en pointillé (inconnu).

Le bloc JavaScript pose SIL = { g, icon } : SIL.icon(sidc, style, px) rend { svg, w, h } ; le centre de la pastille est au centre du dessin ; style 'line' : pastille
papier, dessin à la couleur du camp. Le SVG porte ses propres variables CSS : il se lit aussi en image, hors de la page.
"""

JS = r"""/* Les silhouettes (symbol_silhouettes_block.py) : SIL.icon(sidc, style, px) rend { svg, w, h }, la pastille du camp et son dessin */
const SIL = (() => {
  const wheels = (y, r, xs) => xs.map(x => `<circle cx="${x}" cy="${y}" r="${r}" fill="var(--trou)"/>`).join('');
  const tank = '<path d="M17 14h12l4 7H14z"/><path d="M30 15.5h16v3H31.5z"/><path d="M7 22h33l4 6H4z"/><path d="M4 29h40l-5 9H9z"/>' + wheels(33.2, 2.2, [13, 20.3, 27.6, 35]);
  const ifv = '<path d="M20 14h9l2.5 5h-14z"/><path d="M29 15h13v2H30z"/><path d="M12 20h30l2 8H3z"/><path d="M4 29h40l-4 8H9z"/>' + wheels(32.8, 2, [13, 19, 25, 31, 37]);
  const soldier = '<path d="M17.500 10.500a6.500 6.500 0 0 1 13 0l1.500 1.500v1.500H16V12z"/><path d="M19 14.500h10a5 5 0 0 1-10 0z"/><path d="M15 22q9-4 18 0l2.500 12h-4L30 28v17h-5V34h-2v11h-5V28l-1.500 6h-4z"/><path d="M9.800 33.700 36.500 17l1.500 2.400-6 3.800 1.300 3.400-3 1.700-1.200-2.900L11.400 36.200z" stroke="var(--trou)" stroke-width="1.100"/>';
  /* une vue de dessus : la moitié droite, en écarts à l'axe, est repliée sur la gauche */
  const dessus = pts => 'M' + pts.map(([x, y]) => (24 + x) + ' ' + y).concat(pts.slice().reverse().map(([x, y]) => (24 - x) + ' ' + y)).join('L') + 'z';
  const f15 = '<path d="' + dessus([[0, 0], [1.3, 4], [2.1, 10], [4.6, 12], [5, 17.5], [16.5, 28.5], [16.5, 32.5], [14, 33.8], [5.4, 34.500], [5.6, 37], [11.5, 41.500], [11.5, 45.500], [5.2, 44.2], [4.6, 46.8], [.7, 46.8], [.5, 44]]) + '"/><path d="M22.900 7h2.200l.5 5.500h-3.200z" fill="var(--trou)"/><path d="M18.900 34v9M29.100 34v9" stroke="var(--trou)" stroke-width="1.300"/>';
  const mig29 = '<path d="' + dessus([[0, 0], [1.1, 4], [1.7, 8], [3.6, 10.500], [5.2, 14], [6.300, 19], [16, 28.500], [16, 31.500], [6.900, 33.200], [6.900, 35.500], [13, 42], [13, 45], [6.900, 42.800], [6.300, 47], [2.800, 47], [2.400, 38.500], [1.100, 37], [.7, 42.500], [0, 43.500]]) + '"/><path d="M23 6h2l.5 5.500h-3z" fill="var(--trou)"/><path d="M17.300 33v8M30.700 33v8" stroke="var(--trou)" stroke-width="1.300"/>';
  const su25 = '<path d="' + dessus([[0, 0], [1.700, 2.500], [2.400, 9], [5, 12], [5.300, 16.500], [21, 21.500], [21, 26.500], [5.400, 28], [4.800, 33.500], [2.500, 36], [2.200, 38], [10, 40.500], [10, 44], [1.800, 44.500], [.8, 47.500]]) + '"/><path d="M22.800 5h2.400l.4 5h-3.200z" fill="var(--trou)"/><rect x="1.200" y="18.500" width="3.600" height="11" rx="1.800"/><rect x="43.200" y="18.500" width="3.600" height="11" rx="1.800"/><path d="M7.500 17h2.200v6H7.500zM13 15.500h2.200v6H13zM32.800 15.500H35v6h-2.200zM38.300 17h2.200v6h-2.200z"/>';
  const a10 = '<path d="M24 2q2.600 2 2.800 8l.4 6H46v6.500l-18.500 2L26.500 37H36v5H12v-5h9.500l-1-12.500L2 22.500V16h18.800l.4-6Q21.400 4 24 2z"/><path d="M28.500 25h5v9h-5zM14.500 25h5v9h-5zM11 34h2.600v10H11zM34.400 34H37v10h-2.600z"/><path d="M8 13h2v5H8zM13 13h2v5h-2zM33 13h2v5h-2zM38 13h2v5h-2z"/>';
  const ah64 = '<path d="M5 9h38v2.200H5z"/><ellipse cx="24" cy="6.800" rx="3.800" ry="2.200"/><path d="M22.600 9h2.800v7h-2.800z"/><path d="M1.500 12h3.800l3.500 8.300 10.700-1.500 1-3.300h9l1.700 2.500 4 .3 3 3.700 3.300.5 2.700 3 2.300.8.5 3-3 1.700H26l-7-3-13-3.500-2.300-.7z"/><circle cx="4" cy="14.500" r="4.200" fill="none" stroke="currentColor" stroke-width="1.500"/><path d="M31.500 19.500h2.700l2 2.500h-4.700zM37.500 24h2.700l1.600 2h-4.300z" fill="var(--trou)"/><path d="M19.500 28.300h13.500v5H19.500z" stroke="var(--trou)" stroke-width="1.200"/><path d="M37.500 31h2.400v2.600H47v1.700h-9.500z"/><path d="M33.500 31h2.400v6h-2.400zM5 24h2v5H5z"/><circle cx="34.700" cy="38" r="3.200"/><circle cx="6" cy="29.800" r="2"/>';
  const hind = '<path d="M4 7.500h40v2.300H4z"/><path d="M23.500 8h3.400v6h-3.400z"/><path d="M1 8.500h4l4.500 9.300 9.500-1 1.500-3.800h11.500q2.500 0 2.500 3.500h1q3.500 0 4 4.800h1q3.500.3 4.300 4.700 2.700.6 2.700 2.300 0 2.700-4 3.700l-4 1.500H21l-6.500-5-8-4.700-2.700-2.300z"/><circle cx="3.500" cy="11" r="4" fill="none" stroke="currentColor" stroke-width="1.500"/><path d="M34 18.300q3.500-.3 4.200 3.700H34zM39.300 23.200q2.900-.2 3.500 3h-3.500z" fill="var(--trou)"/><path d="M22 18h2.800v2.800H22zM26 18h2.800v2.800H26zM30 18h2.400v2.800H30z" fill="var(--trou)"/><path d="M19.500 24h10l3.500 6H17z" stroke="var(--trou)" stroke-width="1.300"/><path d="M14.500 30h19v4.300h-19z" stroke="var(--trou)" stroke-width="1.200"/><path d="M23 34h2.200v4H23zM39.500 32h2v5h-2z"/><circle cx="24" cy="39" r="3"/><circle cx="40.500" cy="38.300" r="2.400"/>';
  const mi8 = '<path d="M3 7.500h41v2.300H3z"/><path d="M24.500 8h3.200v6h-3.200z"/><path d="M1 8.500h4L9 18l8-.7 1.800-4.300h15q2 0 2.700 3.500h2q8 .8 8.500 10 0 6.500-5 6.500H22L12.500 26 5 21.500z"/><circle cx="3.500" cy="11" r="4" fill="none" stroke="currentColor" stroke-width="1.500"/><path d="M39.500 19q4 1 5 6.500h-5z" fill="var(--trou)"/>' + [19, 23.700, 28.400, 33.100].map(x => `<circle cx="${x + .8}" cy="22" r="1.700" fill="var(--trou)"/>`).join('') + '<rect x="19.500" y="26.500" width="16" height="5" rx="2.500" stroke="var(--trou)" stroke-width="1.300"/><path d="M22 33h2.200v4H22zM40 33h2v4h-2z"/><circle cx="23" cy="38" r="3.200"/><circle cx="41" cy="37.800" r="2.500"/>';
  const ch47 = '<path d="M-1 5h23v2.300H-1zM26 10h23v2.300H26z"/><path d="M8.500 5.500h3v5h-3zM36.700 10.500h3v4h-3z"/><path d="M3.500 9.500h11l2 7.500H32l1.500-3.500h9l1.500 4q3.500 3 3.500 8 0 5.500-4 5.500H10.500L2.500 23z"/><path d="M41.500 19.500h2q2 2.500 2.200 5h-4.200z" fill="var(--trou)"/>' + [14, 19.200, 24.400, 29.600, 34.800].map(x => `<circle cx="${x}" cy="21.800" r="1.700" fill="var(--trou)"/>`).join('') + '<path d="M10 27h31" stroke="var(--trou)" stroke-width="1.500"/><path d="M13 31h2.200v4H13zM33 31h2.200v4H33z"/><circle cx="14" cy="36" r="3.200"/><circle cx="34" cy="36" r="3.200"/>';
  /* deux appareils l'un sur l'autre : l'unité d'hélicoptères */
  const cerne = x => '<g style="color:var(--fond);--trou:var(--fond)" fill="var(--fond)" stroke="var(--fond)" stroke-width="5" stroke-linejoin="round">' + x + '</g>' + x;
  const paire = (a, b) => '<g transform="translate(10 -6) scale(.76)">' + a + '</g><g transform="translate(-1 16) scale(.8)">' + cerne(b) + '</g>';
  const g = {
    'GPUCI---': soldier,
    'GPUCIZ--': '<g transform="translate(0 7)">' + ifv + '</g><g transform="translate(1 1) scale(.42)">' + '<path d="M13 16a11 11 0 0 1 22 0l3 2.500V21H10v-2.500z"/><path d="M15 23h18a9 9 0 0 1-18 0z"/><path d="M6 46q1-11 12-12h12q11 1 12 12z"/>' + '</g>',
    'GPUCA---': '<g transform="translate(-2 -6) scale(.86)">' + tank + '</g><g transform="translate(8 12) scale(.86)">' + cerne(tank) + '</g>',
    'GPUCR---': '<path d="M10 10h9v5h10v-5h9l1 6 6 17a8.500 8.500 0 0 1-17 3v-8h-8v8a8.500 8.500 0 0 1-17-3l6-17z"/><circle cx="11.700" cy="34" r="4.600" fill="var(--trou)"/><circle cx="36.300" cy="34" r="4.600" fill="var(--trou)"/>',
    'GPUCF---': '<path d="m16 25.500 27-17 2.200 3.500-26 17z"/><path d="M13 20h9l3 9H13z"/><path d="M20 29 3 41l-1.500-3L15 26z"/><circle cx="22.500" cy="33" r="8.500"/><circle cx="22.500" cy="33" r="5.200" fill="var(--trou)"/><path d="M21.500 27.500h2v11h-2zM17 32h11v2H17z"/>',
    'GPUCD---': '<path d="M24 3a21 21 0 1 0 0 42 21 21 0 0 0 0-42zm0 3.600a17.400 17.400 0 1 1 0 34.800 17.400 17.400 0 0 1 0-34.800z" fill-rule="evenodd"/><path d="M22.400 1h3.200v9h-3.200zM22.400 38h3.200v9h-3.200zM1 22.400h9v3.200H1zM38 22.400h9v3.200h-9z"/><path d="m24 12 2 3v6l9.500 6v3L26 27.500V32l3.500 2.500v2L24 35l-5.500 1.500v-2L22 32v-4.500L12.500 30v-3l9.500-6v-6z"/>',
    'GPUCVR--': { F: paire(ch47, ah64), H: paire(mi8, hind), N: paire(ch47, hind) },
    'GPUCE---': '<g transform="rotate(45 24 24)"><path d="M22.300 1h3.400v28h-3.400z"/><path d="M17 28h14v9q0 6-7 10-7-4-7-10z"/><path d="M19 0h10v3.400H19z"/></g><g transform="rotate(-45 24 24)" stroke="var(--fond)" stroke-width="1.400" paint-order="stroke"><path d="M22.300 6h3.400v40h-3.400z"/><path d="M6 13Q24-1 42 13l-1.500 2Q24 6.500 7.500 15z"/></g>',
    'GPUSS---': '<path d="M3 12h25v20H3z"/><path d="M30 17h8.500l6.500 8v7H30z"/><path d="M33 19.500h4.500l4 5H33z" fill="var(--trou)"/><path d="M3 33h42v3H3z"/><circle cx="11.500" cy="37" r="5"/><circle cx="36.500" cy="37" r="5"/>' + wheels(37, 2, [11.5, 36.5]) + '<path d="M9.500 12.500v19M15.500 12.500v19M21.500 12.500v19" stroke="var(--trou)" stroke-width="1.200"/>',
    'GPEVATH-': tank,
    'GPEVAI--': ifv,
    'GPEWMS--': '<g transform="rotate(-38 20 22)"><path d="M4 11h30l8 2.700-8 2.700H4l-2-2.700z"/><path d="M4 11 0 7h6l4 4zM4 16.400 0 20.400h6l4-4z"/><path d="M4 20.500h30l8 2.700-8 2.700H4l-2-2.700z"/><path d="M4 25.900 0 30h6l4-4z"/></g><path d="M20 22h7l4 9H16z"/><path d="M5 31h38v4H5z"/><circle cx="12" cy="38.500" r="4.500"/><circle cx="24" cy="38.500" r="4.500"/><circle cx="36" cy="38.500" r="4.500"/>' + wheels(38.5, 1.700, [12, 24, 36]),
    'GPEWAH--': '<path d="m18 24 21-21 2.400 2.400-20 21zM23.500 28l20-20 2.400 2.400-19 21z"/><path d="M12 22h12l6 10H9z"/><path d="M4 33h36v3.500H4z"/><path d="M8 36h4l-4 8H3zM32 36h4l5 8h-5z"/><circle cx="21" cy="38.500" r="5.500"/><circle cx="21" cy="38.500" r="2.200" fill="var(--trou)"/>',
    'GPESR---': '<path d="M9 5q-6 17 6 26 9 6 19 1z"/><path d="m21 19 9.500-9.500 2 2L23 21z"/><circle cx="33" cy="9" r="3"/><path d="M19 30h7l6 13H13z"/><path d="M9 42h27v3.500H9z"/><path d="M36.500 18.500a10 10 0 0 0 5-6M39.500 23.500a17 17 0 0 0 7.500-10" fill="none" stroke="currentColor" stroke-width="2.600" stroke-linecap="round"/>',
    'APMF----': '<path d="M24 2q3 2 3 8v7l18 10v4.500L27 27v10l6 4.500V45l-9-2-9 2v-3.500l6-4.500V27L3 31.500V27l18-10v-7q0-6 3-8z"/>',
    'APMFF---': { F: f15, H: mig29, N: mig29 },
    'APMFA---': { F: a10, H: su25, N: a10 },
    'APMFB---': '<path d="M24 1q3.200 2 3.200 9v5L47 30v4l-19.800-6v11l8 5v3L24 45l-11.200 2v-3l8-5V28L1 34v-4l19.800-15v-5Q20.800 3 24 1z"/><path d="M11 18h3.400v7H11zM5 23h3.400v7H5zM33.600 18H37v7h-3.400zM39.600 23H43v7h-3.400z"/>',
    'APMFC---': '<path d="M24 1q4.500 2.500 4.500 9v5H47v5.500L28.500 23v13l8.500 3v4.500L24 42l-13 1.500V39l8.500-3V23L1 20.500V15h18.500v-5Q19.500 3.500 24 1z"/><path d="M8 11h3.400v8H8zM14 11h3.400v8H14zM30.600 11H34v8h-3.400zM36.600 11H40v8h-3.400z"/><path d="M5.500 10h8.400v1.500H5.500zM11.700 10h8v1.500h-8zM28.300 10h8v1.500h-8zM34.100 10h8.400v1.500h-8.400z"/>',
    'APMH----': { F: ch47, H: mi8, N: ch47 },
    'APMHA---': { F: ah64, H: hind, N: hind },
    'CPSPR---': '<path d="M24 2a22 22 0 1 0 0 44 22 22 0 0 0 0-44zm0 4a18 18 0 1 1 0 36 18 18 0 0 1 0-36z" fill-rule="evenodd"/><path d="M14.500 12.500h5.500v9h8v-9h5.500v23H28v-9.500h-8v9.500h-5.500z"/>'
  };
  const C = { F: '#1f4fa8', H: '#c8102e', N: '#2e7d32', U: '#8a6700' }, PAPIER = '#f6f0dd';
  /* la pastille : rond (ami), losange (ennemi), carré (neutre), rond à bord pointillé (inconnu) ; k : la part de la pastille que prend la silhouette */
  const forme = { F: ['<circle cx="50" cy="50" r="45"/>', .64], H: ['<path d="M50 -9 109 50 50 109 -9 50z" stroke-linejoin="round"/>', .74], N: ['<rect x="7" y="7" width="86" height="86" rx="6"/>', .72], U: ['<circle cx="50" cy="50" r="45" stroke-dasharray="11 7"/>', .62] };
  function icon(sidc, style, px) {
    const camp = sidc[1], code = sidc.slice(2, 10), c = C[camp] || '#000', G = g[code] || '', gl = typeof G === 'string' ? G : (G[camp] || G.N), line = style === 'line';
    const [f, k0] = forme[camp] || forme.U, large = /^(APMH|GPUCVR)/.test(code), k = camp === 'H' ? (large ? .62 : code === 'APMFA---' ? .68 : k0) : large ? k0 * .97 : k0, big = camp === 'H' ? 1.32 : 1, w = Math.round(px * 1.06 * big), s = k * 100 / 48, o = 50 - 24 * s;
    const vb = camp === 'H' ? '-14 -14 128 128' : '0 0 100 100';
    const fond = line ? PAPIER : c, encre = line ? c : '#ffffff';
    return { w, h: w, svg: `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${w}" viewBox="${vb}" style="color:${encre};--trou:${fond};--fond:${fond};overflow:visible"><g fill="${fond}" stroke="${PAPIER}" stroke-width="13" opacity=".9">${f.replace(/ stroke-dasharray="[^"]*"/, '')}</g><g fill="${fond}" stroke="${line ? c : '#1a1a1a'}" stroke-width="${line ? 6 : 3.500}">${f}</g><g transform="translate(${o} ${o}) scale(${s})" fill="currentColor">${gl}</g></svg>` };
  }
  return { g, icon };
})();
"""


def build_block():
    return JS
