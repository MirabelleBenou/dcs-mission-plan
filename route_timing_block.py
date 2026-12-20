#!/usr/bin/env python3
"""Bloc « HEURES D'UNE ROUTE » : le calcul des heures réelles d'une route, ses heures fixes, ses tronçons intenables ; une seule source pour le Route Planner et le Datacard Generator.

Injecté tel quel (identique à l'octet) dans les deux outils. Des fonctions pures, sans état de l'écran ni DOM : elles prennent les points d'une route
(lat, lon, gs, t, tLock) et la vitesse par défaut, et rendent les temps.

Les heures vivent sur les points : p.t (« HH:MM:SS », dans la référence de la datacard, sans fuseau) et p.tLock (true, seulement avec un p.t valide).
Les heures fixes sont les points verrouillés et le pivot (le seul point qui porte p.t sans verrou). Une route a des heures dès qu'un point porte p.t ;
sans heure fixe, rien ne change : le temps écoulé.

Les vitesses : p.gs (la vitesse de la branche qui arrive au point, jamais au point 0) et p.gsLock (true, seulement avec un p.gs valide) qui la verrouille. Un tronçon
dont les deux heures fixes ne tiennent pas aux vitesses de la route est orange quand les branches libres peuvent les tenir dans la marge (± %, de 1 à 50, défaut 15),
rouge sinon, avec sa cause ; l'orange porte la vitesse recommandée de chaque branche libre, et « Appliquer » l'écrit dans les points.

La distance d'une branche est celle de legCalc des deux outils (haversine, mêmes opérations dans le même ordre, même rayon) : sans heure, les chiffres sont ceux d'avant.

Usage (par les builds) : from route_timing_block import build_block ; texte = build_block()
"""

BLOCK_BEGIN = '/* ===== HEURES D\'UNE ROUTE (calcul, heures fixes, tronçons intenables) ===== */'
BLOCK_END = '/* ===== FIN DES HEURES D\'UNE ROUTE ===== */'

_JS = r"""
const RTM_R_KM = 6371.0088, RTM_DAY = 86400, RTM_TOL = 5, RTM_MARGIN_DEFAULT = 15, RTM_V_MIN = 20, RTM_V_MAX = 3704;

/* Une heure stockée : « HH:MM:SS », 00-23, 00-59, 00-59 */
function rtmValid(s) {
  const m = typeof s === 'string' ? /^(\d{2}):(\d{2}):(\d{2})$/.exec(s) : null;
  return !!m && +m[1] <= 23 && +m[2] <= 59 && +m[3] <= 59;
}
/* Une heure stockée valide → secondes depuis minuit */
function rtmSecs(s) { const m = /^(\d{2}):(\d{2}):(\d{2})$/.exec(s); return +m[1] * 3600 + +m[2] * 60 + +m[3]; }
/* Une saisie « hh:mm:ss » ou « hh:mm » (un ou deux chiffres par champ) → secondes, ou null */
function rtmParse(s) {
  const m = typeof s === 'string' ? /^\s*(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?\s*$/.exec(s) : null;
  if (!m) return null;
  const h = +m[1], mi = +m[2], se = m[3] === undefined ? 0 : +m[3];
  return (h <= 23 && mi <= 59 && se <= 59) ? h * 3600 + mi * 60 + se : null;
}
function rtmPad(n) { return (n < 10 ? '0' : '') + n; }
/* Des secondes (non arrondies, hors de [0 ; 86 400[ s'il le faut) → « HH:MM:SS » : à la seconde la plus proche (0,5 s vers le haut), modulo 24 h */
function rtmClock(sec) {
  const n = (((Math.floor(sec + 0.5)) % RTM_DAY) + RTM_DAY) % RTM_DAY;
  return rtmPad(Math.floor(n / 3600)) + ':' + rtmPad(Math.floor(n / 60) % 60) + ':' + rtmPad(n % 60);
}
/* … → « HH:MM » : l'heure à la seconde, arrondie à la minute la plus proche (30 s vers le haut) */
function rtmClockMin(sec) {
  const n = (((Math.floor(sec + 0.5)) % RTM_DAY) + RTM_DAY) % RTM_DAY;
  const m = Math.floor((n + 30) / 60) % 1440;
  return rtmPad(Math.floor(m / 60)) + ':' + rtmPad(m % 60);
}
/* Les champs d'heure d'un point lu (src) recopiés sur dst s'ils sont valides, écartés sinon */
function rtmRead(src, dst) {
  if (src && rtmValid(src.t)) { dst.t = src.t; if (src.tLock === true) dst.tLock = true; }
  if (src && rtmTlValid(src.tl)) dst.tl = src.tl.trim();       /* le libellé de l'heure, avec ou sans heure */
}
/* Le libellé d'heure d'un point (p.tl) : une chaîne de 1 à RTM_TL_MAX caractères après trim */
const RTM_TL_MAX = 12;
function rtmTlValid(s) {
  if (typeof s !== 'string') return false;
  const n = Array.from(s.trim()).length;
  return n >= 1 && n <= RTM_TL_MAX;
}
/* La clé de comparaison d'un libellé : trim puis minuscules (un libellé est unique dans la route, sans casse ; TGT, tgt et TOT sont le même : rtmTlTagKey) */
function rtmTlKey(s) { return String(s).trim().toLowerCase(); }
/* Le nom de l'heure d'un point libellé : l'heure d'un point TGT se lit « TOT » (Time On Target) ; sinon le libellé après trim */
function rtmTlTag(s) { return rtmTlKey(s) === 'tgt' ? 'TOT' : String(s).trim(); }
function rtmTlTagKey(s) { return rtmTlKey(rtmTlTag(s)); }
/* L'inverse, pour un nom d'heure (la ligne « TOT » du Datacard Generator) : la clé « tot » donne le libellé « TGT », sinon le libellé après trim */
function rtmTlFromTag(s) { return rtmTlKey(s) === 'tot' ? 'TGT' : String(s).trim(); }
/* Poser le libellé s sur le point i : s vide ou invalide, le libellé du point part ; sinon il est posé (trim) et retiré de tout autre point qui le porte (même clé). Vrai si un point a changé */
function rtmSetTl(points, i, s) {
  const p = points[i];
  if (!p) return false;
  let changed = false;
  if (!rtmTlValid(s)) {
    if (p.tl !== undefined) { delete p.tl; changed = true; }
    return changed;
  }
  const v = s.trim(), key = rtmTlTagKey(v);
  if (p.tl !== v) { p.tl = v; changed = true; }
  points.forEach((q, k) => { if (k !== i && q && rtmTlValid(q.tl) && rtmTlTagKey(q.tl) === key) { delete q.tl; changed = true; } });
  return changed;
}
/* Le premier et le dernier point portent d'office Décollage et RTB (déduits du rang, jamais écrits) : un libellé posé sur l'un d'eux est retiré. Vrai si un point a changé */
function rtmTlEnds(points) {
  let changed = false;
  [0, points.length - 1].forEach(k => { const p = points[k]; if (p && p.tl !== undefined) { delete p.tl; changed = true; } });
  return changed;
}
/* La vitesse d'une branche lue (src) recopiée sur dst : p.gs (nombre fini > 0, jamais au point 0, k : son rang), son verrou p.gsLock et la marque p.gsAuto (une vitesse écrite d'office par rtmSettle), seulement avec un p.gs valide */
function rtmReadGs(src, dst, k) {
  if (k > 0 && src && typeof src.gs === 'number' && isFinite(src.gs) && src.gs > 0) { dst.gs = src.gs; if (src.gsLock === true) dst.gsLock = true; if (src.gsAuto === true) dst.gsAuto = true; }
}
/* La marge des vitesses (± %) : un entier de 1 à 50, sinon 15 */
function rtmMargin(x) { return (typeof x === 'number' && isFinite(x) && Math.floor(x) === x && x >= 1 && x <= 50) ? x : RTM_MARGIN_DEFAULT; }
/* Une route lue d'un coup : plusieurs heures sans verrou ne tiennent pas (un seul pivot) ; seule celle du point de plus petit rang reste */
function rtmOnePivot(points) {
  let seen = false;
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    if (!p || !rtmValid(p.t) || p.tLock === true) continue;
    if (seen) { delete p.t; delete p.tLock; } else seen = true;
  }
  return points;
}
/* Distance (km) d'une branche : la formule de legCalc */
function rtmKm(a, b) {
  const r = Math.PI / 180;
  const p1 = a.lat * r, p2 = b.lat * r, dl = (b.lon - a.lon) * r;
  const h = Math.sin((p2 - p1) / 2) * Math.sin((p2 - p1) / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
  return 2 * RTM_R_KM * Math.asin(Math.min(1, Math.sqrt(h)));
}
/* Les temps d'une route : { n, legs (par branche : km, v, sec, lock ; rec et amb sur une branche libre d'un tronçon orange ; auto sur une branche sans vitesse dont la vitesse se déduit des deux heures ; err sur une branche en erreur, v null, sec 0), el (temps écoulé non arrondi, null après une branche en erreur), km, sec (la durée totale, les branches orange à leurs vitesses recommandées), has (une heure fixe au moins), fixed, lock, t (secondes non arrondies, ou null sans heure), red, amb, err, gap }.
   Entre deux heures fixes a et b qui ne tiennent pas à 5 s près : L est le temps des branches verrouillées (gsLock), les autres sont libres, f = (actuel − L) / (besoin − L) ;
   red[b] : null, ou { a, besoin, actuel, f, L, why } : why '0' (besoin nul), 'lk' (aucune branche libre), 'lt' (besoin ≤ L), 'm' (|f − 1| × 100 au-delà de la marge), 'v0' (des branches sans vitesse, et le temps qui reste leur est nul ou négatif : actuel = L = le temps des autres branches), 'ord' (le besoin dépasse 12 h : l'heure de b est antérieure à celle de a, ce n'est pas un passage de minuit), 'vx' (la vitesse commune qu'il leur faudrait, r.v, est hors de [RTM_V_MIN ; RTM_V_MAX] km/h : même sort que 'v0') ;
   amb[b] : null, ou { a, besoin, actuel, f, L, free (les rangs des branches libres) } : dans la marge ; chaque branche libre prend v × f (legs[i].rec), et les heures de a à b se calculent à ces vitesses (b garde sa valeur).
   Une branche sans vitesse (ni p.gs saisi, ni vitesse par défaut) : entre deux heures fixes, toutes celles du tronçon prennent la même vitesse, qui tient l'heure de b (legs[i].auto) ; partout ailleurs (avant la première heure fixe, après la dernière, sans heure fixe) elle est en erreur, et les points qu'on n'atteint pas n'ont pas d'heure (t null).
   err[i] : null, ou { a, b } (les rangs de la branche en erreur faute d'heure) ; une branche d'un tronçon 'v0', 'vx' ou 'ord' est en erreur (legs[i].err) sans err[i] (le tronçon rouge le dit) ; gap : au moins une branche en erreur */
function rtmCompute(points, gsDefault, margin) {
  const n = points.length, legs = [null], el = [0], mg = rtmMargin(margin), gd = (typeof gsDefault === 'number' && isFinite(gsDefault) && gsDefault > 0) ? gsDefault : 0;
  let km = 0, sec = 0;
  const nov = [];
  for (let i = 1; i < n; i++) {
    const k = rtmKm(points[i - 1], points[i]);
    const p = points[i], own = typeof p.gs === 'number' && isFinite(p.gs) && p.gs > 0 && p.gsAuto !== true, v = own ? p.gs : gd;
    if (v > 0) {
      const sc = k / v * 3600;
      legs.push({ km: k, v: v, sec: sc, lock: own && p.gsLock === true });
    } else { legs.push({ km: k, v: null, sec: 0, lock: false, nov: true }); nov.push(i); }
    km += k;
  }
  const fixed = [], lock = [], t = [], red = [], amb = [], err = [], F = [];
  for (let i = 0; i < n; i++) {
    const ok = rtmValid(points[i].t);
    fixed.push(ok); lock.push(ok && points[i].tLock === true); t.push(null); red.push(null); amb.push(null); err.push(null);
    if (ok) F.push(i);
  }
  const T = i => rtmSecs(points[i].t);
  const setErr = (j, extra) => { legs[j] = { km: legs[j].km, v: null, sec: 0, lock: false, err: true }; if (extra) legs[j].v0 = extra.v0; };
  if (nov.length) {
    const inside = new Set();
    for (let k = 0; k + 1 < F.length; k++) {
      const a = F[k], b = F[k + 1], U = nov.filter(j => j > a && j <= b);
      if (!U.length) continue;
      U.forEach(j => inside.add(j));
      let K = 0, sk = 0;
      for (let j = a + 1; j <= b; j++) { if (legs[j].nov) sk += legs[j].km; else K += legs[j].sec; }
      const besoin = (((T(b) - T(a)) % RTM_DAY) + RTM_DAY) % RTM_DAY, R = besoin - K;
      if (besoin > RTM_DAY / 2) {       /* plus de 12 h : une heure antérieure à celle de a, pas un passage de minuit */
        red[b] = { a: a, besoin: besoin, actuel: K, f: null, L: K, why: 'ord' };
        U.forEach(j => setErr(j, { v0: b }));
      } else if (besoin === 0 || R <= RTM_TOL || !(sk > 0)) {
        red[b] = { a: a, besoin: besoin, actuel: K, f: null, L: K, why: 'v0' };
        U.forEach(j => setErr(j, { v0: b }));
      } else {
        const v = sk / R * 3600;
        if (v < RTM_V_MIN || v > RTM_V_MAX) {
          red[b] = { a: a, besoin: besoin, actuel: K, f: null, L: K, why: 'vx', v: v };
          U.forEach(j => setErr(j, { v0: b }));
        } else U.forEach(j => { const kk = legs[j].km; legs[j] = { km: kk, v: v, sec: kk / v * 3600, lock: false, auto: true }; });
      }
    }
    nov.forEach(j => { if (!inside.has(j)) { setErr(j); err[j] = { a: j - 1, b: j }; } });
  }
  let gap = false;
  for (let i = 1; i < n; i++) {
    delete legs[i].nov;
    if (legs[i].err) gap = true;
    if (el[i - 1] === null || legs[i].err) el.push(null);
    else { sec += legs[i].sec; el.push(sec); }
  }
  const span = (i, j) => {       /* le temps de i à j (i < j) : la différence des temps écoulés, ou la somme des branches quand l'un d'eux est inconnu ; null s'il y a une branche en erreur */
    if (el[i] !== null && el[j] !== null) return el[j] - el[i];
    let s = 0;
    for (let m = i + 1; m <= j; m++) { if (legs[m].err) return null; s += legs[m].sec; }
    return s;
  };
  if (F.length) {
    const f0 = F[0], l0 = F[F.length - 1];
    for (let i = 0; i < f0; i++) { const d = span(i, f0); t[i] = d === null ? null : T(f0) - d; }
    for (let i = l0; i < n; i++) { const d = span(l0, i); t[i] = d === null ? null : T(l0) + d; }
    for (let k = 0; k + 1 < F.length; k++) {
      const a = F[k], b = F[k + 1];
      if (red[b] && (red[b].why === 'v0' || red[b].why === 'vx' || red[b].why === 'ord')) { for (let i = a; i < b; i++) { const d = span(a, i); t[i] = d === null ? null : T(a) + d; } continue; }
      let auto = false;
      for (let j = a + 1; j <= b; j++) if (legs[j].auto) auto = true;
      if (auto) { let s = T(a); for (let i = a; i < b; i++) { t[i] = s; s += legs[i + 1].sec; } continue; }
      const besoin = (((T(b) - T(a)) % RTM_DAY) + RTM_DAY) % RTM_DAY, actuel = span(a, b);
      if (Math.abs(actuel - besoin) <= RTM_TOL) { for (let i = a; i < b; i++) t[i] = T(a) + span(a, i); continue; }
      let L = 0;
      const free = [];
      for (let j = a + 1; j <= b; j++) { if (legs[j].lock) L += legs[j].sec; else free.push(j); }
      const info = { a: a, besoin: besoin, actuel: actuel, f: null, L: L, why: '' };
      if (besoin === 0) info.why = '0';
      else if (!free.length) info.why = 'lk';
      else if (besoin <= L) info.why = 'lt';
      else {
        info.f = (actuel - L) / (besoin - L);
        if (Math.abs(info.f - 1) * 100 > mg) info.why = 'm';
      }
      if (info.why !== '') {
        red[b] = info;
        for (let i = a; i < b; i++) t[i] = T(a) + span(a, i);
      } else {
        info.free = free;
        amb[b] = info;
        free.forEach(j => { legs[j].rec = legs[j].v * info.f; legs[j].amb = b; });
        let s = T(a);
        for (let i = a; i < b; i++) { t[i] = s; s += legs[i + 1].amb === b ? legs[i + 1].sec / info.f : legs[i + 1].sec; }
      }
    }
    F.forEach(i => { t[i] = T(i); });
  }
  sec = 0;       /* la durée totale compte les branches d'un tronçon orange à leurs vitesses recommandées (la durée et l'arrivée s'accordent) ; sans orange, c'est la somme des durées des branches (une branche en erreur compte 0) */
  for (let i = 1; i < n; i++) sec += legs[i].amb !== undefined && amb[legs[i].amb] ? legs[i].sec / amb[legs[i].amb].f : legs[i].sec;
  return { n: n, legs: legs, el: el, km: km, sec: sec, has: F.length > 0, fixed: fixed, lock: lock, t: t, red: red, amb: amb, err: err, gap: gap };
}
/* Écrit dans les points les vitesses déduites par rtmCompute (branches « auto ») : p.gs arrondie au km/h et p.gsAuto ; une marque gsAuto qui ne sert plus (la branche a une vitesse saisie, ou par défaut, ou une erreur) part avec sa vitesse.
   Rien d'autre n'est touché. Vrai si un point a changé. */
function rtmSettle(points, gsDefault, margin) {
  const T = rtmCompute(points, gsDefault, margin);
  let changed = false;
  for (let i = 1; i < points.length; i++) {
    const p = points[i], l = T.legs[i];
    if (l.auto) {
      const g = Math.max(1, Math.round(l.v));
      if (p.gs !== g || p.gsAuto !== true) { p.gs = g; p.gsAuto = true; changed = true; }
    } else if (p.gsAuto === true) { delete p.gs; delete p.gsAuto; changed = true; }
  }
  return changed;
}
/* Les vitesses d'un tronçon orange (b : son point d'arrivée) écrites dans les branches libres : v × f arrondie par round (km/h → km/h de l'unité affichée, entier) ; une branche verrouillée et les autres tronçons ne bougent pas ; faux sans tronçon orange en b */
function rtmApply(points, tm, b, round) {
  const a = tm && tm.amb[b];
  if (!a) return false;
  a.free.forEach(j => { if (!tm.legs[j].auto) points[j].gs = round(tm.legs[j].v * a.f); });
  return true;
}
/* Verrouiller la vitesse de la branche qui arrive au point i (jamais le point 0) : sans p.gs, la vitesse par défaut est écrite d'abord (faux, sans rien écrire, quand elle est vide) ; une vitesse écrite d'office (gsAuto) devient une saisie */
function rtmLockGs(points, i, gsDefault) {
  const p = points[i];
  if (!p || i < 1) return false;
  if (!(typeof p.gs === 'number' && isFinite(p.gs) && p.gs > 0)) {
    if (!(typeof gsDefault === 'number' && isFinite(gsDefault) && gsDefault > 0)) return false;
    p.gs = gsDefault;
    delete p.gsAuto;
  } else if (p.gsAuto === true) delete p.gsAuto;
  p.gsLock = true;
  return true;
}
/* Déverrouiller : p.gsLock part, p.gs reste */
function rtmUnlockGs(points, i) {
  const p = points[i];
  if (!p) return false;
  delete p.gsLock;
  return true;
}
/* Taper l'heure du point i (sec : secondes, ou null pour la vider) : un point non verrouillé devient le pivot (l'heure des autres points non verrouillés est retirée) ; un point verrouillé change de valeur et garde son verrou ; taper ne verrouille jamais */
function rtmType(points, i, sec) {
  const p = points[i];
  if (!p) return false;
  if (sec === null) { delete p.t; delete p.tLock; return true; }
  p.t = rtmClock(sec);
  if (p.tLock !== true) points.forEach((q, k) => { if (k !== i && q.tLock !== true) delete q.t; });
  return true;
}
/* Verrouiller le point i : son heure affichée (tm : rtmCompute des points tels qu'ils sont) devient p.t, avec p.tLock ; faux sans heure à fixer */
function rtmLock(points, i, tm) {
  const p = points[i];
  if (!p || !tm || tm.t[i] === null) return false;
  p.t = rtmClock(tm.t[i]); p.tLock = true;
  return true;
}
/* Déverrouiller le point i : p.tLock et p.t sont retirés, sauf si c'était la seule heure fixe de la route : p.t reste, le point devient le pivot */
function rtmUnlock(points, i) {
  const p = points[i];
  if (!p) return false;
  const other = points.some((q, k) => k !== i && rtmValid(q.t));
  delete p.tLock;
  if (other) delete p.t;
  return true;
}
/* Le pourcentage du message : (f − 1) × 100 à l'entier le plus proche, au moins 1 en valeur absolue, toujours signé (« + » ou « − » U+2212) ; en français, espace fine insécable avant « % » */
function rtmPct(f, fr) {
  let n = Math.round((f - 1) * 100);
  if (n === 0) n = f >= 1 ? 1 : -1;
  return (n < 0 ? '−' : '+') + Math.abs(n) + (fr ? ' %' : '%');
}
/* mm:ss d'une durée en secondes (comme l'ETE : à la seconde la plus proche, minutes sur deux chiffres au moins) */
function rtmMmss(sec) { const n = Math.floor(sec + 0.5); return rtmPad(Math.floor(n / 60)) + ':' + rtmPad(n % 60); }
/* La vitesse commune des branches libres d'un tronçon (rangs free) multipliée par f, en km/h ; null si elles n'ont pas toutes la même vitesse */
function rtmCommon(tm, free, f) {
  let v = null;
  for (let k = 0; k < free.length; k++) {
    const w = tm.legs[free[k]].v;
    if (v === null) v = w; else if (w !== v) return null;
  }
  return v === null ? null : v * f;
}
/* Les branches libres d'un tronçon (a → b) : toutes celles qui ne sont pas verrouillées */
function rtmFree(tm, a, b) { const out = []; for (let j = a + 1; j <= b; j++) if (!tm.legs[j].lock) out.push(j); return out; }
/* Le texte d'un message à partir de son modèle : les variables, l'élision « d’ » devant une voyelle ou un h en français (une fonction : aucun « $ » d'un nom n'est interprété), « () » sans vitesse commune retiré ;
   head : le premier membre, jusqu'au premier « : » qui suit les heures marks (l'une après l'autre : une heure porte elle-même des « : ») */
function rtmFinish(text, vars, o, marks) {
  if (o.fr) {
    const ap = ' de ' + vars.a + ' à ';
    if (/^[aeiouàâäéèêëîïôöùûüœæh]/i.test(vars.a)) text = text.replace(ap, () => ' d’' + vars.a + ' à ');
  }
  text = text.replace(' ()', '');
  let from = 0;
  marks.forEach(m => { from = Math.max(0, text.indexOf(m, from)) + m.length; });
  const c = text.slice(from).search(/ ?:/);
  return { text: text, head: c < 0 ? '' : text.slice(0, from + c), n: vars.n };
}
/* Le message d'un tronçon intenable (sa cause dit pourquoi) : { text, head (le premier membre, avant « : »), n (le pourcentage, '' sans) } ; o : { t (le dictionnaire), speedText (km/h → texte dans l'unité affichée), fr, name (i → nom du point), margin } */
function rtmRedMsg(points, tm, i, o) {
  const r = tm.red[i], a = r.a;
  const nm = k => { const s = o.name(k); return typeof s === 'string' && s.trim() !== '' ? s.trim() : String(k); };
  const rr = rtmClock(rtmSecs(points[a].t) + r.actuel);
  const vars = { p: nm(i), h: rtmClock(tm.t[i]), a: nm(a), b: nm(i), r: rr, n: '', v: '', m: String(rtmMargin(o.margin)), d: '' };
  let key = 't.red.0';
  if (r.why === 'm') {
    key = 't.red.m'; vars.n = rtmPct(r.f, o.fr);
    const v = rtmCommon(tm, rtmFree(tm, a, i), r.f);
    if (v !== null) vars.v = o.speedText(v);
  } else if (r.why === 'lk') key = 't.red.lk';
  else if (r.why === 'lt') { key = 't.red.lt'; vars.d = rtmMmss(r.L); }
  else if (r.why === 'v0') { key = 't.red.v0'; vars.d = rtmMmss(r.L); }
  else if (r.why === 'ord') key = 't.red.ord';
  else if (r.why === 'vx') { key = 't.red.vx'; vars.v = o.speedText(r.v); }
  return rtmFinish(o.t(key, vars), vars, o, [vars.h]);
}
/* Le message d'une branche en erreur (la branche qui arrive au point i : rien ne dit sa vitesse, un de ses points n'a pas d'heure) : { text, head, n } comme rtmRedMsg ; o : le même objet */
function rtmGapMsg(points, tm, i, o) {
  const nm = k => { const s = o.name(k); return typeof s === 'string' && s.trim() !== '' ? s.trim() : String(k); };
  const vars = { a: nm(i - 1), b: nm(i), n: '' };
  return rtmFinish(o.t('t.red.gap', vars), vars, o, []);
}
/* Les messages des branches en erreur (une branche sans vitesse dont un point n'a pas d'heure) : une seule, son message (rtmGapMsg) ; deux ou plus, un seul message (t.red.gaps, {n} leur nombre) ; [] sans branche en erreur. o : le même objet */
function rtmGapList(points, tm, o) {
  const ix = [];
  tm.err.forEach((e, i) => { if (e) ix.push(i); });
  if (ix.length === 0) return [];
  if (ix.length === 1) return [rtmGapMsg(points, tm, ix[0], o)];
  const vars = { n: String(ix.length) };
  const m = rtmFinish(o.t('t.red.gaps', vars), vars, o, []);
  m.n = '';       /* le nombre n'est pas mis en gras : rtmRedHtml ne cherche rien */
  return [m];
}
/* Le message d'un tronçon orange (b = i) : « Heures verrouillées {a} {ha} → {b} {hb} : tenues à {n} ({v}) sur les {k} branches, dans la marge ±{m} % » ; une seule branche libre : « sur la branche » (t.amb.1) */
function rtmAmbMsg(points, tm, i, o) {
  const r = tm.amb[i], a = r.a;
  const nm = k => { const s = o.name(k); return typeof s === 'string' && s.trim() !== '' ? s.trim() : String(k); };
  const vars = { a: nm(a), b: nm(i), ha: rtmClock(tm.t[a]), hb: rtmClock(tm.t[i]), n: rtmPct(r.f, o.fr), v: '', k: String(r.free.length), m: String(rtmMargin(o.margin)) };
  const v = rtmCommon(tm, r.free, r.f);
  if (v !== null) vars.v = o.speedText(v);
  return rtmFinish(o.t(r.free.length === 1 ? 't.amb.1' : 't.amb', vars), vars, o, [vars.ha, vars.hb]);
}
/* Le message d'un tronçon orange au Datacard Generator (aucune vitesse) : « {p} à {h} : à tenir par les vitesses de {a} à {b} ({n}) ; appliquez-les au Route Planner. » */
function rtmAmbDgMsg(points, tm, i, o) {
  const r = tm.amb[i], a = r.a;
  const nm = k => { const s = o.name(k); return typeof s === 'string' && s.trim() !== '' ? s.trim() : String(k); };
  const vars = { p: nm(i), h: rtmClock(tm.t[i]), a: nm(a), b: nm(i), n: rtmPct(r.f, o.fr) };
  return rtmFinish(o.t('t.amb.dg', vars), vars, o, [vars.h]);
}
/* L'étiquette d'une branche libre d'un tronçon orange : « → 240 km/h (+9 %) » ; '' pour une autre branche */
function rtmLegLabel(tm, j, o) {
  const l = tm.legs[j];
  if (!l || l.amb === undefined) return '';
  return o.t('t.leg', { v: o.speedText(l.rec), n: rtmPct(tm.amb[l.amb].f, o.fr) });
}
/* Le message en HTML : le premier membre et le pourcentage en gras ; esc : l'échappement de l'outil */
function rtmRedHtml(m, esc) {
  const h = m.head, rest = m.text.slice(h.length);
  const j = m.n !== '' ? rest.indexOf(m.n) : -1;
  const tail = j < 0 ? esc(rest) : esc(rest.slice(0, j)) + '<b>' + esc(m.n) + '</b>' + esc(rest.slice(j + m.n.length));
  return (h !== '' ? '<b>' + esc(h) + '</b>' : '') + tail;
}
"""


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    txt = build_block()
    print(f"[OK] bloc des heures d'une route : {len(txt)} caractères")
