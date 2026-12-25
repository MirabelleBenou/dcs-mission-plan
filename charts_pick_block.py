#!/usr/bin/env python3
"""Bloc « CHARTS À CHOISIR » : la fenêtre « + Charts… », celle des pages de DCS Airfield Charts que sert l'hôte de la suite (contrat dcs-fiches-v1),
écrite une fois et injectée telle quelle dans le Flight Configurator (kneeboard) et le Briefing Generator (charts du briefing).

Trois textes, identiques à l'octet dans les deux dist/ :
  build_block() — le script : l'adresse et le format de l'index, son cache (un échec n'est pas retenu ; un 404 est un index vide, « pas encore de charts », retenu), les pages
                  d'une fiche, la liste de tous les terrains du théâtre (sans saisie, tous ; la recherche, nom ou OACI sans accents, la filtre ; sans plafond ; les terrains sans
                  chart en lignes grisées .kb-acx, où rien ne se choisit), les terrains des théâtres (hélistations et OACI, lus dans airfields.json et airfield_icao.json), le corps de la fenêtre, ses trois gestes
                  (le terrain, une page, la recherche), les vignettes des pages, la lecture d'une page en Blob, les textes (fr/en) et les noms des quatorze théâtres
  build_css()   — la feuille : .ui-panel.kb-acp et les classes kb-ac* (le panneau, la liste des terrains, ses lignes grisées .kb-acx, le compte .kb-account, les pages, la case)
  verify(html, th_fr=None, th_en=None) — le garde-fou de build, dans la page de chaque outil

Noms gardés : les classes kb-ac*, kb-account, #kb-q, data-kbf (le terrain : toutes ses pages cochées ; absent des lignes .kb-acx), data-kbap (une page), les clés kb.ac.* (les textes du bloc).

Ce que l'outil apporte : le titre de la fenêtre (cpT('kb.ac.title')), le bouton « Ajouter », ce qu'on fait des pages choisies, la fermeture. Le bloc ne dessine ni ne ferme la fenêtre.

Ce que le bloc attend de la page, et rien d'autre (le verify le contrôle) :
  - PUBLIC_TILES, de public_host_block.py (une const, avant le bloc) ;
  - uiKeyOk() et uiJoin(), de ui_block.py ;
  - CURRENT_LANG ('fr' | 'en'), la variable que les deux outils tiennent déjà (à défaut, <html lang>), lue à chaque appel ;
  - les classes de la fenêtre de suite (ui-field, ui-lbl, ui-row, ui-in, ui-note, ui-avert, de ui_block.py) et les jetons des thèmes (--amber, --olive, --paper, --paper-light, --ink, --f-ui, --f-typewriter).
Il n'appelle ni t(), ni tf(), ni esc(), ni showToast(), ni aucune autre fonction ou globale d'un outil, et n'a pas d'état hors de ses constantes CP_*.

L'état de la fenêtre est un objet md que l'outil crée par cpNew(théâtre) et complète : { th, q, idx, err, fiche, sel } (sel : un Set d'index de pages) ; l'outil y ajoute
ce qui lui est propre (busy, title, …). Les fonctions du bloc :
  cpTheatreOf(id)        l'id s'il est l'un des quatorze théâtres, sinon 'Caucasus' (la règle commune)
  cpNew(th)              l'état d'une fenêtre neuve
  cpLoad(md, live, render) lit l'index du théâtre ; live() dit si la fenêtre est encore celle-là ; render() la redessine (le focus va à la recherche)
  cpBody(md)             le HTML du corps de la fenêtre
  cpBind(body, host)     les trois gestes sur l'élément du corps : host = { md: () => l'état de la fenêtre ouverte ou null, render: () => redessiner, change: () => la sélection a changé }
  cpCount(md)            le nombre de pages cochées
  cpSelected(md)         [{ i, p }] : les pages cochées, dans l'ordre des pages
  cpImg(url)             une vignette (<img>) à poser dans un cadre .kb-acpp : transparente tant qu'elle n'est pas là, retirée si elle échoue
  cpThumbs(md, root)     après chaque dessin de cpBody : pose les vignettes du terrain choisi dans ses cadres ; les images déjà créées sont reprises (md.thumbs), aucune redemandée
  cpUrl(th, p)           l'adresse d'une page
  cpBlob(th, p)          la page en Blob (une réponse refusée lève une erreur)
  cpPageTitle(p, i)      le titre d'une page, ou son numéro
  cpEdition(md)          l'édition de l'index
  cpT(clé), cpTf(clé, …) un texte du bloc, dans la langue de la page

Usage (par les builds) : from charts_pick_block import build_block, build_css, verify
"""

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

BLOCK_BEGIN = '/* ===== CHARTS À CHOISIR (« + Charts… ») ===== */'
BLOCK_END = '/* ===== FIN DES CHARTS À CHOISIR ===== */'
CSS_BEGIN = '/* ===== CHARTS À CHOISIR : feuille ===== */'
CSS_END = '/* ===== FIN DE LA FEUILLE DES CHARTS À CHOISIR ===== */'

# Les quatorze théâtres du Route Planner, dans leur ordre, et leur nom dans chaque langue (les mêmes que les clés th.* du Flight Configurator, que son verify compare)
THEATRES = ['Caucasus', 'GermanyCW', 'Syria', 'PersianGulf', 'Normandy', 'TheChannel', 'Nevada', 'MarianaIslands', 'MarianaIslandsWWII', 'Kola', 'SinaiMap', 'Iraq', 'Afghanistan', 'Falklands']
TH_NAMES = {
    'fr': {'Afghanistan': 'Afghanistan', 'Caucasus': 'Caucase', 'Falklands': 'Atlantique Sud', 'GermanyCW': 'Allemagne (guerre froide)', 'Iraq': 'Irak', 'Kola': 'Kola',
           'MarianaIslands': 'Mariannes', 'MarianaIslandsWWII': 'Mariannes 1944', 'Nevada': 'Nevada', 'Normandy': 'Normandie', 'PersianGulf': 'Golfe Persique',
           'SinaiMap': 'Sinaï', 'Syria': 'Syrie', 'TheChannel': 'Manche'},
    'en': {'Afghanistan': 'Afghanistan', 'Caucasus': 'Caucasus', 'Falklands': 'South Atlantic', 'GermanyCW': 'Cold War Germany', 'Iraq': 'Iraq', 'Kola': 'Kola',
           'MarianaIslands': 'Mariana Islands', 'MarianaIslandsWWII': 'Mariana Islands WWII', 'Nevada': 'Nevada', 'Normandy': 'Normandy', 'PersianGulf': 'Persian Gulf',
           'SinaiMap': 'Sinai', 'Syria': 'Syria', 'TheChannel': 'The Channel'},
}

# Les textes, au caractère près (ceux du Flight Configurator). of.v / of.c : « d’ » devant une voyelle, « de » sinon (le français ; l'anglais n'a rien).
TEXTS = {
    'fr': {
        'kb.ac.title': 'Pages de DCS Airfield Charts',
        'kb.ac.head': '{0} · édition {1}, servie par l’hôte de la suite',
        'kb.ac.field': 'Terrain',
        'kb.ac.ph': 'Nom ou indicatif OACI',
        'kb.ac.af': 'aérodrome',
        'kb.ac.heli': 'hélistation',
        'kb.ac.pages': 'Pages {0}{1}',
        'kb.ac.of.v': 'd’',
        'kb.ac.of.c': 'de ',
        'kb.ac.fail': 'Les pages de Charts ne se lisent pas (hôte injoignable ou index illisible).',
        'kb.ac.nochart':  'sans chart',
        'kb.ac.none':     '{0} · pas encore de charts pour ce théâtre',
        'kb.ac.count':    '{0} terrains, {1} avec charts',
    },
    'en': {
        'kb.ac.title': 'DCS Airfield Charts pages',
        'kb.ac.head': '{0} · edition {1}, served by the suite’s host',
        'kb.ac.field': 'Field',
        'kb.ac.ph': 'Name or ICAO code',
        'kb.ac.af': 'airfield',
        'kb.ac.heli': 'heliport',
        'kb.ac.pages': '{1} pages',
        'kb.ac.of.v': '',
        'kb.ac.of.c': '',
        'kb.ac.fail': 'The Charts pages cannot be read (host unreachable or unreadable index).',
        'kb.ac.nochart':  'no chart',
        'kb.ac.none':     '{0} · no charts for this theatre yet',
        'kb.ac.count':    '{0} fields, {1} with charts',
    },
}

_CSS = r"""
.ui-panel.kb-acp { width: 560px; }
.kb-acpc input { flex: none; width: 18px; height: 18px; margin: 0; accent-color: var(--amber); }
.kb-achead { margin: 0 0 10px; font-family: var(--f-typewriter); font-size: 13px; line-height: 1.45; color: var(--paper); }
.kb-acl { list-style: none; margin: 8px 0 0; padding: 0; border: 1px solid var(--olive); max-height: 264px; overflow-y: auto; }
.kb-acf { box-sizing: border-box; display: flex; width: 100%; min-height: 44px; align-items: center; justify-content: space-between; gap: 6px 12px; flex-wrap: wrap; padding: 4px 12px; background: none; border: 0; border-left: 3px solid transparent; border-radius: 0; color: var(--paper-light); font-family: var(--f-ui); font-size: 13px; text-align: left; cursor: pointer; }
.kb-acf:hover { background: rgba(255,255,255,.05); }
.kb-acf[aria-pressed="true"] { background: var(--olive); border-left-color: var(--amber); }
.kb-ack { font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); }
.kb-acx { box-sizing: border-box; display: flex; width: 100%; min-height: 44px; align-items: center; justify-content: space-between; gap: 6px 12px; flex-wrap: wrap; padding: 4px 12px; border-left: 3px solid transparent; font-family: var(--f-ui); font-size: 13px; color: var(--paper); cursor: default; }
.kb-acx .kb-ack { color: var(--paper-dark); }
.kb-acp .kb-account { margin: 0 0 10px; }
.kb-acp-l { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px; }
.kb-acpg { display: flex; flex-direction: column; align-items: center; gap: 6px; cursor: pointer; }
.kb-acpp { position: relative; box-sizing: border-box; width: 84px; height: 119px; display: flex; align-items: flex-end; justify-content: center; padding: 0 4px 6px; border: 2px solid var(--amber); background: var(--paper-light); color: var(--ink); font-family: var(--f-ui); font-weight: 700; font-size: 12px; text-align: center; overflow-wrap: anywhere; }
.kb-acpp img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
.kb-acpp img.kb-acok { background: var(--paper-light); }
.kb-acpc { display: flex; align-items: center; gap: 6px; min-height: 44px; font-family: var(--f-ui); font-size: 13px; color: var(--paper-light); }
.kb-acerr { margin: 0; }
"""

_JS = r"""
const CP_FICHES = PUBLIC_TILES + 'fiches/', CP_FICHES_FORMAT = 'dcs-fiches-v1';
// Les terrains des théâtres : les hélistations (airfields.json) et les indicatifs OACI (airfield_icao.json), pour la recherche
const CP_AF = @@CP_AF@@;
const CP_TEXTS = @@CP_TEXTS@@;
const CP_THEATRES = @@CP_THEATRES@@;
const CP_TH_NAMES = @@CP_TH_NAMES@@;
// théâtre → promesse de l'index (une fois par session, retirée sur un échec)
const CP_IDX = new Map();

function cpLang() {
  let l = '';
  try { l = typeof CURRENT_LANG !== 'undefined' ? CURRENT_LANG : ''; } catch (e) { l = ''; }
  if (l !== 'fr' && l !== 'en') l = (document.documentElement.lang || 'fr').slice(0, 2).toLowerCase();
  return l === 'en' ? 'en' : 'fr';
}
function cpT(key) { const v = CP_TEXTS[cpLang()][key]; return v === undefined ? key : v; }
function cpTf(key, ...args) { return cpT(key).replace(/\{(\d+)\}/g, (m, i) => (Number(i) < args.length ? String(args[i]) : m)); }
function cpEsc(s) { return String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function cpObj(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }
function cpHas(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
function cpStr(v) { return typeof v === 'string' ? v : ''; }
function cpTheatreOf(id) { return typeof id === 'string' && CP_THEATRES.indexOf(id) >= 0 ? id : 'Caucasus'; }
function cpThName(id) { return CP_THEATRES.indexOf(id) >= 0 ? CP_TH_NAMES[cpLang()][id] : String(id); }
function cpPre(name) { return cpT(/^[AEIOUY]/.test(String(name).normalize('NFD').charAt(0).toUpperCase()) ? 'kb.ac.of.v' : 'kb.ac.of.c'); }

// L'index d'un théâtre (dcs-fiches-v1), lu par l'hôte de la suite ; un 404 est l'index vide (none : pas encore de charts), retenu ; tout autre échec n'est pas retenu
function cpIndex(th) {
  if (CP_IDX.has(th)) return CP_IDX.get(th);
  let p;
  try {
    p = fetch(CP_FICHES + encodeURIComponent(th) + '/index.json', { cache: 'no-cache' })
      .then(r => { if (r.status === 404) return { format: CP_FICHES_FORMAT, edition: '', fiches: {}, none: true }; if (!r.ok) throw new Error('http'); return r.json(); })
      .then(j => { if (!cpObj(j) || j.format !== CP_FICHES_FORMAT || !cpObj(j.fiches)) throw new Error('format'); return j; });
  } catch (e) { p = Promise.reject(e); }
  CP_IDX.set(th, p);
  p.catch(() => { if (CP_IDX.get(th) === p) CP_IDX.delete(th); });
  return p;
}
// Les pages utilisables d'une fiche : titre et fichier en texte (le cadre d'une hélistation n'est pas lu : la page se prend entière)
function cpPages(entry) {
  if (!cpObj(entry) || !Array.isArray(entry.pages)) return [];
  return entry.pages.filter(p => cpObj(p) && typeof p.fichier === 'string' && p.fichier.trim() !== '').map(p => ({ titre: cpStr(p.titre), fichier: p.fichier.trim() }));
}
function cpNorm(x) { return String(x).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
function cpHeli(th, name) { const a = cpHas(CP_AF, th) ? CP_AF[th] : null; return !!a && a.h.indexOf(name) >= 0; }
function cpIcao(th, name) { const a = cpHas(CP_AF, th) ? CP_AF[th] : null; return a && cpHas(a.icao, name) ? a.icao[name] : ''; }
// Tous les terrains du théâtre (aérodromes, hélistations, clés de l'index), sans doublon, triés, filtrés par la saisie (nom ou OACI) ; sans saisie, tous
function cpAll(md) {
  const a = cpHas(CP_AF, md.th) ? CP_AF[md.th] : null, seen = new Set(), out = [];
  (a ? a.a.concat(a.h) : []).concat(md.idx ? Object.keys(md.idx.fiches) : []).forEach(n => { if (!seen.has(n)) { seen.add(n); out.push(n); } });
  return out.sort((x, y) => x.localeCompare(y));
}
function cpHasChart(md, n) { return !!md.idx && uiKeyOk(n) && cpHas(md.idx.fiches, n) && cpPages(md.idx.fiches[n]).length > 0; }
function cpFound(md) {
  const q = cpNorm(md.q.trim());
  if (!md.idx) return [];
  return cpAll(md).filter(n => !q || cpNorm(n).indexOf(q) >= 0 || cpNorm(cpIcao(md.th, n)).indexOf(q) >= 0);
}
function cpNew(th) { return { th: th, q: '', idx: null, err: false, fiche: '', sel: new Set() }; }
function cpBody(md) {
  if (md.err) return `<p class="ui-avert kb-acerr" role="alert">${cpEsc(cpT('kb.ac.fail'))}</p>`;
  if (!md.idx) return `<p class="ui-note">…</p>`;
  const found = cpFound(md), pages = md.fiche ? cpPages(md.idx.fiches[md.fiche]) : [];
  const all = cpAll(md), list = found.map(n => {
    if (!cpHasChart(md, n)) return `<li><div class="kb-acx" aria-disabled="true"><span class="kb-acn">${cpEsc(n)}</span><span class="kb-ack">${cpEsc(uiJoin([cpT(cpHeli(md.th, n) ? 'kb.ac.heli' : 'kb.ac.af'), cpIcao(md.th, n), cpT('kb.ac.nochart')]))}</span></div></li>`;
    const ps = cpPages(md.idx.fiches[n]).map(p => p.titre).filter(Boolean).join(', ');
    return `<li><button type="button" class="kb-acf" data-kbf="${cpEsc(n)}" aria-pressed="${n === md.fiche}"><span class="kb-acn">${cpEsc(n)}</span><span class="kb-ack">${cpEsc(uiJoin([cpT(cpHeli(md.th, n) ? 'kb.ac.heli' : 'kb.ac.af'), ps]))}</span></button></li>`;
  }).join('');
  return `<div class="kb-achead">${cpEsc(md.idx.none ? cpTf('kb.ac.none', cpThName(md.th)) : cpTf('kb.ac.head', cpThName(md.th), cpStr(md.idx.edition).trim() || '—'))}</div>
    ${all.length ? `<p class="ui-note kb-account">${cpEsc(cpTf('kb.ac.count', all.length, all.filter(n => cpHasChart(md, n)).length))}</p>` : ''}
    <div class="ui-field"><label class="ui-lbl" for="kb-q">${cpEsc(cpT('kb.ac.field'))}</label><div class="ui-row"><input class="ui-in" id="kb-q" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" value="${cpEsc(md.q)}" placeholder="${cpEsc(cpT('kb.ac.ph'))}"></div>
    ${list ? `<ul class="kb-acl">${list}</ul>` : ''}</div>
    ${md.fiche ? `<div class="ui-field"><span class="ui-lbl">${cpEsc(cpTf('kb.ac.pages', cpPre(md.fiche), md.fiche))}</span><div class="kb-acp-l">${pages.map((p, i) =>
      `<label class="kb-acpg"><span class="kb-acpp">${cpEsc(p.titre)}</span><span class="kb-acpc"><input type="checkbox" data-kbap="${i}"${md.sel.has(i) ? ' checked' : ''}> ${cpEsc(p.titre || String(i + 1))}</span></label>`).join('')}</div></div>` : ''}`;
}
// L'index lu à l'ouverture : la fenêtre se redessine avec lui (le focus va à la recherche) ou, sur un échec, avec le message ; live() dit si la fenêtre est encore celle-là
function cpLoad(md, live, render) {
  cpIndex(md.th).then(idx => { if (!live()) return; md.idx = idx; render(); const q = document.getElementById('kb-q'); if (q) q.focus({ preventScroll: true }); },
    () => { if (!live()) return; md.err = true; render(); });
}
function cpCount(md) { return md.fiche ? md.sel.size : 0; }
function cpEdition(md) { return cpStr(md.idx && md.idx.edition).trim(); }
function cpSelected(md) {
  const pages = cpPages(md.idx.fiches[md.fiche]);
  return Array.from(md.sel).sort((a, b) => a - b).map(i => ({ i: i, p: pages[i] })).filter(x => !!x.p);
}
function cpPageTitle(p, i) { return p.titre || String(i + 1); }
// L'adresse d'une page : chaque segment encodé, les « / » gardés
function cpUrl(th, p) { return CP_FICHES + encodeURIComponent(th) + '/' + p.fichier.split('/').map(encodeURIComponent).join('/'); }
// Une vignette, posée sur le titre du cadre : le cadre reste tel quel tant qu'elle n'est pas là ; en échec, elle se retire.
// Une page de l'hôte se demande en CORS, comme cpBlob : la copie que garde le navigateur sert alors aussi à l'ajout
function cpImg(url) {
  const im = document.createElement('img');
  im.alt = '';
  im.setAttribute('loading', 'lazy');
  im.setAttribute('decoding', 'async');
  if (url.indexOf(CP_FICHES) === 0) im.setAttribute('crossorigin', 'anonymous');
  im.addEventListener('load', () => im.classList.add('kb-acok'));
  im.addEventListener('error', () => im.remove());
  im.setAttribute('src', url);
  return im;
}
// Les vignettes du terrain choisi, après chaque dessin de cpBody : les images déjà créées sont reprises (null : en échec, pas redemandée), lâchées au changement de terrain
function cpThumbs(md, root) {
  const key = md.fiche ? md.th + '/' + md.fiche : '';
  if (!md.thumbs || md.thumbs.key !== key) md.thumbs = { key: key, img: new Map() };
  if (!key || !md.idx) return;
  const pages = cpPages(md.idx.fiches[md.fiche]), kept = md.thumbs.img;
  root.querySelectorAll('.kb-acpp').forEach((box, i) => {
    let im = kept.get(i);
    if (im === undefined && pages[i]) {
      im = cpImg(cpUrl(md.th, pages[i]));
      kept.set(i, im);
      im.addEventListener('error', () => kept.set(i, null));
    }
    if (im) box.appendChild(im);
  });
}
// Une page de la fiche, en Blob
async function cpBlob(th, p) {
  const r = await fetch(cpUrl(th, p));
  if (!r.ok) throw new Error('http');
  return r.blob();
}
// Les trois gestes : choisir un terrain (toutes ses pages cochées), cocher une page, chercher (le curseur gardé)
function cpBind(body, host) {
  body.addEventListener('click', e => {
    const md = host.md(), b = e.target.closest ? e.target.closest('[data-kbf]') : null;
    if (!md || !b || md.busy) return;
    const n = b.getAttribute('data-kbf');
    md.fiche = n;
    md.sel = new Set(cpPages(md.idx.fiches[n]).map((p, i) => i));       // toutes cochées au départ
    host.render();
    const again = body.querySelector(`[data-kbf="${CSS.escape(n)}"]`);
    if (again) again.focus({ preventScroll: true });
  });
  body.addEventListener('change', e => {
    const md = host.md(), el = e.target;
    if (!md || !el.hasAttribute('data-kbap')) return;
    const i = Number(el.getAttribute('data-kbap'));
    if (el.checked) md.sel.add(i); else md.sel.delete(i);
    host.change();
  });
  body.addEventListener('input', e => {
    const md = host.md();
    if (!md || e.target.id !== 'kb-q') return;
    md.q = e.target.value;
    const pos = e.target.selectionStart;
    host.render();
    const q = document.getElementById('kb-q');
    if (q) { q.focus({ preventScroll: true }); try { q.setSelectionRange(pos, pos); } catch (err) { /* un champ de recherche sans curseur */ } }
  });
}
"""


def kb_airfields():
    """Les terrains de chaque théâtre pour la liste et la recherche : { théâtre: { a: [aérodromes], h: [hélistations], icao: { nom: OACI } } },
    a et h dans l'ordre du fichier, lus dans airfields.json (dcs-airfields-v1, le genre « a » ou « h ») et airfield_icao.json (dcs-airfield-icao-v1), tels quels."""
    with open(os.path.join(HERE, 'airfields.json'), encoding='utf-8') as fh:
        af = json.load(fh)
    with open(os.path.join(HERE, 'airfield_icao.json'), encoding='utf-8') as fh:
        ic = json.load(fh)
    if af.get('format') != 'dcs-airfields-v1' or ic.get('format') != 'dcs-airfield-icao-v1':
        raise SystemExit('[ERREUR] airfields.json ou airfield_icao.json : format inattendu')
    out = {}
    for th in sorted(set(af['theatres']) | set(ic['theatres'])):
        out[th] = {'a': [a[0] for a in af['theatres'].get(th, []) if a[3] == 'a'], 'h': [a[0] for a in af['theatres'].get(th, []) if a[3] == 'h'], 'icao': ic['theatres'].get(th, {})}
    return json.dumps(out, ensure_ascii=False, separators=(',', ':'), sort_keys=True).replace('</', '<\\/')


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    js = (_JS.replace('@@CP_AF@@', kb_airfields())
             .replace('@@CP_TEXTS@@', json.dumps(TEXTS, ensure_ascii=False, indent=1))
             .replace('@@CP_THEATRES@@', json.dumps(THEATRES))
             .replace('@@CP_TH_NAMES@@', json.dumps(TH_NAMES, ensure_ascii=False, indent=1)))
    return BLOCK_BEGIN + js + BLOCK_END + '\n'


def build_css():
    """La feuille du bloc, délimitée par ses deux commentaires, terminée par un saut de ligne."""
    return CSS_BEGIN + _CSS + CSS_END + '\n'

def _code_only(src):
    """Le code du bloc sans les commentaires, les chaînes, le texte des gabarits ni les expressions régulières ; les ${…} des gabarits restent."""
    out, i, n, stack, tpl, depth, prev = [], 0, len(src), [], False, 0, ''
    while i < n:
        ch = src[i]
        if tpl:
            if ch == '\\':
                i += 2
            elif ch == '`':
                tpl = False; out.append(' '); i += 1
            elif src.startswith('${', i):
                stack.append(depth); depth = 0; tpl = False; out.append(' ( '); i += 2
            else:
                i += 1
            continue
        if ch == '`':
            tpl = True; i += 1; continue
        if ch in '\'"':
            i += 1
            while i < n and src[i] != ch:
                i += 2 if src[i] == '\\' else 1
            i += 1; out.append(' '); prev = ch; continue
        if src.startswith('//', i):
            while i < n and src[i] != '\n':
                i += 1
            continue
        if src.startswith('/*', i):
            i = src.index('*/', i) + 2; continue
        if ch == '/' and (prev == '' or prev in '(,=:?&|!;{}[\n'):
            j, cls = i + 1, False
            while j < n and (cls or src[j] != '/') and src[j] != '\n':
                if src[j] == '\\':
                    j += 1
                elif src[j] == '[':
                    cls = True
                elif src[j] == ']':
                    cls = False
                j += 1
            j += 1
            while j < n and src[j].isalpha():
                j += 1
            i = j; out.append(' '); prev = 'x'; continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            if depth == 0 and stack:
                depth = stack.pop(); tpl = True; out.append(' ) '); i += 1; continue
            depth -= 1
        out.append(ch)
        if not ch.isspace():
            prev = ch
        i += 1
    return ''.join(out)


def _bare_names(js):
    """Les identifiants nus du bloc (ni .x, ni clé d'objet) qu'il ne déclare pas lui-même (const, let, function, paramètres, catch)."""
    s = _code_only(js)
    ids = set(re.findall(r'(?<![\w.$])([A-Za-z_$][\w$]*)(?![\w$])(?!\s*:(?!:))', s))
    decl = set()
    for m in re.finditer(r'\b(?:const|let|var)\s+([^=;]*?)(?==|;|\bof\b|\bin\b)', s):
        decl |= set(re.findall(r'[A-Za-z_$][\w$]*', m.group(1)))
    decl |= set(re.findall(r'(?:\bconst\s+|\blet\s+|\bvar\s+|,\s*)([A-Za-z_$][\w$]*)\s*=(?![=>])', s))     # chaque déclarant d'un const a, b = …
    for m in re.finditer(r'\bfunction\s*\w*\s*\(([^)]*)\)', s):
        decl |= set(re.findall(r'[A-Za-z_$][\w$]*', m.group(1)))
    decl |= set(re.findall(r'\bfunction\s+(\w+)', s))
    for m in re.finditer(r'\(([^()]*)\)\s*=>', s):
        decl |= set(re.findall(r'[A-Za-z_$][\w$]*', m.group(1)))
    decl |= set(re.findall(r'([A-Za-z_$][\w$]*)\s*=>', s))
    decl |= set(re.findall(r'\bcatch\s*\((\w+)\)', s))
    return ids, decl


_KEYWORDS = {'async', 'await', 'catch', 'const', 'else', 'false', 'function', 'if', 'let', 'new', 'null', 'return', 'throw', 'true', 'try', 'typeof', 'undefined', 'for', 'while', 'of', 'in', 'var', 'this', 'void', 'delete', 'instanceof', 'break', 'continue', 'switch', 'case', 'default', 'do'}
_NATIVES = {'Array', 'Boolean', 'Error', 'Map', 'Number', 'Object', 'Promise', 'Set', 'String', 'JSON', 'Math', 'parseInt', 'isFinite', 'encodeURIComponent', 'fetch', 'document', 'CSS', 'Blob'}
_TOOL_GLOBALS = {'state', 'S', 'KB', 'GS', 'showToast', 'localStorage', 'sessionStorage', 'window', 'globalThis', 'self', 'top', 'parent', 'navigator', 'location', 'eval'}


def verify(html, th_fr=None, th_en=None):
    """Garde-fou de build, par page : le bloc (script et feuille) est dans le livrable, tel quel et une fois ; ce que le bloc attend de la page y est (PUBLIC_TILES avant lui,
    uiKeyOk et uiJoin, CURRENT_LANG) ; il n'appelle aucune fonction ni globale d'un outil ; ses deux fetch (l'index, une page) sont aux adresses de dcs-fiches-v1 ; ses textes FR et EN ont les mêmes
    clés ; aucune couleur écrite en dur ; le texte se pose en HTML échappé (cpEsc). th_fr / th_en (facultatifs) : les noms de théâtre de l'outil (clés th.*), qui doivent être ceux du bloc."""
    blk, css = build_block(), build_css()
    if html.count(blk) != 1 or html.count(css) != 1:
        raise SystemExit('[ERREUR] charts à choisir : bloc absent du livrable, modifié ou en double')
    i = html.index(blk)
    if not re.search(r"(?m)^const PUBLIC_TILES = '[^']+';", html[:i]):
        raise SystemExit("[ERREUR] charts à choisir : PUBLIC_TILES (public_host_block.py) n'est pas défini avant le bloc")
    for need in ('function uiKeyOk(', 'function uiJoin(', 'let CURRENT_LANG'):
        if need not in html:
            raise SystemExit("[ERREUR] charts à choisir : la page n'a pas %s (ce que le bloc attend d'elle)" % need)
    js = _JS
    # ni fonction ni globale d'un outil : les appels libres du bloc sont les siens (cp*, ui*), ceux du navigateur et du langage
    own = set(re.findall(r'\bfunction (\w+)\(', js))
    allowed = own | {'uiKeyOk', 'uiJoin', 'fetch', 'encodeURIComponent', 'Number', 'String', 'Array', 'Object', 'Map', 'Set', 'Error', 'Promise', 'JSON', 'parseInt', 'isFinite', 'Boolean', 'live', 'render'}
    calls = set(re.findall(r'(?<![\w.$])([A-Za-z_]\w*)\(', re.sub(r"'[^'\n]*'", "''", js)))
    calls -= {'if', 'for', 'while', 'switch', 'catch', 'function', 'return', 'typeof', 'async', 'await', 'try', 'new'}
    alien = sorted(calls - allowed)
    if alien:
        raise SystemExit("[ERREUR] charts à choisir : le bloc appelle des fonctions qui ne sont ni les siennes ni celles de ui_block.py : %s" % alien)
    if re.search(r'(?<![\w.$])(t|tf|esc|isObj|has|str|showToast|theatreName|fpPre|state|S|KB)\(', js):
        raise SystemExit("[ERREUR] charts à choisir : le bloc appelle une fonction d'un outil")
    # ni lecture d'une globale d'un outil : tout identifiant nu du bloc est le sien (cp*, CP_*, déclaré), de ui_block.py, PUBLIC_TILES, CURRENT_LANG, ou du navigateur et du langage
    ids, decl = _bare_names(js)
    stranger = sorted((ids & _TOOL_GLOBALS) | {x for x in ids - decl - _KEYWORDS - _NATIVES
                      if not (x.startswith('cp') or x.startswith('CP_') or x in ('uiKeyOk', 'uiJoin', 'PUBLIC_TILES', 'CURRENT_LANG'))})
    if stranger:
        raise SystemExit("[ERREUR] charts à choisir : le bloc lit des noms qui ne sont ni les siens ni ceux de ui_block.py, PUBLIC_TILES, CURRENT_LANG, ni du navigateur : %s" % stranger)
    if len(re.findall(r'\bfetch\(', js)) != 2 or "fetch(CP_FICHES + encodeURIComponent(th) + '/index.json', { cache: 'no-cache' })" not in js \
            or "function cpUrl(th, p) { return CP_FICHES + encodeURIComponent(th) + '/' + p.fichier.split('/').map(encodeURIComponent).join('/'); }" not in js \
            or "fetch(cpUrl(th, p))" not in js \
            or "const CP_FICHES = PUBLIC_TILES + 'fiches/', CP_FICHES_FORMAT = 'dcs-fiches-v1';" not in js:
        raise SystemExit("[ERREUR] charts à choisir : les deux fetch (l'index, une page) ne sont pas aux adresses de dcs-fiches-v1")
    if set(TEXTS['fr']) != set(TEXTS['en']) or set(TH_NAMES['fr']) != set(THEATRES) or set(TH_NAMES['en']) != set(THEATRES) or len(set(THEATRES)) != 14:
        raise SystemExit("[ERREUR] charts à choisir : textes FR et EN de clés différentes, ou noms de théâtre qui ne sont pas ceux des quatorze")
    if re.findall(r'#[0-9a-fA-F]{3,8}\b', _CSS):
        raise SystemExit("[ERREUR] charts à choisir : une couleur écrite en dur dans la feuille")
    if 'innerHTML' in js or 'cpEsc(' not in js:
        raise SystemExit("[ERREUR] charts à choisir : le bloc ne pose pas de HTML lui-même ; son texte passe par cpEsc")
    if th_fr is not None and (th_fr != TH_NAMES['fr'] or th_en != TH_NAMES['en']):
        raise SystemExit("[ERREUR] charts à choisir : les noms de théâtre du bloc ne sont pas ceux de l'outil (th.*)")
    print("[OK] charts à choisir : bloc inséré tel quel (script %d, feuille %d caractères), deux fetch de dcs-fiches-v1, aucun appel à un outil, attend PUBLIC_TILES, uiKeyOk, uiJoin et CURRENT_LANG" % (len(blk), len(css)))


if __name__ == '__main__':
    print("[OK] bloc des charts à choisir : script %d caractères, feuille %d" % (len(build_block()), len(build_css())))
