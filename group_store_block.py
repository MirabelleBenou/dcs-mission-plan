#!/usr/bin/env python3
"""Bloc « GROUPES PARTAGÉS (flight_set_v1) » : la fiche des groupes du Flight Leader, une seule source pour le Route Planner et le Flight Configurator.

Une clé de stockage, flight_set_v1, que les deux modules lisent et écrivent : { format: 'dcs-flight-set-v1', theatre, flights: [ groupe, … ] }.
Un groupe est le vol du Flight Configurator tel qu'il est dans son état (fcId, name, coalition, route, routeLink, units, …) ; toute clé inconnue d'un groupe
ou d'une unité est gardée telle quelle. Un groupe peut n'avoir aucune unité (units: []).

Une seule façon d'écrire : relire la clé, changer le seul groupe touché, écrire (gsPutFlight, gsRemoveFlight, gsSetTheatre). Seule gsReplaceAll écrit toute la liste.
Retirer un groupe (gsRemoveFlight) retire aussi sa datacard de datacard_state_v1 (gsDropCard) : un groupe supprimé l'est partout.
gsClearAll() : le « Tout effacer » des trois outils du Flight Leader (Flight Configurator, Route Planner, Datacard Generator), une seule fois pour les trois (voir plus bas).
Un échec d'écriture (stockage plein) appelle une fois par série d'échecs gsOnSaveFail() si le module la définit (son toast).
Une route porte, facultative, la date de la mission d'où elle vient (route.missionDate, AAAA-MM-JJ) : gsRouteCopy la recopie, gsMigrate la reprend de route_set_v1 ; magRouteDate (bloc de la déclinaison) la valide.
Une route porte aussi, facultatives, les heures que le pilote a posées (route.times, aux clés de route.points) : gsRouteTimes les tire des points d'une route, gsTimesClean les lit, gsTimeApply les repose sur un point,
gsRouteCopy les recopie ; rtmValid et rtmTlValid (bloc des heures d'une route) les valident. Aucun module n'écrit ni ne lit times autrement.
Un départ qui bouge est marqué sur le groupe (depFrom, gsDepMark) : le Flight Configurator, seul à lire la base de départ, consomme la marque ; elle n'entre pas dans le paquet.
Le premier et le dernier point d'une route prennent le nom de leur aérodrome (nextName, gsEndName, gsPassName) : la règle du Route Planner et du Datacard Generator.
Rien ici ne touche au DOM, à t() ni au réseau ; tout accès au stockage est en try/catch : sans stockage, l'écran marche.

gsMigrate(packFn) : au premier chargement de l'un des deux modules, la fiche est bâtie des groupes de fc_state_v1 puis des routes de route_set_v1 qui portent un lien
par nom ; packFn(route, théâtre) rend les points de la route au format du paquet (ou null : la route est laissée de côté).

Usage (par les builds) : from group_store_block import build_block ; texte = build_block()
"""

BLOCK_BEGIN = '/* ===== GROUPES PARTAGÉS (flight_set_v1) ===== */'
BLOCK_END = '/* ===== FIN DES GROUPES PARTAGÉS ===== */'

_JS = r"""
const KEY_FLIGHT_SET = 'flight_set_v1', KEY_FLIGHT_SET_BAD = 'flight_set_v1_illisible', FLIGHT_SET_FORMAT = 'dcs-flight-set-v1';
const GS_KEY_FC = 'fc_state_v1', GS_KEY_ROUTES = 'route_set_v1', GS_KEY_ROUTE = 'route_state_v1', GS_KEY_DG = 'datacard_state_v1', GS_KEY_LAYERS = 'route_layers_v1';
/* Les clés de contenu des trois outils du Flight Leader (Flight Configurator, Route Planner, Datacard Generator), écrites une seule fois : ce que le geste « Remplacer » (Exemple, ouverture d'un fichier) photographie
   pour « Restaurer », quel que soit l'outil où l'on est. Les groupes, leurs routes et calques, les datacards, le théâtre, les unités et les réglages de cap communs. Ni la langue, ni le thème, ni les replis.
   Ni les presets d'emport : fc_presets_v1 (Flight Configurator) est une bibliothèque personnelle, pas une clé de contenu ; elle n'entre dans aucune liste de clés ni portée de « Remplacer ». */
const GS_CONTENT_KEYS = ['fc_state_v1', 'flight_set_v1', 'flight_set_v1_illisible', 'route_set_v1', 'route_state_v1', 'route_layers_v1', 'datacard_state_v1', 'mp_theatre_v1', 'mp_units_v1', 'mp_nav_v1'];
/* Un geste « Remplacer » se termine par gsSettled : les autres outils ouverts dans la page suivent le geste par évènement « storage » et, après un court calme, réécrivent leurs copies (les datacards gardent la dernière copie de la route) ;
   « Restaurer » ne compare le stockage à ce qu'il était qu'une fois ce calme passé, sinon il se croirait devant des données changées. À rendre par run (replaceWithRestore attend la promesse) : run: () => { …; return gsSettled(); }. Faux (rien n'a changé) passe tel quel.
   Le calme est mesuré, pas supposé : aucune écriture des clés de contenu (GS_CONTENT_KEYS) pendant GS_CALM_MS, qu'elle vienne d'un autre outil (évènement « storage ») ou de cette page (le texte des clés relu toutes les GS_CALM_STEP_MS) ;
   il doit se retrouver à deux relectures de suite (une écriture qui tombe juste à l'échéance, comme la reprise du Route Planner après 400 ms, repart de zéro) ; au bout de GS_CALM_MAX_MS on continue comme avant, calme ou non. */
const GS_CALM_MS = 400, GS_CALM_MAX_MS = 3000, GS_CALM_STEP_MS = 50;
function gsSettled(r) {
  if (r === false) return false;
  return new Promise(res => {
    const t0 = Date.now(), vals = GS_CONTENT_KEYS.map(gsLsGet);
    let last = t0, calm = 0, tm = 0;
    const onSt = e => { if (e.key === null || GS_CONTENT_KEYS.indexOf(e.key) >= 0) last = Date.now(); };
    window.addEventListener('storage', onSt);
    const tick = () => {
      const now = Date.now();
      GS_CONTENT_KEYS.forEach((k, i) => { const v = gsLsGet(k); if (v !== vals[i]) { vals[i] = v; last = now; } });
      calm = now - last >= GS_CALM_MS ? calm + 1 : 0;
      if (calm >= 2 || now - t0 >= GS_CALM_MAX_MS) { window.removeEventListener('storage', onSt); res(r); return; }
      tm = setTimeout(tick, GS_CALM_STEP_MS);
    };
    tm = setTimeout(tick, GS_CALM_STEP_MS);
  });
}

function gsIsObj(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }
function gsLsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function gsLsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
function gsLsDel(k) { try { localStorage.removeItem(k); return true; } catch (e) { return false; } }
function gsJson(k) { try { const r = gsLsGet(k); return r === null ? null : JSON.parse(r); } catch (e) { return null; } }
/* Le JSON d'une valeur à clés triées : deux groupes égaux se comparent par leur texte, quel que soit l'ordre de leurs clés */
function gsStable(v) {
  return JSON.stringify(v, (k, x) => {
    if (!gsIsObj(x)) return x;
    const o = {};
    Object.keys(x).sort().forEach(n => { if (uiKeyOk(n)) o[n] = x[n]; });
    return o;
  });
}
/* Les canaux à imprimer sur la datacard d'un groupe : radioPrint, « type|poste|canal » → { on, label, mod }, une clé de groupe comme les autres (le Flight Configurator coche, le Datacard Generator coche, nomme et module ;
   le paquet de vol ne la porte pas). gsPrintNorm en rend une copie lisible : seules les entrées objets sont gardées, on est un booléen, label et mod des textes. */
function gsPrintNorm(o) {
  const r = {};
  if (gsIsObj(o)) Object.keys(o).forEach(k => {
    const e = o[k];
    if (uiKeyOk(k) && gsIsObj(e)) r[k] = { on: e.on === true, label: typeof e.label === 'string' ? e.label : '', mod: typeof e.mod === 'string' ? e.mod : '' };
  });
  return r;
}
/* La fusion des canaux d'une carte et de son groupe, une seule règle, partout où une carte est liée au groupe de la fiche (chargement du Datacard Generator et du Flight Configurator, relecture de la fiche, « Rattacher à un groupe »,
   ouverture d'un fichier de datacards : tout passe par gsApplyAll au Datacard Generator) : pour chaque entrée « type|poste|canal », le groupe gagne sur une entrée qu'il a ; une entrée que seule la carte a s'ajoute au groupe.
   Une entrée que seule la carte a ne compte que si elle porte quelque chose (cochée, nommée ou modulée) : une entrée vide, { on: false, label: '', mod: '' }, vaut une entrée absente. Rien ne s'enlève jamais au groupe.
   gsPrintMergeOf(radioPrint du groupe, radioSel de la carte) rend { print, added } sans rien écrire ; gsPrintMerge(cards, g) l'écrit pour chaque groupe de la fiche qui a une carte liée dans cards (gsId = fcId du groupe) : g est la fiche
   déjà lue (sinon elle est lue ici). Sans cards, les cartes sont lues dans datacard_state_v1 (le Flight Configurator). Rend vrai si un groupe a été écrit. */
function gsPrintMergeOf(grp, card) {
  const print = {};
  if (gsIsObj(grp)) Object.keys(grp).forEach(k => { if (uiKeyOk(k)) print[k] = grp[k]; });
  let added = 0;
  if (gsIsObj(card)) Object.keys(card).forEach(k => {
    const e = card[k];
    if (!uiKeyOk(k) || gsIsObj(print[k]) || !gsIsObj(e)) return;
    const n = { on: e.on === true, label: typeof e.label === 'string' ? e.label : '', mod: typeof e.mod === 'string' ? e.mod : '' };
    if (n.on || n.label !== '' || n.mod !== '') { print[k] = n; added++; }
  });
  return { print: print, added: added };
}
function gsPrintCards() { const d = gsJson(GS_KEY_DG); return gsIsObj(d) && Array.isArray(d.cards) ? d.cards : null; }
/* Le radioPrint d'un groupe tel que la fusion le donnerait, les cartes lues dans datacard_state_v1, sans rien écrire (le Flight Configurator part de lui pour une case cochée) */
function gsPrintBase(f) {
  const cards = gsPrintCards(), c = cards ? cards.find(x => gsIsObj(x) && x.gsId === f.fcId) : null;
  return gsPrintMergeOf(f.radioPrint, c ? c.radioSel : null).print;
}
function gsPrintMerge(cards, g) {
  if (cards === undefined) cards = gsPrintCards();
  if (!Array.isArray(cards)) return false;
  if (!g) g = gsRead();
  if (g === null) return false;
  let any = false;
  g.flights.forEach(f => {
    const c = cards.find(x => gsIsObj(x) && x.gsId === f.fcId && gsIsObj(x.radioSel));
    if (!c) return;
    const m = gsPrintMergeOf(f.radioPrint, c.radioSel);
    if (!m.added) return;
    const nf = JSON.parse(JSON.stringify(f));
    nf.radioPrint = m.print;
    if (gsPutFlight(nf)) any = true;
  });
  return any;
}
/* L'identifiant d'un groupe neuf : « f » et trois nombres aléatoires en base 36 */
function gsNewId() {
  try {
    const a = new Uint32Array(3);
    crypto.getRandomValues(a);
    return 'f' + Array.prototype.map.call(a, x => x.toString(36)).join('');
  } catch (e) { return 'f' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36); }
}
/* Un camp qui n'est ni rouge ni bleu est « aucun » ('') ; un nom se compare rogné des deux côtés, la casse compte */
function gsSide(c) { return c === 'red' || c === 'blue' ? c : ''; }
function gsNameKey(s) { return typeof s === 'string' ? s.trim() : ''; }

/* Les groupes d'un état v1 (fc_state_v1, fichier de travail) avec un fcId chacun, le même partout : un groupe sans fcId (ou dont le fcId est déjà pris) reçoit 'fv1' + son rang dans la liste ;
   une seule fonction, pour la migration (RP ou FC) et pour le FC qui lit l'état. Rend une copie de la liste (les groupes changés sont des copies), les entrées qui ne sont pas des objets sont gardées. */
function gsLegacyIds(list) {
  const seen = new Set();
  list.forEach(f => { if (gsIsObj(f) && typeof f.fcId === 'string' && f.fcId !== '') seen.add(f.fcId); });
  const used = new Set();
  return list.map((f, i) => {
    if (!gsIsObj(f)) return f;
    let id = typeof f.fcId === 'string' ? f.fcId : '';
    if (id === '' || used.has(id)) {
      id = 'fv1' + i;
      while (used.has(id) || (seen.has(id) && id !== f.fcId)) id += 'x';
      const g = {};
      Object.keys(f).forEach(k => { if (uiKeyOk(k)) g[k] = f[k]; });
      g.fcId = id;
      f = g;
    }
    used.add(id);
    return f;
  });
}

/* La fiche lue et vérifiée : { theatre, flights } ; clé absente ou illisible : null. Un groupe sans fcId, ou dont le fcId est déjà pris, est écarté. */
function gsRead() {
  const o = gsJson(KEY_FLIGHT_SET);
  if (!gsIsObj(o) || o.format !== FLIGHT_SET_FORMAT || !Array.isArray(o.flights)) return null;
  const seen = new Set(), flights = [];
  o.flights.forEach(f => {
    if (!gsIsObj(f) || typeof f.fcId !== 'string' || f.fcId === '' || seen.has(f.fcId)) return;
    seen.add(f.fcId);
    flights.push(f);
  });
  return { theatre: typeof o.theatre === 'string' ? o.theatre : '', flights: flights };
}
let GS_FAILED = false;
function gsNoteWrite(ok) {
  if (ok) { GS_FAILED = false; return; }
  if (GS_FAILED) return;
  GS_FAILED = true;
  try { if (typeof gsOnSaveFail === 'function') gsOnSaveFail(); } catch (e) { /* le toast est facultatif */ }
}
function gsWrite(theatre, flights) {
  const ok = gsLsSet(KEY_FLIGHT_SET, JSON.stringify({ format: FLIGHT_SET_FORMAT, theatre: typeof theatre === 'string' ? theatre : '', flights: flights }));
  gsNoteWrite(ok);
  return ok;
}
/* Les points d'une route lue brute (route_set_v1) au format du paquet, à la vitesse sol gs (km/h) ; null sans projection du théâtre. Un point sans coordonnées valides est écarté. */
function gsPackRoute(r, th, gs) {
  if (!Object.prototype.hasOwnProperty.call(TM_PARAMS, th)) return null;
  const o = {};
  (Array.isArray(r.points) ? r.points : []).filter(p => gsIsObj(p) && packValidCoord(p.lat, p.lon)).forEach((p, k) => { o[String(k + 1)] = packPoint(p, k, th, gs); });
  return o;
}
/* Les heures d'une route hors du Route Planner : times, à côté de points et aux mêmes clés : { « 1 » : { t, fixed, label, speed } }. Une heure n'est jamais posée dans un point (HQ copie au .miz toutes les clés d'un point du paquet).
   t : « HH:MM:SS » ; fixed : « locked » (p.tLock) ou « reference » (le pivot, la seule heure posée sans verrou) ; label : p.tl ; speed, ce que points ne dit pas de la branche qui arrive au point : « locked » (p.gsLock),
   « auto » (p.gsAuto), « unset » (ni vitesse au point ni vitesse par défaut : packSpeed y écrit 220). La copie d'un groupe ne porte que ce que le pilote a posé ; un t sans fixed (une heure calculée, ajoutée au paquet) est écarté à la lecture. */
const GS_TIME_FIXED = ['locked', 'reference'], GS_TIME_SPEEDS = ['locked', 'auto', 'unset'], GS_SPEED_DEFAULT = 220;
/* La vitesse par défaut brute d'un état du Route Planner (route_state_v1) : 0 quand son champ est vide, 220 quand l'état n'en dit rien */
function gsRawSpeed(st) { return gsIsObj(st) && typeof st.groundSpeed === 'number' && st.groundSpeed >= 0 ? st.groundSpeed : GS_SPEED_DEFAULT; }
/* Un times lu, contre les points d'un paquet ou d'une copie : seules les valeurs valides d'une clé de ces points restent, un seul « reference » (le premier), jamais de vitesse au point 1 (aucune branche n'y arrive) ; null s'il ne reste ni heure ni libellé */
function gsTimesClean(times, points) {
  if (!gsIsObj(times) || !gsIsObj(points)) return null;
  const o = {};
  let pivot = false, any = false;
  Object.keys(points).filter(k => /^\d+$/.test(k)).sort((a, b) => a - b).forEach((k, i) => {
    const s = Object.prototype.hasOwnProperty.call(times, k) ? times[k] : null, e = {};
    if (!gsIsObj(s)) return;
    if (GS_TIME_FIXED.indexOf(s.fixed) >= 0 && rtmValid(s.t) && !(s.fixed === 'reference' && pivot)) {
      e.t = s.t; e.fixed = s.fixed;
      if (s.fixed === 'reference') pivot = true;
    }
    if (rtmTlValid(s.label)) e.label = s.label.trim();
    if (i > 0 && GS_TIME_SPEEDS.indexOf(s.speed) >= 0) e.speed = s.speed;
    if (Object.keys(e).length) o[k] = e;
    if (e.t !== undefined || e.label !== undefined) any = true;
  });
  return any ? o : null;
}
/* Le times des points d'une route du Route Planner (points en lat, lon ; gsDefault : sa vitesse par défaut brute, 0 : aucune) : mêmes points écartés et même numérotation que gsPackRoute ; null sans heure posée ni libellé */
function gsRouteTimes(points, gsDefault) {
  const o = {}, keys = {};
  (Array.isArray(points) ? points : []).filter(p => gsIsObj(p) && packValidCoord(p.lat, p.lon)).forEach((p, k) => {
    const n = String(k + 1), own = typeof p.gs === 'number' && isFinite(p.gs) && p.gs > 0;
    keys[n] = true;
    o[n] = { t: p.t, fixed: p.tLock === true ? 'locked' : 'reference', label: p.tl, speed: own ? (p.gsAuto === true ? 'auto' : (p.gsLock === true ? 'locked' : '')) : (gsDefault > 0 ? '' : 'unset') };
  });
  return gsTimesClean(o, keys);
}
/* Une entrée de times (lue par gsTimesClean) reposée sur un point du Route Planner : t, tLock, tl, gsLock, gsAuto ; « unset » retire sa vitesse */
function gsTimeApply(p, e) {
  if (!gsIsObj(e)) return p;
  if (e.fixed) { p.t = e.t; if (e.fixed === 'locked') p.tLock = true; }
  if (e.label !== undefined) p.tl = e.label;
  if (e.speed === 'unset') { delete p.gs; delete p.gsLock; delete p.gsAuto; }
  else if (e.speed && p.gs > 0) p[e.speed === 'auto' ? 'gsAuto' : 'gsLock'] = true;
  return p;
}
/* La copie de route d'un groupe : { points } et, si la route a reçu une date de sa source (AAAA-MM-JJ lisible, magRouteDate du bloc de la déclinaison), missionDate ; si le pilote a posé des heures ou des libellés, times.
   La date et les heures suivent la route : toute copie en passe par ici. */
function gsRouteCopy(pts, date, times) {
  const r = { points: pts }, d = magRouteDate(date), tm = gsTimesClean(times, pts);
  if (d !== '') r.missionDate = d;
  if (tm) r.times = tm;
  return r;
}
/* Le départ d'une route a bougé : plus de 10 m entre l'ancien premier point et le neuf. gsDepMoved(old, pts) : old est le groupe avant l'écriture, pts les points qu'il va porter ; rend { from, to }
   (from null : le groupe n'avait pas de route), ou null. gsDepMark(nf, old, pts) pose alors sur nf la marque depFrom = { x, y } du départ d'avant (la première marque reste ; le départ revenu à 10 m d'elle
   l'efface). Le Flight Configurator, seul à lire la base de départ, la consomme ; elle n'entre jamais dans le paquet. Ce qui retire la route, ou l'écrit à neuf par un import, retire la marque. */
const GS_DEP_MOVE_M = 10;
function gsFirstPoint(pts) {
  if (!gsIsObj(pts)) return null;
  const k = Object.keys(pts).filter(x => /^\d+$/.test(x)).sort((a, b) => a - b)[0], p = k === undefined ? null : pts[k];
  return gsIsObj(p) && Number.isFinite(p.x) && Number.isFinite(p.y) ? { x: p.x, y: p.y } : null;
}
function gsApart(a, b) { return !a || !b || Math.hypot(a.x - b.x, a.y - b.y) > GS_DEP_MOVE_M; }
function gsDepMoved(old, pts) {
  const to = gsFirstPoint(pts), from = gsFirstPoint(old && old.route ? old.route.points : null);
  return to && gsApart(from, to) ? { from: from, to: to } : null;
}
function gsDepMark(nf, old, pts) {
  const m = gsDepMoved(old, pts);
  if (!m) return;
  if (!Object.prototype.hasOwnProperty.call(nf, 'depFrom')) nf.depFrom = m.from;
  else if (nf.depFrom && !gsApart(nf.depFrom, m.to)) delete nf.depFrom;
}
/* Les aérodromes voisins. gsAirfield(list, p) : l'aérodrome { x, y, … } de list le plus proche de p, à 3 000 m au plus, ou null. gsDepField(list, p, o) : celui où est le départ p d'un groupe venu de l'aérodrome o (null : d'aucun).
   Tant que p reste à 3 000 m au plus de o, un autre ne le remplace que si p est posé à 500 m au plus de lui, et plus près que de o. */
const GS_AF_REACH_M = 3000, GS_AF_ON_M = 500;
function gsAirfield(list, p) {
  let best = null, near = GS_AF_REACH_M;
  if (p) list.forEach(a => { const d = Math.hypot(a.x - p.x, a.y - p.y); if (d <= near) { best = a; near = d; } });
  return best;
}
function gsDepField(list, p, o) {
  const m = gsAirfield(list, p);
  if (!o || m === o) return m;
  const far = Math.hypot(o.x - p.x, o.y - p.y);
  if (far > GS_AF_REACH_M) return m;
  const d = m ? Math.hypot(m.x - p.x, m.y - p.y) : Infinity;
  return d <= GS_AF_ON_M && d < far ? m : o;
}
/* Le nom des extrémités d'une route. WP<k> : le plus petit entier k ≥ rank qu'aucun point ne porte déjà sous la forme WP<k> */
function nextName(points, rank) {
  const used = {};
  points.forEach(p => { used[p.name] = true; });
  let k = rank > 0 ? rank : 0;
  while (used['WP' + k]) k++;
  return 'WP' + k;
}
function gsNameFold(s) { return typeof s === 'string' ? s.trim().toLowerCase() : ''; }       /* les noms se comparent sans casse ni espaces de bord */
/* gsEndName(list, name, was, now, free) : le nom d'un point d'extrémité posé en now ({ x, y } ; was : sa position d'avant, null s'il vient d'être ajouté ; free : le nom numéroté à prendre s'il le faut) ;
   list : tous les aérodromes { name, x, y } du théâtre. Le nom est automatique s'il est WP<nombre> ou celui d'un aérodrome à 3 000 m au plus de was ; sinon il a été tapé et il est rendu tel quel. */
function gsEndName(list, name, was, now, free) {
  const key = gsNameFold(name), numbered = /^wp\d+$/.test(key);
  const worn = was ? list.find(a => gsNameFold(a.name) === key && Math.hypot(a.x - was.x, a.y - was.y) <= GS_AF_REACH_M) || null : null;
  if (!numbered && !worn) return name;
  const to = gsDepField(list, now, worn || gsAirfield(list, was));
  if (to) return gsNameFold(to.name) === key ? name : to.name.toUpperCase();
  return worn ? free : name;
}
/* gsPassName(list, name, at, free) : le point en at était le dernier et la route continue ; il ne garde le nom d'un aérodrome à 3 000 m au plus que s'il en est à 500 m au plus */
function gsPassName(list, name, at, free) {
  const key = gsNameFold(name);
  return list.some(a => { const d = Math.hypot(a.x - at.x, a.y - at.y); return gsNameFold(a.name) === key && d > GS_AF_ON_M && d <= GS_AF_REACH_M; }) ? free : name;
}
/* Seule la migration fait naître la fiche : une écriture sur une fiche absente la fait d'abord ; si la migration ne peut pas écrire, l'écriture rend faux et rien n'est écrit. */
let GS_PACKER = null;
function gsEnsure() {
  if (gsRead() !== null) return true;
  gsMigrate(GS_PACKER);
  return gsRead() !== null;
}
/* Remplace le groupe de même fcId (à sa place) ou ajoute f à la fin ; relit d'abord. Vrai si la fiche porte f à la fin (écrite, ou déjà identique). */
function gsPutFlight(f) {
  if (!gsIsObj(f) || typeof f.fcId !== 'string' || f.fcId === '') return false;
  if (!gsEnsure()) return false;
  const g = gsRead();
  const i = g.flights.findIndex(x => x.fcId === f.fcId);
  if (i >= 0) {
    if (gsStable(g.flights[i]) === gsStable(f)) return true;
    g.flights[i] = f;
  } else g.flights.push(f);
  return gsWrite(g.theatre, g.flights);
}
/* La datacard d'un groupe retiré : les cartes de datacard_state_v1 qui portent son fcId (gsId) sont retirées ; le reste du document est gardé tel quel (ses réglages, ses autres cartes).
   Un document absent ou illisible n'est pas touché. Les modules qui montrent des datacards se relisent par l'évènement « storage » de la clé. */
function gsDropCard(fcId) {
  const d = gsJson(GS_KEY_DG);
  if (!gsIsObj(d) || !Array.isArray(d.cards)) return false;
  const n = d.cards.filter(c => !(gsIsObj(c) && c.gsId === fcId));
  if (n.length === d.cards.length) return false;
  d.cards = n;
  return gsLsSet(GS_KEY_DG, JSON.stringify(d));
}
function gsRemoveFlight(fcId) {
  if (!gsEnsure()) return false;
  const g = gsRead();
  const n = g.flights.filter(x => x.fcId !== fcId);
  if (n.length === g.flights.length) return true;
  if (!gsWrite(g.theatre, n)) return false;
  gsDropCard(fcId);       /* la fiche d'abord : sans elle, la datacard reste */
  return true;
}
function gsSetTheatre(th) {
  if (!gsEnsure()) return false;
  const g = gsRead();
  if (g.theatre === th) return true;
  return gsWrite(th, g.flights);
}
/* Écrit tout : l'ouverture d'un fichier de travail du Flight Configurator */
function gsReplaceAll(theatre, flights) {
  return gsWrite(theatre, flights.filter(gsIsObj));
}

/* La migration : la fiche n'existe pas encore (ou ne se lit pas).
   1. les groupes de fc_state_v1 (avec leur fcId) et son théâtre ; à défaut le théâtre de route_state_v1 ; à défaut '' ;
   2. dans l'ordre de route_set_v1, chaque route du théâtre de la fiche (son champ theatre, sinon celui de route_state_v1 : routeTheatre) qui porte un lien par nom (flight) : les groupes de même nom rogné (casse exacte) et même camp :
      un seul, sans route : il la prend ; un seul qui a déjà une route : rien ; aucun : un groupe neuf sans unité ; plusieurs : rien.
      Pas de route retenue sans théâtre commun : le théâtre de la fiche et celui de route_state_v1 doivent être le même ;
   3. écrit la fiche (même vide), puis, seulement si elle est écrite, réécrit fc_state_v1 en { v: 2, sel } (plus mine, sauf celui d'un état d'avant qui y était, que le Flight Configurator verse à fc_presets_v1) : un stockage plein laisse fc_state_v1 tel qu'il est. route_set_v1 n'est pas touché.
   Une fiche qui existe sans se lire est recopiée sous flight_set_v1_illisible (une seule fois) avant d'être remplacée ; si la copie échoue, rien n'est remplacé.
   Un échec pose gsMigrateFailed dans fc_state_v1 ; une migration retentée ne fait alors que l'étape 1 (les liens par nom ne sont posés qu'au premier essai réussi d'un module qui n'a jamais échoué).
   Rend vrai si la fiche a été écrite. */
function gsMigrateFail() {
  /* le premier échec est noté dans fc_state_v1 : une migration retentée ne refait pas l'étape 2 */
  const fc = gsJson(GS_KEY_FC);
  if (gsIsObj(fc) && fc.gsMigrateFailed !== true) gsLsSet(GS_KEY_FC, JSON.stringify(Object.assign(uiCopy(fc), { gsMigrateFailed: true })));
  return false;
}
function gsMigrate(packFn) {
  if (typeof packFn === 'function') GS_PACKER = packFn;
  if (gsRead() !== null) return false;
  const bad = gsLsGet(KEY_FLIGHT_SET);       // une fiche qui existe mais ne se lit pas : sa valeur est gardée telle quelle, une seule fois, avant d'être remplacée ; sans copie, pas de remplacement
  if (bad !== null && gsLsGet(KEY_FLIGHT_SET_BAD) === null && !gsLsSet(KEY_FLIGHT_SET_BAD, bad)) { gsNoteWrite(false); return gsMigrateFail(); }
  const fc = gsJson(GS_KEY_FC), st = gsIsObj(fc) && gsIsObj(fc.state) ? fc.state : null;
  const retry = gsIsObj(fc) && fc.gsMigrateFailed === true;       // un premier essai a échoué : seulement l'étape 1
  const rs = gsJson(GS_KEY_ROUTE), rsTheatre = gsIsObj(rs) && typeof rs.theatre === 'string' ? rs.theatre : '';
  const flights = [], seen = new Set();
  if (st && Array.isArray(st.flights)) gsLegacyIds(st.flights).forEach(f => {
    if (!gsIsObj(f)) return;
    seen.add(f.fcId);
    flights.push(f);
  });
  const theatre = st && typeof st.theatre === 'string' && st.theatre !== '' ? st.theatre : rsTheatre;
  const set = gsJson(GS_KEY_ROUTES);
  if (!retry && theatre !== '' && theatre === rsTheatre && gsIsObj(set) && Array.isArray(set.routes) && typeof packFn === 'function') {
    set.routes.forEach(r => {
      if (!gsIsObj(r) || !gsIsObj(r.flight) || typeof r.rid !== 'string' || !/^[a-z0-9]{6,32}$/.test(r.rid)) return;
      if (routeTheatre(r, rsTheatre) !== theatre) return;       /* une route d'un autre théâtre (masquée au Route Planner) ne se lie à aucun groupe : elle n'est pas de ce théâtre */
      const name = gsNameKey(r.flight.groupName), side = gsSide(r.flight.coalition);
      if (name === '') return;
      const hits = flights.filter(f => gsNameKey(f.name) === name && gsSide(f.coalition) === side);
      if (hits.length > 1 || (hits.length === 1 && hits[0].route)) return;
      let pts = null;
      try { pts = packFn(r, theatre); } catch (e) { pts = null; }
      if (!gsIsObj(pts)) return;
      const link = { rid: r.rid, name: typeof r.name === 'string' ? r.name : '' };
      const route = gsRouteCopy(pts, r.missionDate, gsRouteTimes(r.points, gsRawSpeed(rs)));
      if (hits.length === 1) { hits[0].route = route; hits[0].routeLink = link; }
      else flights.push({ fcId: gsNewId(), name: r.flight.groupName, coalition: side, route: route, routeLink: link, units: [] });
    });
  }
  if (!gsWrite(theatre, flights)) return gsMigrateFail();
  if (gsIsObj(fc)) {
    const sel = st && gsIsObj(st.sel) ? st.sel : (gsIsObj(fc.sel) ? fc.sel : { f: 0, u: 0 });
    const out = { v: 2, sel: sel };
    if (gsIsObj(fc.mine)) out.mine = fc.mine;       /* les presets d'un état d'avant restent tels quels s'ils y étaient ; jamais de mine vide */
    gsLsSet(GS_KEY_FC, JSON.stringify(out));
  }
  return true;
}

/* « Tout effacer » des trois outils du Flight Leader : ce qui est effacé, ce qui reste.
   Effacé : les groupes (flight_set_v1 : une fiche vide, son théâtre gardé ; fc_state_v1 : la sélection revient au premier groupe), les routes de tous les théâtres (route_set_v1 retirée), la route, ses références
   et sa date (route_state_v1), les calques (route_layers_v1 retirée), toutes les datacards (datacard_state_v1 : aucune carte), libres et liées.
   Reste : les presets d'emport (fc_presets_v1), les réglages de route_state_v1 (théâtre, unités, cap, vitesse, boîtes, affichage), le mode et le théâtre du document des datacards, mp_theatre_v1, mp_units_v1, mp_nav_v1,
   la langue, le thème, les replis, l'affichage ; HQ (mission_snapshot_v1), le Briefing Generator, Recon Station et wing_config_v1 ne sont jamais touchés. La copie d'anciens groupes qu'un module a gardée de la fiche
   (flight_set_v1_illisible) est retirée aussi : un groupe effacé ne doit pas revenir de là. Les marques de la trame du Flight Leader (trame_fl_v1 : les étapes cochées, les gestes) sont retirées aussi : le travail effacé ne laisse pas d'étapes faites ; celles du Mission Commander (trame_mc_v1) restent : ces trois outils sont ceux du Flight Leader.
   Les clés qui se lisent s'écrivent d'abord, la fiche en dernier : un module qui suit les évènements « storage » relit les groupes une fois le reste en place. Rend faux si une écriture a échoué. */
function gsClearAll() {
  let ok = true;
  const set = (k, v) => { if (!gsLsSet(k, v)) ok = false; };
  const del = k => { if (gsLsGet(k) !== null && !gsLsDel(k)) ok = false; };
  del(GS_KEY_ROUTES);
  del(GS_KEY_LAYERS);
  del(KEY_FLIGHT_SET_BAD);
  del('trame_fl_v1');       // les étapes cochées de la trame de l'accueil (lot mp-retex-lde-trame) : le travail est effacé, ses marques aussi
  const rs = gsJson(GS_KEY_ROUTE);
  if (gsIsObj(rs)) { rs.name = ''; rs.points = []; rs.refs = []; delete rs.missionDate; set(GS_KEY_ROUTE, JSON.stringify(rs)); }
  else del(GS_KEY_ROUTE);
  const dg = gsJson(GS_KEY_DG);
  if (gsIsObj(dg)) { dg.cards = []; set(GS_KEY_DG, JSON.stringify(dg)); }
  else del(GS_KEY_DG);
  const fc = gsJson(GS_KEY_FC);
  if (gsIsObj(fc)) { const out = { v: 2, sel: { f: 0, u: 0 } }; if (gsIsObj(fc.mine)) out.mine = fc.mine; set(GS_KEY_FC, JSON.stringify(out)); }       // mine seulement s'il y était (état d'avant) : les presets sont dans fc_presets_v1
  const g = gsRead();
  if (!gsWrite(g ? g.theatre : '', [])) ok = false;
  return ok;
}
"""


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    txt = build_block()
    print(f"[OK] bloc des groupes partagés : {len(txt)} caractères")
