#!/usr/bin/env python3
"""Bloc « ASSISTANT METAR » : le formulaire qui compose une ligne METAR, écrit une fois et injecté tel quel dans le Briefing Generator et le Datacard Generator.

Trois textes, identiques à l'octet dans les deux dist/ :
  build_block() — le script : les textes (fr/en), ajoutés au dictionnaire I18N de l'outil, l'écriture et la lecture d'une ligne (buildMetarString, parseMetarString),
                  les valeurs d'origine (_metarDefaults), l'état de l'assistant (_metarParams), le formulaire (maFormHtml), ses gestes (maRender) et sa lecture (_readMetarForm)
  build_css()   — la feuille : les classes metar-* du formulaire et le bouton de sa liste « Nuages »
  verify(html)  — le garde-fou de build

Ce que l'outil apporte, par maRender(cont, p, host) :
  cont             l'élément où le formulaire se pose ; il n'y en a qu'un par page (les identifiants ma-* sont fixes)
  p                les paramètres à montrer : le METAR courant lu par parseMetarString, ou _metarDefaults(), avec l'OACI par défaut de l'outil
  host.render(p)   redessiner le formulaire (Calme, VRB, CAVOK, Nuages)
  host.insert(m)   « Insérer dans METAR » : m est la ligne composée
  host.take, help  facultatifs : le HTML d'un bouton de plus avant « Insérer » et d'une ligne d'aide sous les boutons (le Briefing Generator : « Reprendre de la mission d'HQ »)
  host.rendered()  facultatif : rappelé dès que le HTML est posé

Ce que le bloc attend de la page : const I18N = { fr, en } avant lui, t() et escapeHtml().

Les textes sont aussi lus par les planches du Field Manual (fm_planches_block.py, outil « ma »).

Usage (par les builds) : from metar_block import build_block, build_css, verify
"""

import re

BLOCK_BEGIN = '/* ===== ASSISTANT METAR ===== */'
BLOCK_END = "/* ===== FIN DE L'ASSISTANT METAR ===== */"
CSS_BEGIN = '/* ===== ASSISTANT METAR : feuille ===== */'
CSS_END = "/* ===== FIN DE LA FEUILLE DE L'ASSISTANT METAR ===== */"

# Les textes, au caractère près (ceux du Briefing Generator)
I18N_FR = {
    'editor.sitac.metarAssistant': '🛠 Assistant METAR',
    'toast.metarReplaced': 'METAR remplacé',
    'toast.hqReplaced': 'Remplacement par la mission d’HQ : {what}',
    'toast.hqWhat.wx': 'météo',
    'toast.hqWhat.date': 'date',
    'toast.hqWhat.time': 'heure',
    'metar.hq.btn': 'Reprendre de la mission d’HQ',
    'metar.f.calm': 'Calme (00000KT)',
    'metar.f.speed': 'Vit kt',
    'metar.f.gust': 'Rafales kt',
    'hint.optional': 'facultatif',
    'metar.f.vis': 'Visibilité m',
    'metar.f.clouds': 'Nuages',
    'metar.f.dew': 'Rosée °C',
    'metar.f.more': '▸ Plus',
    'metar.f.insert': '✔ Insérer dans METAR',
    'metar.hq.off': 'Ouvrez un .miz dans HQ',
    'metar.hq.nowx': 'Pas de météo dans la mission d’HQ',
    'placeholder.icao': 'OACI',
    'placeholder.ddhhmm': 'JJhhmm',
}
I18N_EN = {
    'editor.sitac.metarAssistant': '🛠 METAR Assistant',
    'toast.metarReplaced': 'METAR replaced',
    'toast.hqReplaced': 'Replaced from the HQ mission: {what}',
    'toast.hqWhat.wx': 'weather',
    'toast.hqWhat.date': 'date',
    'toast.hqWhat.time': 'time',
    'metar.hq.btn': 'Take from HQ mission',
    'metar.f.calm': 'Calm (00000KT)',
    'metar.f.speed': 'Speed kt',
    'metar.f.gust': 'Gusts kt',
    'hint.optional': 'optional',
    'metar.f.vis': 'Visibility m',
    'metar.f.clouds': 'Clouds',
    'metar.f.dew': 'Dew point °C',
    'metar.f.more': '▸ More',
    'metar.f.insert': '✔ Insert into METAR',
    'metar.hq.off': 'Open a .miz in HQ',
    'metar.hq.nowx': 'No weather in the HQ mission',
    'placeholder.icao': 'ICAO',
    'placeholder.ddhhmm': 'DDhhmm',
}


_CSS = r"""
.metar-field .tbm-trigger.tbm-field {
  font-family: var(--f-field); font-size: 13px; width: 80px; padding: 3px 28px 3px 6px;
  background: var(--input-bg); border: 1px solid var(--border); color: var(--text);
}
.metar-field .tbm-trigger.tbm-field.tbm-narrow { padding-right: 26px; transition: none; }
/* ── Assistant METAR (10A + 10C) ─────────────────────────────────── */
.metar-form { padding: 10px 0; }
.metar-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
  align-items: center;
}
.metar-field { display: flex; flex-direction: column; gap: 3px; }
.metar-field label {
  font-family: var(--f-ui);
  font-size: 12px;
  text-transform: uppercase;
  color: var(--amber);
  letter-spacing: 1px;
}
.metar-field input, .metar-field select {
  font-family: var(--f-field);
  font-size: 13px;
  width: 80px;
  padding: 3px 6px;
  background: var(--input-bg);
  border: 1px solid var(--border);
  color: var(--text);
}
.metar-field input[type="text"] { width: 90px; }
.metar-field input[type="number"] { width: 60px; }
#ma-wspd, #ma-gust { width: 52px; }
.metar-check-label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-family: var(--f-ui);
  font-size: 12px;
  text-transform: uppercase;
  color: var(--amber);
  cursor: pointer;
}
.metar-check-label input[type="checkbox"] {
  accent-color: var(--amber);
  width: 15px; height: 15px;
}
.metar-preview-line {
  margin: 10px 0;
  padding: 8px 12px;
  background: rgba(0,0,0,.25);
  border-left: 3px solid var(--amber);
  font-family: var(--f-mono);
  font-size: 13px;
  color: var(--text);
  letter-spacing: 1.5px;
  word-break: break-all;
}
.metar-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.metar-actions .ed-btn-add:disabled { opacity: .5; cursor: not-allowed; }
.metar-actions .ed-btn-add:disabled:hover { background: transparent; color: var(--amber); }
.metar-actions .ed-btn-add:disabled:active { transform: none; }
.metar-more > summary {
  font-family: var(--f-ui);
  font-size: 12px;
  color: var(--text-dim);
  cursor: pointer;
  margin-bottom: 6px;
}
"""

_JS = r"""
const MA_TEXTS = @@MA_TEXTS@@;
Object.assign(I18N.fr, MA_TEXTS.fr); Object.assign(I18N.en, MA_TEXTS.en);

function buildMetarString(p) {
  let s = '';
  if (p.icao)  s += p.icao.toUpperCase() + ' ';
  if (p.ddhhmm) s += p.ddhhmm + 'Z ';
  // Vent
  if (p.calm)       s += '00000KT ';
  else if (p.vrb)   s += 'VRB' + String(p.windSpd||0).padStart(2,'0') + 'KT ';
  else {
    const dir = String(p.windDir||0).padStart(3,'0');
    const spd = String(p.windSpd||0).padStart(2,'0');
    const gust = p.windGust ? 'G' + String(p.windGust).padStart(2,'0') : '';
    s += dir + spd + gust + 'KT ';
  }
  // Visibilité
  if (p.cavok) s += 'CAVOK ';
  else {
    const vis = p.visibility;
    if (!vis || vis >= 10000) s += '9999 ';
    else s += String(Math.round(vis)).padStart(4,'0') + ' ';
    // Phénomènes
    if (p.phenomena && p.phenomena.length) s += p.phenomena.join(' ') + ' ';
    // Nuages
    if (p.cloudCover && p.cloudCover !== 'NSC') {
      const base = String(Math.round((p.cloudBase||1500)/30.48)).padStart(3,'0');
      s += p.cloudCover + base + ' ';
    } else if (p.cloudCover === 'NSC') s += 'NSC ';
  }
  // Temp/rosée
  const temp = p.temp != null ? (p.temp < 0 ? 'M' + String(Math.abs(p.temp)).padStart(2,'0') : String(p.temp).padStart(2,'0')) : 'XX';
  const dew  = p.dew  != null ? (p.dew  < 0 ? 'M' + String(Math.abs(p.dew)).padStart(2,'0')  : String(p.dew).padStart(2,'0'))  : 'XX';
  s += temp + '/' + dew + ' ';
  // QNH
  if (p.qnh) {
    if (p.qnhInHg) s += 'A' + Math.round(p.qnh * 100) + ' ';
    else           s += 'Q' + String(Math.round(p.qnh)).padStart(4,'0') + ' ';
  }
  return s.trim();
}

function parseMetarString(str) {
  if (!str) return null;
  try {
    const p = { icao:'', ddhhmm:'', calm:false, vrb:false, windDir:0, windSpd:0, windGust:null,
                cavok:false, visibility:9999, phenomena:[], cloudCover:'SCT', cloudBase:1500,
                temp:20, dew:15, qnh:1013, qnhInHg:false };
    // Les groupes de gauche à droite : un groupe inconnu est sauté, et pour chaque donnée le premier groupe reconnu compte
    const seen = new Set();
    const first = k => !seen.has(k) && !!seen.add(k);
    const degres = v => v === 'XX' ? null : v[0] === 'M' ? -parseInt(v.slice(1)) : parseInt(v);
    for (const g of str.trim().split(/\s+/)) {
      let m;
      if (/^(TEMPO|BECMG|NOSIG|RMK)$/.test(g)) break;
      // ICAO : avant tout autre groupe reconnu (AUTO n'en est pas un)
      if (!seen.size && g !== 'AUTO' && /^[A-Z]{4}$/.test(g)) { p.icao = g; seen.add('icao'); }
      // DDhhmmZ
      else if (/^\d{6}Z$/.test(g)) { if (first('ddhhmm')) p.ddhhmm = g.slice(0,6); }
      // Vent
      else if ((m = g.match(/^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?KT$/))) {
        if (first('wind')) {
          if (m[1]==='VRB') p.vrb=true;
          else { p.windDir=parseInt(m[1]); if(p.windDir===0 && parseInt(m[2])===0) p.calm=true; }
          p.windSpd=parseInt(m[2]);
          if(m[3]) p.windGust=parseInt(m[3]);
        }
      }
      // CAVOK/visibilité (trois chiffres : les lignes déjà enregistrées)
      else if (g==='CAVOK') { if (first('vis')) p.cavok=true; }
      else if (/^\d{3,4}$/.test(g)) { if (first('vis')) p.visibility=parseInt(g); }
      // Phénomènes, avec intensité ; collés (« -RABR »), le signe va au premier
      else if ((m = g.match(/^([-+]?)((?:RA|SN|BR|FG|TS|DU|SA|SS)+)$/))) {
        seen.add('phenomena');
        m[2].match(/../g).forEach((ph, i) => p.phenomena.push(i ? ph : m[1] + ph));
      }
      // Nuages : la première couche
      else if ((m = g.match(/^(FEW|SCT|BKN|OVC|NSC)(\d{3})?$/))) {
        if (first('clouds')) { p.cloudCover = m[1]; if(m[2]) p.cloudBase = parseInt(m[2])*30.48; }
      }
      // Temp/dew (XX : inconnu)
      else if ((m = g.match(/^(M?\d+|XX)\/(M?\d+|XX)$/))) {
        if (first('temp')) { p.temp = degres(m[1]); p.dew = degres(m[2]); }
      }
      // QNH
      else if (/^Q\d{3,4}$/.test(g)) { if (first('qnh')) p.qnh=parseInt(g.slice(1)); }
      else if (/^A\d{4}$/.test(g)) { if (first('qnh')) { p.qnh=parseInt(g.slice(1))/100; p.qnhInHg=true; } }
    }
    return p;
  } catch(e) { return null; }
}

/* L'état de l'assistant : les paramètres que montre le formulaire */
let _metarParams = null;

/* Les paramètres d'un assistant neuf (sans OACI : l'outil le donne) */
function _metarDefaults() {
  return {
    icao: '', ddhhmm:'', calm:false, vrb:false,
    windDir:270, windSpd:8, windGust:null,
    cavok:true, visibility:9999, phenomena:[], cloudCover:'SCT', cloudBase:1500,
    temp:20, dew:15, qnh:1013, qnhInHg:false
  };
}

/* Le HTML du formulaire pour les paramètres p ; take et help : le bouton et la ligne d'aide que l'outil ajoute (facultatifs) */
function maFormHtml(p, take, help) {
  const preview = buildMetarString(p);
  return `
    <div class="metar-form">
      <div class="metar-row">
        <div class="metar-field"><label>ICAO</label>
          <input id="ma-icao" type="text" value="${escapeHtml(p.icao||'')}" placeholder="${escapeHtml(t('placeholder.icao'))}" maxlength="4"></div>
        <div class="metar-field"><label>DDhhmmZ</label>
          <input id="ma-ddhhmm" type="text" value="${escapeHtml(p.ddhhmm||'')}" placeholder="${escapeHtml(t('placeholder.ddhhmm'))}" maxlength="6"></div>
      </div>
      <div class="metar-row">
        <label class="metar-check-label"><input id="ma-calm" type="checkbox" ${p.calm?'checked':''}> ${escapeHtml(t('metar.f.calm'))}</label>
        <label class="metar-check-label"><input id="ma-vrb" type="checkbox" ${p.vrb?'checked':''}> VRB</label>
        <div class="metar-field"><label>Dir °</label>
          <input id="ma-wdir" type="number" min="0" max="360" value="${p.windDir||0}" ${p.calm||p.vrb?'disabled':''}></div>
        <div class="metar-field"><label>${escapeHtml(t('metar.f.speed'))}</label>
          <input id="ma-wspd" type="number" min="0" max="99" value="${p.windSpd||0}" ${p.calm?'disabled':''}></div>
        <div class="metar-field" id="ma-gust-wrap">
          <label>${escapeHtml(t('metar.f.gust'))}</label>
          <input id="ma-gust" type="number" min="0" max="99" value="${p.windGust||''}" placeholder="${escapeHtml(t('hint.optional'))}"></div>
      </div>
      <div class="metar-row">
        <label class="metar-check-label"><input id="ma-cavok" type="checkbox" ${p.cavok?'checked':''}> CAVOK</label>
        <div class="metar-field" ${p.cavok?'style="display:none"':''} id="ma-vis-wrap">
          <label>${escapeHtml(t('metar.f.vis'))}</label>
          <input id="ma-vis" type="number" min="0" max="9999" value="${p.cavok?9999:p.visibility}"></div>
      </div>
      <div class="metar-row" id="ma-clouds-wrap" ${p.cavok?'style="display:none"':''}>
        <div class="metar-field"><label>${escapeHtml(t('metar.f.clouds'))}</label>
          <select id="ma-cloud">
            ${['NSC','FEW','SCT','BKN','OVC'].map(c=>`<option value="${c}" ${p.cloudCover===c?'selected':''}>${c}</option>`).join('')}
          </select></div>
        <div class="metar-field" id="ma-base-wrap" ${p.cloudCover==='NSC'?'style="display:none"':''}>
          <label>Base ft</label>
          <input id="ma-base" type="number" min="0" step="100" value="${Math.round(p.cloudBase/0.3048/100)*100||1500}"></div>
      </div>
      <div class="metar-row">
        <div class="metar-field"><label>Temp °C</label>
          <input id="ma-temp" type="number" min="-50" max="50" value="${p.temp!=null?p.temp:''}"></div>
        <div class="metar-field"><label>${escapeHtml(t('metar.f.dew'))}</label>
          <input id="ma-dew" type="number" min="-50" max="50" value="${p.dew!=null?p.dew:''}"></div>
        <div class="metar-field"><label>QNH hPa</label>
          <input id="ma-qnh" type="number" min="900" max="1100" value="${p.qnhInHg?Math.round(p.qnh*33.864):p.qnh||1013}"></div>
      </div>
      <details class="metar-more">
        <summary>${escapeHtml(t('metar.f.more'))}</summary>
        <div class="metar-row" style="flex-wrap:wrap;gap:6px;">
          ${['RA','SN','BR','FG','TS','DU','SA','SS'].map(ph=>`<label class="metar-check-label"><input type="checkbox" class="ma-phenom" value="${ph}" ${(p.phenomena||[]).includes(ph)?'checked':''}> ${ph}</label>`).join('')}
        </div>
      </details>
      <div class="metar-preview-line">${escapeHtml(preview)}</div>
      <div class="metar-actions">
        ${take ? take + '\n        ' : ''}<button type="button" class="ed-btn-add" id="ma-insert">${escapeHtml(t('metar.f.insert'))}</button>
      </div>${help ? '\n      ' + help : ''}
    </div>
  `;
}

/* Le formulaire dans cont, rempli de p, ses gestes posés (host : voir l'en-tête de metar_block.py) */
function maRender(cont, p, host) {
  cont.innerHTML = maFormHtml(p, host.take, host.help);
  if (host.rendered) host.rendered();

  // Wirer les événements
  const update = () => {
    _metarParams = _readMetarForm();
    const prev = document.querySelector('.metar-preview-line');
    if (prev) prev.textContent = buildMetarString(_metarParams);
  };

  const fields = ['ma-icao','ma-ddhhmm','ma-wdir','ma-wspd','ma-gust','ma-vis','ma-base','ma-temp','ma-dew','ma-qnh'];
  fields.forEach(id => { const el=document.getElementById(id); if(el) el.addEventListener('input', update); });
  ['ma-calm','ma-vrb','ma-cavok','ma-cloud'].forEach(id => {
    const el=document.getElementById(id); if(el) el.addEventListener('change', () => { _metarParams=_readMetarForm(); host.render(_metarParams); });
  });
  document.querySelectorAll('.ma-phenom').forEach(cb => cb.addEventListener('change', update));

  document.getElementById('ma-insert').addEventListener('click', () => { host.insert(buildMetarString(_metarParams)); });
}

function _readMetarForm() {
  const g = id => document.getElementById(id);
  const v = id => { const el=g(id); return el?el.value:''; };
  const c = id => { const el=g(id); return el?el.checked:false; };
  const n = id => { const el=g(id); const val=parseFloat(el&&el.value); return isNaN(val)?0:val; };
  const deg = id => v(id) === '' ? null : n(id);     // température, rosée : un champ vide est inconnu
  const calm = c('ma-calm'), vrb = c('ma-vrb'), cavok = c('ma-cavok');
  const cloud = v('ma-cloud');
  const phenom = [...document.querySelectorAll('.ma-phenom:checked')].map(cb=>cb.value);
  return {
    icao:     v('ma-icao').toUpperCase().slice(0,4),
    ddhhmm:   v('ma-ddhhmm').slice(0,6),
    calm, vrb,
    windDir:  n('ma-wdir'), windSpd:  n('ma-wspd'),
    windGust: v('ma-gust') ? n('ma-gust') : null,
    cavok, visibility: n('ma-vis'),
    phenomena: phenom,
    cloudCover: cloud,
    cloudBase:  n('ma-base') * 0.3048,
    temp:  deg('ma-temp'), dew: deg('ma-dew'),
    qnh:   n('ma-qnh'), qnhInHg: false
  };
}
"""


def _js_str(s):
    return "'" + s.replace('\\', '\\\\').replace("'", "\\'") + "'"


def _js_texts():
    return '{\n' + ',\n'.join('  %s: {\n' % lang + ''.join('    %s: %s,\n' % (_js_str(k), _js_str(v)) for k, v in d.items()) + '  }'
                              for lang, d in (('fr', I18N_FR), ('en', I18N_EN))) + '\n}'


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS.replace('@@MA_TEXTS@@', _js_texts()) + BLOCK_END + '\n'


def build_css():
    """La feuille du bloc, délimitée par ses deux commentaires, terminée par un saut de ligne."""
    return CSS_BEGIN + '\n' + _CSS + CSS_END + '\n'


def verify(html):
    """Garde-fou de build, par page : le bloc (script et feuille) est dans le livrable, tel quel et une fois, sans autre copie de ses fonctions ; I18N est déclaré avant lui, t() et escapeHtml()
    sont dans la page ; ses textes FR et EN ont les mêmes clés, et toute clé qu'il demande est la sienne."""
    blk, css = build_block(), build_css()
    if html.count(blk) != 1 or html.count(css) != 1:
        raise SystemExit('[ERREUR] assistant METAR : bloc absent du livrable, modifié ou en double')
    if 'const I18N = {' not in html[:html.index(blk)]:
        raise SystemExit("[ERREUR] assistant METAR : I18N n'est pas déclaré avant le bloc")
    for need in ('function t(', 'function escapeHtml('):
        if need not in html:
            raise SystemExit("[ERREUR] assistant METAR : la page n'a pas %s (ce que le bloc attend d'elle)" % need)
    for name in re.findall(r'(?m)^function (\w+)\(', _JS):
        if len(re.findall(r'\bfunction %s\(' % name, html)) != 1:
            raise SystemExit('[ERREUR] assistant METAR : une autre copie de %s() dans la page' % name)
    if set(I18N_FR) != set(I18N_EN):
        raise SystemExit("[ERREUR] assistant METAR : les textes FR et EN n'ont pas les mêmes clés")
    alien = sorted(set(re.findall(r"(?<![\w.$])t\('([^']+)'\)", _JS)) - set(I18N_FR))
    if alien:
        raise SystemExit("[ERREUR] assistant METAR : le bloc demande des textes qui ne sont pas les siens : %s" % alien)
    print("[OK] assistant METAR : bloc inséré tel quel (script %d, feuille %d caractères), une seule copie, %d textes FR et EN" % (len(blk), len(css), len(I18N_FR)))


if __name__ == '__main__':
    print("[OK] bloc de l'assistant METAR : script %d caractères, feuille %d" % (len(build_block()), len(build_css())))
