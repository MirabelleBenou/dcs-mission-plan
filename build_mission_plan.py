#!/usr/bin/env python3
"""
build_mission_plan.py — DCS Mission Plan shell v1.0
Produit dist/dcs_mission_plan.html (fichier autonome, single-file, offline).

Usage : python3 build_mission_plan.py
Sortie : ./dist/dcs_mission_plan.html

Sources modules actifs (produits par les sept autres build_*.py, dans ./dist/) :
  dist/dcs_hq.html
  dist/dcs_briefing_generator.html
  dist/dcs_datacard_generator.html
  dist/dcs_recon_station.html
  dist/dcs_route_planner.html
  dist/dcs_flight_configurator.html
  dist/dcs_field_manual.html

Sources images (à placer dans ./tiles/) :
  tiles/hq.webp  tiles/bg.webp  tiles/rs.webp  tiles/rp.webp  tiles/kg.webp  tiles/fc.webp
  (le Field Manual n'a plus de carte : tiles/fm.webp reste au dépôt, il n'est pas embarqué)
"""

import base64
import gzip
import json
import os
import re
import struct
import sys
import zlib

from version_block import SUITE_VERSION, DEV_BUILD
from brand_block import add_tab_icons as brand_tab_icons, INSIGNE_MP, INSIGNE_RR, PICTO
from shell_only_block import build_block as build_shell_only_block, BLOCK_BEGIN as SHELL_ONLY_BEGIN, BLOCK_END as SHELL_ONLY_END
from credits_block import build_block as build_credits_block, verify as credits_verify
from messages_block import build_block as build_messages_block, build_css as build_messages_css
from ui_block import build_css as build_ui_css, build_bar_js, fingerprint as ui_fingerprint, CARTES_THEMES, ARCHIVES_THEMES
BAR_JS_TEXT = build_bar_js()
from work_part_block import build_block as build_work_part_block
from aircraft_types_block import build_block as build_aircraft_types_block
from suite_file_block import build_presets_merge, build_block as build_suite_file_block, build_html as build_suite_file_html, build_css as build_suite_file_css, THEME_VARS as SUITE_THEME_VARS
import group_store_block

CONTRAST_CSS = r"""
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-nato"]) .bigstamp { color: #d7a29a; }
:where(body[data-theme="cw-nato"]) .pver { color: #40392c; }
:where(body[data-theme="cw-nato"]) .pdesc { color: #40392c; }
:where(body[data-theme="cw-nato"]) .pstatus { color: #373d24; }
:where(body[data-theme="cw-nato"]) .foot { color: #f1ece3; }
:where(body[data-theme="cw-soviet"]) .bigstamp { color: #cda3a3; }
:where(body[data-theme="cw-soviet"]) .pver { color: #3c3629; }
:where(body[data-theme="cw-soviet"]) .pdesc { color: #3c3629; }
:where(body[data-theme="cw-soviet"]) .pstatus { color: #2f3a26; }
:where(body[data-theme="cw-soviet"]) .foot { color: #f1ebd5; }
:where(body[data-theme="modern-nato"]) .foot { color: #e8ebed; }
[data-theme="modern-nato"] .bigstamp { color: #e8ebed; }
:where(body[data-theme="modern-east"]) .foot { color: #edebe7; }
[data-theme="modern-east"] .bigstamp { color: #f1eae9; }
/* MP-20 end */
"""

LANDING_CSS = r"""
/* ===== Deux cadres selon le rôle : Mission Commander, Flight Leader (sans numéro) ===== */
.mp-grp{position:relative; padding:34px 0 22px;}
.mp-tab{position:absolute; top:-15px; left:22px; z-index:7; display:flex; gap:10px; align-items:baseline; background:var(--paper); color:var(--ink);
  border:1px solid var(--paper-edge); padding:5px 14px; border-radius:4px; box-shadow:0 6px 14px rgba(0,0,0,.45); transform:rotate(-1deg);}
.mp-tab b{font-family:var(--f-sten); font-size:18px; letter-spacing:.04em;}
.mp-tab small{font-family:var(--f-mono); font-size:12px; letter-spacing:.16em; text-transform:uppercase; color:var(--ink-2);}
/* ===== La barre du haut : Ouvrir…, Sauvegarder, Exemple ▾, Field Manual (icône et texte ; l'icône seule sous 720 px) ===== */
.mp-sep{width:1px; align-self:stretch; background:var(--line); margin:0 2px;}
.mp-railbtn{display:inline-flex; align-items:center; justify-content:center; gap:7px; box-sizing:border-box; min-width:44px; min-height:44px; padding:7px 12px;
  font-family:var(--f-ui); font-weight:500; font-size:12px; letter-spacing:.08em; text-transform:uppercase; color:var(--mp-text); background:transparent;
  border:1px solid var(--mp-line); border-radius:4px; cursor:pointer;}
.mp-railbtn:hover{border-color:var(--mp-text-2);}
.mp-railbtn svg{flex:none; color:var(--mp-text-2);}
/* Sauvegarder : l'action principale, le seul bouton plein de la barre */
#btn-work-save{background:var(--mp-action); border-color:var(--mp-action); color:var(--mp-on-action);}
#btn-work-save:hover{background:color-mix(in srgb, var(--mp-action) 86%, #fff); border-color:var(--mp-action);}
#btn-work-save svg, #btn-work-save .mp-sv-word{color:var(--mp-on-action);}
#btn-work-clear .tb-btn-label{display:none;}       /* icône seule dans la barre ; sous « ⋯ », la ligne lit ce libellé */
#btn-example .mp-chev, #btn-checklist .mp-chev{width:10px; height:6px;}
#btn-example[aria-expanded="true"], #btn-checklist[aria-expanded="true"]{border-color:var(--mp-action);}
#btn-example[aria-expanded="true"] .mp-chev, #btn-checklist[aria-expanded="true"] .mp-chev{transform:rotate(180deg);}
/* Le menu Exemple ▾ : le composant des listes de la barre (tbm-panel), deux lignes aux libellés entiers (à l'étroit, ils passent à la ligne) */
.tbm-panel.mp-ex-panel{max-width:min(560px, calc(100vw - 16px)); outline:none;}
.mp-ex-panel .tbm-opt{white-space:normal; line-height:1.3; padding-top:8px; padding-bottom:8px;}
.mp-ex-panel .tbm-opt:focus-visible{background:rgba(255,255,255,.06); color:color-mix(in srgb, var(--mp-action) 55%, #fff);}
.mp-ex-title{padding:10px 18px 9px; font-family:var(--f-ui); font-weight:600; font-size:13px; line-height:1.3; color:var(--paper); border-bottom:1px solid var(--line);}
/* « Charger un exemple » de l'accueil : sous 720 px, tant qu'il n'y a pas de travail (homeExSync) */
.mp-homeex{display:none; position:relative; z-index:2;}
@media(max-width: 719.98px){
  .mp-homeex:not([hidden]){display:flex; width:max-content; max-width:100%; margin:0 auto 28px;}
  .mp-railbtn.mp-homeex{padding:7px 18px;}
  .mp-railbtn.mp-homeex span{display:inline;}
}
.mp-homeex .mp-chev{width:10px; height:6px;}
.mp-homeex[aria-expanded="true"]{border-color:var(--mp-action);}
.mp-homeex[aria-expanded="true"] .mp-chev{transform:rotate(180deg);}
.rail .theme-sel{min-height:44px;}
.rail .flag{width:44px; height:44px;}
/* La barre se réduit comme celle des outils : la séquence de ui_block.py (uiBarFit, build_bar_js) pose tb-st1 à tb-st9 sur .ctrl quand il manque de place ;
   ici, 1 le tampon « Classified » part, 5 les boutons n'ont plus que leur icône, 8 « ⋯ » prend ce qui suit le groupe des fichiers (langue, puis Thème, puis Manuel : le dernier d'abord), 9 les écarts se serrent.
   Les noms ne sont jamais coupés ni mis sur deux lignes : ce qui ne tient pas passe à l'étape suivante. */
.rail .ctrl{min-width:0;}
.rail .ctrl > *{flex:none;}
.rail .mp-railbtn{white-space:nowrap;}
.rail .ctrl [data-mp-off]{display:none !important;}
.rail .ctrl.tb-st5 .mp-railbtn span{display:none;}
.rail .ctrl.tb-st5 .mp-railbtn{padding:7px 9px;}
.rail .mp-railbtn.mp-ico span{display:none;}
.rail .mp-railbtn.mp-ico{padding:7px 9px;}
.rail .ctrl.tb-st9{column-gap:2px;}
.rail .ctrl.tb-st9 > *{margin-left:0 !important; margin-right:0 !important;}
.rail .tb-more-btn{box-sizing:border-box; width:44px; min-width:44px; height:44px; padding:0; margin-left:auto; display:inline-flex; align-items:center; justify-content:center;
  font-family:var(--f-ui); font-weight:500; font-size:24px; line-height:1; letter-spacing:0; color:var(--mp-text); background:transparent; border:1px solid var(--mp-line); border-radius:4px; cursor:pointer;}
.rail .tb-more-btn:hover{border-color:var(--mp-text-2);}
.rail .tb-more-btn[aria-expanded="true"]{border-color:var(--mp-action);}
@media(max-width: 719.98px){
  .rail{padding:11px 12px; gap:10px;}
  .rail .spacer{display:none;}
  .rail .ctrl{flex:1 1 100%; min-width:0;}
  .rail .ctrl .flag{margin-left:auto;}
  .mp-railbtn span{display:none;}
  .mp-railbtn{padding:7px 9px;}
}
@media(max-width: 719.98px){
  .mp-tab{flex-direction:column; gap:0; padding:4px 12px;}
  .mp-tab b{font-size:16px; white-space:nowrap;}
  .mp-tab small{font-size:12px;}
}

/* ===== La trame par rôle (lot mp-retex-lde-trame) : numéro, ce que fait l'étape, état fait / à faire / suivante / si besoin, tampon, bande du retour du vol, avancement sur l'onglet ===== */
.print .tr-num, .tr-band .tr-num{position:absolute; top:-13px; left:-13px; z-index:8; width:40px; height:40px; border-radius:50%; box-sizing:border-box;
  display:flex; align-items:center; justify-content:center; font-family:var(--f-sten); font-size:24px; line-height:1;
  color:var(--ink); background:var(--paper); border:2px solid var(--ink); box-shadow:0 4px 9px rgba(0,0,0,.5);}
.tr-quoi{font-family:var(--f-mono); font-size:12px; letter-spacing:.12em; text-transform:uppercase; color:var(--ink-2); margin:0 0 7px;}
/* la ligne d'état est un bouton (aria-pressed) : il bascule « fait » sans ouvrir l'outil ; son aspect reste celui de l'ancien état, une ligne de texte */
button.tr-etat{appearance:none; -webkit-appearance:none; background:none; border:0; padding:0; margin:8px 0 0; text-align:left; cursor:pointer; border-radius:2px;}
button.tr-etat:hover .tr-txt{text-decoration:underline;}
button.tr-etat:focus-visible{outline:2px solid var(--ink); outline-offset:3px;}
@media (pointer:coarse){ button.tr-etat{min-height:44px;} }
.tr-etat{font-weight:700;}
.tr-etat .tr-ico{display:inline-block; width:12px; text-align:center;}
.tr-fait .tr-etat{color:var(--olive);}
.tr-afaire .tr-etat, .tr-option .tr-etat{color:var(--ink-2);}
.tr-suivante .tr-etat{color:var(--ink);}
/* « À faire maintenant » : le point plein est à la couleur de l'action (comme l'encadré et le bouton de la fiche), cerné d'encre pour se lire sur le papier ; le mot reste à l'encre (de l'ambre ne se lit pas sur du papier) */
.tr-suivante .tr-etat .tr-ico{color:var(--mp-action); -webkit-text-stroke:1px var(--ink); paint-order:stroke fill;}
.tr-suivante .tr-num{background:var(--mp-action);}
/* l'étape suivante : la seule fiche encadrée et au bouton plein, à la couleur de l'action (comme Sauvegarder dans la barre) */
.print.tr-suivante{outline:3px solid var(--mp-action); outline-offset:3px;}
.tr-suivante .cta{background:var(--mp-action) !important; color:var(--ink) !important; font-weight:700;}
/* une étape faite : le tampon sur la photo, la légende estompée */
.tr-tampon{display:none; position:absolute; right:12px; bottom:12px; z-index:3; transform:rotate(-8deg); font-family:var(--f-sten); font-size:22px;
  letter-spacing:.14em; text-transform:uppercase; color:#cfe0b4; border:3px double #cfe0b4; padding:2px 12px 0; background:rgba(40,52,28,.55);}
.print.tr-fait .tr-tampon{display:block;}
.print.tr-fait .pdesc, .print.tr-fait .cta{opacity:.8;}
/* l'avancement, sur l'onglet du rôle, après le sous-titre */
.mp-tab .tr-prog{margin-left:6px; padding-left:10px; border-left:1px solid var(--paper-edge); color:var(--ink); font-weight:700;}
/* la bande du retour du vol (étape 4 du Flight Leader), sous les fiches : une bande de papier */
.tr-band{position:relative; display:flex; align-items:center; gap:18px; margin:30px 6px 0; padding:14px 18px 14px 40px;
  background:linear-gradient(158deg, color-mix(in srgb,var(--paper) 96%, #fff 4%), color-mix(in srgb,var(--paper) 82%, #1a1208 18%));
  border:1px solid var(--paper-edge); box-shadow:0 12px 26px rgba(0,0,0,.5); color:var(--ink); transform:rotate(-.4deg);}
.tr-band.tr-suivante{outline:3px solid var(--mp-action); outline-offset:3px;}
.tr-band .tr-r-txt{flex:1; min-width:0;}
.tr-band .tr-quoi{margin:0 0 4px;}
.tr-band p{margin:0; font-family:var(--f-ui); font-size:14px; line-height:1.4;}
.tr-band .tr-r-act{display:flex; flex-direction:column; align-items:flex-end; gap:6px; flex:none;}
.tr-band button.tr-etat{margin:0;}
.tr-band .cta{margin:0; cursor:pointer;}
.tr-band .tr-etat.pstatus{margin-top:0;}
/* De 720 à 1 023 px, les fiches à trois par rangée sont étroites : le bouton tient sur une ligne (« ▶ Commencer l’étape N ») */
@media (min-width: 720px) and (max-width: 1023.98px){
  .print .cta{margin-left:4px; margin-right:4px; padding:0 8px; letter-spacing:.02em; white-space:nowrap;}
}
@media (max-width: 719.98px){
  .tr-band{flex-direction:column; align-items:stretch; gap:10px; padding:16px 14px 14px 30px; margin:26px 0 0;}
  .tr-band .tr-r-act{flex-direction:row; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px;}
  .tr-band .tr-etat{white-space:nowrap;}
  .mp-tab .tr-prog{margin-left:0; padding-left:0; border-left:0;}
  .print .tr-num, .tr-band .tr-num{width:34px; height:34px; font-size:18px; top:-11px; left:-9px;}
}
"""

# Salle des cartes (cartes-nuit, cartes-jour) : l'accueil. Le balisage est écrit une fois dans la page (.ct-*), caché par la feuille sous les quatre autres thèmes et montré sous ces deux-là.
CARTES_CSS = r"""
/* ===== SALLE DES CARTES : l'accueil ===== */
.ct-ticks, .ct-route, .ct-sym { display: none; }
[data-theme^="cartes-"] .atmos, [data-theme^="cartes-"] .soviet-star, [data-theme^="cartes-"] .print .pin, [data-theme^="cartes-"] .print .tape, [data-theme^="cartes-"] .props, [data-theme^="cartes-"] #bigstamp,
[data-theme^="cartes-"] .print .shot, [data-theme^="cartes-"] .print .logo { display: none !important; }
[data-theme^="cartes-"] .print::before, [data-theme^="cartes-"] .print::after, [data-theme^="cartes-"] .board::before, [data-theme^="cartes-"] .board::after { display: none !important; }
[data-theme^="cartes-"] .board, [data-theme^="cartes-"] .app, [data-theme^="cartes-"] #landing {
  background-color: var(--c-fond) !important; background-position: -1px -1px !important; background-size: 32px 32px, 32px 32px, 160px 160px, 160px 160px !important;
  background-image: linear-gradient(var(--c-grille) 1px, transparent 1px), linear-gradient(90deg, var(--c-grille) 1px, transparent 1px),
    linear-gradient(var(--c-grille2) 1px, transparent 1px), linear-gradient(90deg, var(--c-grille2) 1px, transparent 1px) !important; color: var(--c-tx); }
[data-theme^="cartes-"] .board { position: relative; }
[data-theme^="cartes-"] .rail { background: var(--c-surf) !important; border-bottom: 1px solid var(--c-filet) !important; backdrop-filter: none; }
[data-theme^="cartes-"] .rail .plate { background: none !important; border: 0 !important; }
[data-theme^="cartes-"] .rail .plate .mark { color: var(--c-tx) !important; font: 700 16px/1 'B612', sans-serif !important; letter-spacing: 0 !important; }
[data-theme^="cartes-"] .rail :is(button, select) { color: var(--c-tx) !important; border-color: var(--c-filet) !important; background: transparent !important; border-radius: 4px !important;
  font: 400 14px/1 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
[data-theme^="cartes-"] .rail :is(button, select) svg { color: var(--c-tx2); }
[data-theme^="cartes-"] .rail #btn-work-save { background: var(--c-prim-bg) !important; color: var(--c-prim-fg) !important; border-color: var(--c-prim-bg) !important; font-weight: 700 !important; }
[data-theme^="cartes-"] .rail #btn-work-save svg, [data-theme^="cartes-"] .rail #btn-work-save .mp-sv-word { color: var(--c-prim-fg) !important; }
[data-theme^="cartes-"] .rail .mp-sep { background: var(--c-filet) !important; }
[data-theme^="cartes-"] .mp-sv-hub { background: var(--c-surf); color: var(--c-tx2); border-bottom-color: var(--c-filet); }
[data-theme^="cartes-"] .ct-ticks { display: block; position: absolute; inset: 0; pointer-events: none; font: 400 12px/1 'B612 Mono', monospace; color: var(--c-tx2); z-index: 0; }
[data-theme^="cartes-"] .ct-ticks span { position: absolute; }
[data-theme^="cartes-"] .wall-head { position: relative; min-height: 300px; padding-top: 40px; }
[data-theme^="cartes-"] .ct-route { display: block; position: absolute; inset: 0 -40px 0 0; pointer-events: none; z-index: 0; }
[data-theme^="cartes-"] .ct-route svg { width: 100%; height: 100%; }
[data-theme^="cartes-"] .wall-head .tab { position: relative; z-index: 1; background: none !important; transform: none !important; box-shadow: none !important; border: 0 !important;
  display: grid !important; grid-template-columns: 168px auto; grid-template-rows: auto auto; column-gap: 30px; align-items: center; justify-content: start; padding: 0 !important; }
[data-theme^="cartes-"] .wall-head #mp-crest { position: static !important; transform: none !important; filter: none !important; grid-column: 1; grid-row: 1 / span 2; width: 168px !important; height: 168px !important; }
[data-theme^="cartes-"] .wall-head .tab h1 { grid-column: 2; grid-row: 1; align-self: end; margin: 0; font: 600 104px/.9 'Barlow Condensed', sans-serif !important; letter-spacing: -.005em !important; color: var(--c-tx) !important; text-shadow: none !important; }
[data-theme^="cartes-"] .wall-head .tab .ribbon { grid-column: 2; grid-row: 2; align-self: start; margin-top: 12px; padding-right: 0 !important; font: 400 18px/1.4 'B612', sans-serif !important; color: var(--c-tx2) !important; letter-spacing: 0 !important; text-transform: none !important; }
[data-theme^="cartes-"] .mp-grp { background: none !important; border: 0 !important; padding-top: 0 !important; }
[data-theme^="cartes-"] .mp-tab { position: static !important; display: flex !important; flex-direction: row !important; align-items: baseline; flex-wrap: wrap; column-gap: 14px; row-gap: 4px;
  background: none !important; color: var(--c-tx) !important; transform: none !important; box-shadow: none !important; border: 0 !important; padding: 0 !important; margin: 0 0 14px !important; }
[data-theme^="cartes-"] .mp-tab b { font: 600 24px/1 'Barlow Condensed', sans-serif !important; letter-spacing: 0 !important; }
[data-theme^="cartes-"] .mp-tab small { font: 400 16px/1 'B612', sans-serif !important; color: var(--c-tx2) !important; letter-spacing: 0 !important; text-transform: none !important; }
[data-theme^="cartes-"] .print { display: grid !important; grid-template-columns: 72px 1fr auto; grid-template-rows: auto auto auto; column-gap: 18px; row-gap: 0; padding: 20px !important; align-items: start;
  background: var(--c-surf) !important; transform: none !important; border: 1px solid var(--c-filet) !important; border-radius: 6px !important; box-shadow: none !important; }
[data-theme^="cartes-"] .active-row .print:hover { transform: none !important; box-shadow: 0 0 0 2px var(--c-or) !important; }
[data-theme^="cartes-"] .print .caption { display: contents !important; }
[data-theme^="cartes-"] .print .ct-sym { grid-column: 1; grid-row: 1 / span 3; width: 72px; height: 72px; display: grid; place-items: center; border: 1.5px solid var(--c-tx2); border-radius: 50%; color: var(--c-tx); }
[data-theme^="cartes-"] .print .ct-sym.route { color: var(--c-mag); border-color: var(--c-mag); }
[data-theme^="cartes-"] .print .cap-row { grid-column: 2 / span 2; grid-row: 1; margin: 2px 0 6px !important; }
[data-theme^="cartes-"] .print .ptitle { font: 700 18px/1.2 'B612', sans-serif !important; color: var(--c-tx) !important; }
[data-theme^="cartes-"] .print .pdesc { grid-column: 2 / span 2; grid-row: 2; margin: 0 0 16px !important; font: 400 13px/1.5 'B612', sans-serif !important; color: var(--c-tx2) !important;
  display: -webkit-box !important; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
[data-theme^="cartes-"] .print .pstatus { grid-column: 2; grid-row: 3; align-self: center; margin: 0 !important; font: 400 12px/1 'B612', sans-serif !important; color: var(--c-tx2) !important; text-transform: none !important; letter-spacing: 0 !important; }
[data-theme^="cartes-"] .print .pstatus .dot { background: var(--c-ok) !important; box-shadow: none !important; }
[data-theme^="cartes-"] .print .cta { grid-column: 3; grid-row: 3; position: static !important; margin: 0 !important; min-height: 44px; display: inline-flex !important; align-items: center; padding: 0 16px !important;
  background: transparent !important; color: var(--c-or) !important; border: 1px solid var(--c-or) !important; border-radius: 4px !important; box-shadow: none !important; font: 700 14px/1 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; white-space: nowrap; filter: none !important; }

/* La trame sous la Salle des cartes : le rendu du thème principal, sans soin propre (les fiches n'ont pas de photo : ni tampon, ni ligne « Étape N · … » ; le numéro, l'état et l'avancement restent) */
[data-theme^="cartes-"] .print .tr-quoi, [data-theme^="cartes-"] .print .tr-tampon { display: none !important; }
[data-theme^="cartes-"] .print .tr-num, [data-theme^="cartes-"] .tr-band .tr-num { background: var(--c-surf2, var(--c-surf)); color: var(--c-tx); border-color: var(--c-tx2); font-family: 'Barlow Condensed', sans-serif; box-shadow: none; }
[data-theme^="cartes-"] .tr-suivante .tr-num { background: var(--c-or); color: var(--c-fond); border-color: var(--c-or); }
[data-theme^="cartes-"] .print.tr-suivante { outline-color: var(--c-or); }
[data-theme^="cartes-"] .tr-band { background: var(--c-surf); color: var(--c-tx); border: 1px solid var(--c-filet); border-radius: 6px; box-shadow: none; transform: none; font-family: 'B612', sans-serif; }
[data-theme^="cartes-"] .tr-band.tr-suivante { outline-color: var(--c-or); }
[data-theme^="cartes-"] .tr-band .tr-quoi, [data-theme^="cartes-"] .tr-band p { font-family: 'B612', sans-serif; color: var(--c-tx2); letter-spacing: 0; text-transform: none; }
[data-theme^="cartes-"] .tr-band .cta { background: transparent !important; color: var(--c-or) !important; border: 1px solid var(--c-or); border-radius: 4px; font: 700 14px/1 'B612', sans-serif; text-transform: none; letter-spacing: 0; padding: 0 16px; min-height: 44px; }
[data-theme^="cartes-"] .print.tr-suivante .cta { background: var(--c-or) !important; color: var(--c-fond) !important; }
[data-theme^="cartes-"] .tr-etat, [data-theme^="cartes-"] .tr-fait .tr-etat { color: var(--c-tx2); }
[data-theme^="cartes-"] button.tr-etat:focus-visible { outline-color: var(--c-tx2); }       /* le contour à l’encre de la base ne se voit pas sur la surface de la carte */
[data-theme^="cartes-"] .print.tr-suivante .pstatus, [data-theme^="cartes-"] .tr-band.tr-suivante .tr-etat { color: var(--mp-action) !important; font-weight: 700 !important; }       /* « À faire maintenant » : à la couleur d'action du thème (l'or de la nuit, le marine du jour : celle du bouton Sauvegarder) ; surface unie, le texte s'y lit */
[data-theme^="cartes-"] .tr-suivante .tr-etat .tr-ico { color: inherit; -webkit-text-stroke: 0; }
[data-theme^="cartes-"] .mp-tab .tr-prog { color: var(--c-tx); border-left-color: var(--c-filet); letter-spacing: 0; text-transform: none; }
[data-theme^="cartes-"] :is(.foot, #credits) { color: var(--c-tx2); }
[data-theme^="cartes-"] #credits .mp-signature { color: var(--c-or); }
@media (max-width: 719.98px) {
  [data-theme^="cartes-"] .ct-route, [data-theme^="cartes-"] .ct-ticks { display: none; }
  [data-theme^="cartes-"] .wall-head { min-height: 0; padding-top: 24px; }
  [data-theme^="cartes-"] .wall-head .tab { grid-template-columns: 78px auto; column-gap: 16px; }
  [data-theme^="cartes-"] .wall-head #mp-crest { width: 78px !important; height: 78px !important; }
  [data-theme^="cartes-"] .wall-head .tab h1 { font-size: 52px !important; }
  [data-theme^="cartes-"] .wall-head .tab .ribbon { font-size: 14px !important; margin-top: 6px; }
  [data-theme^="cartes-"] .mp-tab b { font-size: 24px !important; } [data-theme^="cartes-"] .mp-tab small { font-size: 13px !important; }
}
/* De 720 à 1 023 px : trois cartes par rangée ; le titre à 64 px, pour ne pas croiser le dessin de la route */
@media (min-width: 720px) and (max-width: 1023.98px) {
  [data-theme^="cartes-"] .wall-head .tab h1 { font-size: 64px !important; }
}
/* La carte serrée, sous 1 024 px */
@media (max-width: 1023.98px) {
  [data-theme^="cartes-"] .print { grid-template-columns: 52px 1fr auto; column-gap: 14px; padding: 14px !important; }
  [data-theme^="cartes-"] .print .ct-sym { width: 52px; height: 52px; } [data-theme^="cartes-"] .print .ct-sym svg { width: 26px; height: 26px; }
  [data-theme^="cartes-"] .print .ptitle { font-size: 16px !important; }
  [data-theme^="cartes-"] .print .cta { white-space: nowrap; padding: 0 12px !important; font-size: 13px !important; }
}
/* à trois par rangée dès 720 px, la marge de côté de la carte se serre : « ▶ Commencer l’étape N » (176 px) tient dans la largeur utile */
@media (min-width: 720px) and (max-width: 1023.98px) {
  [data-theme^="cartes-"] .print { padding: 14px 10px !important; }
  [data-theme^="cartes-"] .print .ct-sym { position: relative; left: 6px; }       /* la pastille du numéro ne recouvre pas le pictogramme ; la colonne du texte ne bouge pas (l’écart passe de 14 à 8 px) */
}
/* Les colonnes de la rangée rétrécissent sous le contenu des cartes : jamais une carte hors de la fenêtre. */
[data-theme^="cartes-"] .active-row { grid-template-columns: repeat(3, minmax(0, 1fr)); }
@media (max-width: 719.98px) { [data-theme^="cartes-"] .active-row { grid-template-columns: minmax(0, 1fr); } }
/* Chaque carte est son propre conteneur : quand sa largeur ne suffit pas à « pictogramme · pastille · bouton » sur une ligne, le bouton passe sous la pastille.
   Seuils, sur la largeur utile de la carte, dans la langue la plus longue : 72 + 18 + 92 + 18 + 141 = 341 px ; sous 1 024 px, 52 + 14 + 89 + 14 + 125 = 294 px.
   Quand la colonne du texte est elle-même plus étroite que le bouton (141 px en français, 146 en anglais ; 125 et 130 sous 1 024 px), le bouton prend toute la largeur utile. */
[data-theme^="cartes-"] .active-row .print { container-type: inline-size; grid-template-rows: auto auto auto 1fr; }
@media (min-width: 1024px) {
  @container (max-width: 340px) { [data-theme^="cartes-"] .print .cta { grid-column: 2 / span 2; grid-row: 4; justify-self: start; margin: 12px 0 0 !important; } }
  @container (max-width: 237px) { [data-theme^="cartes-"] .print .cta { grid-column: 1 / -1; } }
}
@media (max-width: 1023.98px) {
  @container (max-width: 293px) { [data-theme^="cartes-"] .print .cta { grid-column: 2 / span 2; grid-row: 4; justify-self: start; margin: 12px 0 0 !important; } }
  @container (max-width: 191px) { [data-theme^="cartes-"] .print .cta { grid-column: 1 / -1; } }
}
/* Le pied de la fiche « suivante » : son bouton « ▶ Commencer l'étape N » (196 px en français, 176 sous 1 024 px) est plus large que « ▶ Ouvrir l'outil » (141, 125) pour lequel les seuils ci-dessus sont calculés, et débordait de la fiche.
   Mêmes règles, seuils de la fiche à faire maintenant : « ● À faire maintenant » (126 px en français, sur une ligne ; 79 en anglais) + le bouton : 72 + 18 + 126 + 18 + 196 = 430 px ; sous 1 024 px, 52 + 14 + 126 + 14 + 176 = 382 px ; le bouton prend toute la largeur utile sous 72 + 18 + 196 = 286 px (242 sous 1 024 px).
   L'état passe au-dessus (rangée 3), le bouton dessous (rangée 4) ; l'état ne se coupe jamais. */
[data-theme^="cartes-"] .print .pstatus { white-space: nowrap; }
@media (min-width: 1024px) {
  @container (max-width: 430px) { [data-theme^="cartes-"] .print.tr-suivante .cta { grid-column: 2 / span 2; grid-row: 4; justify-self: start; margin: 12px 0 0 !important; } }
  @container (max-width: 286px) { [data-theme^="cartes-"] .print.tr-suivante .cta { grid-column: 1 / -1; } }
}
@media (max-width: 1023.98px) {
  @container (max-width: 382px) { [data-theme^="cartes-"] .print.tr-suivante .cta { grid-column: 2 / span 2; grid-row: 4; justify-self: start; margin: 12px 0 0 !important; } }
  @container (max-width: 242px) { [data-theme^="cartes-"] .print.tr-suivante .cta { grid-column: 1 / -1; } }
}
/* La carte trop étroite pour son titre ou son état à côté du pictogramme (« ● À faire maintenant » demande 52 + 14 + 127 = 193 px de largeur utile, et la marge d'une police plus large) :
   le titre, la description, l'état et le bouton passent sous le pictogramme, sur toute la largeur utile ; le bouton reste au pied de la carte. */
@media (max-width: 1023.98px) {
  @container (max-width: 199px) {
    [data-theme^="cartes-"] .print .ct-sym { grid-row: 1; }
    [data-theme^="cartes-"] .print .cap-row { grid-column: 1 / -1; grid-row: 2; margin-top: 10px !important; }
    [data-theme^="cartes-"] .print .pdesc { grid-column: 1 / -1; grid-row: 3; }
    [data-theme^="cartes-"] .print .pstatus { grid-column: 1 / -1; grid-row: 4; align-self: start; }
    [data-theme^="cartes-"] .print .cta, [data-theme^="cartes-"] .print.tr-suivante .cta { grid-column: 1 / -1; grid-row: 5; justify-self: start; margin: 12px 0 0 !important; }
  }
}
"""


# Archives (archives-jour, archives-nuit) : l'accueil est un dossier ouvert (couverture, bordereau des pièces). Le balisage .ar-* est écrit une fois, caché sous les six autres thèmes ; .ar-wrap et .ar-chemise
# n'y ont pas de boîte. Les polices ne sont posées dans les outils que sous ces deux thèmes (style#mp-ar-fonts, mpFrameTheme).
ARCHIVES_CSS = r"""
/* ===== ARCHIVES : l'accueil ===== */
.ar-only { display: none; }
.ar-wrap, .ar-chemise { display: contents; }
@A .atmos, @A .soviet-star, @A .print .pin, @A .print .shot, @A .print::before, @A .print::after, @A .board::before, @A .board::after { display: none !important; }
@A .rail { background: var(--ar-bond); border-bottom: 2px solid var(--ar-encre); backdrop-filter: none; }
@A .rail .plate { background: none; border: 0; }
@A .rail .plate .mark { color: var(--ar-encre); font: 18px/1 var(--ar-sten); letter-spacing: .03em; }
@A .rail :is(button, select) { color: var(--ar-encre) !important; border: 1px solid var(--ar-encre) !important; border-radius: 0 !important; background: transparent !important; font-family: var(--ar-form) !important; font-weight: 600 !important; font-size: 14px !important; letter-spacing: .02em !important; text-transform: none !important; }
@A .rail :is(button, select) svg { color: var(--ar-encre2); }
@A .rail #btn-work-save { background: var(--ar-encre) !important; }
@A .rail #btn-work-save, @A .rail #btn-work-save :is(svg, .mp-sv-word) { color: var(--ar-bond) !important; }
@A .rail .mp-sv-word { font-size: 12px !important; }
@A .rail .mp-sep { background: var(--ar-encre); }
@A .mp-sv-hub { background: var(--ar-bond); color: var(--ar-encre2); border-bottom-color: var(--ar-regle2); }
@A .ar-bande { display: block; position: relative; z-index: 6; text-align: center; font: 600 13px/24px var(--ar-form); letter-spacing: .32em; color: var(--ar-rouge); background: var(--ar-bond); border-bottom: 1px solid var(--ar-regle2); }
@A .tbm-panel { background: var(--ar-bond); border: 1px solid var(--ar-encre); border-top-width: 3px; }
@A .tbm-head { font-size: 12px; color: var(--ar-encre2); }
@A .mp-ex-title { color: var(--ar-encre); border-bottom-color: var(--ar-regle2); }
@A .mp-railbtn.mp-homeex { color: var(--ar-encre); border: 1px solid var(--ar-encre); border-radius: 0; background: var(--ar-bond); font: 600 14px var(--ar-form); letter-spacing: .02em; text-transform: none; }
@A .mp-homeex svg { color: var(--ar-encre2); }
@A .tbm-opt { color: var(--ar-encre); text-transform: none; letter-spacing: .02em; font-size: 14px; }
@A .tbm-opt:is(.active, :hover, :focus-visible, [aria-selected="true"]) { color: var(--ar-encre) !important; }
@A .tbm-opt:is(.active, :hover, :focus-visible) { background: var(--ar-kraft) !important; }
@A .tbm-opt[aria-selected="true"]::before { background: var(--ar-encre); }
@A #module-loading { background: var(--ar-sous); color: var(--ar-bas); }
@A #module-loading[data-err] button { color: var(--ar-bas); border-color: var(--ar-bas); }
@A .board { background: var(--ar-sous); padding: 48px 28px 34px; }
@A .ar-wrap { display: block; max-width: 1440px; margin: 0 auto; container: arw / inline-size; }
@A .ar-chemise { display: grid; grid-template-columns: 400px minmax(0, 1fr); gap: 24px; position: relative; padding: 24px; background: var(--ar-kraft); box-shadow: 0 18px 40px var(--ar-ombre); }
@A .ar-onglet { display: flex; align-items: center; position: absolute; left: 0; top: -32px; height: 33px; padding: 0 24px; background: var(--ar-kraft); font: 600 14px/1 var(--ar-form); letter-spacing: .14em; color: var(--ar-encre2); text-transform: uppercase; }
@A .ar-chemise > :is(.wall-head, .wall-stage) { margin: 0; max-width: none; width: auto; min-width: 0; background: var(--ar-bond); box-shadow: 0 2px 0 var(--ar-regle2), 0 12px 26px var(--ar-ombre); }
/* la couverture */
@A .wall-head { display: flex; flex-direction: column; align-items: stretch; flex-wrap: nowrap; gap: 0; padding: 34px 30px 30px 44px; }
@A .ar-trous { display: flex; position: absolute; left: 14px; top: 0; bottom: 0; flex-direction: column; justify-content: space-around; }
@A .ar-trous i { width: 13px; height: 13px; border-radius: 50%; background: var(--ar-kraft2); box-shadow: inset 0 1px 2px var(--ar-ombre); }
@A .wall-head .tab { display: flex; flex-direction: column; align-items: flex-start; background: none; border: 0; box-shadow: none; transform: none; padding: 0; }
@A #mp-crest { position: static; width: 128px; height: 128px; margin: 0 0 24px; transform: none; filter: none; }
@A .wall-head .tab h1 { order: 1; margin: 0; font: 92px/.88 var(--ar-sten); letter-spacing: .01em; color: var(--ar-encre); }
@A .wall-head .tab h1 .x { display: block; color: inherit; }
@A .wall-head .tab .ribbon { order: 2; margin: 18px 0 0; padding: 0; font: 400 14px/1.5 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--ar-encre); }
@A .wall-head #bigstamp { display: none; }       /* la fiche porte déjà « Diffusion restreinte » */
@A .ar-cartouche { display: block; margin: auto 0 0; border: 1px solid var(--ar-encre); font: 400 14px/1.3 var(--ar-type); color: var(--ar-encre); }
@A .ar-cartouche div { display: grid; grid-template-columns: 124px 1fr; border-top: 1px solid var(--ar-regle2); }
@A .ar-cartouche div:first-child { border-top: 0; }
@A .ar-cartouche span { padding: 9px 10px; font: 500 14px/1.1 var(--ar-form); color: var(--ar-encre2); border-right: 1px solid var(--ar-regle2); }
@A .ar-cartouche em { font-style: normal; padding: 8px 10px; }
/* le bordereau */
@A .wall-stage { display: block; padding: 26px 34px 28px; counter-reset: partie; }
@A .ar-titre { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 16px; font: 600 18px/1 var(--ar-form); letter-spacing: .16em; color: var(--ar-encre); text-transform: uppercase; }
@A .ar-titre small { font: 400 14px/1.3 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--ar-encre2); }
@A .mp-grp { padding: 0; margin: 14px 0 0; background: none; border: 0; counter-increment: partie; }
@A .mp-tab { position: static; flex-direction: row; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; padding: 8px 0 7px; background: none; color: var(--ar-encre); border: 0; border-bottom: 2px solid var(--ar-encre); border-radius: 0; box-shadow: none; transform: none; }
@A .mp-tab b { font: 600 24px/1 var(--ar-form); letter-spacing: 0; white-space: normal; }
@A .mp-tab b::before { content: counter(partie, upper-alpha) '. '; }
@A .mp-tab small { font: 400 14px/1 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--ar-encre2); }
@A .mp-tab .tr-prog { margin-left: auto; padding: 0; border: 0; color: var(--ar-encre); font-weight: 700; }
@A .active-row { display: block; }
@A :is(.print, .tr-band) { display: grid !important; grid-template-columns: 34px 62px auto minmax(0, 1fr) 190px; grid-template-rows: auto auto; column-gap: 14px; row-gap: 3px; align-items: center; width: auto; margin: 0; padding: 10px 0; background: none; color: var(--ar-encre); border: 0; border-bottom: 1px solid var(--ar-regle2); border-radius: 0; box-shadow: none; transform: none !important; }
@A :is(.print, .tr-band):not(:focus-visible) { outline: 0 !important; }
@A button.tr-etat:focus-visible { outline-color: var(--ar-encre); }
@A .print:focus-visible { outline: 2px solid var(--ar-encre); outline-offset: -2px; }
@A .print :is(.caption, .cap-row) { display: contents; }
@A :is(.print, .tr-band) .tr-num { position: static; grid-column: 1; grid-row: 1 / span 2; justify-self: center; display: grid; place-items: center; width: 32px; height: 32px; border: 0; box-shadow: none; background: none; color: var(--ar-encre); font: 24px/1 var(--ar-sten); }
@A .print .logo { grid-column: 2; grid-row: 1 / span 2; display: grid; place-items: center; width: 62px; height: 46px; padding: 0; color: var(--ar-encre); background: none; border: 1.5px solid var(--ar-encre); border-left: 8px solid var(--card-accent); font: 600 16px/1 var(--ar-form); letter-spacing: .08em; }
@A .print .ptitle { grid-column: 3; grid-row: 1; align-self: baseline; font: 600 18px/1.1 var(--ar-form); color: var(--ar-encre); white-space: nowrap; }
@A .print .tr-quoi { grid-column: 4; grid-row: 1; min-width: 0; margin: 0; align-self: baseline; font: 400 14px/1.2 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--ar-encre); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@A :is(.print, .tr-band) .tr-quoi-n { display: none; }
@A .print .pdesc { grid-column: 3 / span 2; grid-row: 2; margin: 0; font: 400 13px/1.35 var(--ar-type); color: var(--ar-encre2); opacity: 1; }
@A :is(.print, .tr-band) .pstatus { grid-column: 5; grid-row: 1; justify-self: end; display: inline-flex; align-items: center; gap: 7px; margin: 0; padding: 0; background: none; border: 0; border-radius: 0; font: 500 14px/1 var(--ar-form); letter-spacing: .03em; text-transform: none; color: var(--ar-encre); }
@media (pointer: coarse) { @A :is(.print, .tr-band) .pstatus { min-height: 44px; } }
@A :is(.print, .tr-band) .tr-ico { box-sizing: border-box; width: 14px; height: 14px; flex: none; border: 1.5px solid currentColor; font-size: 0; -webkit-text-stroke: 0; }
@A .tr-option .tr-ico { border-style: dashed; }
@A .tr-fait .tr-ico { background: linear-gradient(45deg, transparent 43%, currentColor 43% 57%, transparent 57%), linear-gradient(-45deg, transparent 43%, currentColor 43% 57%, transparent 57%); }
@A :is(.print, .tr-band) .cta { grid-column: 5; grid-row: 2; justify-self: stretch; display: grid; place-items: center; min-height: 44px; margin: 3px 0 0; padding: 0 10px; background: transparent !important; color: var(--ar-encre) !important; border: 1.5px solid var(--ar-encre); border-radius: 0; font: 600 14px/1 var(--ar-form); letter-spacing: .02em; text-transform: none; white-space: nowrap; opacity: 1; filter: none !important; }
/* l'étape à faire maintenant : la ligne sur kraft, le numéro dans un rond plein, le seul bouton plein de son cadre */
@A :is(.print, .tr-band).tr-suivante { background: color-mix(in srgb, var(--ar-kraft) 46%, var(--ar-bond)); box-shadow: -12px 0 0 color-mix(in srgb, var(--ar-kraft) 46%, var(--ar-bond)), 12px 0 0 color-mix(in srgb, var(--ar-kraft) 46%, var(--ar-bond)); }
@A .tr-suivante .tr-num { background: var(--ar-encre); color: var(--ar-bond); border-radius: 50%; font-size: 18px; }
@A :is(.print, .tr-band).tr-suivante .pstatus { font-weight: 600; }
@A :is(.print, .tr-band).tr-suivante .cta { background: var(--ar-encre) !important; color: var(--ar-bond) !important; }
@A .tr-band { border-bottom: 0; padding-bottom: 0; }
@A .tr-band .tr-r-txt { grid-column: 2 / span 3; grid-row: 1 / span 2; }
@A .tr-band .tr-quoi { margin: 0; font: 600 18px/1.1 var(--ar-form); letter-spacing: 0; text-transform: none; color: var(--ar-encre); }
@A .tr-band p { margin: 4px 0 0; font: 400 13px/1.35 var(--ar-type); color: var(--ar-encre2); }
@A .tr-band .tr-r-act { display: contents; }
@A #credits, @A #credits .mp-signature, @A .foot, @A .foot .right { color: var(--ar-bas); opacity: 1; }
@A #credits, @A #credits .mp-signature, @A .foot { font-size: 12px; }
@container arw (max-width: 1223px) {
  @A .ar-chemise { grid-template-columns: 300px minmax(0, 1fr); gap: 18px; padding: 18px; }
  @A .wall-head .tab h1 { font-size: 68px; }
  @A #mp-crest { width: 104px; height: 104px; }
  @A .wall-stage { padding: 22px; } @A .ar-cartouche div { grid-template-columns: 96px 1fr; }
  @A .print .ptitle { grid-column: 3 / span 2; } @A .print .tr-quoi { display: none; }
}
@media (max-width: 1023.98px) {
  @A .ar-chemise { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  @A .wall-head { padding: 20px 20px 18px 44px; } @A .ar-cartouche { display: none; }
  @A .wall-head .tab { display: grid; grid-template-columns: 88px minmax(0, 1fr); column-gap: 16px; align-items: center; }
  @A #mp-crest { grid-column: 1; grid-row: 1 / span 2; width: 88px; height: 88px; margin: 0; }
  @A .wall-head .tab h1 { grid-column: 2; grid-row: 1; font-size: 52px; } @A .wall-head .tab .ribbon { grid-column: 2; grid-row: 2; margin: 6px 0 0; font-size: 13px; }
}
@media (max-width: 719.98px) {
  @A .board { padding: 40px 8px 24px; } @A .ar-chemise { padding: 10px; gap: 10px; }
  @A .ar-bande { letter-spacing: .14em; font-size: 12px; } @A .ar-onglet { font-size: 12px; padding: 0 14px; letter-spacing: .08em; }
  @A .wall-head { padding: 16px 12px 16px 34px; } @A .wall-head .tab { grid-template-columns: 72px minmax(0, 1fr); column-gap: 12px; }
  @A #mp-crest { width: 72px; height: 72px; } @A .wall-head .tab h1 { font-size: 44px; }
  @A .wall-stage { padding: 16px 14px; }
  @A :is(.print, .tr-band) { grid-template-columns: 30px 54px minmax(0, 1fr) auto; grid-template-rows: auto auto auto; column-gap: 10px; }
  @A .print .logo { width: 54px; height: 40px; grid-row: 1; border-left-width: 6px; font-size: 14px; } @A :is(.print, .tr-band) .tr-num { grid-row: 1; }
  @A .print .ptitle { grid-column: 3 / span 2; white-space: normal; } @A .print .pdesc { grid-column: 2 / -1; padding-top: 4px; }
  @A :is(.print, .tr-band) .pstatus { grid-column: 2 / span 2; grid-row: 3; justify-self: start; min-height: 44px; } @A :is(.print, .tr-band) .cta { grid-column: 4; grid-row: 3; }
  @A .tr-band .tr-r-txt { grid-column: 2 / -1; grid-row: 1 / span 2; }
}
""".replace('@A', '[data-theme^="archives-"]')


# L'étiquette #mp-ev de l'accueil : la mission de la Ready Room pour laquelle le travail est préparé (suite_file_block.py, suiteEvPaint). Cachée, l'accueil ne change pas : le décor ne cède sa place (#bigstamp à toutes
# les largeurs ; le dessin de la route de la Salle des cartes de 720 à 1 023 px) que quand elle se voit.
EV_CSS = r"""
/* ===== L'ÉTIQUETTE DE LA MISSION PRÉPARÉE ===== */
#mp-ev{position:relative; z-index:4; box-sizing:border-box; display:grid; grid-template-columns:minmax(0,1fr) auto; column-gap:12px; align-items:center; min-width:0; background:var(--paper); color:var(--ink); border:1px solid var(--paper-edge); border-left:6px solid var(--stamp); border-radius:4px; padding:8px 6px 8px 14px; box-shadow:0 8px 20px rgba(0,0,0,.45); transform:rotate(.5deg); flex:1 1 100%;}
#mp-ev .ev-k{display:block; font-family:var(--f-mono); font-size:12px; letter-spacing:.12em; text-transform:uppercase; color:var(--ink-2);}
#mp-ev b{display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; font-family:var(--f-ui); font-weight:600; font-size:18px; line-height:1.25; overflow-wrap:anywhere;}
#mp-ev .ev-l{display:block; font-family:var(--f-ui); font-size:14px; line-height:1.4; color:var(--ink-2);}
#mp-ev .ev-w{display:block; font-family:var(--f-ui); font-size:14px; line-height:1.4; font-weight:600; color:#7f2f00;}
#mp-ev .ev-w[hidden]{display:none;}
#mp-ev .ev-x{width:44px; height:44px; border:0; background:none; color:inherit; font:400 24px/1 Arial,sans-serif; cursor:pointer; border-radius:4px;}
#mp-ev .ev-x:hover{background:rgba(0,0,0,.1);}
#mp-ev .ev-x:focus-visible{outline:2px solid currentColor; outline-offset:-4px;}
#mp-ev[hidden]{display:none;}
#mp-ev .ev-l i{font-style:normal; white-space:nowrap;}
@media(min-width: 1024px){
  #mp-ev{flex:1 1 320px; max-width:460px; margin-left:144px; align-self:center;}
}
#mp-ev:not([hidden]) ~ #bigstamp{display:none;}
@media(min-width: 720px) and (max-width: 1023.98px){ #mp-ev{margin-top:16px;} }
[data-theme^="cartes-"] #mp-ev{background:var(--c-surf); color:var(--c-tx); border:1px solid var(--c-filet); border-left:6px solid var(--c-mag); border-radius:6px; box-shadow:none; transform:none; flex:1 1 100%; max-width:640px; margin:0;}
[data-theme^="cartes-"] #mp-ev :is(.ev-k,.ev-l){color:var(--c-tx2); font-family:'B612',sans-serif; letter-spacing:0; text-transform:none;}
[data-theme^="cartes-"] #mp-ev b{font-family:'B612',sans-serif; font-weight:700; font-size:16px;}
@media(min-width: 720px) and (max-width: 1023.98px){ [data-theme^="cartes-"] .wall-head:has(#mp-ev:not([hidden])) .ct-route{display:none;} }
[data-theme="cartes-jour"] #mp-ev .ev-w{color:#8a4503; font-family:'B612',sans-serif;}
[data-theme="cartes-nuit"] #mp-ev .ev-w{color:#f0a35a; font-family:'B612',sans-serif;}
[data-theme^="archives-"] #mp-ev{background:none; color:var(--ar-encre); border:1px solid var(--ar-encre); border-left-width:6px; border-radius:0; box-shadow:none; transform:none; margin:24px 0; flex:none; max-width:none; align-self:stretch;}
[data-theme^="archives-"] #mp-ev .ev-k{font:500 14px/1.3 var(--ar-form); letter-spacing:0; text-transform:none; color:var(--ar-encre2);}
[data-theme^="archives-"] #mp-ev b{font:600 18px/1.25 var(--ar-form);}
[data-theme^="archives-"] #mp-ev .ev-l{font:400 13px/1.5 var(--ar-type); color:var(--ar-encre);}
[data-theme="archives-jour"] #mp-ev .ev-w{color:#8a4503; font-family:var(--ar-form);}
[data-theme="archives-nuit"] #mp-ev .ev-w{color:#f0a35a; font-family:var(--ar-form);}
@media(max-width: 1023.98px){ [data-theme^="archives-"] #mp-ev{margin:16px 0 0;} }
"""


# Le bouton « Wing » de la fiche d'HQ (sur la ligne du nom, à la même place sous les huit thèmes) et le lien de la signature. Posée après les feuilles de thème.
WING_CSS = r"""
/* ===== « WING » SUR LA FICHE D'HQ ; LA SIGNATURE ===== */
.hq-wing{position:relative;display:inline-flex;align-items:center;gap:6px;box-sizing:border-box;min-height:32px;margin:0 0 0 auto;padding:0 10px;border:1px solid var(--ink);border-radius:0;background:transparent;color:var(--ink);font-family:var(--f-ui);font-weight:600;font-size:12px;letter-spacing:.08em;text-transform:uppercase;white-space:nowrap;cursor:pointer}
.hq-wing[hidden]{display:none}
.hq-wing::after{content:'';position:absolute;inset:-7px}
.hq-wing:focus-visible{outline:2px solid currentColor;outline-offset:2px}
[data-theme^="cartes-"] .hq-wing{color:var(--c-or);border-color:var(--c-or);border-radius:4px;margin:-5px 0 -5px auto;font:700 13px/1 'B612',sans-serif;letter-spacing:0;text-transform:none}
[data-theme^="archives-"] .hq-wing{grid-column:4;grid-row:1 / span 2;justify-self:end;align-self:center;margin:0;color:var(--ar-encre);border:1.5px solid var(--ar-encre);font:600 14px/1 var(--ar-form);letter-spacing:.02em;text-transform:none}
[data-theme^="archives-"] #card-hq:has(.hq-wing:not([hidden])) :is(.pdesc,.tr-quoi){margin-right:92px}
@media (max-width: 719.98px) {
  [data-theme^="archives-"] .hq-wing{grid-column:4;grid-row:1}
  [data-theme^="archives-"] #card-hq:has(.hq-wing:not([hidden])) .ptitle{grid-column:3}
  [data-theme^="archives-"] #card-hq:has(.hq-wing:not([hidden])) .pdesc{margin-right:0}
}
#credits .mp-signature a{color:inherit;text-decoration:underline;text-underline-offset:4px}
#credits .mp-signature a:focus-visible{outline:2px solid currentColor;outline-offset:2px}
[data-theme="cartes-jour"] #credits .mp-signature{color:var(--c-tx);opacity:1}
"""


# ── Configuration ──────────────────────────────────────────────────────────────
OUT_FILE = 'dist/dcs_mission_plan.html'

# Le poids du shell écrit ne dépasse pas ce budget (octets) : au-delà, le build s'arrête. Le relever est une décision.
SHELL_BUDGET = 9_500_000

# status : 'active' = module embarqué ; 'soon' = carte voilée uniquement
# Ordre des modules actifs = ordre des cartes de la landing, en deux cadres selon la trame de chaque rôle : Mission Commander (rs, bg, hq) puis Flight Leader (fc, rp, dg).
# RÈGLE : Field Manual reste TOUJOURS le dernier module actif (il s'ouvre dans le shell, par la barre du haut) et n'a pas de carte :
# 'tile': None. Tout module activé plus tard s'insère avant lui, dans le cadre de son rôle.
MODULES = [
    {'id': 'rs', 'status': 'active', 'src': 'dist/dcs_recon_station.html',             'tile': 'tiles/rs.webp'},
    {'id': 'bg', 'status': 'active', 'src': 'dist/dcs_briefing_generator.html',       'tile': 'tiles/bg.webp'},
    {'id': 'hq', 'status': 'active', 'src': 'dist/dcs_hq.html',                        'tile': 'tiles/hq.webp'},
    {'id': 'fc', 'status': 'active', 'src': 'dist/dcs_flight_configurator.html',       'tile': 'tiles/fc.webp'},
    {'id': 'rp', 'status': 'active', 'src': 'dist/dcs_route_planner.html',             'tile': 'tiles/rp.webp'},
    {'id': 'dg', 'status': 'active', 'src': 'dist/dcs_datacard_generator.html',        'tile': 'tiles/kg.webp'},
    {'id': 'fm', 'status': 'active', 'src': 'dist/dcs_field_manual.html',              'tile': None},
]

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Le numéro de dev : un entier >= 0 (pas un booléen), sinon le build s'arrête avant d'écrire quoi que ce soit
if type(DEV_BUILD) is not int or DEV_BUILD < 0:
    raise SystemExit(f"[ERREUR] DEV_BUILD de version_block.py doit être un entier >= 0 ({DEV_BUILD!r}) — build arrêté")
FOOT_VERSION = (f'<span id="foot-version" data-dev-build>MP-V{SUITE_VERSION}+{DEV_BUILD}</span>' if DEV_BUILD > 0
                else f'<span id="foot-version">v{SUITE_VERSION}</span>')

# Les polices communes aux outils, dans l'ordre : le rang est celui de la marque « @@MPF<rang>@@ » posée dans un outil embarqué, et de la feuille <style id="mp-fonts"> du shell.
# Une police commune à venir s'ajoute à la liste, elle ne se recopie pas.
TOOL_FONTS = (
    ('OSWALD_500', 'Oswald', 500), ('OSWALD_700', 'Oswald', 700),
    ('STARDOS_400', 'Stardos Stencil', 400), ('STARDOS_700', 'Stardos Stencil', 700),
    ('ROBOTO_MONO_400', 'Roboto Mono', 400),
    ('B612_400', 'B612', 400), ('B612_700', 'B612', 700), ('B612_MONO_400', 'B612 Mono', 400),
    ('BARLOW_COND_500', 'Barlow Condensed', 500), ('BARLOW_COND_600', 'Barlow Condensed', 600),
    ('SPECIAL_ELITE', 'Special Elite', 400),
)
FONT_MARK = '@@MPF'
_FONT_DATA_RE = re.compile(r'data:font/[^,"\')]*,([A-Za-z0-9+/=]{1000,})')

# Les polices : celles de la suite, embarquées (octets d'assets.json) ; la page n'appelle aucune police distante
with open(os.path.join(SCRIPT_DIR, 'assets.json')) as _f:
    A = json.load(_f)
for _k in tuple(k for k, _, _ in TOOL_FONTS) + ('COURIER_PRIME_400', 'COURIER_PRIME_700', 'BIG_SHOULDERS_STENCIL_800'):
    if not A.get(_k):
        raise SystemExit(f"[ERREUR] Entrée manquante : {_k} dans assets.json")


_KEY_LANG_RE = re.compile(r"\bKEY_LANG\s*=\s*'([0-9A-Za-z_]+)'")
# Les seuls scripts que le <head> d'un module porte : des bibliothèques embarquées (aucun code d'outil), reconnues à leur mention en tête
_HEAD_LIB_BANNERS = ('/*!\n\nJSZip v3.10.1', '/*!\n * html2canvas 1.4.1', '/* @preserve\n * Leaflet 1.9.4', '/*! milsymbol 3.0.5')


def check_shell_only_block():
    """Garde d'identité : la garde du module seul (shell_only_block.build_block()) doit figurer exactement une fois, telle quelle,
    dans chacun des sept modules, dans une balise <script data-lang-key="lang_v1">, premier élément du <body> (la page seule est
    peinte : posée dans le <head>, la garde arrêtait l'analyse avant le <body>, et rien ne se peignait). Le <head> d'un module ne porte
    que des bibliothèques embarquées (JSZip, html2canvas, Leaflet, milsymbol), jamais un script d'outil. Sinon le build s'arrête avant
    toute écriture, en nommant le module."""
    block = build_shell_only_block()
    for mod in MODULES:
        try:
            with open(os.path.join(SCRIPT_DIR, mod['src']), 'r', encoding='utf-8') as fh:
                html = fh.read()
        except OSError as exc:
            raise SystemExit(f"[ERREUR] Module illisible ({exc}) — build arrêté")
        if html.count(block) != 1:
            raise SystemExit(f"[ERREUR] La garde du module seul de {mod['src']} diffère de shell_only_block.py (attendu : une fois, à l'identique) — build arrêté")
        if html.count(SHELL_ONLY_BEGIN) != 1 or html.count(SHELL_ONLY_END) != 1:
            raise SystemExit(f"[ERREUR] Un marqueur de la garde du module seul figure plusieurs fois dans {mod['src']} — build arrêté")
        key = _KEY_LANG_RE.search(html)
        if not key:
            raise SystemExit(f"[ERREUR] KEY_LANG introuvable dans {mod['src']} — build arrêté")
        if key.group(1) != 'lang_v1':
            raise SystemExit(f"[ERREUR] {mod['src']} ne lit pas la langue de la suite (lang_v1) : {key.group(1)} — build arrêté")
        tag = f'<script data-lang-key="{key.group(1)}">\n{block}</script>'
        if html.count(tag) != 1:
            raise SystemExit(f"[ERREUR] {mod['src']} : la garde du module seul n'est pas posée dans une balise <script data-lang-key=\"{key.group(1)}\"> — build arrêté")
        at = html.index(tag)
        head, head_end = html.find('<head>'), html.find('</head>')
        if head < 0 or head_end < head:
            raise SystemExit(f"[ERREUR] {mod['src']} : <head> introuvable — build arrêté")
        for sc in re.finditer(r'<script[^>]*>', html[head:head_end]):
            if not html[head + sc.end():head + sc.end() + 80].startswith(_HEAD_LIB_BANNERS):
                raise SystemExit(f"[ERREUR] {mod['src']} : le <head> porte un script qui n'est pas une bibliothèque embarquée — build arrêté")
        body = re.compile(r'<body[^>]*>\s*').search(html, head_end)
        if not body or html[head_end + len('</head>'):body.start()].strip() or body.end() != at:
            raise SystemExit(f"[ERREUR] {mod['src']} : la garde du module seul n'est pas le premier élément du <body> — build arrêté")
        print(f"  [OK] Garde du module seul identique à shell_only_block.py ({mod['src']})")


def check_suite_colors():
    """Les variables des feuilles de ui_block et de messages_block, posées par le shell sur la fenêtre du nom et sur #toast (suite_file_block.THEME_VARS),
    ont dans chacun des six outils la valeur que le shell leur donne, thème par thème (une variable qui ne change pas d'un thème à l'autre est celle de :root).
    Sinon le build s'arrête, en nommant l'outil, le thème et la variable."""
    for mod in MODULES:
        if mod['id'] in ('fm',):
            continue                                    # le Field Manual n'a ni fenêtre de suite ni toast
        with open(os.path.join(SCRIPT_DIR, mod['src']), 'r', encoding='utf-8') as fh:
            html = fh.read()
        for th, vs in SUITE_THEME_VARS.items():
            for var, val in vs.items():
                if var in ('--f-ui', '--f-stencil'):
                    pat = re.escape(var) + r'\s*:\s*' + re.escape(val)
                elif len({SUITE_THEME_VARS[x][var] for x in SUITE_THEME_VARS if x not in CARTES_THEMES + ARCHIVES_THEMES}) == 1 and (th not in CARTES_THEMES + ARCHIVES_THEMES or val == SUITE_THEME_VARS['cw-nato'][var]):
                    pat = r'(?::root|html)\s*\{[^}]*?' + re.escape(var) + r'\s*:\s*' + re.escape(val) + r'\s*[;}]'
                else:
                    pat = r'\[data-theme="' + th + r'"\]\s*\{[^}]*?' + re.escape(var) + r'\s*:\s*' + re.escape(val) + r'\s*[;}]'
                if not re.search(pat, html, re.I):
                    raise SystemExit(f"[ERREUR] {mod['src']} : {var} n'a pas la valeur {val} au thème {th} (la fenêtre du nom et le toast du shell l'ont) — build arrêté")
    print('  [OK] couleurs de la fenêtre du nom et du toast : celles des six outils, aux huit thèmes')


# Les textes de l'exemple de l'accueil : une seule table, la même en FR et en EN ; le shell en porte les libellés, le build les compare à celle-ci (les cinq outils n'ont plus de menu Exemple)
EX_BTN_TIP = {'fr': 'Charger l’exemple STEPPE WIND', 'en': 'Load the STEPPE WIND example'}
EX_BTN_LABEL = {'fr': 'Exemple', 'en': 'Example'}
EX_MENU = {'mc': 'Mission Commander — Recon Station, Briefing Generator',
           'fl': 'Flight Leader — Flight Configurator, Route Planner, Datacard Generator'}
EX_TOAST = {'mc': {'fr': 'Exemple STEPPE WIND chargé : Mission Commander', 'en': 'STEPPE WIND example loaded: Mission Commander'},
            'fl': {'fr': 'Exemple STEPPE WIND chargé : Flight Leader', 'en': 'STEPPE WIND example loaded: Flight Leader'}}
EX_TOOLS = {'bg': 'mc', 'rs': 'mc', 'rp': 'fl', 'dg': 'fl', 'fc': 'fl'}
WORK_FORMAT = 'dcs-mission-plan-work-v1'


def read_suite_examples():
    """Les deux fichiers d'exemple (samples/example_work_fr.json, _en.json), lus tels quels, sauf le champ « version » (celui du fichier de travail), qui prend SUITE_VERSION. Rend {fr: objet, en: objet}. Les contrôles sont ceux de check_suite_examples()."""
    out = {}
    for lang in ('fr', 'en'):
        path = os.path.join(SCRIPT_DIR, 'samples', 'example_work_%s.json' % lang)
        if not os.path.isfile(path):
            raise SystemExit(f"[ERREUR] Entrée manquante : {path} — build arrêté")
        with open(path, 'r', encoding='utf-8') as fh:
            try:
                out[lang] = json.load(fh)
            except ValueError as exc:
                raise SystemExit(f"[ERREUR] samples/example_work_{lang}.json illisible ({exc}) — build arrêté")
        if isinstance(out[lang], dict) and 'version' in out[lang]:
            out[lang]['version'] = SUITE_VERSION    # le fichier d'exemple porte le numéro de la suite (le champ « version » d'un fichier de travail)
        # La datacard de l'exemple n'a pas de mode : il suit le thème (la nuit sous Salle des cartes · nuit, le jour ailleurs). Le fichier garde son « mode » ; l'exemple posé dans le shell ne le porte pas.
        keys = out[lang].get('keys') if isinstance(out[lang], dict) else None
        if isinstance(keys, dict) and isinstance(keys.get('datacard_state_v1'), str):
            try:
                dc = json.loads(keys['datacard_state_v1'])
            except ValueError:
                dc = None
            if isinstance(dc, dict) and dc.get('mode') == 'day' and json.dumps(dc, separators=(',', ':'), ensure_ascii=False) == keys['datacard_state_v1']:
                del dc['mode']
                keys['datacard_state_v1'] = json.dumps(dc, separators=(',', ':'), ensure_ascii=False)
    return out


def check_suite_examples(ex, group_keys):
    """Les fichiers d'exemple : le format du fichier de travail, le théâtre Syria, les mêmes clés en FR et en EN, chaque clé dans un groupe, chaque valeur une chaîne qui se lit en JSON.
    group_keys : {groupe: [clés]}. Sinon le build s'arrête, en nommant le fichier et la clé."""
    in_group = {k for ks in group_keys.values() for k in ks}
    for lang in ('fr', 'en'):
        f, o = 'samples/example_work_%s.json' % lang, ex[lang]
        if not isinstance(o, dict) or o.get('format') != WORK_FORMAT:
            raise SystemExit(f"[ERREUR] {f} : format attendu {WORK_FORMAT} — build arrêté")
        if o.get('theatre') != 'Syria':
            raise SystemExit(f"[ERREUR] {f} : theatre attendu Syria ({o.get('theatre')!r}) — build arrêté")
        if not isinstance(o.get('keys'), dict) or not o['keys']:
            raise SystemExit(f"[ERREUR] {f} : keys absent ou vide — build arrêté")
        for k, v in o['keys'].items():
            if k not in in_group:
                raise SystemExit(f"[ERREUR] {f} : la clé {k} n'est d'aucun groupe — build arrêté")
            if not isinstance(v, str):
                raise SystemExit(f"[ERREUR] {f} : la valeur de {k} n'est pas une chaîne — build arrêté")
            try:
                json.loads(v)
            except ValueError:
                raise SystemExit(f"[ERREUR] {f} : la valeur de {k} ne se lit pas en JSON — build arrêté")
    if sorted(ex['fr']['keys']) != sorted(ex['en']['keys']):
        raise SystemExit("[ERREUR] les fichiers d'exemple FR et EN n'ont pas les mêmes clés — build arrêté")
    # Les presets d'emport sont personnels : le fc_state_v1 d'un exemple ne porte pas de « mine »
    for lang in ('fr', 'en'):
        fc = ex[lang]['keys'].get('fc_state_v1')
        if fc is not None and 'mine' in json.loads(fc):
            raise SystemExit("[ERREUR] samples/example_work_%s.json : fc_state_v1 porte « mine » (les presets ne sont pas dans un exemple) — build arrêté" % lang)


def check_no_example_menu():
    """Le menu Exemple ▾ n'est que sur l'accueil : aucun des cinq outils (EX_TOOLS) n'en porte le bouton, la fonction, les textes ni l'appel du shell ; un menu revenu arrête le build.
    HQ garde son propre bouton Example (l'escadre de démonstration) : il n'est pas dans EX_TOOLS."""
    markers = ('btn-example', 'workExample', 'MP_WORK_EXAMPLE', 'toolbar.example', 'tb.example', 'ExampleMenu')
    for mid in EX_TOOLS:
        src = next(m['src'] for m in MODULES if m['id'] == mid)
        with open(os.path.join(SCRIPT_DIR, src), 'r', encoding='utf-8') as fh:
            html = fh.read()
        for mk in markers:
            if mk in html:
                raise SystemExit(f"[ERREUR] {src} : le menu Exemple est revenu dans l'outil ({mk}) : il n'est que sur l'accueil — build arrêté")


def encode_file_b64(path):
    abs_path = os.path.join(SCRIPT_DIR, path)
    if not os.path.isfile(abs_path):
        raise SystemExit(f"[ERREUR] Entrée manquante : {abs_path}")
    with open(abs_path, 'rb') as f:
        return base64.b64encode(f.read()).decode('ascii')


def octets(n):
    """Un nombre d'octets groupé par trois, avec une espace ordinaire (8 000 000)."""
    return f'{n:,}'.replace(',', ' ')


def gzip_bytes(raw):
    """Le gzip de `raw`, écrit à la main : l'en-tête est fixe (mtime 0, XFL 2 pour le niveau 9, OS 255 : ceux de Python 3.13) autour d'un deflate brut de niveau 9, avec le CRC32 et la taille en queue.
    Python sort ainsi de l'équation (gzip.compress écrit un octet OS qui change d'une version à l'autre) : la sortie ne dépend plus que de l'implémentation de zlib (version imprimée par le build)."""
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = c.compress(raw) + c.flush()
    return b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff' + body + struct.pack('<II', zlib.crc32(raw), len(raw) & 0xffffffff)


def restore_fonts(text):
    """Les marques « @@MPF<rang>@@ » remises : chacune par le base64 de la police de ce rang (la même règle que decodeModule)."""
    return re.sub(FONT_MARK + r'(\d+)@@', lambda m: A[TOOL_FONTS[int(m.group(1))][0]], text)


def encode_module_b64(path):
    """Le HTML d'un outil (les octets de son fichier, de l'UTF-8), les polices de TOOL_FONTS remplacées par leur marque, compressé (gzip niveau 9, mtime 0 : les mêmes octets à chaque passage), puis en base64.
    Rend (base64, taille brute du fichier, taille compressée, texte marqué)."""
    abs_path = os.path.join(SCRIPT_DIR, path)
    if not os.path.isfile(abs_path):
        raise SystemExit(f"[ERREUR] Entrée manquante : {abs_path} (lancer d'abord les builds de modules)")
    with open(abs_path, 'rb') as fh:                    # les octets du fichier de l'outil, tels quels (un chemin texte retirerait les CR de ce qu'un outil embarque, ses feuilles de Leaflet)
        raw = fh.read()
    text = raw.decode('utf-8')                          # un fichier qui n'est pas de l'UTF-8 valide arrête le build
    if FONT_MARK in text:
        raise SystemExit(f"[ERREUR] {path} : l'outil porte déjà une marque de police ({FONT_MARK}) — build arrêté")
    for rank, (key, _, _) in enumerate(TOOL_FONTS):
        text = text.replace(A[key], f'{FONT_MARK}{rank}@@')
    if restore_fonts(text).encode('utf-8') != raw:
        raise SystemExit(f"[ERREUR] {path} : les polices remises ne redonnent pas le fichier — build arrêté")
    marked = text.encode('utf-8')
    packed = gzip_bytes(marked)
    if gzip.decompress(packed) != marked:
        raise SystemExit(f"[ERREUR] {path} : le compressé ne redonne pas le fichier — build arrêté")
    return base64.b64encode(packed).decode('ascii'), len(raw), len(packed), text


def build_module_html_js(modules):
    """N'encode que les modules 'active'. Chaque outil : poids brut, compressé, base64."""
    print(f'  [zlib] {zlib.ZLIB_RUNTIME_VERSION} (compilée avec {zlib.ZLIB_VERSION}) : le compressé change avec elle')
    lines = ['const MODULE_HTML = {']
    active = [m for m in modules if m['status'] == 'active']
    seen = {}                                           # base64 d'une police restée dans un outil → cet outil
    for i, mod in enumerate(active):
        b64, n_raw, n_gz, marked = encode_module_b64(mod['src'])
        for font in set(_FONT_DATA_RE.findall(marked)):
            if font in seen:
                raise SystemExit(f"[ERREUR] {seen[font]} et {mod['src']} portent la même police ({len(font)} caractères en base64) : l'ajouter à TOOL_FONTS — build arrêté")
            seen[font] = mod['src']
        comma = ',' if i < len(active) - 1 else ''
        lines.append(f'  {mod["id"]}: "{b64}"{comma}')
        print(f'  [OK] Module {mod["id"]} — {n_raw} octets bruts, {n_gz} compressés (gzip, sans les polices communes), {len(b64)} en base64')
    lines.append('};')
    return '\n'.join(lines)


def build_tile_uris(modules):
    """Encode les tuiles des modules qui ont une carte (le Field Manual n'en a pas : tile None)."""
    uris = {}
    for mod in modules:
        if not mod['tile']:
            continue
        b64 = encode_file_b64(mod['tile'])
        if b64 is None:
            print(f'  [WARN] Image tuile introuvable : {mod["tile"]} — placeholder utilisé', file=sys.stderr)
            uris[mod['id']] = ''
        else:
            uris[mod['id']] = f'data:image/webp;base64,{b64}'
            print(f'  [OK] Tuile {mod["id"]} — {len(b64)//1024} Ko base64')
    return uris


# ── La navigation de la suite : l'historique du navigateur, tenu par le shell seul ───────────────────────────────────────────────
# Texte brut (pas un f-string) : posé dans le gabarit par {NAV_JS}.
NAV_JS_SRC = r"""/* ── Le geste retour du téléphone : un niveau à la fois ────────────────────────────────────────────────────────────────
   Niveaux : 0 le mur (l'accueil) ; 1 un outil affiché (les six outils et le Field Manual) ; 2 au-dessus de l'outil, une fenêtre ou un menu ouvert (un seul niveau, quel que soit le nombre de fenêtres empilées) ;
   au mur, une fenêtre ou un menu du shell est le niveau 1. L'historique (history.state : { mp: niveau, tool: id ou null } ; l'entrée du mur, nulle ou { mp: 0 }) est tenu ici, par le shell seul : aucun outil n'y touche.
   Règle, quel que soit le chemin : l'entrée courante dit le niveau affiché, et il n'y a jamais plus de deux entrées au-dessus de celle du mur. Le niveau affiché se lit sur le DOM (NAV_LEVELS) : un MutationObserver sur le shell et sur
   chaque outil chargé ; une entrée s'ajoute à l'ouverture d'un niveau et se consomme (history.go) à sa fermeture, par n'importe quel geste (croix, Échap, choix, toucher au-dehors, code, « ◄ »).
   Le retour du navigateur ferme le niveau du dessus (une fenêtre par sa croix, un menu par un keydown Échap envoyé à son élément), ramène de l'outil au mur comme « ◄ », et quitte la page depuis le mur.
   NAV.h = le nombre d'entrées qu'on tient pour posées au-dessus du mur ; NAV.pending = les traversées que le shell a lui-même demandées (leur popstate n'est pas un geste de l'utilisateur). */
var NAV = { h: 0, pending: 0, timer: 0, booting: false, ok: true, queued: false, base: '', wallY: 0 };

/* La table unique : ce qui dit « un niveau est ouvert » dans un document (l'état tel que le DOM le montre). Commun au shell et à chaque outil : une fenêtre .ui-modal visible (#ui-confirm compris, et #mp-work-modal au shell),
   et un panneau .tbm-panel (liste au thème, « ⋯ », panneaux MN des barres et DSP du Route Planner, Exemple ▾ du shell : tous posés en fin de <body> et retirés à la fermeture). Propre à un outil : */
var NAV_COMMON = ['.ui-modal:not([hidden])', '.tbm-panel'];
var NAV_OWN = {
  rp: ['#fiche:not([hidden])', '#sr-panel:not([hidden])', '#dr-pop:not([hidden])'],      /* la fiche d'aérodrome (.rt-modal), la recherche, la liste des calques du dessin */
  fm: ['#fm-zoom:not([hidden])', 'body.fmnav-open']                                        /* le zoom d'un schéma, le panneau du sommaire */
};
function navSel(id) { return NAV_COMMON.concat(NAV_OWN[id] || []).join(', '); }
function navOpenIn(doc, id) { try { return !!doc.querySelector(navSel(id)); } catch (e) { return false; } }
function navToolDoc() { try { return activeModule && iframes[activeModule] ? iframes[activeModule].contentDocument : null; } catch (e) { return null; } }
function navLevel() {
  if (navOpenIn(document, 'shell')) return true;
  var d = navToolDoc();
  return !!d && navOpenIn(d, activeModule);
}
function navDepth() { return (activeModule ? 1 : 0) + (navLevel() ? 1 : 0); }

/* Fermer le niveau du dessus. Une fenêtre (.ui-modal, .rt-modal) se ferme par sa croix (la question #ui-confirm par son bouton Annuler), jamais par Échap : l'Échap synthétique remonterait au gestionnaire du document
   de l'outil (au Recon Station il remet l'outil de dessin à « sélection »). Un menu ou un panneau (.tbm-panel, recherche, calques, zoom, sommaire) ferme par Échap, envoyé de son élément : il remonte au document et à la fenêtre de l'outil,
   où les menus l'écoutent. Le shell d'abord (ses fenêtres sont au-dessus de l'outil), puis l'outil. Si le niveau est encore là : on rend faux. */
function navTopEl(doc, id) {
  var c = doc.getElementById('ui-confirm');
  if (c && !c.hidden) return c;
  var l = doc.querySelectorAll(navSel(id));
  return l.length ? l[l.length - 1] : null;
}
function navClosed(el, id) { return !el.isConnected || !el.matches(navSel(id)); }
function navCloseTop() {
  var pairs = [[document, 'shell']], td = navToolDoc();
  if (td) pairs.push([td, activeModule]);
  for (var i = 0; i < pairs.length; i++) {
    var doc = pairs[i][0], id = pairs[i][1];
    if (!navOpenIn(doc, id)) continue;
    var el = navTopEl(doc, id);
    if (!el) continue;
    try {
      if (el.matches('.ui-modal, .rt-modal')) {
        var no = el.id === 'ui-confirm' ? doc.getElementById('ui-confirm-cancel') : null;
        var x = no && !no.hidden && no.offsetParent !== null ? no : el.querySelector('.ui-close, .rt-close');
        if (x) x.click();
      } else {
        var W = doc.defaultView;
        el.dispatchEvent(new W.KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true, cancelable: true }));
      }
    } catch (e) { /* le document de l'outil ne répond pas */ }
    return navClosed(el, id);
  }
  return false;
}

/* L'état et l'adresse que dit un niveau : l'adresse est #<id> dès qu'un outil est affiché, rien d'autre (au mur, celle de la page, sans #) */
function navState(n) { return n === 0 ? { mp: 0 } : { mp: n, tool: activeModule || null }; }
function navAddr(n) { return n > 0 && activeModule ? NAV.base + '#' + activeModule : NAV.base; }
function navPush(n) { try { history.pushState(navState(n), '', navAddr(n)); } catch (e) { NAV.ok = false; } }
function navFix() {                          /* l'entrée courante dit le niveau et l'outil affichés (un outil à un autre sans le mur : l'entrée est remplacée, non ajoutée) */
  if (!NAV.ok) return;
  try {
    var st = history.state, n = NAV.h, want = navState(n), cur = st && typeof st.mp === 'number' ? st.mp : 0;
    var same = cur === n && (n === 0 || st.tool === want.tool) && (location.hash === (n > 0 && activeModule ? '#' + activeModule : ''));
    if (!same) history.replaceState(want, '', navAddr(n));
  } catch (e) { NAV.ok = false; }
}
function navGo(delta) {                      /* une traversée demandée par le shell : sa popstate n'est pas un geste */
  NAV.pending++;
  clearTimeout(NAV.timer);
  NAV.timer = setTimeout(navStuck, 1500);
  try { history.go(delta); } catch (e) { NAV.pending = 0; NAV.ok = false; }
}
function navStuck() {                        /* aucune popstate n'est venue (pas d'entrée où aller) : on repart de ce qu'on voit */
  if (!NAV.pending) return;
  NAV.pending = 0;
  if (NAV.booting) {
    NAV.booting = false;
    try { history.replaceState({ mp: 0 }, '', NAV.base); } catch (e) { NAV.ok = false; }
    NAV.h = 0;
  }
  navSync();
}

/* Le niveau affiché contre les entrées posées : une entrée de plus pour chaque niveau ouvert, une traversée de moins pour chaque niveau fermé */
function navSync() {
  if (!NAV.ok || NAV.pending > 0 || NAV.booting) return;
  var d = navDepth();
  if (d > NAV.h) { while (NAV.h < d) { NAV.h++; navPush(NAV.h); } }
  else if (d < NAV.h) { var n = NAV.h - d; NAV.h = d; navGo(-n); }
  else navFix();
}
function navQueue() {
  if (NAV.queued) return;
  NAV.queued = true;
  var run = function () { if (!NAV.queued) return; NAV.queued = false; navSync(); };
  (window.requestAnimationFrame || setTimeout)(run);
  setTimeout(run, 150);
}
function navWatch(doc) {
  try {
    new MutationObserver(navQueue).observe(doc.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'class', 'style', 'aria-expanded'] });
  } catch (e) { console.warn('[M·P] niveaux : ' + e); }
}
/* Un outil qui change de page par son adresse interne (le Field Manual : location.hash) ajouterait des entrées à l'historique de la suite : ces changements d'adresse remplacent l'entrée au lieu d'en ajouter.
   Avec l'API de navigation : le changement est annulé et rejoué en location.replace. Sans elle (Safari avant 26.2, Firefox avant 147, vieux WebView) : le shell prend les clics sur les liens d'ancre du manuel, en capture,
   et enveloppe ses fonctions de page (fmGo, navigate) pour passer par le même location.replace. */
function navFmReplace(w, id) { w.location.replace(w.location.href.split('#')[0] + '#' + id); }
function navFmGo(w, id) {
  if (w.location.hash === '#' + id) { if (w.onHashChange) w.onHashChange(); } else navFmReplace(w, id);
  var r = w.document.getElementById('fm-root');
  if (r) { try { r.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } }
}
function navFrame(iframe) {
  try {
    var w = iframe.contentWindow;
    if (!w) return;
    if (w.navigation && w.navigation.addEventListener) {
      w.navigation.addEventListener('navigate', function (e) {
        if (e.cancelable && e.navigationType === 'push' && e.hashChange && e.destination && e.destination.sameDocument) { e.preventDefault(); w.location.replace(e.destination.url); }
      });
    } else if (typeof w.fmGo === 'function') {
      w.fmGo = function (h) { navFmGo(w, h); };
      w.navigate = function (id) { navFmReplace(w, id); };
      w.document.addEventListener('click', function (e) {
        var a = e.target && e.target.closest ? e.target.closest('a[href^="#"]') : null;
        var h = a ? a.getAttribute('href').slice(1) : '';
        if (!h) return;
        e.preventDefault(); e.stopPropagation();
        navFmGo(w, h);
      }, true);
    }
  } catch (e) { /* l'outil garde ses entrées */ }
}

/* Le retour du navigateur (ou « Avancer ») : l'entrée où l'on arrive dit un niveau E ; on le met d'accord avec ce qui est affiché */
function navPop(ev) {
  var st = ev.state, E = st && typeof st.mp === 'number' ? st.mp : 0;
  if (NAV.pending > 0) {
    NAV.pending--;
    if (NAV.pending > 0) return;
    clearTimeout(NAV.timer);
    if (NAV.booting) { navBoot(); return; }
    if (E === NAV.h) { navFix(); navSync(); return; }
  }
  if (NAV.booting) { navBoot(); return; }
  if (E === NAV.h) { navFix(); return; }
  if (E > NAV.h) { navGo(NAV.h - E); return; }                        /* « Avancer » sur une entrée qui décrit plus que ce qui est affiché : un retour en silence, rien n'est rouvert */
  var skipped = NAV.h - E;                                            /* un retour : le niveau du dessus se ferme, ou l'outil ramène au mur comme « ◄ » */
  NAV.h = E;
  for (var g = 0; g < 12; g++) {                                      /* le navigateur a pu sauter plusieurs entrées (appui long, history.go(-2)) : les niveaux se ferment un à un jusqu'à l'entrée d'arrivée */
    var lvl = navLevel();
    if (((activeModule ? 1 : 0) + (lvl ? 1 : 0)) <= E) break;
    if (lvl) {
      var shut = navCloseTop();
      if (navLevel()) { if (skipped >= 2 && shut) continue; break; }  /* un seul retour : une fenêtre reste dessous, navSync rétablit l'entrée du niveau 2 */
    } else goHub();
  }
  navSync();
}

/* Au chargement : une entrée de niveau restaurée par le navigateur (rechargement) se corrige ; #<id> connu : le mur, puis l'outil ([mur, outil]) ; inconnu : le mur, adresse nettoyée */
function navBoot() {
  var st = history.state, E = st && typeof st.mp === 'number' ? st.mp : 0;
  var id = E > 0 ? ((st && st.tool) || '') : (location.hash || '').replace(/^#/, '');
  var known = !!(id && MODULE_HTML[id]);
  NAV.booting = false;
  try {
    if (E === 0) {
      if (location.hash || (st && st.mp !== 0)) history.replaceState({ mp: 0 }, '', NAV.base);
      NAV.h = 0;
      if (known) openModule(id);
      return;
    }
    if (E === 1 && known) { NAV.h = 1; openModule(id); return; }       /* l'entrée restaurée devient celle de l'outil : [mur, outil] */
    if (history.length > 1) { NAV.h = E; NAV.booting = true; navGo(-1); return; }   /* une entrée de fenêtre, ou d'un outil inconnu : un retour, puis on recommence ; rien n'est rouvert */
    history.replaceState({ mp: 0 }, '', NAV.base);
    NAV.h = 0;
  } catch (e) { NAV.ok = false; if (known) openModule(id); }
}

/* La question avant de quitter : tant qu'une mission d'HQ est ouverte (mission_snapshot_v1 dans le stockage, que le shell efface au démarrage), le navigateur demande avant de quitter, de recharger ou de s'en aller */
function navMissionOpen() { try { return localStorage.getItem('mission_snapshot_v1') !== null; } catch (e) { return false; } }
function navInit() {
  NAV.base = location.href.split('#')[0];
  try { if ('scrollRestoration' in history) history.scrollRestoration = 'manual'; } catch (e) { /* le défilement du mur est rendu par le shell */ }
  window.addEventListener('popstate', navPop);
  window.addEventListener('beforeunload', function (e) {
    if (!navMissionOpen()) return;
    e.preventDefault();
    e.returnValue = '';
  });
  navWatch(document);
  navBoot();
}
"""


# ── Le kneeboard du Flight Configurator (lot mp-kneeboard) : les pages du Briefing Generator et du Datacard Generator, rendues par l'outil lui-même ───────────
# Texte brut (pas un f-string) : posé dans le gabarit par {KB_JS}.
KB_JS_SRC = r"""/* ── Le kneeboard : le shell offre aux outils de lister et de rendre les pages du BG et du DG, et porte au Flight Configurator les pages envoyées ──────────────────────
   MP_KB_TOOL(id, req) : l'outil id (bg ou dg) répond à req par sa seule fonction MP_KB_PAGES (ready, list, render, red), qui rend ses pages par son propre code d'export.
     L'outil ouvert mais caché est posé un instant hors de l'écran (display: block, position: fixed, left: -20000px, à la taille de la fenêtre), puis remis tel qu'il était ;
     un outil jamais ouvert est chargé dans un cadre hors de l'écran, attendu (10 s au plus), puis retiré. Rien ne s'affiche ; activeModule et iframes ne changent pas.
     Les appels passent un à un (KB.q). La réponse est recopiée dans le shell (les images en Blob du shell) avant que le cadre ne parte.
   MP_KB_TARGET() et MP_KB_SEND(outil, pages) : « Vers le kneeboard » du BG et du DG, et les bandes de carte du Route Planner. Le Flight Configurator est chargé caché s'il ne
     l'est pas (un outil de la suite comme un autre, dans iframes) ; il dit son groupe choisi, puis prend les pages (MP_KB_RECEIVE), en mémoire seulement ; chaque image garde son type. */
var KB = { q: Promise.resolve(), tools: ['bg', 'dg'], waitMs: 10000, callMs: 30000, cleanMs: 2000 };
/* Le ménage des images du kneeboard (SUITE.kbClean) est attendu, au plus 2 s, avant qu'un outil démarre : le premier cadre ne reçoit son outil qu'après */
function kbCleanWait() { var p = (typeof SUITE !== 'undefined' && SUITE.kbClean) || null; return p ? Promise.race([p.catch(function () {}), kbSleep(KB.cleanMs)]) : Promise.resolve(); }
function kbSleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
function kbOffCss() { return 'display:block;position:fixed;left:-20000px;top:0;width:' + window.innerWidth + 'px;height:' + window.innerHeight + 'px;border:0;'; }
/* La réponse d'un outil, recopiée dans le shell : les données par JSON, chaque image (pngs) en un Blob neuf */
async function kbCopy(res) {
  if (!res || typeof res !== 'object') return res === undefined ? null : JSON.parse(JSON.stringify(res));
  var pngs = Array.isArray(res.pngs) ? res.pngs : null, out = {};
  Object.keys(res).forEach(function (k) { if (k !== 'pngs') out[k] = res[k]; });
  out = JSON.parse(JSON.stringify(out));
  if (pngs) {
    out.pngs = [];
    for (var i = 0; i < pngs.length; i++) out.pngs.push(pngs[i] ? new Blob([await pngs[i].arrayBuffer()], { type: 'image/png' }) : null);
  }
  return out;
}
/* L'outil prêt : sa fonction est là et dit oui (ready), au plus 10 s après le début de l'appel */
async function kbReady(win, t0) {
  for (;;) {
    try { if (win && win.document.readyState === 'complete' && typeof win.MP_KB_PAGES === 'function' && await win.MP_KB_PAGES({ op: 'ready' })) return true; } catch (e) { /* pas encore */ }
    if (Date.now() - t0 > KB.waitMs) return false;
    await kbSleep(150);
  }
}
async function kbCallNow(id, req) {
  if (KB.tools.indexOf(id) < 0 || !MODULE_HTML[id]) return { err: 'nothing' };
  var t0 = Date.now(), f = iframes[id], temp = null, old = null;
  while (f && f.mpState !== 'ready' && iframes[id] === f && Date.now() - t0 < KB.waitMs) await kbSleep(100);       /* l'outil se charge (on vient de l'ouvrir) : on l'attend */
  if (f && iframes[id] !== f) f = iframes[id] || null;
  var mv = document.getElementById('module-view'), shown = !!mv && getComputedStyle(mv).display !== 'none';
  if (f && f.mpState === 'ready' && shown) {       /* #module-view caché (retour à l'accueil) : un cadre à part, posé sur body, comme pour un outil jamais ouvert */
    if (f.style.display === 'none') { old = f.getAttribute('style') || ''; f.style.cssText = kbOffCss(); }
  } else {
    temp = document.createElement('iframe');
    temp.id = 'kb-' + id;
    temp.title = id;
    temp.setAttribute('aria-hidden', 'true');
    temp.tabIndex = -1;
    temp.style.cssText = kbOffCss();
    var loaded = new Promise(function (res) {
      temp.addEventListener('load', function () { if (temp.mpKb === 'loading') { temp.mpKb = 'ready'; res(true); } });
      setTimeout(function () { res(false); }, KB.waitMs);
    });
    document.body.appendChild(temp);
    try { var h = await decodeModule(MODULE_HTML[id]); await kbCleanWait(); temp.mpKb = 'loading'; temp.srcdoc = h; }
    catch (e) { temp.remove(); return { err: 'nothing' }; }
    if (!await loaded) { temp.remove(); return { err: 'nothing' }; }
    try { mpFrameTheme(temp.contentDocument, document.body.getAttribute('data-theme') || 'cw-nato'); } catch (e) { /* le thème est facultatif */ }
  }
  try {
    var win = (temp || f).contentWindow;
    if (!await kbReady(win, t0)) return { err: 'nothing' };
    var late = {};       /* l'outil qui ne répond pas en 30 s : rien ne se rend, le cadre part et la file se libère */
    var res = await Promise.race([win.MP_KB_PAGES(req), kbSleep(KB.callMs).then(function () { return late; })]);
    if (res === late) return { err: 'nothing' };
    return await kbCopy(res);
  } catch (e) {
    console.warn('[M·P] kneeboard ' + id + ' : ' + e);
    return { err: 'nothing' };
  } finally {
    if (temp) temp.remove();
    if (old !== null) { f.setAttribute('style', old); if (activeModule === id) f.style.display = 'block'; }       /* l'outil qu'on a ouvert pendant le rendu reste à l'écran */
  }
}
window.MP_KB_TOOL = function (id, req) {
  var job = KB.q.then(function () { return kbCallNow(id, req); });
  KB.q = job.catch(function () {});
  return job;
};
/* Le Flight Configurator, chargé caché s'il ne l'est pas ; sa fenêtre, ou null au bout de 10 s */
async function kbFc() {
  var t0 = Date.now();
  if (!iframes.fc) mpMakeFrame('fc', true);
  for (;;) {
    var f = iframes.fc;
    try { if (f && f.mpState === 'ready' && typeof f.contentWindow.MP_KB_RECEIVE === 'function') return f.contentWindow; } catch (e) { /* pas encore */ }
    if (Date.now() - t0 > KB.waitMs) return null;
    await kbSleep(100);
  }
}
window.MP_KB_TARGET = async function () {
  var w = await kbFc();
  if (!w) return { err: 'fc' };
  try { return JSON.parse(JSON.stringify(w.MP_KB_RECEIVE(null, null))); } catch (e) { return { err: 'fc' }; }
};
window.MP_KB_SEND = async function (tool, pages) {
  var w = await kbFc();
  if (!w) return { err: 'fc' };
  try {
    var copies = [];
    for (var i = 0; i < pages.length; i++) copies.push({ title: String(pages[i].title || ''), png: new Blob([await pages[i].png.arrayBuffer()], { type: pages[i].png.type || 'image/png' }) });
    return JSON.parse(JSON.stringify(await w.MP_KB_RECEIVE(String(tool), copies)));
  } catch (e) { console.warn('[M·P] kneeboard : ' + e); return { err: 'fc' }; }
};
/* MP_RR_CALQUE() : le calque DCS Battleground du serveur, pour le Route Planner (window.parent.MP_RR_CALQUE). Attend la détection de la Ready Room ; hors Ready Room, rend null sans aucune requête ;
   sinon GET /api/calques/battleground : 200 → l'objet JSON lu ({ err: true } s'il n'est pas du JSON), 404 → { none: true } (le serveur n'a pas de calque), un autre statut ou une erreur réseau → { err: true }. */
window.MP_RR_CALQUE = async function () {
  try { await SUITE.rrReady; } catch (e) { /* la détection ne rejette pas */ }
  if (!SUITE.rr) return null;
  var r;
  try { r = await fetch('/api/calques/battleground', { credentials: 'same-origin', cache: 'no-store' }); } catch (e) { return { err: true }; }
  if (r.status === 404) return { none: true };
  if (r.status !== 200) return { err: true };
  try { return await r.json(); } catch (e) { return { err: true }; }
};
"""


def build_html(module_html_js, tile_uris, suite_examples_js):
    MESSAGES_CSS = build_messages_css()          # le toast : la feuille de messages_block.py, telle quelle (le shell parle par le même toast que les outils)
    UI_CSS = build_ui_css()                      # la feuille de ui_block.py, telle quelle : la fenêtre du nom est une .ui-modal (le shell ne reçoit pas le script de ui_block)
    BAR_JS = build_bar_js()                      # la séquence de réduction de la barre et le menu « ⋯ » de ui_block.py, tels quels : le rail de l'accueil les prend (la part « barre » du script du bloc, comme le Field Manual)
    SUITE_CSS = build_suite_file_css()           # les couleurs de ces deux feuilles, posées sur la fenêtre du nom et sur #toast
    MESSAGES_JS = build_messages_block()
    CREDITS_JS = build_credits_block()         # le « i » des crédits et sa bulle (credits_block.py)
    SUITE_JS = build_suite_file_block()
    WORK_PART_JS = build_work_part_block()       # workRoutes et workBriefing : la lecture d'un fichier de travail par la question d'ouverture
    TYPES_JS = build_aircraft_types_block()       # gameAircraftName : les appareils des vols d'un fichier
    NAV_JS = NAV_JS_SRC
    KB_JS = KB_JS_SRC
    SUITE_HTML = build_suite_file_html()
    # Les polices communes, écrites une fois : decodeModule les remet dans l'outil qu'il ouvre (la marque de rang n prend la n-ième)
    FONTS_CSS = '\n'.join(f"@font-face{{ font-family:'{family}'; font-weight:{weight}; font-display:swap; src:url('data:font/woff2;base64,{A[key]}') format('woff2'); }}"
                          for key, family, weight in TOOL_FONTS)
    tile_hq = tile_uris.get('hq', '')
    tile_bg = tile_uris.get('bg', '')
    tile_rs = tile_uris.get('rs', '')
    tile_rp = tile_uris.get('rp', '')
    tile_dg = tile_uris.get('dg', '')
    tile_fc = tile_uris.get('fc', '')

    return brand_tab_icons(f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, interactive-widget=resizes-content">
<title>DCS Mission Plan</title>
<style id="mp-fonts">
{FONTS_CSS}
</style>
<style>
/* ============================================================
   DCS MISSION PLAN — DA v4 (shell)
   Landing « Mur de situation » — 4 thèmes
   ============================================================ */
:root{{
  --paper:#d8c9a5; --paper-edge:#8a7a52; --ink:#1f1c16; --ink-2:#463f30;
  --accent:#a98a4e; --olive:#4a5230; --stamp:#a83524; --amber:#c0892a;
  --board:#2a2417; --board-2:#1a1610; --lamp:rgba(255,228,168,.22);
  --line:rgba(192,137,42,.30); --grain:.08; --scan:0; --rot:-2.6deg; --rad:2px;
  --f-disp:'Roboto Mono','Courier New',monospace;
  --f-sten:'Stardos Stencil','Impact',sans-serif;
  --f-ui:'Oswald','Arial Narrow',sans-serif;
  --f-body:'Oswald','Arial Narrow',sans-serif;
  --f-mono:'Roboto Mono','Courier New',monospace;
  --a-hq:#4FB286; --a-bg:#c0892a; --a-rp:#3fb0c6; --a-dg:#a3a0e0; --a-rs:#c95a9c; --a-fc:#d0784a; --a-fm:#7E8FA6;
}}
[data-theme="cw-nato"]{{ --khaki:#807454; --paper:#d8c9a5; --paper-edge:#8a7a52; --ink:#1f1c16; --ink-2:#463f30;
  --accent:#a98a4e; --olive:#4a5230; --stamp:#a83524; --rust:#7a3a20;
  --board:#2a2417; --board-2:#1a1610; --lamp:rgba(255,228,168,.22);
  --line:rgba(192,137,42,.30); --grain:.08; --scan:0; --rot:-2.6deg; --rad:2px; }}
[data-theme="cw-soviet"]{{ --khaki:#3a4a2e; --paper:#d9cfb0; --paper-edge:#8a8060; --ink:#1f1c16; --ink-2:#463f30;
  --accent:#b3a789; --olive:#2f3a26; --stamp:#841e1e; --rust:#6b2a20;
  --board:#231d12; --board-2:#15110a; --lamp:rgba(255,224,150,.20);
  --line:rgba(217,207,176,.26); --grain:.09; --scan:0; --rot:-4deg; --rad:1px; }}
[data-theme="modern-nato"]{{ --khaki:#5c6b7a; --paper:#e8e3d8; --paper-edge:#948c7c; --ink:#15181c; --ink-2:#3a4048;
  --accent:#7a8a98; --olive:#2a3038; --stamp:#1a1a1a; --rust:#2a2a2a;
  --board:#10141a; --board-2:#080b0f; --lamp:rgba(170,200,225,.14);
  --line:rgba(122,138,152,.30); --grain:.03; --scan:.06; --rot:-.8deg; --rad:6px; }}
[data-theme="modern-east"]{{ --khaki:#4a5238; --paper:#cdc6b8; --paper-edge:#7a7466; --ink:#1a1610; --ink-2:#3d3024;
  --accent:#8a7c5e; --olive:#3d3024; --stamp:#7a2424; --rust:#5a1a1a;
  --board:#16110b; --board-2:#0c0805; --lamp:rgba(220,190,150,.14);
  --line:rgba(160,120,80,.26); --grain:.05; --scan:.04; --rot:-1.4deg; --rad:4px; }}

*{{box-sizing:border-box;margin:0;padding:0;}}
button:focus-visible, select:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible,
a[href]:focus-visible, [tabindex]:focus-visible, [role="button"]:focus-visible {{
  outline: 2px solid var(--mp-action); outline-offset: 2px;
}}
html,body{{height:100%; overscroll-behavior-y:none;}}
body{{font-family:var(--f-body); background:var(--board-2); color:var(--paper); min-height:100vh; overflow-x:hidden; transition:background .5s ease;}}
.app{{position:relative; z-index:3; min-height:100vh; display:flex; flex-direction:column;}}

/* ===== RAIL ===== */
.rail{{display:flex; align-items:center; gap:14px; flex-wrap:wrap; padding:11px 22px; border-bottom:1px solid var(--line);
  position:relative; z-index:6; background:linear-gradient(180deg, rgba(0,0,0,.6), rgba(0,0,0,.18)); backdrop-filter:blur(2px);}}
.plate{{display:flex; align-items:baseline; gap:9px; padding:5px 11px; border:1px solid var(--line); border-radius:var(--rad);
  background:linear-gradient(180deg, rgba(255,255,255,.06), rgba(0,0,0,.3));}}
.plate .mark{{font-family:var(--f-ui); font-weight:500; font-size:16px; letter-spacing:.06em; color:var(--mp-text);}}
.plate .sub{{font-family:var(--f-mono); font-size:12px; letter-spacing:.24em; color:var(--accent); text-transform:uppercase;}}
.plate .mp-plate-picto{{vertical-align:-6px; margin-right:10px;}}
.rail .spacer{{flex:1;}}
.ctrl{{display:flex; align-items:center; gap:8px;}}
.seg{{display:inline-flex; border:1px solid var(--line); border-radius:var(--rad); overflow:hidden;}}
.seg button{{font-family:var(--f-ui); font-weight:500; font-size:12px; letter-spacing:.06em; text-transform:uppercase; background:rgba(0,0,0,.4);
  color:var(--accent); border:none; padding:7px 13px; cursor:pointer;}}
.seg button + button{{border-left:1px solid var(--line);}}
.seg button.on{{background:var(--amber); color:#15120c;}}
.theme-sel{{font-family:var(--f-ui); font-weight:500; font-size:12px; letter-spacing:.05em; text-transform:uppercase; background:transparent;
  color:var(--mp-text); border:1px solid var(--mp-line); padding:7px 11px; border-radius:var(--rad); cursor:pointer; outline:none;}}

/* ---------- Liste du thème au thème de la landing (lot mp-ui-listes) ----------
   Le <select> reste dans la page, masqué ; un bouton de mêmes classes prend sa place (voir initToolbarMenus). */
select[data-tbm-src] {{ display: none !important; }}
.tbm-trigger {{ position: relative; display: inline-block; text-align: left; white-space: nowrap; }}
.tbm-lbl {{ display: block; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; padding: 4px 16px 4px 4px; margin: -3.25px 0 -2.75px; pointer-events: none; }}
.tbm-lbl::after {{ content: attr(data-w); display: block; height: 0; overflow: hidden; visibility: hidden; white-space: pre; }}
@supports (width: calc-size(max-content, round(up, size, 1px))) {{ .tbm-lbl::after {{ width: calc-size(max-content, round(up, size, 1px)); }} }}
.tbm-trigger::after {{ content: ''; position: absolute; right: 3px; top: 50%; width: 10px; height: 6px; margin-top: -3px; pointer-events: none;
  background: currentColor; -webkit-mask: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 6'><path d='M1 1l4 4 4-4' fill='none' stroke='black' stroke-width='2'/></svg>") center / 10px 6px no-repeat;
  mask: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 6'><path d='M1 1l4 4 4-4' fill='none' stroke='black' stroke-width='2'/></svg>") center / 10px 6px no-repeat; }}
.tbm-trigger-open {{ border-color: var(--mp-action) !important; }}
.tbm-panel {{
  position: fixed; z-index: 5000; min-width: 180px; max-width: min(340px, calc(100vw - 16px));
  max-height: min(62vh, 440px); overflow-y: auto; overscroll-behavior: contain;
  background: linear-gradient(180deg, var(--board) 0%, var(--board-2) 100%);
  border: 1px solid var(--line); border-top: 3px solid var(--mp-text-2); border-radius: var(--rad);
  box-shadow: 0 12px 28px rgba(0,0,0,.55), 0 2px 0 rgba(0,0,0,.35);
  padding: 4px 0; margin: 0; list-style: none; scrollbar-width: thin; scrollbar-color: var(--line) transparent;
  transform-origin: top left; animation: tbm-in .12s ease-out;
}}
@keyframes tbm-in {{ from {{ opacity: 0; transform: translateY(-4px); }} to {{ opacity: 1; transform: none; }} }}
.tbm-head {{
  font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase;
  color: var(--accent); padding: 8px 14px 6px; border-bottom: 1px solid var(--line); margin-bottom: 2px;
}}
.tbm-opt {{
  position: relative; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 16px 0 18px;
  font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: 1.3px; text-transform: uppercase;
  color: var(--paper); cursor: pointer; white-space: nowrap; user-select: none;
}}
.tbm-opt + .tbm-opt {{ border-top: 1px solid var(--line); }}
.tbm-opt .tbm-mark {{ width: 7px; height: 7px; flex: none; transform: rotate(45deg); border: 1px solid var(--accent); }}
.tbm-opt.active, .tbm-opt:hover, .tbm-opt:focus-visible {{ background: rgba(255,255,255,.06); color: color-mix(in srgb, var(--amber) 55%, #fff); }}
.tbm-opt.active .tbm-mark, .tbm-opt:hover .tbm-mark, .tbm-opt:focus-visible .tbm-mark {{ border-color: var(--amber); }}
.tbm-opt[aria-selected="true"] {{ color: color-mix(in srgb, var(--amber) 55%, #fff); }}
.tbm-opt[aria-selected="true"]::before {{ content: ''; position: absolute; left: 0; top: 6px; bottom: 6px; width: 3px; background: var(--amber); }}
.tbm-opt[aria-selected="true"] .tbm-mark {{ background: var(--amber); border-color: var(--amber); }}
.tbm-opt[aria-disabled="true"] {{ color: var(--accent); cursor: not-allowed; background: none; }}
.tbm-opt[aria-disabled="true"] .tbm-mark {{ border-style: dashed; border-color: var(--accent); background: none; }}
.tbm-opt[aria-disabled="true"] .tbm-note {{ color: var(--accent); font-size: 12px; letter-spacing: 1px; margin-left: auto; padding-left: 14px; }}
@media (prefers-reduced-motion: reduce) {{ .tbm-panel {{ animation: none; }} }}
@media print {{ .tbm-panel {{ display: none; }} }}

.flag{{font-size:16px; background:transparent; border:1px solid var(--mp-line); width:38px; height:34px; border-radius:var(--rad); cursor:pointer; color:var(--mp-text); display:inline-flex; align-items:center; justify-content:center; padding:0;}}
.flag svg{{display:block;}}

.atmos{{position:fixed; inset:0; z-index:0; pointer-events:none;}}
.atmos .grain{{position:absolute; inset:0; opacity:var(--grain); mix-blend-mode:overlay;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2'/></filter><rect width='100%25' height='100%25' filter='url(%23n)'/></svg>");}}
.atmos .scan{{position:absolute; inset:0; opacity:var(--scan); background:repeating-linear-gradient(to bottom, rgba(255,255,255,.5) 0 1px, transparent 1px 3px);}}

/* ============ DIRECTION WALL ============ */
.board{{position:relative; flex:1; padding:24px 26px 56px; overflow:hidden; isolation:isolate;}}
.board::before{{content:''; position:absolute; inset:0; z-index:-1; transition:background .5s ease;
  background:
    url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'><filter id='t'><feTurbulence type='fractalNoise' baseFrequency='0.014' numOctaves='2' seed='4'/></filter><rect width='100%25' height='100%25' filter='url(%23t)' opacity='0.4'/></svg>"),
    radial-gradient(58% 44% at 50% 20%, var(--lamp), transparent 62%),
    radial-gradient(150% 130% at 50% 120%, transparent 30%, rgba(0,0,0,.82)),
    linear-gradient(160deg, var(--board), var(--board-2));
  background-size:420px 420px, auto, auto, auto;
  background-blend-mode:overlay, normal, normal, normal;}}
.board::after{{content:''; position:absolute; inset:0; z-index:-1; opacity:.09; color:var(--accent);
  background-image:linear-gradient(var(--accent) 1px, transparent 1px), linear-gradient(90deg, var(--accent) 1px, transparent 1px);
  background-size:46px 46px; -webkit-mask:radial-gradient(78% 70% at 50% 34%, #000, transparent 88%); mask:radial-gradient(78% 70% at 50% 34%, #000, transparent 88%);}}

.wall-head{{position:relative; z-index:2; max-width:1200px; margin:0 auto 44px; width:100%; display:flex; align-items:flex-end; gap:20px; flex-wrap:wrap;}}
.tab{{position:relative; background:var(--paper); color:var(--ink); padding:13px 22px 15px; border-radius:6px 6px 0 0;
  box-shadow:0 10px 26px rgba(0,0,0,.5); transform:rotate(-1deg); border:1px solid var(--paper-edge); border-bottom:none;}}
.tab .ribbon{{font-family:var(--f-mono); font-size:12px; letter-spacing:.26em; color:var(--ink-2); text-transform:uppercase;}}
.tab h1{{font-family:var(--f-sten); font-size:clamp(40px,4.8vw,48px); line-height:.9; letter-spacing:.02em; color:var(--ink); margin-top:4px;}}
.tab h1 .x{{color:var(--stamp);}}
@media(max-width: 719.98px){{.tab h1{{font-size:24px;}}}}
/* L'insigne de Mission Plan, ou l'emblème de l'escadre quand la Ready Room ouvre Mission Plan (mpCrestRefresh) : posé sur la plaque du titre, en absolu, à toutes les largeurs ; il garde ses couleurs sur tous les thèmes */
#mp-crest{{position:absolute; left:calc(100% + 18px); top:-14px; width:120px; height:120px; object-fit:contain; transform:rotate(7deg); filter:drop-shadow(2px 4px 6px rgba(0,0,0,.6)); z-index:3;}}
@media(max-width: 719.98px){{
  /* au téléphone : en sceau sur le coin haut-droit de la plaque ; seul le sur-titre s'écarte de lui (taille de l'écusson moins 6 px) */
  #mp-crest{{left:auto; right:-12px; top:-16px; width:64px; height:64px;}}
  .tab .ribbon{{padding-right:58px;}}
}}
@media(min-width: 480px) and (max-width: 719.98px){{
  #mp-crest{{width:72px; height:72px;}}
  .tab .ribbon{{padding-right:66px;}}
}}
.note{{display:flex; border:1px solid var(--line); border-radius:var(--rad); overflow:hidden; background:rgba(0,0,0,.32); transform:rotate(.6deg);}}
.note .cell{{padding:8px 13px; border-right:1px solid var(--line);}} .note .cell:last-child{{border-right:none;}}
.note .k{{font-family:var(--f-mono); font-size:12px; letter-spacing:.18em; color:var(--accent); text-transform:uppercase; display:block;}}
.note .v{{font-family:var(--f-ui); font-weight:500; font-size:13px; color:var(--mp-text);}}

.wall-stage{{position:relative; z-index:1; max-width:1200px; margin:0 auto; width:100%; display:flex; flex-direction:column; gap:36px;}}
.active-row{{display:grid; grid-template-columns:1fr 1fr 1fr; gap:26px;}}
.soon-row{{display:grid; grid-template-columns:1fr 1fr; gap:26px; max-width:760px;}}

.print{{position:relative; border:1px solid var(--paper-edge); border-radius:var(--rad); padding:11px 11px 0;
  background:linear-gradient(158deg, color-mix(in srgb,var(--paper) 96%, #fff 4%), color-mix(in srgb,var(--paper) 80%, #1a1208 20%));
  box-shadow:0 18px 40px rgba(0,0,0,.6), inset 0 1px 0 rgba(255,255,255,.18); transition:transform .4s cubic-bezier(.2,.75,.2,1), box-shadow .4s;}}
.print::after{{content:''; position:absolute; inset:0; z-index:3; pointer-events:none; border-radius:inherit; mix-blend-mode:multiply; opacity:.7;
  box-shadow:inset 0 0 42px rgba(52,34,12,.5), inset 0 0 8px rgba(0,0,0,.34);
  background:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'><filter id='p'><feTurbulence type='fractalNoise' baseFrequency='0.55' numOctaves='3'/></filter><rect width='100%25' height='100%25' filter='url(%23p)' opacity='0.75'/></svg>"); background-size:200px 200px;}}
.print::before{{content:''; position:absolute; inset:0; z-index:3; pointer-events:none; border-radius:inherit; mix-blend-mode:multiply; opacity:.85;
  background:radial-gradient(circle at 88% 92%, rgba(96,64,30,.5), transparent 15%), radial-gradient(circle at 10% 90%, rgba(96,64,30,.4), transparent 13%);}}
#card-bg::before{{background:radial-gradient(circle at 93% 94%, rgba(96,64,30,.5), transparent 14%);}}
#card-rs::before{{background:radial-gradient(circle at 8% 90%, rgba(96,64,30,.5), transparent 15%);}}
.soon-row .print:nth-child(1)::before{{background:
  radial-gradient(circle at 94% 88%, rgba(96,64,30,.54), transparent 18%), radial-gradient(circle at 10% 10%, rgba(80,52,24,.42), transparent 12%);}}
[data-theme^="modern"] .print::after{{opacity:.32;}}
[data-theme^="modern"] .print::before{{opacity:.35;}}
.pin{{position:absolute; width:15px; height:15px; border-radius:50%; z-index:6;
  background:radial-gradient(circle at 35% 30%, #ff8f7e, var(--stamp)); box-shadow:0 4px 7px rgba(0,0,0,.55), inset 0 -2px 3px rgba(0,0,0,.35);}}
.pin.tl{{top:-7px; left:calc(50% - 7px);}}
.shot{{position:relative; border-radius:1px; overflow:hidden; background:var(--board-2) center/cover no-repeat;}}
/* les six images sont étalonnées ensemble : un seul filtre, les images ne changent pas */
.print .shot{{filter:sepia(.32) saturate(.62) contrast(1.06) brightness(.94);}}
.shot .tagchip{{position:absolute; top:9px; left:9px; font-family:var(--f-mono); font-size:12px; letter-spacing:.14em; text-transform:uppercase;
  color:#f3ecd9; background:rgba(0,0,0,.6); padding:3px 8px; border:1px solid rgba(255,255,255,.18);}}
.caption{{padding:11px 8px 13px; color:var(--ink);}}
.cap-row{{display:flex; align-items:center; gap:9px;}}
/* le sigle de l'outil : au trait, à l'encre de l'outil (4,5 : 1 sur le papier de la fiche dans les quatre thèmes) */
#card-hq{{--tool-ink:#275a42;}} #card-bg{{--tool-ink:#6e460b;}} #card-rs{{--tool-ink:#6b3263;}} #card-rp{{--tool-ink:#2a5561;}} #card-dg{{--tool-ink:#34475f;}} #card-fc{{--tool-ink:#7d3818;}}
.logo{{position:relative; z-index:4; font-family:var(--f-mono); font-weight:400; font-size:12px; color:var(--tool-ink); background:var(--paper); border:1.5px solid var(--tool-ink); padding:3px 6px; border-radius:0; letter-spacing:.05em;}}
.ptitle{{font-family:var(--f-ui); font-size:16px; font-weight:700; color:var(--ink);}}
.pver{{margin-left:auto; font-family:var(--f-mono); font-size:12px; color:var(--ink-2); border:1px solid var(--paper-edge); padding:1px 6px; border-radius:2px;}}
.pdesc{{font-family:var(--f-body); font-weight:500; font-size:13px; color:var(--ink-2); line-height:1.4; margin-top:6px;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}}
.pstatus{{display:flex; align-items:center; gap:7px; margin-top:8px; font-family:var(--f-mono); font-size:12px; letter-spacing:.12em; text-transform:uppercase; color:var(--olive);}}
.pstatus .dot{{width:7px; height:7px; border-radius:50%; background:#4f8a3a; box-shadow:0 0 8px #4f8a3a;}}

/* ── Cartes ACTIVES (dossiers ouverts) : BG + Recon, traitement identique ── */
.print.active{{cursor:pointer;}}
.print.active .shot{{height:130px; cursor:pointer;}}
#card-hq .shot{{background-image:url("{tile_hq}");}}
#card-hq::before{{background:radial-gradient(circle at 12% 8%, rgba(96,64,30,.5), transparent 14%);}}
#card-bg .shot{{background-image:url("{tile_bg}");}}
#card-rs .shot{{background-image:url("{tile_rs}");}}
#card-fc .shot{{background-image:url("{tile_fc}");}}
#card-fc::before{{background:radial-gradient(circle at 92% 90%, rgba(96,64,30,.5), transparent 15%);}}
#card-dg .shot{{background-image:url("{tile_dg}");}}
#card-dg::before{{background:radial-gradient(circle at 10% 92%, rgba(96,64,30,.5), transparent 15%);}}
#card-rp .shot{{background-image:url("{tile_rp}");}}
#card-rp::before{{background:
  radial-gradient(circle at 94% 88%, rgba(96,64,30,.54), transparent 18%), radial-gradient(circle at 10% 10%, rgba(80,52,24,.42), transparent 12%);}}
/* Chaque carte a son angle au repos, son angle au survol et sa durée de bascule, visés par son id (et non par sa position) : l'ordre des cartes peut changer. */
.active-row .print[id="card-hq"]{{transform:rotate(-1.8deg); transition:transform .42s cubic-bezier(.2,.75,.2,1), box-shadow .42s;}}
.active-row .print[id="card-bg"]{{transform:rotate(1.1deg); transition:transform .36s cubic-bezier(.2,.75,.2,1), box-shadow .36s;}}
.active-row .print[id="card-dg"]{{transform:rotate(1.6deg); transition:transform .46s cubic-bezier(.2,.75,.2,1), box-shadow .46s;}}
.active-row .print[id="card-rp"]{{transform:rotate(-0.9deg); transition:transform .38s cubic-bezier(.2,.75,.2,1), box-shadow .38s;}}
.active-row .print[id="card-rs"]{{transform:rotate(0.6deg); transition:transform .44s cubic-bezier(.2,.75,.2,1), box-shadow .44s;}}
.active-row .print[id="card-fc"]{{transform:rotate(-1.2deg); transition:transform .4s cubic-bezier(.2,.75,.2,1), box-shadow .4s;}}
.print.active:hover{{transform:rotate(0) translateY(-7px); cursor:pointer; box-shadow:0 30px 64px rgba(0,0,0,.6), 0 0 0 2px var(--card-accent);}}
.active-row .print[id="card-hq"]:hover{{transform:rotate(-0.7deg) translateY(-7px);}}
.active-row .print[id="card-bg"]:hover{{transform:rotate(0.3deg) translateY(-7px);}}
.active-row .print[id="card-dg"]:hover{{transform:rotate(0.6deg) translateY(-7px);}}
.active-row .print[id="card-rp"]:hover{{transform:rotate(-0.2deg) translateY(-7px);}}
.active-row .print[id="card-rs"]:hover{{transform:rotate(-0.4deg) translateY(-7px);}}
.active-row .print[id="card-fc"]:hover{{transform:rotate(-0.4deg) translateY(-7px);}}
.cta{{margin:0 8px 10px; display:inline-flex; align-items:center; gap:8px; box-sizing:border-box; min-height:40px; font-family:var(--f-ui); font-weight:500; font-size:12px; letter-spacing:.08em; text-transform:uppercase;
  color:var(--paper); background:var(--ink); border:0; box-shadow:none; padding:0 14px; border-radius:0;}}
@media (pointer:coarse){{ .cta{{min-height:44px;}} }}
.print.active:hover .cta{{filter:brightness(1.12);}}

/* sealed (à venir) — plus petites, voilées + tampon */
.soon-row .print:nth-child(1){{transform:rotate(-3deg) translate(2px,0);}}
.print.sealed .shot{{height:150px;}}
.print.sealed .shot::after{{content:''; position:absolute; inset:0; background:rgba(10,8,6,.32);}}
.avenir{{position:absolute; top:10px; right:10px; z-index:4; font-family:var(--f-disp); font-size:12px; letter-spacing:.16em; text-transform:uppercase;
  color:var(--stamp); border:2px solid var(--stamp); padding:3px 8px; background:rgba(0,0,0,.4); transform:rotate(-6deg);}}
[data-theme="modern-nato"] .avenir,[data-theme="modern-east"] .avenir{{border-width:1.5px; font-family:var(--f-mono); font-size:12px;}}
.print.sealed .caption{{padding:9px 8px 11px;}}
.print.sealed .ptitle{{font-size:16px; color:var(--ink-2);}}

.bigstamp{{position:absolute; top:18px; right:0; z-index:5; transform:rotate(var(--rot)); font-family:var(--f-disp); color:var(--stamp);
  border:3px double var(--stamp); padding:9px 17px; font-size:16px; letter-spacing:.16em; text-transform:uppercase; opacity:.7; background:rgba(0,0,0,.14); border-radius:var(--rad);}}
[data-theme="modern-nato"] .bigstamp{{color:#8e9aa6; border-color:#5f6b76;}}
[data-theme="modern-east"] .bigstamp{{color:#a4756c; border-color:#79554e;}}
[data-theme="modern-nato"] .bigstamp,[data-theme="modern-east"] .bigstamp{{opacity:.5;}}
/* L'état de sauvegarde en mots : sous le nom de « Sauvegarder » (.mp-sv-col et .mp-sv-word, la feuille commune de ui_block.py) ; quand le bouton n'a plus son nom (étape 5 de la barre, ou téléphone), sur une ligne sous la barre */
.mp-sv-hub{{display:flex; align-items:center; box-sizing:border-box; height:26px; padding:0 22px; overflow:hidden; white-space:nowrap; font-family:var(--f-ui); font-weight:500; font-size:12px; letter-spacing:.02em;
  color:var(--mp-text-2); background:rgba(0,0,0,.25); border-bottom:1px solid rgba(185,173,140,.3);}}
.mp-sv-hub[hidden]{{display:none;}}
@media(max-width: 719.98px){{ .mp-sv-hub{{padding:0 12px;}} }}
.soviet-star{{position:absolute; top:18px; left:30px; width:58px; height:58px; z-index:5; opacity:0; transition:opacity .4s;}}
[data-theme="cw-soviet"] .soviet-star{{opacity:.55;}}

/* ===== CRÉDIT (l'attribution de la licence, à l'accueil seulement) ===== */
#credits{{margin-top:24px; padding:0 24px 14px; text-align:center; font-family:var(--f-mono); font-size:12px; line-height:1.55; color:var(--accent); position:relative; z-index:6;
  overflow-wrap:anywhere;}}
#credits .mp-signature{{text-align:center; font:500 12px var(--f-ui); letter-spacing:2.5px; text-transform:uppercase; color:#C9A64A; margin:0; opacity:.9; display:flex; justify-content:center; align-items:center;}}
#credits .mp-signature .mpc-i{{margin-left:4px;}}
#credits .mp-signature img{{vertical-align:-4px; margin-right:8px;}}

/* ===== PIED ===== */
.foot{{padding:13px 24px; border-top:1px solid var(--line); display:flex; gap:14px; align-items:center; flex-wrap:wrap; position:relative; z-index:6;
  font-family:var(--f-mono); font-size:12px; letter-spacing:.16em; color:var(--accent); text-transform:uppercase;}}
.foot .dot{{opacity:.5;}} .foot .right{{margin-left:auto; color:var(--mp-text-2);}}

/* Animations — translate, jamais transform (cf. DESIGN §6.1) */
.reveal{{opacity:0; translate:0 12px; animation:rise .65s cubic-bezier(.2,.7,.2,1) forwards;}}
@keyframes rise{{to{{opacity:1; translate:0 0;}}}}
.d1{{animation-delay:.05s}}.d2{{animation-delay:.16s}}.d3{{animation-delay:.3s}}.d4{{animation-delay:.42s}}.d5{{animation-delay:.54s}}.d6{{animation-delay:.66s}}

/* ===== VUE MODULE ===== */
#landing{{display:flex; flex-direction:column; flex:1;}}
#module-view{{display:none; position:fixed; inset:0; z-index:200;}}
#module-view.active{{display:block;}}
#module-view iframe{{width:100%; height:100%; border:none; display:block;}}
#module-loading{{position:fixed; inset:0; z-index:201; background:rgba(10,8,6,.92);
  display:flex; align-items:center; justify-content:center;
  font-family:var(--f-mono); font-size:13px; letter-spacing:.18em; color:var(--mp-text-2); text-transform:uppercase;}}
#module-loading.hidden{{display:none;}}
#module-loading[data-err]{{flex-direction:column; gap:22px; padding:24px; text-align:center; text-transform:none; letter-spacing:.02em; font-size:16px; line-height:1.5;}}
#module-loading[data-err] p{{margin:0; max-width:34em;}}
#module-loading[data-err] button{{font:inherit; font-size:13px; letter-spacing:.06em; cursor:pointer; color:var(--mp-action); background:transparent; border:1px solid var(--mp-action); border-radius:3px; padding:0 18px; min-height:44px; min-width:44px;}}

@media(max-width: 719.98px){{ .active-row,.soon-row{{grid-template-columns:1fr;}} }}
@media(max-width: 1023.98px){{
  .bigstamp,.soviet-star{{display:none;}}
}}
{MESSAGES_CSS}{UI_CSS}{SUITE_CSS}{LANDING_CSS}{CONTRAST_CSS}{CARTES_CSS}{ARCHIVES_CSS}{EV_CSS}{WING_CSS}</style>
<style id="mp-ar-fonts">
@font-face{{ font-family:'Courier Prime'; font-weight:400; font-display:swap; src:url('data:font/woff2;base64,{A["COURIER_PRIME_400"]}') format('woff2'); }}
@font-face{{ font-family:'Courier Prime'; font-weight:700; font-display:swap; src:url('data:font/woff2;base64,{A["COURIER_PRIME_700"]}') format('woff2'); }}
@font-face{{ font-family:'Big Shoulders Stencil Display'; font-weight:800; font-display:swap; src:url('data:font/woff2;base64,{A["BIG_SHOULDERS_STENCIL_800"]}') format('woff2'); }}
</style>
</head>
<body data-theme="cw-nato">

<div class="atmos"><div class="grain"></div><div class="scan"></div></div>

<div id="landing">
<div class="app">

  <!-- RAIL -->
  <div class="rail reveal d1">
    <div class="plate"><span class="mark"><img class="mp-plate-picto" src="{PICTO}" alt="" width="24" height="24">DCS · MISSION PLAN</span></div>
    <div class="spacer"></div>
    <div class="ctrl">
      <button type="button" class="mp-railbtn tb-file" id="btn-work-open" data-i18n-title="work.open.tip" data-i18n-aria="work.open.tip" title="Ouvrir un travail de Mission Plan (JSON)" aria-label="Ouvrir un travail de Mission Plan (JSON)"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 7h6l2 2h10v10H3z"/></svg><span data-i18n="work.open.btn">Ouvrir…</span></button>
      <button type="button" class="mp-railbtn tb-file" id="btn-miz-open" title="Ouvrir la mission de DCS (.miz)" aria-label="Ouvrir la mission de DCS (.miz)"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/></svg><span id="btn-miz-label">Ouvrir un .miz…</span></button>
      <button type="button" class="mp-railbtn tb-file" id="btn-checklist" aria-haspopup="menu" aria-expanded="false" data-i18n-title="cl.tip" data-i18n-aria="cl.btn" title="La check-list de la préparation" aria-label="Check-list"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11"/><path d="M3.5 6l1.5 1.5L7 5M3.5 12l1.5 1.5L7 11M3.5 18l1.5 1.5L7 17"/></svg><span data-i18n="cl.btn">Check-list</span><svg class="mp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg></button>
      <button type="button" class="mp-railbtn tb-file" id="btn-work-save" data-i18n-title="work.save.tip" data-i18n-aria="work.save.tip" title="Sauvegarder tout le travail de Mission Plan (JSON)" aria-label="Sauvegarder tout le travail de Mission Plan (JSON)"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 3h12l3 3v15H5z"/><path d="M8 3v6h8V3M8 21v-7h8v7"/></svg><span data-i18n="work.save.btn">Sauvegarder</span></button>
      <button type="button" class="mp-railbtn tb-file" id="btn-example" aria-haspopup="menu" aria-expanded="false" data-i18n-title="ex.tip" data-i18n-aria="ex.tip" title="Charger l’exemple STEPPE WIND" aria-label="Charger l’exemple STEPPE WIND"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/></svg><span data-i18n="ex.btn">Exemple</span><svg class="mp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg></button>
      <span class="mp-sep tb-files-end" aria-hidden="true"></span>
      <button type="button" class="mp-railbtn tb-btn" id="btn-fm" data-i18n-title="fm.tip" data-i18n-aria="fm.tip" title="Le manuel de la suite" aria-label="Le manuel de la suite"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4zM20 4h-6M20 4v14h-6"/></svg><span class="tb-btn-label" data-i18n="fm.btn">Field Manual</span></button>
      <select class="theme-sel" id="theme-sel" onchange="setTheme(this.value)" data-i18n-title="theme.sel" title="Thème">
        <option value="cw-nato" data-i18n="theme.cwnato">Cold War OTAN</option>
        <option value="cw-soviet" data-i18n="theme.cwsoviet">Cold War soviétique</option>
        <option value="modern-nato" data-i18n="theme.modernnato">OTAN moderne</option>
        <option value="modern-east" data-i18n="theme.moderneast">Bloc de l’Est moderne</option>
        <option value="cartes-jour" data-i18n="theme.cartesjour">Salle des cartes · jour</option>
        <option value="cartes-nuit" data-i18n="theme.cartesnuit">Salle des cartes · nuit</option>
        <option value="archives-jour" data-i18n="theme.archivesjour">Archives · jour</option>
        <option value="archives-nuit" data-i18n="theme.archivesnuit">Archives · nuit</option>
      </select>
      <button type="button" class="mp-railbtn tb-btn" id="btn-work-clear" data-i18n-title="wc.tip" data-i18n-aria="wc.tip" title="Effacer tout le travail…" aria-label="Effacer tout le travail…"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg><span class="tb-btn-label" data-i18n="wc.row">Tout effacer…</span></button>
      <button class="flag tb-lang-btn" id="flag-btn" title="Passer en anglais" aria-label="Passer en anglais"><svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg></button>
    </div>
  </div>
  <div class="mp-sv-hub" id="mp-sv-hub" aria-hidden="true" hidden></div>
  <div class="mp-sv-live" id="mp-sv-live" role="status" aria-live="polite"></div>
  <div class="ar-only ar-bande" data-i18n="ar.bande">DIFFUSION RESTREINTE — ENTRAÎNEMENT</div>

  <!-- ============ WALL ============ -->
  <div id="dir-wall" class="board">
    <div class="ct-ticks" aria-hidden="true"><span style="top:6px;left:14%">32°20′E</span><span style="top:6px;left:36%">32°40′E</span><span style="top:6px;left:58%">33°00′E</span><span style="top:6px;left:80%">33°20′E</span><span style="left:8px;top:180px">35°00′N</span><span style="left:8px;top:560px">34°50′N</span><span style="left:8px;top:940px">34°40′N</span></div>
    <svg class="soviet-star" viewBox="0 0 100 100"><polygon points="50,4 61,38 97,38 68,60 79,95 50,73 21,95 32,60 3,38 39,38" fill="var(--stamp)" stroke="var(--amber)" stroke-width="1.5"/></svg>

    <div class="ar-wrap"><div class="ar-chemise">
    <div class="ar-only ar-onglet" data-i18n="ar.onglet">Mission Plan — dossier de préparation</div>
    <div class="wall-head">
      <div class="ar-only ar-trous" aria-hidden="true"><i></i><i></i></div>
      <div class="ct-route" aria-hidden="true"><svg viewBox="0 0 1440 330" preserveAspectRatio="xMaxYMid meet"><g fill="none" stroke="var(--c-mag)" stroke-width="3" stroke-linecap="round"><path d="M1380 280 L1180 220 L1050 90 L880 60"/></g><g stroke="var(--c-mag)" stroke-width="2"><path d="M1327 256l-5 16M1275 241l-5 16M1223 225l-5 16M1153 186l12-12M1125 158l12-12M1097 130l12-12M1000 74l-3 16M940 66l-3 16"/></g><g fill="var(--c-fond)" stroke="var(--c-mag)" stroke-width="3"><circle cx="1380" cy="280" r="11"/><circle cx="1180" cy="220" r="11"/><circle cx="1050" cy="90" r="11"/><circle cx="880" cy="60" r="11"/></g><g font-family="B612" font-size="13" fill="var(--c-tx2)"><text x="1300" y="312">AKROTIRI</text><text x="1160" y="252">WP1</text><text x="1068" y="112">POLIS</text><text x="840" y="40">IP</text><text x="1228" y="208" fill="var(--c-mag)">289° · 30.1 km</text><text x="1130" y="130" fill="var(--c-mag)">336° · 47.1 km</text></g><g transform="translate(1290 30)" stroke="var(--c-tx2)" fill="none" opacity=".55"><circle r="58" cx="58" cy="58"/><circle r="44" cx="58" cy="58" stroke-dasharray="2 6"/><path d="M58 0v116M0 58h116" stroke-width=".8"/><path d="M58 8l7 50-7 6-7-6z" fill="var(--c-tx2)"/></g><text x="1341" y="22" font-family="B612" font-size="12" fill="var(--c-tx2)">N</text></svg></div>
      <div class="tab reveal d2">
        <div class="ribbon" data-i18n="ribbon">// Suite de préparation opérationnelle</div>
        <h1>MISSION <span class="x">PLAN</span></h1>
        <img id="mp-crest" src="{INSIGNE_MP}" alt="Mission Plan" data-source="mp">
      </div>
      <div id="mp-ev" role="group" aria-label="Mission préparée" data-i18n-aria="ev.group" hidden><div><span class="ev-k" data-i18n="ev.k">Pour la mission</span><b></b><span class="ev-l"></span><span class="ev-w" hidden></span></div><button type="button" class="ev-x" title="Détacher de cette mission" aria-label="Détacher de cette mission" data-i18n-title="ev.x" data-i18n-aria="ev.x">×</button></div>
      <div class="bigstamp" id="bigstamp">Declassified</div>
      <div class="ar-only ar-cartouche">
        <div><span data-i18n="ar.classement">Classement</span><em data-i18n="ar.restreint">Diffusion restreinte</em></div>
        <div><span>Mission Commander</span><em id="ar-prog-mc"></em></div>
        <div><span>Flight Leader</span><em id="ar-prog-fl"></em></div>
        <div><span data-i18n="ar.pieces">Pièces</span><em data-i18n="ar.outils">6 outils, Field Manual</em></div>
      </div>
    </div>

    <button type="button" class="mp-railbtn mp-homeex" id="btn-example-home" aria-haspopup="menu" aria-expanded="false" hidden><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/></svg><span data-i18n="ex.load">Charger un exemple</span><svg class="mp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg></button>

    <div class="wall-stage">
      <div class="ar-only ar-titre"><span data-i18n="ar.bordereau">Bordereau des pièces</span> <small data-i18n="ar.ordre">dans l’ordre du travail</small></div>

      <!-- Modules actifs : dossiers ouverts, traitement identique, en deux cadres selon le rôle, chaque rôle suivant une trame numérotée (la trame, ses états et son avancement : suite_file_block.py, trameRefresh).
           Mission Commander : 1 Recon Station (facultative) · 2 Briefing Generator · 3 HQ (le .miz s'ouvre depuis le bouton « Ouvrir un .miz… » de la barre du haut).
           Flight Leader : 1 Flight Configurator · 2 Route Planner · 3 Datacard Generator · 4 la bande « Remettre le vol au Mission Commander ».
           Chaque étape porte data-trame (mc|fl), data-step (1…4) et data-etat (fait|suivante|afaire|option) : une fiche sur .print, la bande sur .tr-band.
           Le Field Manual n'a pas de carte : il s'ouvre par la barre du haut.
           RÈGLE : un module activé plus tard s'insère dans le cadre de son rôle, à son rang dans la trame (et dans MODULES, avant le Field Manual). -->
      <div class="mp-grp" id="grp-mc">
        <div class="mp-tab"><b>Mission Commander</b><small data-i18n="grp.mc.sub">prépare la mission</small><small class="tr-prog" id="tr-prog-mc"></small></div>
        <div class="active-row">
          <div class="print active reveal d1" id="card-rs" style="--card-accent:var(--a-rs)" tabindex="0" role="group" data-trame="mc" data-step="1" data-etat="option" aria-label="Recon Station">
            <div class="ct-sym" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="13" height="11"/><circle cx="15" cy="15" r="4"/><path d="m18 18 3.5 3.5"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">1</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">R·S</span>
                <span class="ptitle">Recon Station</span>
              </div>
              <div class="pdesc" data-i18n="rs.desc">Photos annotées pour le briefing, ou en PNG.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>

          <div class="print active reveal d2" id="card-bg" style="--card-accent:var(--a-bg)" tabindex="0" role="group" data-trame="mc" data-step="2" data-etat="suivante" aria-label="Briefing Generator">
            <div class="ct-sym" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2.5h9l4 4V21.5H6z"/><path d="M15 2.5v4h4"/><path d="M9 11h7M9 14.5h7M9 18h4.5"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">2</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">B·G</span>
                <span class="ptitle">Briefing Generator</span>
              </div>
              <div class="pdesc" data-i18n="bg.desc">Le briefing complet, en PDF, PNG ou kneeboard.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>

          <div class="print active reveal d3" id="card-hq" style="--card-accent:var(--a-hq)" tabindex="0" role="group" data-trame="mc" data-step="3" data-etat="afaire" aria-label="HQ">
            <div class="ct-sym" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 21V3.5"/><path d="M6 4h11l-2.5 3.5L17 11H6"/><path d="M3 21h8"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">3</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">H·Q</span>
                <span class="ptitle">HQ</span>
                <button type="button" class="hq-wing" data-i18n-title="hq.wing.tip" data-i18n-aria="hq.wing.tip" title="Régler le wing dans HQ" aria-label="Régler le wing dans HQ"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l7 2.5v5.5c0 4.6-3 8-7 10-4-2-7-5.4-7-10V5.5z"/></svg><span>Wing</span></button>
              </div>
              <div class="pdesc" data-i18n="hq.desc">Pose les vols dans le .miz final.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>
        </div>
      </div>

      <div class="mp-grp" id="grp-fl">
        <div class="mp-tab"><b>Flight Leader</b><small data-i18n="grp.fl.sub">prépare son vol</small><small class="tr-prog" id="tr-prog-fl"></small></div>
        <div class="active-row">
          <div class="print active reveal d4" id="card-fc" style="--card-accent:var(--a-fc)" tabindex="0" role="group" data-trame="fl" data-step="1" data-etat="suivante" aria-label="Flight Configurator">
            <div class="ct-sym" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.5v19M4 12.5l8-3.5 8 3.5M8.5 20.5 12 19l3.5 1.5"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">1</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">F·C</span>
                <span class="ptitle">Flight Configurator</span>
              </div>
              <div class="pdesc" data-i18n="fc.desc">L’emport et les radios du vol, remis à HQ.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>

          <div class="print active reveal d5" id="card-rp" style="--card-accent:var(--a-rp)" tabindex="0" role="group" data-trame="fl" data-step="2" data-etat="afaire" aria-label="Route Planner">
            <div class="ct-sym route" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="18" r="2"/><circle cx="12" cy="7" r="2"/><circle cx="19.5" cy="14" r="2"/><path d="m6.2 16.3 4.6-7.6M13.6 8.4l4.5 4.2"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">2</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">R·P</span>
                <span class="ptitle">Route Planner</span>
              </div>
              <div class="pdesc" data-i18n="rp.desc">La route du vol, reprise dans la datacard.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>

          <div class="print active reveal d6" id="card-dg" style="--card-accent:var(--a-dg)" tabindex="0" role="group" data-trame="fl" data-step="3" data-etat="afaire" aria-label="Datacard Generator">
            <div class="ct-sym" aria-hidden="true"><svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="4" width="14" height="17" rx="1"/><path d="M9 4V2.5h6V4M8.5 9.5h7M8.5 13h7M8.5 16.5h4"/></svg></div>
            <span class="pin tl"></span>
            <span class="tr-num" aria-hidden="true">3</span>
            <div class="shot"><span class="tr-tampon" aria-hidden="true" data-i18n="tr.stamp">Fait</span></div>
            <div class="caption">
              <div class="tr-quoi"></div>
              <div class="cap-row">
                <span class="logo">D·G</span>
                <span class="ptitle">Datacard Generator</span>
              </div>
              <div class="pdesc" data-i18n="dg.desc">La page du pilote, en PNG, PDF ou kneeboard.</div>
              <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            </div>
            <span class="cta">▶ Ouvrir l’outil</span>
          </div>
        </div>
        <div class="tr-band" id="tr-band-fl" data-trame="fl" data-step="4" data-etat="afaire">
          <span class="tr-num" aria-hidden="true">4</span>
          <div class="tr-r-txt"><div class="tr-quoi"></div><p class="tr-band-txt"></p></div>
          <div class="tr-r-act">
            <button type="button" class="pstatus tr-etat" aria-pressed="false"><span class="tr-ico" aria-hidden="true"></span><span class="tr-txt"></span></button>
            <button type="button" class="cta tr-band-cta" id="tr-band-cta"></button>
          </div>
        </div>
      </div>

    </div>
    </div></div>
  </div>

  <div id="credits">
    <div class="mp-signature"><img src="{PICTO}" alt="" width="18" height="18"><a href="https://mirabellebenou.github.io/" target="_blank" rel="noopener">Squadron Ready Room family <span aria-hidden="true">↗</span></a></div>
  </div>

  <div class="foot">
    <span>DCS Mission Plan</span><span class="dot">·</span>
    {FOOT_VERSION}<span class="dot">·</span>
    <span>Open source · AGPL-3.0</span><span class="dot">·</span>
    <span id="foot-info">Cold War OTAN</span>
    <span class="right" id="foot-right">Mission Plan</span>
  </div>

</div>
</div>

<!-- Module view -->
<div id="module-view"></div>
<div id="module-loading" class="hidden">Chargement…</div>

{SUITE_HTML}
<script>
  /* ── Données ──────────────────────────────────────────────── */
  {module_html_js}

  /* Les fichiers d'exemple (samples/example_work_fr.json, samples/example_work_en.json), au format du fichier de travail : l'exemple de chaque groupe, dans la langue du shell */
  const SUITE_EXAMPLES = {suite_examples_js};

  var APP_VERSION = '{SUITE_VERSION}';
  var KEY_LANG  = 'lang_v1';
  var KEY_THEME = 'theme_v1';

  var THEMES = {{
    'cw-nato':    {{label:'Cold War OTAN',       stamp:'Declassified'}},
    'cw-soviet':  {{label:'Cold War soviétique', stamp:'Секретно'}},
    'modern-nato':{{label:'OTAN moderne',        stamp:'Restricted'}},
    'modern-east':{{label:"Bloc de l’Est moderne",    stamp:'MZ-7 // Restr'}},
    'cartes-jour':{{label:'Salle des cartes · jour', stamp:'Declassified'}},
    'cartes-nuit':{{label:'Salle des cartes · nuit', stamp:'Declassified'}},
    'archives-jour':{{label:'Archives · jour', stamp:'Declassified'}},
    'archives-nuit':{{label:'Archives · nuit', stamp:'Declassified'}}
  }};

  var I18N = {{
    fr: {{
      ribbon: '// Suite de préparation opérationnelle',
      'grp.mc.sub': 'prépare la mission',
      'grp.fl.sub': 'prépare son vol',
      'tr.stamp': 'Fait',
      'tr.word': 'Étape ',
      'tr.step': 'Étape {{0}}',
      'tr.mc.1': 'Préparer les photos (si besoin)',
      'tr.mc.2': 'Rédiger le briefing',
      'tr.mc.3': 'Écrire le .miz final',
      'tr.fl.1': 'Configurer le vol',
      'tr.fl.2': 'Tracer la route',
      'tr.fl.3': 'Sortir la datacard (si besoin)',
      'tr.fl.4': 'Remettre le vol au Mission Commander',
      'tr.fl.4.short': 'Remettre le vol',
      'tr.st.fait': 'Fait',
      'tr.st.afaire': 'À faire',
      'tr.st.suivante': 'À faire maintenant',
      'tr.st.option': 'Si besoin',
      'tr.how.mc.1': 'Faite quand le briefing a une photo',
      'tr.how.mc.2': 'Faite au premier champ rempli du briefing',
      'tr.how.mc.3': 'Faite à la sauvegarde du .miz',
      'tr.how.fl.1': 'Faite quand un groupe a un nom',
      'tr.how.fl.2': 'Faite quand une route a au moins 2 points',
      'tr.how.fl.3': 'Faite à l’export de la datacard',
      'tr.how.fl.4': 'Faite à la remise du vol, à la mission ou par fichier',
      'tr.how.hand': ' ; se coche aussi à la main sur l’accueil',
      'tr.hand.ticked': 'Cochée à la main',
      'tr.hand.unticked': 'Décochée à la main',
      'tr.tip.tick': 'Cocher : marquer cette étape comme faite',
      'tr.tip.untick': 'Décocher : remettre cette étape à faire',
      'tr.state.name': 'Étape faite',
      'tr.cta.start': '▶ Commencer l’étape {{0}}',
      'tr.prog': '{{0}} / {{1}} faites',
      'tr.ready': 'prêt',
      'tr.band.txt': 'Le paquet de vol s’exporte en fichier, à envoyer au Mission Commander.',
      'tr.band.txt.rr': 'Le paquet de vol part à la mission choisie ; HQ l’y retrouve.',
      'tr.band.cta': '▶ Remettre mon vol',
      'tr.bar.tip': 'Étape suivante du {{3}} : {{0}} · {{1}} ({{2}})',
      'tr.bar.tip.last': 'Dernière étape du {{0}}',
      'tr.bar.line': 'Étape {{0}} · {{1}} ▶',
      'tr.bar.last': 'Étape {{0}} / {{1}}',
      'miz.btn': 'Ouvrir un .miz…',
      'miz.tip': 'Ouvrir la mission de DCS (.miz) : ses groupes, sa date, son heure et sa météo servent ensuite à tous les outils',
      'miz.change': 'Changer de mission…',
      'miz.err.hq': '⚠ HQ ne répond pas : le .miz n’a pas été ouvert.',
      'miz.loading': 'Chargement de la mission…',
      'miz.busy': 'Une mission est déjà en cours d’ouverture.',
      'ex.btn': 'Exemple',
      'ex.load': 'Charger un exemple',
      'ex.tip': "Charger l’exemple STEPPE WIND",
      'ex.mc': 'Mission Commander — Recon Station, Briefing Generator',
      'ex.fl': 'Flight Leader — Flight Configurator, Route Planner, Datacard Generator',
      'work.example.mc': 'Exemple STEPPE WIND chargé : Mission Commander',
      'work.example.fl': 'Exemple STEPPE WIND chargé : Flight Leader',
      'wc.tip': 'Effacer tout le travail…',
      'wc.row': 'Tout effacer…',
      'wc.title': 'Effacer tout le travail ?',
      'wc.text': 'Le travail du Mission Commander et du Flight Leader est effacé : groupes, routes, calques, datacards, briefing, Recon Station, étapes de la check-list. Vos gabarits, vos presets, vos réglages et le théâtre restent ; « Restaurer » le rend.',
      'wc.verb': 'Tout effacer',
      'wc.toast': 'Tout le travail est effacé',
      'wc.miz': 'Le .miz « {{0}} » est fermé ; « Restaurer » ne le rouvre pas.',
      'wc.miz.dirty.one': '1 modification de la mission non sauvegardée est perdue.',
      'wc.miz.dirty.many': '{{0}} modifications de la mission non sauvegardées sont perdues.',
      'work.open.btn': 'Ouvrir…',
      'work.open.tip': 'Ouvrir un travail de Mission Plan (JSON)',
      'work.save.btn': 'Sauvegarder',
      'work.save.tip': 'Sauvegarder tout le travail de Mission Plan (JSON)',
      'fm.btn': 'Field Manual',
      'fm.tip': 'Le manuel de la suite',
      'work.name.title': 'Sauvegarder le travail',
      'work.name.label': 'Nom du fichier',
      'sv.u': 'Non sauvegardé', 'sv.u2': 'depuis {{0}}', 'sv.u2d': 'depuis le {{0}}',
      'sv.s': 'Sauvegardé', 'sv.s2': 'à {{0}}', 'sv.s2d': 'le {{0}}', 'sv.n': 'Jamais sauvegardé',
      'sv.months': 'janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.',
      'work.opened': 'Travail ouvert : {{0}}',
      'work.bad': 'illisible, repris à vide : {{0}}',
      'work.bad.settings': 'réglages',
      'work.bad.lib': 'illisible, ignoré : {{0}}',
      'work.bad.tpl': 'gabarits du Briefing Generator',
      'work.bad.presets': 'presets du Flight Configurator',
      'work.libs': 'Presets et gabarits ajoutés, travail gardé : {{0}}',
      'work.kb.fail.one': '1 image du kneeboard non écrite',
      'work.kb.fail': '{{0}} images du kneeboard non écrites',
      'work.err.json': "⚠ Fichier illisible : ce n'est pas du JSON.",
      'work.err.format': "⚠ Ce fichier n'est pas un travail de Mission Plan.",
      'work.err.empty': "⚠ Ce travail est vide : rien n'a changé.",
      'work.err.full': "⚠ Mémoire du navigateur pleine : le travail n'a pas été ouvert.",
      'share.h': 'Partager avec la mission',
      'share.load': 'Recherche de vos missions…',
      'share.none': 'Aucune mission à venir où vous êtes présent (de −12 h à 7 jours).',
      'share.mine': 'votre travail y est déjà : il sera remplacé',
      'share.note': 'Visible des pilotes inscrits à la mission (présent ou peut-être) ; effacé 30 jours après la mission.',
      'share.go': 'Partager',
      'share.days': 'dim. lun. mar. mer. jeu. ven. sam.',
      'share.done': 'Partagé avec la mission : {{0}} ({{1}})',
      'share.brief.mine': 'votre briefing y est déjà : il sera remplacé',
      'share.brief.done': 'Briefing envoyé à la mission : {{0}} ({{1}})',
      'share.brief.denied': "⚠ Envoi refusé : vous n'êtes pas inscrit présent à cette mission.",
      'share.brief.old': '⚠ Cette Ready Room ne reçoit pas encore les briefings.',
      'share.brief.size': '⚠ Briefing trop lourd : {{0}} (8 Mo au plus). Choisissez moins de pages.',
      'share.err.list': '⚠ Vos missions ne se lisent pas : réessayez plus tard.',
      'share.err.size': '⚠ Travail trop lourd pour un partage : {{0}} (10 Mo au plus).',
      'share.err.auth': '⚠ Session de la Ready Room expirée : reconnectez-vous.',
      'share.err.denied': "⚠ Partage refusé : vous n'êtes pas inscrit présent à cette mission.",
      'share.err.gone': '⚠ Mission introuvable ou annulée.',
      'share.err.net': '⚠ La Ready Room ne répond pas ({{0}}).',
      'share.net': 'réseau',
      'share.hand.done': 'Vol remis à la mission : {{0}} ({{1}})',
      'share.hand.size': '⚠ Vol trop lourd pour la Ready Room : {{0}} (10 Mo au plus). Retirez des pages du kneeboard, ou passez par le fichier.',
      'share.hand.full': '⚠ Cette mission a déjà 30 paquets et calques : passez par le fichier.',
      'share.hand.denied': "⚠ Remise refusée : vous n'êtes pas inscrit présent à cette mission.",
      'share.name': 'travail partagé',
      'recv.name': 'travail reçu',
      'recv.err.size': '⚠ Travail reçu trop gros (10 Mo au plus) : rien n’a changé.',
      'ev.group': 'Mission préparée',
      'ev.k': 'Pour la mission',
      'ev.p1': '1 présent',
      'ev.p': '{{0}} présents',
      'ev.m': '{{0}} peut-être',
      'ev.none': 'aucun inscrit',
      'ev.gone': 'cette mission n’est plus au planning',
      'ev.th': '⚠ Votre travail est sur {{0}}, la mission sur {{1}}.',
      'ev.x': 'Détacher de cette mission',
      'ev.done': 'Prêt pour « {{0}} » : titre et théâtre remplis',
      'ev.done.noth': 'Prêt pour « {{0}} » : titre rempli',
      'ev.kept': 'Travail rattaché à « {{0}} »',
      'ev.off': 'Travail détaché de « {{0}} »',
      'ev.err.denied': '⚠ Cette mission est réservée aux membres de la Ready Room.',
      'ev.err.gone': '⚠ Cette mission n’est plus au planning.',
      'ev.err.read': '⚠ La mission reçue de la Ready Room ne se lit pas.',
      'evq.title': 'Préparer « {{0}} »',
      'evq.has': 'Vous avez déjà un travail en cours : {{0}}, sur {{1}}.',
      'evq.has.noth': 'Vous avez déjà un travail en cours : {{0}}.',
      'evq.has.none': 'Vous avez déjà un travail en cours.',
      'evq.for': 'Il est préparé pour « {{0}} ».',
      'evq.only': 'Vous avez déjà partagé un travail à cette mission.',
      'evq.mine': 'Reprendre mon travail partagé',
      'evq.mine2': '« {{0}} » · partagé aujourd’hui à {{1}}',
      'evq.mine2d': '« {{0}} » · partagé le {{1}}',
      'evq.keep': 'Garder le travail en cours',
      'evq.keep2': 'Il est rattaché à la mission, rien d’autre ne change.',
      'evq.keep.th': 'La mission est sur {{0}}.',
      'evq.new': 'Commencer un travail neuf',
      'evq.new2': 'Le titre et le théâtre de la mission sont remplis.',
      'evq.new2.noth': 'Le titre de la mission est rempli.',
      'evq.note': 'Si vous le remplacez, le travail en cours reste sous « Ouvrir… ».',
      'share.att': 'la mission que vous préparez',
      'share.att.off': 'la mission que vous préparez ; passez d’abord « présent »',
      'ask.title': 'Vous avez déjà un travail en cours',
      'ask.has': '« {{0}} » contient {{1}}, sur {{2}}.',
      'ask.has.noth': '« {{0}} » contient {{1}}.',
      'ask.has.none': '« {{0}} » ne contient ni vol ni briefing.',
      'ask.f.one': '1 vol',
      'ask.f': '{{0}} vols',
      'ask.b': 'un briefing',
      'ask.and': 'et',
      'ask.p.route': 'route',
      'ask.p.radios': 'radios',
      'ask.p.loadout': 'emport',
      'ask.p.card': 'datacard',
      'ask.unnamed': 'Vol sans nom',
      'ask.taken': 'Vous avez déjà un vol de ce nom : le cocher remplace le vôtre',
      'ask.note': 'Ajouter ne touche ni à votre briefing, ni à vos calques. Si vous remplacez, votre travail actuel reste sous « Ouvrir… ».',
      'ask.note.only': 'Si vous remplacez, votre travail actuel reste sous « Ouvrir… ».',
      'ask.noth': 'Votre travail est sur {{0}} : les vols de celui-ci ne peuvent pas s’y ajouter.',
      'ask.replace': 'Remplacer mon travail',
      'ask.add0': 'Ajouter',
      'ask.add1': 'Ajouter 1 vol',
      'ask.add': 'Ajouter {{0}} vols',
      'ask.done1': '1 vol ajouté : {{0}}',
      'ask.done': '{{0}} vols ajoutés : {{1}}',
      'ask.max1': '1 route non reprise (12 au plus)',
      'ask.max': '{{0}} routes non reprises (12 au plus)',
      'prev.title': 'Ouvrir un travail',
      'prev.file': 'Choisir un fichier…',
      'prev.file2': 'Un travail sauvegardé (.json)',
      'prev.back': 'Revenir au travail d’avant',
      'prev.rep': 'remplacé aujourd’hui à {{0}}',
      'prev.repd': 'remplacé le {{0}}',
      'prev.clr': 'effacé aujourd’hui à {{0}}',
      'prev.clrd': 'effacé le {{0}}',
      'prev.done': 'Travail d’avant repris',
      'prev.fail': '⚠ Votre travail n’a pas pu être mis de côté : rien n’a changé. Sauvegardez-le d’abord.',
      'prev.bad': '⚠ Le travail d’avant ne se lit plus : rien n’a changé.',
      'share.open.denied': '⚠ Ce travail partagé est réservé aux pilotes inscrits à sa mission.',
      'share.open.gone': "⚠ Ce travail partagé n'existe plus (effacé 30 jours après la mission, ou retiré).",
      'share.open.rr': "⚠ Un travail partagé s'ouvre depuis la Ready Room.",
      'ui.cancel': 'Annuler',
      'ui.close': 'Fermer',
      'ui.restore': 'Restaurer',
      'ui.restore.refused': 'Restauration impossible\u202f: les données ont changé depuis.',
      'hq.desc': 'Pose les vols dans le .miz final.',
      'hq.wing.tip': 'Régler le wing dans HQ',
      'bg.desc': 'Le briefing complet, en PDF, PNG ou kneeboard.',
      'rs.desc': 'Photos annotées pour le briefing, ou en PNG.',
      'dg.desc': 'La page du pilote, en PNG, PDF ou kneeboard.',
      'fc.desc': 'L’emport et les radios du vol, remis à HQ.',
      'rp.desc': 'La route du vol, reprise dans la datacard.',
      'crest.wingAlt': 'Emblème de l\u2019escadre',
      cta: '▶ Ouvrir l’outil',
      soon: 'À venir',
      loading: 'Chargement',
      oldBrowser: 'Ce navigateur est trop ancien pour Mission Plan : il faut Safari ou iOS 16.4, Chrome ou Edge 80, Firefox 113, ou plus récent.',
      back: '◄ Mission Plan',
      'back.tip': 'Retour à l’accueil de Mission Plan',
      'switch.name': 'Check-list : changer d’outil',
      'switch.suffix': ', check-list et changement d’outil',
      'switch.plain': 'Changer d’outil',
      'switch.plain.suffix': ', changer d’outil',
      'switch.docs': 'Documentation',
      'cl.btn': 'Check-list',
      'cl.name': 'Check-list de la préparation',
      'cl.row': 'Étape {{0}}, {{1}}, {{2}}',
      'cl.tip': 'La check-list de la préparation : ce qui est fait, ce qui reste à faire, rôle par rôle. Un clic sur une ligne ouvre l’outil.',
      'theme.cwnato': 'Cold War OTAN',
      'theme.cwsoviet': 'Cold War soviétique',
      'theme.modernnato': 'OTAN moderne',
      'theme.moderneast': "Bloc de l’Est moderne",
      'theme.cartesnuit': "Salle des cartes · nuit",
      'theme.cartesjour': "Salle des cartes · jour",
      'theme.archivesjour': "Archives · jour",
      'theme.archivesnuit': "Archives · nuit",
      'ar.bande': 'DIFFUSION RESTREINTE — ENTRAÎNEMENT',
      'ar.onglet': 'Mission Plan — dossier de préparation',
      'ar.classement': 'Classement',
      'ar.restreint': 'Diffusion restreinte',
      'ar.pieces': 'Pièces',
      'ar.outils': '6 outils, Field Manual',
      'ar.bordereau': 'Bordereau des pièces',
      'ar.ordre': 'dans l’ordre du travail',
      'theme.sel': 'Thème'
    }},
    en: {{
      ribbon: '// Operational planning suite',
      'grp.mc.sub': 'prepares the mission',
      'grp.fl.sub': 'prepares the flight',
      'tr.stamp': 'Done',
      'tr.word': 'Step ',
      'tr.step': 'Step {{0}}',
      'tr.mc.1': 'Prepare the photos (if needed)',
      'tr.mc.2': 'Write the briefing',
      'tr.mc.3': 'Write the final .miz',
      'tr.fl.1': 'Configure the flight',
      'tr.fl.2': 'Plot the route',
      'tr.fl.3': 'Issue the datacard (if needed)',
      'tr.fl.4': 'Hand the flight to the Mission Commander',
      'tr.fl.4.short': 'Hand over the flight',
      'tr.st.fait': 'Done',
      'tr.st.afaire': 'To do',
      'tr.st.suivante': 'To do now',
      'tr.st.option': 'If needed',
      'tr.how.mc.1': 'Done once the briefing has a photo',
      'tr.how.mc.2': 'Done at the first filled-in field of the briefing',
      'tr.how.mc.3': 'Done when the .miz is saved',
      'tr.how.fl.1': 'Done once a group has a name',
      'tr.how.fl.2': 'Done once a route has at least 2 points',
      'tr.how.fl.3': 'Done when the datacard is exported',
      'tr.how.fl.4': 'Done when the flight is handed over, to the mission or as a file',
      'tr.how.hand': '; can also be ticked by hand on the home screen',
      'tr.hand.ticked': 'Ticked by hand',
      'tr.hand.unticked': 'Unticked by hand',
      'tr.tip.tick': 'Tick: mark this step as done',
      'tr.tip.untick': 'Untick: mark this step as still to do',
      'tr.state.name': 'Step done',
      'tr.cta.start': '▶ Start step {{0}}',
      'tr.prog': '{{0}} / {{1}} done',
      'tr.ready': 'ready',
      'tr.band.txt': 'The flight package is exported as a file, to send to the Mission Commander.',
      'tr.band.txt.rr': 'The flight package goes to the mission you choose; HQ finds it there.',
      'tr.band.cta': '▶ Hand over my flight',
      'tr.bar.tip': 'Next step for the {{3}}: {{0}} · {{1}} ({{2}})',
      'tr.bar.tip.last': 'Last step for the {{0}}',
      'tr.bar.line': 'Step {{0}} · {{1}} ▶',
      'tr.bar.last': 'Step {{0}} / {{1}}',
      'miz.btn': 'Open a .miz…',
      'miz.tip': 'Open the DCS mission (.miz): its groups, date, time and weather then serve every tool',
      'miz.change': 'Change mission…',
      'miz.err.hq': '⚠ HQ does not answer: the .miz was not opened.',
      'miz.loading': 'Loading the mission…',
      'miz.busy': 'A mission is already opening.',
      'ex.btn': 'Example',
      'ex.load': 'Load an example',
      'ex.tip': 'Load the STEPPE WIND example',
      'ex.mc': 'Mission Commander — Recon Station, Briefing Generator',
      'ex.fl': 'Flight Leader — Flight Configurator, Route Planner, Datacard Generator',
      'work.example.mc': 'STEPPE WIND example loaded: Mission Commander',
      'work.example.fl': 'STEPPE WIND example loaded: Flight Leader',
      'wc.tip': 'Clear the whole work…',
      'wc.row': 'Clear everything…',
      'wc.title': 'Clear the whole work?',
      'wc.text': 'The work of the Mission Commander and the Flight Leader is cleared: groups, routes, layers, datacards, briefing, Recon Station, checklist steps. Your templates, presets, settings and the theatre stay; “Restore” brings the work back.',
      'wc.verb': 'Clear everything',
      'wc.toast': 'The whole work is cleared',
      'wc.miz': 'The .miz “{{0}}” is closed; “Restore” does not reopen it.',
      'wc.miz.dirty.one': '1 unsaved change to the mission is lost.',
      'wc.miz.dirty.many': '{{0}} unsaved changes to the mission are lost.',
      'work.open.btn': 'Open…',
      'work.open.tip': 'Open a Mission Plan work file (JSON)',
      'work.save.btn': 'Save',
      'work.save.tip': 'Save all the Mission Plan work (JSON)',
      'fm.btn': 'Field Manual',
      'fm.tip': "The suite's manual",
      'work.name.title': 'Save the work',
      'work.name.label': 'File name',
      'sv.u': 'Unsaved', 'sv.u2': 'since {{0}}', 'sv.u2d': 'since {{0}}',
      'sv.s': 'Saved', 'sv.s2': 'at {{0}}', 'sv.s2d': 'on {{0}}', 'sv.n': 'Never saved',
      'sv.months': 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec',
      'work.opened': 'Work opened: {{0}}',
      'work.bad': 'unreadable, started empty: {{0}}',
      'work.bad.settings': 'settings',
      'work.bad.lib': 'unreadable, ignored: {{0}}',
      'work.bad.tpl': 'Briefing Generator templates',
      'work.bad.presets': 'Flight Configurator presets',
      'work.libs': 'Presets and templates added, work kept: {{0}}',
      'work.kb.fail.one': '1 kneeboard image not written',
      'work.kb.fail': '{{0}} kneeboard images not written',
      'work.err.json': '⚠ Unreadable file: this is not JSON.',
      'work.err.format': '⚠ This file is not a Mission Plan work file.',
      'work.err.empty': '⚠ This work file is empty: nothing has changed.',
      'work.err.full': '⚠ Browser storage is full: the work was not opened.',
      'share.h': 'Share with the mission',
      'share.load': 'Looking for your missions…',
      'share.none': 'No upcoming mission where you are present (from −12 h to 7 days).',
      'share.mine': 'your work is already there: it will be replaced',
      'share.note': 'Seen by the pilots signed up for the mission (present or maybe); deleted 30 days after the mission.',
      'share.go': 'Share',
      'share.days': 'Sun Mon Tue Wed Thu Fri Sat',
      'share.done': 'Shared with the mission: {{0}} ({{1}})',
      'share.brief.mine': 'your briefing is already there: it will be replaced',
      'share.brief.done': 'Briefing sent to the mission: {{0}} ({{1}})',
      'share.brief.denied': '⚠ Sending refused: you are not signed up as present for this mission.',
      'share.brief.old': '⚠ This Ready Room does not accept briefings yet.',
      'share.brief.size': '⚠ Briefing too heavy: {{0}} (8 MB at most). Choose fewer pages.',
      'share.err.list': '⚠ Your missions cannot be read: try again later.',
      'share.err.size': '⚠ Work too heavy to share: {{0}} (10 MB at most).',
      'share.err.auth': '⚠ Ready Room session expired: sign in again.',
      'share.err.denied': '⚠ Sharing refused: you are not signed up as present for this mission.',
      'share.err.gone': '⚠ Mission not found or cancelled.',
      'share.err.net': '⚠ The Ready Room does not answer ({{0}}).',
      'share.net': 'network',
      'share.hand.done': 'Flight handed over to the mission: {{0}} ({{1}})',
      'share.hand.size': '⚠ Flight too heavy for the Ready Room: {{0}} (10 MB at most). Remove kneeboard pages, or use the file.',
      'share.hand.full': '⚠ This mission already has 30 packages and layers: use the file.',
      'share.hand.denied': '⚠ Not handed over: you are not signed up as present for this mission.',
      'share.name': 'shared work',
      'recv.name': 'received work',
      'recv.err.size': '⚠ The received work is too large (10 MB at most): nothing has changed.',
      'ev.group': 'Prepared mission',
      'ev.k': 'For the mission',
      'ev.p1': '1 present',
      'ev.p': '{{0}} present',
      'ev.m': '{{0}} maybe',
      'ev.none': 'nobody signed up',
      'ev.gone': 'this mission is no longer scheduled',
      'ev.th': '⚠ Your work is on {{0}}, the mission on {{1}}.',
      'ev.x': 'Detach from this mission',
      'ev.done': 'Ready for “{{0}}”: title and theatre filled in',
      'ev.done.noth': 'Ready for “{{0}}”: title filled in',
      'ev.kept': 'Work attached to “{{0}}”',
      'ev.off': 'Work detached from “{{0}}”',
      'ev.err.denied': '⚠ This mission is for members of the Ready Room only.',
      'ev.err.gone': '⚠ This mission is no longer scheduled.',
      'ev.err.read': '⚠ The mission received from the Ready Room cannot be read.',
      'evq.title': 'Prepare “{{0}}”',
      'evq.has': 'You already have work in progress: {{0}}, on {{1}}.',
      'evq.has.noth': 'You already have work in progress: {{0}}.',
      'evq.has.none': 'You already have work in progress.',
      'evq.for': 'It is prepared for “{{0}}”.',
      'evq.only': 'You already shared work with this mission.',
      'evq.mine': 'Take back my shared work',
      'evq.mine2': '“{{0}}” · shared today at {{1}}',
      'evq.mine2d': '“{{0}}” · shared on {{1}}',
      'evq.keep': 'Keep the work in progress',
      'evq.keep2': 'It is attached to the mission, nothing else changes.',
      'evq.keep.th': 'The mission is on {{0}}.',
      'evq.new': 'Start afresh',
      'evq.new2': 'The mission’s title and theatre are filled in.',
      'evq.new2.noth': 'The mission’s title is filled in.',
      'evq.note': 'If you replace it, the work in progress stays under “Open…”.',
      'share.att': 'the mission you are preparing',
      'share.att.off': 'the mission you are preparing; mark yourself present first',
      'ask.title': 'You already have work in progress',
      'ask.has': '“{{0}}” holds {{1}}, on {{2}}.',
      'ask.has.noth': '“{{0}}” holds {{1}}.',
      'ask.has.none': '“{{0}}” holds neither a flight nor a briefing.',
      'ask.f.one': '1 flight',
      'ask.f': '{{0}} flights',
      'ask.b': 'a briefing',
      'ask.and': 'and',
      'ask.p.route': 'route',
      'ask.p.radios': 'radios',
      'ask.p.loadout': 'loadout',
      'ask.p.card': 'datacard',
      'ask.unnamed': 'Unnamed flight',
      'ask.taken': 'You already have a flight of this name: ticking it replaces yours',
      'ask.note': 'Adding touches neither your briefing nor your layers. If you replace, your current work stays under “Open…”.',
      'ask.note.only': 'If you replace, your current work stays under “Open…”.',
      'ask.noth': 'Your work is on {{0}}: the flights of this one cannot be added to it.',
      'ask.replace': 'Replace my work',
      'ask.add0': 'Add',
      'ask.add1': 'Add 1 flight',
      'ask.add': 'Add {{0}} flights',
      'ask.done1': '1 flight added: {{0}}',
      'ask.done': '{{0}} flights added: {{1}}',
      'ask.max1': '1 route left out (12 at most)',
      'ask.max': '{{0}} routes left out (12 at most)',
      'prev.title': 'Open work',
      'prev.file': 'Choose a file…',
      'prev.file2': 'A saved work file (.json)',
      'prev.back': 'Go back to the previous work',
      'prev.rep': 'replaced today at {{0}}',
      'prev.repd': 'replaced on {{0}}',
      'prev.clr': 'cleared today at {{0}}',
      'prev.clrd': 'cleared on {{0}}',
      'prev.done': 'Previous work is back',
      'prev.fail': '⚠ Your work could not be set aside: nothing has changed. Save it first.',
      'prev.bad': '⚠ The previous work can no longer be read: nothing has changed.',
      'share.open.denied': '⚠ This shared work is for the pilots signed up for its mission.',
      'share.open.gone': '⚠ This shared work no longer exists (deleted 30 days after the mission, or removed).',
      'share.open.rr': '⚠ A shared work opens from the Ready Room.',
      'ui.cancel': 'Cancel',
      'ui.close': 'Close',
      'ui.restore': 'Restore',
      'ui.restore.refused': 'Cannot restore: the data has changed since.',
      'hq.desc': 'Puts the flights in the final .miz.',
      'hq.wing.tip': 'Set up the wing in HQ',
      'bg.desc': 'The full briefing, as PDF, PNG or kneeboard.',
      'rs.desc': 'Annotated photos for the briefing, or as PNG.',
      'dg.desc': 'The pilot’s page, as PNG, PDF or kneeboard.',
      'fc.desc': 'The flight’s loadout and radios, sent to HQ.',
      'rp.desc': 'The flight’s route, reused in the datacard.',
      'crest.wingAlt': 'Wing emblem',
      cta: '▶ Open the tool',
      soon: 'Coming soon',
      loading: 'Loading',
      oldBrowser: 'This browser is too old for Mission Plan: it needs Safari or iOS 16.4, Chrome or Edge 80, Firefox 113, or later.',
      back: '◄ Mission Plan',
      'back.tip': 'Back to the Mission Plan home',
      'switch.name': 'Checklist: switch tool',
      'switch.suffix': ', checklist and tool switch',
      'switch.plain': 'Switch tool',
      'switch.plain.suffix': ', switch tool',
      'switch.docs': 'Documentation',
      'cl.btn': 'Checklist',
      'cl.name': 'Preparation checklist',
      'cl.row': 'Step {{0}}, {{1}}, {{2}}',
      'cl.tip': 'The preparation checklist: what is done, what is left to do, role by role. Click a row to open the tool.',
      'theme.cwnato': 'Cold War NATO',
      'theme.cwsoviet': 'Cold War Soviet',
      'theme.modernnato': 'Modern NATO',
      'theme.moderneast': 'Modern Eastern Bloc',
      'theme.cartesnuit': 'Chart room · night',
      'theme.cartesjour': 'Chart room · day',
      'theme.archivesjour': 'Archives · day',
      'theme.archivesnuit': 'Archives · night',
      'ar.bande': 'RESTRICTED — TRAINING',
      'ar.onglet': 'Mission Plan — planning folder',
      'ar.classement': 'Classification',
      'ar.restreint': 'Restricted',
      'ar.pieces': 'Items',
      'ar.outils': '6 tools, Field Manual',
      'ar.bordereau': 'List of items',
      'ar.ordre': 'in working order',
      'theme.sel': 'Theme'
    }}
  }};

  var CURRENT_LANG = 'fr';
  var iframes = {{}};
  var activeModule = null;
  var viewSeq = 0;      /* change à chaque outil affiché et à chaque retour à l'accueil (mpRemettre) */
  var barSync = {{}};   /* id du module -> fonction qui remet à jour sa barre (bouton retour, dégradé) */

  function t(key) {{
    return (I18N[CURRENT_LANG] && I18N[CURRENT_LANG][key]) || key;
  }}

  /* ── Thème ─────────────────────────────────────────────────── */
  /* ── Tampon escadrille (lecture wing_config_v1) ───────────────── */
  function wingShortName() {{
    try {{
      var c = JSON.parse(localStorage.getItem('wing_config_v1') || 'null');
      return (c && c.wing && c.wing.shortName) ? c.wing.shortName : '';
    }} catch(e) {{ return ''; }}
  }}
  function refreshWingStamps() {{
    var name = wingShortName();
    Object.keys(iframes).forEach(function(iid) {{
      if (iid === 'bg') return;   /* le BG remplit seul son tampon (applyWingBranding) */
      try {{
        var lbl = iframes[iid].contentDocument.querySelector('.mp-wing-stamp-label');
        if (lbl) lbl.textContent = name;
      }} catch(e) {{}}
    }});
  }}
  /* Salle des cartes : le titre « Mission Plan » en casse normale et le ruban sans « // » de tête ; sous les quatre autres thèmes, le titre en capitales et le ruban avec ses « // », comme avant (les dictionnaires ne changent pas) */
  function mpHeadText(val) {{
    var cartes = val.indexOf('cartes-') === 0, nu = cartes || val.indexOf('archives-') === 0;
    var h1 = document.querySelector('.wall-head .tab h1'), rb = document.querySelector('.wall-head .tab .ribbon');
    var want = cartes ? 'Mission Plan' : 'MISSION <span class="x">PLAN</span>';
    if (h1 && h1.innerHTML !== want) h1.innerHTML = want;
    if (rb) {{ var tx = t('ribbon'); tx = nu ? tx.replace(/^ *[/][/] */, '') : tx; if (rb.textContent !== tx) rb.textContent = tx; }}
  }}
  /* le thème d'un outil ouvert dans le shell ; sous Archives seulement, ses polices avec lui (la feuille du shell, une fois par cadre) */
  function mpFrameTheme(doc, val) {{
    if (val.indexOf('archives-') === 0 && !doc.getElementById('mp-ar-fonts')) {{
      var st = doc.createElement('style'); st.id = 'mp-ar-fonts'; st.textContent = document.getElementById('mp-ar-fonts').textContent; doc.head.appendChild(st);
    }}
    doc.body.setAttribute('data-theme', val);
  }}
  function setTheme(val) {{
    if (!THEMES[val]) return;
    var d = THEMES[val];
    document.body.setAttribute('data-theme', val);
    mpHeadText(val);
    document.getElementById('bigstamp').textContent = d.stamp;
    document.getElementById('theme-sel').value = val;
    document.getElementById('foot-info').textContent = (function() {{ var k = 'theme.' + val.replace('-', ''), x = t(k); return x !== k ? x : d.label; }})();
    /* i18n soon labels */
    document.querySelectorAll('[data-i18n="soon"]').forEach(function(el) {{
      el.textContent = val.indexOf('modern') === 0 ? (CURRENT_LANG === 'en' ? 'Coming' : 'Bientôt') : t('soon');
    }});
    try {{ localStorage.setItem(KEY_THEME, val); }} catch(e) {{}}
    /* Propagation live : pousser data-theme dans les modules ouverts (CSS body[data-theme]) */
    Object.keys(iframes).forEach(function(iid) {{
      try {{ mpFrameTheme(iframes[iid].contentDocument, val); }} catch(e) {{}}
    }});
  }}

  /* ── Langue ────────────────────────────────────────────────── */
  function applyI18n() {{
    document.querySelectorAll('[data-i18n]').forEach(function(el) {{
      var key = el.getAttribute('data-i18n');
      /* Les options select : mettre à jour textContent */
      var txt = t(key);
      if (txt !== key) el.textContent = txt;
    }});
    document.querySelectorAll('[data-i18n-title]').forEach(function(el) {{
      el.title = t(el.getAttribute('data-i18n-title'));
    }});
    document.querySelectorAll('[data-i18n-aria]').forEach(function(el) {{
      el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria')));
    }});
    suiteEvPaint();       /* les lignes de l'étiquette de la mission préparée suivent la langue */
    /* Sync bigstamp via thème actuel */
    var cur = document.body.getAttribute('data-theme') || 'cw-nato';
    setTheme(cur);
    /* Bouton chargement */
    var loadEl = document.getElementById('module-loading');
    if (loadEl) {{ if (loadEl.hasAttribute('data-err')) renderLoadError(); else loadEl.textContent = t('loading') + '…'; }}
    mpCrestRefresh();
    if (typeof suiteSaveRefresh === 'function') suiteSaveRefresh();       /* l'indicateur de sauvegarde suit la langue : ses textes, l'infobulle de « Sauvegarder » */
    if (typeof trameRefresh === 'function') {{ trameRefresh(); mizSync(); }}       /* la trame et le bouton du .miz suivent la langue */
  }}

  /* ── L'écusson de l'accueil ─────────────────────────────────────
     Par défaut l'insigne de Mission Plan. Ouvert par la Ready Room (wing_config_v1 porte managedBy, une chaîne non vide) : le logo de l'escadre s'il est une image
     data: reconnue, sinon l'insigne de la Ready Room. Un Wing sans managedBy ne change rien. Clé absente, JSON invalide, autre schéma d'URL, stockage refusé :
     l'insigne de Mission Plan. Une image qui ne se charge pas : retour à l'insigne de Mission Plan, une seule fois. Rien n'est écrit dans wing_config_v1. */
  var MP_CREST_RR = '{INSIGNE_RR}';
  var MP_CREST_MP = null;
  var MP_CREST_KINDS = ['png', 'jpeg', 'webp', 'gif', 'svg+xml'];
  function mpCrestLogoOk(u) {{
    return typeof u === 'string' && MP_CREST_KINDS.some(function(k) {{ var pre = 'data:image/' + k; return u.indexOf(pre + ';') === 0 || u.indexOf(pre + ',') === 0; }});
  }}
  function mpCrestRead() {{
    try {{
      var raw = localStorage.getItem('wing_config_v1');
      if (!raw) return null;
      var c = JSON.parse(raw);
      if (!c || typeof c !== 'object' || typeof c.managedBy !== 'string' || !c.managedBy.trim()) return null;
      var w = (c.wing && typeof c.wing === 'object') ? c.wing : {{}};
      return {{
        logo: mpCrestLogoOk(w.logo) ? w.logo : '',
        full: (typeof w.fullName === 'string') ? w.fullName : '',
        short: (typeof w.shortName === 'string') ? w.shortName : ''
      }};
    }} catch (e) {{ return null; }}
  }}
  function mpCrestSet(el, source, src, alt) {{
    if (el.getAttribute('src') !== src) el.setAttribute('src', src);
    el.setAttribute('alt', alt);
    el.setAttribute('data-source', source);
  }}
  function mpCrestRefresh() {{
    var wb = document.querySelector('.hq-wing');
    if (wb) wb.hidden = !!mpCrestRead();       /* le wing vient d'un autre outil (managedBy) : la fiche d'HQ ne propose pas de le régler */
    var el = document.getElementById('mp-crest');
    if (!el) return;
    if (MP_CREST_MP === null) {{
      MP_CREST_MP = el.getAttribute('src');
      el.addEventListener('error', function() {{
        if (el.getAttribute('data-source') === 'mp') return;       /* une seule fois : l'insigne de Mission Plan ne se remplace pas lui-même */
        mpCrestSet(el, 'mp', MP_CREST_MP, 'Mission Plan');
      }});
    }}
    var m = mpCrestRead();
    if (!m) mpCrestSet(el, 'mp', MP_CREST_MP, 'Mission Plan');
    else if (m.logo) mpCrestSet(el, 'wing', m.logo, m.full.trim() ? m.full : (m.short.trim() ? m.short : t('crest.wingAlt')));
    else mpCrestSet(el, 'rr', MP_CREST_RR, 'Squadron Ready Room');
  }}

  /* Les drapeaux sont dessinés (ils ne s'affichent pas en lettres sous Windows) ; le bouton montre la langue vers laquelle il bascule */
  var FLAG_FR = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="7" height="14" fill="#002395"/><rect x="7" width="6" height="14" fill="#fff"/><rect x="13" width="7" height="14" fill="#ED2939"/></svg>';
  var FLAG_EN = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg>';

  function updateFlagBtn() {{
    var btn = document.getElementById('flag-btn');
    if (!btn) return;
    btn.innerHTML = CURRENT_LANG === 'fr' ? FLAG_EN : FLAG_FR;
    var tip = CURRENT_LANG === 'fr' ? 'Passer en anglais' : 'Switch to French';
    btn.title = tip;
    btn.setAttribute('aria-label', tip);
  }}

  function setLang(lang) {{
    if (lang !== 'fr' && lang !== 'en') return;
    CURRENT_LANG = lang;
    document.documentElement.lang = lang;
    try {{ localStorage.setItem(KEY_LANG, lang); }} catch(e) {{}}
    applyI18n();
    updateFlagBtn();
    Object.keys(barSync).forEach(function(bid) {{ barSync[bid](); }});
    trameRefresh();       /* les mots d'état et le menu Check-list ouvert suivent la langue */
    try {{ clMenuRefill(); }} catch(e) {{}}
    suiteWinLang();       /* la question d'ouverture et « Ouvrir un travail », si l'une est à l'écran */
  }}

  function toggleLang() {{
    setLang(CURRENT_LANG === 'fr' ? 'en' : 'fr');
  }}

  function initLang() {{
    var stored = null;
    try {{ stored = localStorage.getItem(KEY_LANG); }} catch(e) {{}}
    /* Sans lang_v1 (profil neuf, ou stockage qui lève) : la règle des outils (« fr… » → français, sinon anglais). Le shell n'écrit rien : il reprend lang_v1, il ne le pose pas. */
    CURRENT_LANG = (stored === 'fr' || stored === 'en') ? stored : ((navigator.language || 'fr').toLowerCase().startsWith('fr') ? 'fr' : 'en');
    document.documentElement.lang = CURRENT_LANG;
  }}

  /* ── Module : décodage (base64, puis gzip, puis UTF-8) ───────── */
  /* Les polices communes, lues une fois dans la feuille #mp-fonts (leur rang est celui de TOOL_FONTS), puis gardées. */
  var mpFontList = null;
  function mpPutFonts(html) {{
    if (!mpFontList) mpFontList = Array.from(document.getElementById('mp-fonts').textContent.matchAll(/base64,([A-Za-z0-9+/=]+)/g), function(m) {{ return m[1]; }});
    return html.replace(/@@MPF(\\d+)@@/g, function(mark, rank) {{
      var font = mpFontList[+rank];
      if (!font) throw new Error('police inconnue : ' + mark);
      return font;
    }});
  }}

  /* Rend une promesse du HTML de l'outil, ses polices communes remises. Sans DecompressionStream (Safari et Firefox d'avant mars 2023), ou si le décodage échoue : promesse rejetée, pas de repli. */
  function decodeModule(b64) {{
    if (typeof DecompressionStream !== 'function') return Promise.reject(new Error('DecompressionStream absent'));
    try {{
      var bin = atob(b64);
      var bytes = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text().then(mpPutFonts);
    }} catch (e) {{ return Promise.reject(e); }}
  }}

  /* Le message d'un navigateur trop ancien (ou d'un décodage qui échoue) : dans #module-loading, dans la langue du shell, avec le retour à l'accueil. */
  function renderLoadError() {{
    var el = document.getElementById('module-loading');
    if (!el) return;
    var had = el.contains(document.activeElement);                      /* le bouton refait par un changement de langue garde le clavier s'il l'avait */
    el.setAttribute('data-err', '1');
    el.setAttribute('role', 'alert');                                   /* lu par les lecteurs d'écran */
    el.textContent = '';
    var msg = document.createElement('p');
    msg.textContent = t('oldBrowser');
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = t('back');
    btn.addEventListener('click', goHub);
    el.appendChild(msg);
    el.appendChild(btn);
    if (had) btn.focus();
  }}
  function clearLoadError(el) {{
    el.removeAttribute('data-err');
    el.removeAttribute('role');
  }}
  function showLoadError() {{
    renderLoadError();
    var el = document.getElementById('module-loading');
    el.classList.remove('hidden');
    try {{ el.querySelector('button').focus(); }} catch(e) {{}}           /* la carte ou la touche qui a ouvert l'outil est cachée : le clavier va au retour */
  }}

  /* ── Barre d'un outil dans le shell ────────────────────────── */
  /* Remet à jour, dans le document de l'outil : le bouton retour (flèche seule sous 720 px, avec son nom en aria-label ;
     texte entier au-delà ; l'infobulle, toujours, dit où il mène) et le fondu du bord droit (barre qui défile et qui n'est pas au bout). Rappelée au
     défilement de la barre, au redimensionnement, aux changements de la barre (langue de l'outil) et au changement de
     langue du shell. */
  /* La liste des outils que donne le shell à la marque de la barre (uiSwitchSet, ui_block.py) : « ◄ Mission Plan », puis les outils dans l'ordre de MODULES, groupés comme les cadres de l'accueil (le titre de
     chaque cadre est lu sur le mur), puis un titre « Documentation » pour ceux qui n'ont pas de carte (le Field Manual) ; le carré de chaque ligne est à l'accent de l'outil (--a-<id>) ; cur = l'outil dont c'est la barre. */
  var SWITCH_NAMES = {{ fm: 'Field Manual' }};
  /* La check-list : les étapes de chaque rôle et leur état, tels que trameRefresh (suite_file_block.py) les a calculés en dernier ; rien n'est relu ni écrit ici.
     Une ligne : (mid : l'outil ouvert, n : le numéro de l'étape, etat : fait | suivante | afaire | option, st : le mot de l'état, text : le nom de l'outil) ; l'étape 4 du Flight Leader (la remise du vol) n'a pas d'outil à elle :
     sa ligne ouvre le Flight Configurator, comme la bande de l'accueil. Le compte de chaque rôle est celui de l'onglet de l'accueil (« N / M faites » : les étapes obligatoires). */
  function clIsStep(mid) {{ return ['mc', 'fl'].some(function(role) {{ return Object.keys(TRAME[role].tools).some(function(n) {{ return TRAME[role].tools[n] === mid; }}); }}); }}       /* l'outil est une étape de la trame (le Field Manual n'en est pas une) */
  function clState(role, n) {{
    var r = TRAME_LAST[role], st = r ? r.steps[n - 1] : null;
    return st ? {{ n: n, etat: st.etat, st: t('tr.st.' + st.etat) }} : null;
  }}
  function clCount(role) {{ var el = document.getElementById('tr-prog-' + role); return el ? el.textContent : ''; }}
  /* Les rôles de la check-list, dans l'ordre de la trame : [(role, name, count, rows)] (vide tant que la trame n'a pas eu sa première relecture) */
  function clRoles() {{
    var root = getComputedStyle(document.documentElement), out = [];
    ['mc', 'fl'].forEach(function(role) {{
      if (!TRAME_LAST[role]) return;
      var head = document.querySelector('#grp-' + role + ' .mp-tab b'), rows = [];
      for (var n = 1; n <= TRAME[role].n; n++) {{
        var mid = TRAME[role].tools[n] || 'fc', card = document.getElementById('card-' + mid), ttl = card ? card.querySelector('.ptitle') : null, s = clState(role, n);
        if (!s) continue;
        var txt = TRAME[role].tools[n] ? (ttl ? ttl.textContent : mid.toUpperCase()).trim() : t('tr.fl.4.short');
        rows.push({{ mid: mid, text: txt, color: (root.getPropertyValue('--a-' + mid) || '').trim() || '#c0892a', n: n, etat: s.etat, st: s.st, tip: trameHow(role, n),
          key: role + ':' + n, aria: t('cl.row').replace('{{0}}', n).replace('{{1}}', txt).replace('{{2}}', t('tr.st.' + s.etat)) }});
      }}
      out.push({{ role: role, name: head ? head.textContent.trim() : role, count: clCount(role), rows: rows }});
    }});
    return out;
  }}
  function switchCfg(cur) {{
    var items = [{{ kind: 'back', text: t('back'), run: goHub }}], root = getComputedStyle(document.documentElement), grp = null, docs = false, roles = clRoles();
    if (roles.length) {{       /* la liste d'aujourd'hui (mêmes groupes, même ordre) devient la check-list : le numéro et l'état de chaque étape, le compte de chaque rôle */
      roles.forEach(function(r) {{
        items.push({{ kind: 'group', text: r.name, count: r.count }});
        r.rows.forEach(function(row) {{
          if (!MODULE_HTML[row.mid]) return;
          items.push({{ kind: 'tool', text: row.text, color: row.color, current: row.mid === cur && !(r.role === 'fl' && row.n === 4), n: row.n, etat: row.etat, st: row.st, aria: row.aria, tip: row.tip, key: row.key, run: function() {{ if (r.role === 'fl' && row.n === 4) mpRemettre(); else openModule(row.mid); }} }});
        }});
      }});
      items.push({{ kind: 'group', text: t('switch.docs') }});
      Object.keys(MODULE_HTML).forEach(function(mid) {{
        if (!MODULE_HTML[mid] || clIsStep(mid)) return;
        items.push({{ kind: 'tool', text: (SWITCH_NAMES[mid] || mid.toUpperCase()).trim(), color: (root.getPropertyValue('--a-' + mid) || '').trim() || '#c0892a', current: mid === cur, run: function() {{ openModule(mid); }} }});
      }});
      return {{ name: t('switch.name'), suffix: t('switch.suffix'), items: items }};
    }}
    Object.keys(MODULE_HTML).forEach(function(mid) {{
      if (!MODULE_HTML[mid]) return;
      var card = document.getElementById('card-' + mid), box = card && card.closest ? card.closest('.mp-grp') : null;
      var head = box ? box.querySelector('.mp-tab b') : null, ttl = card ? card.querySelector('.ptitle') : null;
      if (box && head && head.textContent !== grp) {{ grp = head.textContent; items.push({{ kind: 'group', text: grp }}); }}
      if (!box && !docs) {{ docs = true; items.push({{ kind: 'group', text: t('switch.docs') }}); }}
      items.push({{
        kind: 'tool', text: (ttl ? ttl.textContent : SWITCH_NAMES[mid] || mid.toUpperCase()).trim(),
        color: (root.getPropertyValue('--a-' + mid) || '').trim() || '#c0892a', current: mid === cur,
        run: function() {{ openModule(mid); }}
      }});
    }});
    return {{ name: t('switch.plain'), suffix: t('switch.plain.suffix'), items: items }};       /* name : l'infobulle ; suffix : ce qui suit le texte affiché de la marque dans son nom accessible (uiSwitchSet) */
  }}
  /* Un changement d'état de la trame (autre outil, autre onglet, coche de l'accueil) : les listes des outils chargés et le menu Check-list ouvert se refont (uniquement quand la signature des états a changé : trameRefresh) */
  function mpListsRefresh() {{
    try {{ clMenuRefill(); }} catch(e) {{}}
    Object.keys(barSync).forEach(function(bid) {{
      try {{
        var f = document.getElementById('iframe-' + bid);
        if (!f || !f.isConnected) {{ delete barSync[bid]; return; }}       /* un cadre détaché sort de la liste */
        barSync[bid]();
      }} catch(e) {{}}
    }});
  }}

  /* La trame dans la barre d'un outil (lot mp-retex-lde-trame, R5 ; la forme de l'addendum 3) : sous le nom de l'outil, à la place de son sous-titre (caché tant que la ligne paraît), une ligne « Étape N · SIGLE ▶ » (N : l'étape qui suit celle de l'outil dans la trame de son rôle,
     SIGLE : l'outil qu'elle ouvre), la même dans les cinq outils : RS → « Étape 2 · BG », BG → « Étape 3 · HQ », FC → « Étape 2 · RP », RP → « Étape 3 · DG », DG → « Étape 4 · FC » (la remise du vol ouvre le FC) ;
     HQ, dernière étape, « Étape 3 / 3 », sans bouton ; le Field Manual, hors trame, rien. La ligne porte la classe .tb-brand-sub : elle prend, sans rien mesurer, la police, la taille, la graisse, l'interlettrage et la casse
     du sous-titre de l'outil (la couleur de l'action en plus) ; son texte ne change qu'avec la langue ou l'outil suivant.
     Construction : la ligne n'est PAS dans la marque (.tb-brand est un role="button" : pas de contrôle dans un contrôle ; Échap, Ctrl+S et la fermeture des menus passent comme depuis tout bouton de la barre). Elle vit dans un
     support de largeur nulle (.mp-trame-anc), frère de la marque : dans l'ordre du DOM (donc du clavier et des lecteurs d'écran) il la suit (la marque, puis la ligne), à l'écran il la précède (order : ◄ -3, le tampon -2,
     le support -1, la marque 0), si bien que son bord gauche est celui de la marque : sa marge droite négative rend à la marque l'écart que le support prend (la valeur est celle de la barre, --mp-fade-gap, déjà tenue par
     mpBindToolbar). La ligne, posée en bas de ce support (44 px, comme la marque), paraît sous le nom ; ni mesure ni écriture de style. La marque reçoit la classe .mp-brand-step : 14 px de marge basse, qui lui font
     laisser la place de la ligne (la marque montre deux lignes : le nom et l'étape). Ni la marque commune, ni uiSwitchSet n'y changent.
     Quand le sous-titre n'est plus là (étape 7 de la séquence C5 : le sigle) ou que le pointeur est grossier (tablette, téléphone), la ligne et son support sont cachés ; le bouton « N ▶ » (44 px) paraît alors après la marque,
     avant les boutons de fichier (jamais les deux ; « ⋯ » ne le prend jamais). */
  var TRAME_BAR = {{ rs: ['mc', 1, 'bg'], bg: ['mc', 2, 'hq'], hq: ['mc', 3, null], fc: ['fl', 1, 'rp'], rp: ['fl', 2, 'dg'], dg: ['fl', 3, 'fc'] }};
  var TRAME_BAR_N = {{ mc: 3, fl: 4 }};
  /* La largeur de la ligne d'étape, donnée à la marque : un double du texte, dans la typographie du sous-titre, jamais lu ni vu, sans hauteur. Le sous-titre effacé ne prend plus de largeur. */
  function mpTrameGauge(doc, brand, txt) {{
    var g = brand.querySelector('.mp-trame-gauge');
    if (!g) {{
      g = doc.createElement('span');
      g.className = 'tb-brand-sub mp-trame-gauge';
      g.setAttribute('aria-hidden', 'true');
      brand.appendChild(g);
    }}
    if (g.textContent !== txt) g.textContent = txt;
  }}
  function mpTrameBar(id, doc, toolbar) {{
    var info = TRAME_BAR[id], brand = info ? toolbar.querySelector('.tb-brand') : null;
    if (!info || !brand) return;
    var role = info[0], k = info[1], next = info[2], n = TRAME_BAR_N[role], head = document.querySelector('#grp-' + role + ' .mp-tab b'), roleName = head ? head.textContent.trim() : role;       /* le nom du rôle est celui du cadre de l'accueil (le même dans les deux langues) */
    var anc = toolbar.querySelector('.mp-trame-anc'), line = anc ? anc.firstChild : null, btn = toolbar.querySelector('.mp-step-btn');
    if (!anc) {{
      anc = doc.createElement('span');
      anc.className = 'mp-trame-anc';
      line = doc.createElement(next ? 'button' : 'span');
      line.className = 'tb-brand-sub mp-trame-role';
      if (next) {{
        line.type = 'button';
        line.addEventListener('click', function() {{ if (next === 'fc') mpRemettre(); else openModule(next); }});
      }}
      anc.appendChild(line);
    }}
    if (brand.nextElementSibling !== anc && !(btn && brand.nextElementSibling === btn && btn.nextElementSibling === anc)) brand.after(anc);       /* dans l'ordre du DOM (donc du clavier) : la marque, son bouton « N ▶ » s'il y est, puis la ligne ; à l'écran, le support passe avant la marque (order) */
    if (!brand.classList.contains('mp-brand-step')) brand.classList.add('mp-brand-step');
    if (!next) {{
      if (btn) btn.remove();
      var last = t('tr.bar.last').replace('{{0}}', k).replace('{{1}}', n), lastTip = t('tr.bar.tip.last').replace('{{0}}', roleName);
      if (line.textContent !== last) line.textContent = last;
      if (line.title !== lastTip) line.title = lastTip;
      mpTrameGauge(doc, brand, last);
      return;
    }}
    var nk = next === 'fc' ? 4 : TRAME_BAR[next][1], sigle = next.toUpperCase();
    var card = document.getElementById('card-' + next), ttl = card ? card.querySelector('.ptitle') : null;
    var tool = (ttl ? ttl.textContent : sigle).trim();
    var what = next === 'fc' ? t('tr.fl.4.short') : tool;
    var nextRole = next === 'fc' ? 'fl' : TRAME_BAR[next][0];
    var tip = t('tr.bar.tip').replace('{{0}}', nk).replace('{{1}}', t('tr.' + nextRole + '.' + nk).replace(/ \((.*)\)$/, ', $1')).replace('{{2}}', tool).replace('{{3}}', roleName);
    var txt = t('tr.bar.line').replace('{{0}}', nk).replace('{{1}}', sigle), lineAria = t('tr.word') + nk + ' · ' + sigle + ' : ' + tool;
    if (line.textContent !== txt) line.textContent = txt;
    mpTrameGauge(doc, brand, txt);
    if (line.title !== tip) line.title = tip;
    if (line.getAttribute('aria-label') !== lineAria) line.setAttribute('aria-label', lineAria);
    if (!btn) {{
      btn = doc.createElement('button');
      btn.type = 'button';
      btn.className = 'tb-btn mp-step-btn';
      brand.after(btn);
      btn.addEventListener('click', function() {{ if (next === 'fc') mpRemettre(); else openModule(next); }});
      ['mp-st-n', 'mp-st-ar'].forEach(function(c) {{ var sp = doc.createElement('span'); sp.className = c; btn.appendChild(sp); }});
    }} else if (btn.previousElementSibling !== brand) {{ brand.after(btn); }}
    var parts = [String(nk), ' ▶'], cls = ['.mp-st-n', '.mp-st-ar'];
    cls.forEach(function(c, i) {{ var el = btn.querySelector(c); if (el.textContent !== parts[i]) el.textContent = parts[i]; }});
    var aria = t('tr.word') + nk + ' · ' + what;
    if (btn.title !== tip) btn.title = tip;
    if (btn.getAttribute('aria-label') !== aria) btn.setAttribute('aria-label', aria);
  }}

  function mpBindToolbar(iframe, toolbar, back) {{
    var doc = iframe.contentDocument, win = iframe.contentWindow, queued = false;
    function sync() {{
      queued = false;
      try {{
        adoptStoredLang();       /* le drapeau de l'outil vient de changer la langue (lang_v1) : le nom de la marque, son infobulle et la liste la suivent aussitôt */
        var full = t('back');
        var cut = full.indexOf(' ');
        var arrow = cut > 0 ? full.slice(0, cut) : full;
        var name = (cut > 0 ? full.slice(cut) : full).trim();
        var compact = win.matchMedia('(max-width: 719.98px)').matches;
        var txt = compact ? arrow : full;
        if (back.textContent !== txt) back.textContent = txt;
        if (back.getAttribute('aria-label') !== name) back.setAttribute('aria-label', name);
        var tip = t('back.tip');
        if (back.title !== tip) back.title = tip;
        mpTrameBar(iframe.id.replace(/^iframe-/, ''), doc, toolbar);         /* l'étape suivante de la trame, dans la barre (avant la liste : la marque garde son nom accessible) */
        if (typeof win.uiSwitchSet === 'function') win.uiSwitchSet(switchCfg(iframe.id.replace(/^iframe-/, '')));      /* la marque de la barre ouvre la liste des outils */
        var g = win.getComputedStyle(toolbar).columnGap;
        g = (g && g !== 'normal') ? g : '0px';
        if (toolbar.style.getPropertyValue('--mp-fade-gap') !== g) toolbar.style.setProperty('--mp-fade-gap', g);
        var max = toolbar.scrollWidth - toolbar.clientWidth;
        var on = max > 1 && toolbar.scrollLeft < max - 1;
        if (toolbar.classList.contains('mp-fade-r') !== on) toolbar.classList.toggle('mp-fade-r', on);
      }} catch(e) {{}}
    }}
    function later() {{
      if (queued) return;
      queued = true;
      (win.requestAnimationFrame || win.setTimeout)(sync);
    }}
    toolbar.addEventListener('scroll', later, {{ passive: true }});
    win.addEventListener('resize', later);
    new win.MutationObserver(later).observe(toolbar, {{
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ['hidden', 'class', 'style', 'disabled', 'aria-pressed']
    }});
    try {{ if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(later); }} catch(e) {{}}
    sync();
    return later;
  }}

  /* ── Navigation ────────────────────────────────────────────── */
  /* La langue de la suite est celle de lang_v1 : un outil qui change sa langue par son drapeau l'écrit, mais CURRENT_LANG du shell
     n'est remis à jour qu'au retour à l'accueil. Chemin commun à tout ce qui montre un module (accueil, « Vers la datacard »,
     « Vers le briefing », MP_SEND_MAP) : le shell reprend lang_v1 (drapeau de l'accueil compris), sans rien écrire. */
  function adoptStoredLang() {{
    try {{
      var s = localStorage.getItem(KEY_LANG);
      if ((s === 'fr' || s === 'en') && s !== CURRENT_LANG) {{
        CURRENT_LANG = s;
        document.documentElement.lang = s;
        applyI18n();
        updateFlagBtn();
        Object.keys(barSync).forEach(function(bid) {{ barSync[bid](); }});
      }}
    }} catch(e) {{}}
  }}

  window.addEventListener('storage', function(e) {{ if (e.key === KEY_LANG || e.key === null) adoptStoredLang(); }});       /* un outil change la langue par son drapeau : le shell la reprend aussitôt, sans attendre un changement d'outil */

  /* Le cadre d'un outil : créé, rangé dans iframes, décodé ; srcdoc posé à la résolution. hidden : rangé caché (le Flight Configurator que « Vers le kneeboard » charge sans l'ouvrir). */
  function mpMakeFrame(id, hidden) {{
    var iframe = document.createElement('iframe');
    iframe.id = 'iframe-' + id;
    iframe.title = id;
    iframe.mpState = 'decoding';                                         /* decoding : l'outil se décode, le cadre est vide ; loading : srcdoc posé ; ready : chargé */

    iframe.addEventListener('load', function() {{
      if (iframe.mpState === 'decoding') return;                        /* le « load » du cadre vide, à son insertion : pas encore l'outil */
      try {{ if (iframe.contentWindow.location.href === 'about:blank') return; }} catch(e) {{}}
      iframe.mpState = 'ready';
      if (activeModule === id) document.getElementById('module-loading').classList.add('hidden');          /* l'outil chargé n'est pas celui qu'on regarde (retour à l'accueil, autre outil) : « Chargement… » reste à celui qui se charge */
      if (typeof suiteOnLoad === 'function') suiteOnLoad(id);
      toastWatch(iframe);
      var doc = iframe.contentDocument;
      navWatch(doc);                                                    /* un niveau ouvert dans l'outil (fenêtre, menu) : l'historique le suit */
      navFrame(iframe);
      /* Injection bouton retour dans .toolbar (pas #app-header — cf. vérif grep) */
      var toolbar = doc && doc.querySelector('.toolbar');
      if (toolbar && !toolbar.querySelector('.mp-back-injected')) {{
        var back = doc.createElement('button');
        back.className = 'mp-back-injected';
        back.textContent = t('back');
        back.style.cssText = 'font-family:Oswald,"Arial Narrow",sans-serif;font-weight:500;font-size:12px;cursor:pointer;color:var(--mp-text,#e6dcc4);'
          + 'background:transparent;border:1px solid var(--mp-line,#3a4a2e);border-radius:3px;padding:4px 10px;text-transform:uppercase;'
          + 'margin-right:12px;letter-spacing:.06em;min-height:44px;box-sizing:border-box;flex-shrink:0;';
        back.addEventListener('click', goHub);
        toolbar.insertBefore(back, toolbar.firstChild);
        /* La barre des outils dans le shell : un seul style pour tous les outils (défilement de la barre, bouton retour
           réduit à la flèche et tampon masqué sous 720 px, fondu sur le bord droit), que le tampon existe ou non */
        if (!doc.getElementById('mp-toolbar-style')) {{
          var tbs = doc.createElement('style');
          tbs.id = 'mp-toolbar-style';
          tbs.textContent =
              'html,body{{overscroll-behavior-y:none;}}'
            + '.toolbar{{overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-webkit-overflow-scrolling:touch;}}'
            + '.toolbar::-webkit-scrollbar{{display:none;}}'
            + '.toolbar.mp-fade-r::after{{content:"";position:sticky;right:0;flex:0 0 28px;width:28px;align-self:stretch;'
            + 'margin-left:calc(-28px - var(--mp-fade-gap,0px));pointer-events:none;opacity:1;z-index:2;background:inherit;'
            + '-webkit-mask-image:linear-gradient(270deg,#000,transparent);mask-image:linear-gradient(270deg,#000,transparent);}}'
            + '.toolbar .mp-step-btn{{flex:none;white-space:nowrap;display:none;color:var(--amber);border-color:var(--amber);background:transparent;}}'
            + '.toolbar .mp-step-btn:hover,.toolbar .mp-step-btn:focus-visible{{background:var(--olive);color:var(--amber);border-color:var(--amber);}}'
            + '.toolbar.tb-st7 .mp-step-btn{{display:inline-flex;}}'
            + '.toolbar::before{{order:-4;}}.toolbar .mp-back-injected{{order:-3;}}.toolbar .mp-wing-stamp{{order:-2;}}'
            + '.toolbar .mp-trame-anc{{display:block;position:relative;z-index:1;order:-1;flex:0 0 0;width:0;min-width:0;height:44px;align-self:center;margin:0 calc(-1 * var(--mp-fade-gap,8px)) 0 0;padding:0;border:0;overflow:visible;}}'
            + '.toolbar .mp-trame-role{{position:absolute;left:0;bottom:calc(12.5px - .5lh);margin:0;padding:0;border:0;background:none;box-sizing:content-box;text-align:left;line-height:1.1;text-decoration:none;}}'
            + '.toolbar button.mp-trame-role.tb-brand-sub{{cursor:pointer;color:var(--amber);}}'
            + '.toolbar button.mp-trame-role:focus-visible{{outline:2px solid var(--amber);outline-offset:1px;}}'
            + '.toolbar .tb-brand.mp-brand-step{{padding-bottom:14px;}}'
            + '.toolbar .tb-brand .mp-trame-gauge{{display:none;}}'
            + '@media not all and (pointer:coarse){{.toolbar:not(.tb-st7) .tb-brand.mp-brand-step .tb-brand-sub{{display:block;visibility:hidden;height:0;margin-top:-1px;overflow:hidden;}}'
            + '.toolbar:not(.tb-st7) .tb-brand.mp-brand-step .tb-brand-sub:not(.mp-trame-gauge){{width:0;min-width:0;white-space:nowrap;}}'
            + 'body[data-theme^="archives-"] .toolbar :is(.mp-brand-step .tb-brand-sub,.mp-trame-role.tb-brand-sub){{letter-spacing:.04em;}}}}'       /* la ligne d’étape, à 12 px, tient sous le nom sans toucher le « ▾ » */
            + 'body[data-theme^="cartes-"] .toolbar :is(.mp-trame-role,.mp-trame-gauge).tb-brand-sub{{text-transform:uppercase !important;}}'
            + 'body[data-theme^="cartes-"] .toolbar button.mp-trame-role.tb-brand-sub{{color:var(--c-or) !important;}}'
            + 'body[data-theme^="archives-"] .toolbar :is(.mp-trame-role,.mp-trame-gauge).tb-brand-sub{{text-transform:uppercase !important;}}'
            + 'body[data-theme^="archives-"] .toolbar button.mp-trame-role.tb-brand-sub{{color:var(--ar-encre) !important;}}'
            + '.toolbar.tb-st7 .mp-trame-anc{{display:none;}}'
            + '.toolbar.tb-st7 .tb-brand.mp-brand-step{{padding-bottom:0;}}'
            + '@media (pointer:coarse){{.toolbar .mp-trame-anc{{display:none;}}.toolbar .tb-brand.mp-brand-step{{padding-bottom:0;}}.toolbar .mp-step-btn{{display:inline-flex;}}}}'
            + '@media (max-width: 719.98px){{'
            + '.mp-wing-stamp{{display:none !important;}}'
            + '.toolbar .mp-back-injected{{box-sizing:border-box !important;width:44px !important;min-width:44px !important;'
            + 'height:44px !important;min-height:44px !important;padding:0 !important;font-size:13px !important;'
            + 'line-height:1 !important;overflow:hidden;white-space:nowrap;}}'
            + '}}';
          doc.head.appendChild(tbs);
        }}
        barSync[id] = mpBindToolbar(iframe, toolbar, back);
        /* Tampon escadrille — clone du .tb-brand natif de BG (BG exclu : il l'a déjà) */
        var sn = wingShortName();
        var acc = (getComputedStyle(document.documentElement).getPropertyValue('--a-' + id) || '').trim() || '#c0892a';
        if (id !== 'bg' && sn && !toolbar.querySelector('.mp-wing-stamp')) {{
          if (!doc.getElementById('mp-stamp-style')) {{
            var st = doc.createElement('style');
            st.id = 'mp-stamp-style';
            st.textContent =
              '.mp-wing-stamp{{display:inline-flex;align-items:center;gap:10px;'
            + 'margin-right:12px;padding-right:12px;border-right:1px solid #807454;'
            + "font-family:Oswald,'Arial Narrow',sans-serif;"
            + 'font-weight:500;letter-spacing:.06em;font-size:16px;color:var(--mp-text,#e6dcc4);'
            + 'white-space:nowrap;flex-shrink:0;}}'
            + '.mp-wing-stamp::before{{content:"";display:inline-block;width:8px;height:8px;'
            + 'border-radius:50%;background:' + acc + ';box-shadow:0 0 8px ' + acc + ';'
            + 'animation:mp-pulse 2s ease-in-out infinite;flex-shrink:0;}}'
            + '@keyframes mp-pulse{{0%,100%{{opacity:1;}}50%{{opacity:.4;}}}}';
            doc.head.appendChild(st);
          }}
          var stamp = doc.createElement('span');
          stamp.className = 'mp-wing-stamp';
          var lbl = doc.createElement('span');
          lbl.className = 'mp-wing-stamp-label';
          lbl.textContent = sn;
          stamp.appendChild(lbl);
          toolbar.insertBefore(stamp, back.nextSibling);
        }}
        /* Déplacer #btn-lang en fin de toolbar */
        var btnLang = doc.getElementById('btn-lang');
        if (btnLang) toolbar.appendChild(btnLang);
      }}
      try {{ mpFrameTheme(doc, document.body.getAttribute('data-theme') || 'cw-nato'); }} catch(e) {{}}
      if (activeModule === id && !suiteWinTop()) {{ try {{ iframe.contentWindow.focus(); }} catch(e) {{}} }}       /* l'outil ouvert reçoit le clavier : Ctrl+S lui parvient sans clic ; un outil caché ne le prend pas, et une fenêtre de la suite le garde */
    }});

    if (hidden) iframe.style.display = 'none';
    document.getElementById('module-view').appendChild(iframe);
    iframes[id] = iframe;
    /* Le cadre est rangé tout de suite ; l'outil se décode, et srcdoc n'est posé qu'à la résolution (un cadre retiré entre-temps n'est pas rempli) */
    Promise.all([decodeModule(MODULE_HTML[id]), kbCleanWait()]).then(function(r) {{       /* le ménage du kneeboard d'abord (2 s au plus) */
      var html = r[0];
      if (iframes[id] !== iframe) return;
      iframe.mpState = 'loading';
      iframe.srcdoc = html;
    }}).catch(function(e) {{
      if (iframes[id] !== iframe) {{ iframe.remove(); return; }}         /* un cadre périmé (retiré entre-temps) : rien à dire, le cadre neuf a son propre sort */
      console.warn('[M·P] Module ' + id + ' : ' + e);
      delete iframes[id];                    /* le cadre vide n'est pas gardé : un autre essai repart de zéro */
      iframe.remove();
      if (activeModule === id) showLoadError();
    }});
  }}

  function openModule(id) {{
    if (!MODULE_HTML[id]) {{
      console.warn('[M·P] Module ' + id + ' : base64 vide');
      return;
    }}
    adoptStoredLang();
    if (!activeModule) NAV.wallY = window.pageYOffset || document.documentElement.scrollTop || 0;     /* le mur rend ce défilement au retour */
    document.getElementById('landing').style.display = 'none';
    var mv = document.getElementById('module-view');
    mv.style.display = 'block';

    Object.keys(iframes).forEach(function(iid) {{ iframes[iid].style.display = 'none'; }});

    if (!iframes[id]) {{
      var loading = document.getElementById('module-loading');
      clearLoadError(loading);
      loading.classList.remove('hidden');
      loading.textContent = t('loading') + '…';

      mpMakeFrame(id, false);
    }} else if (iframes[id].mpState !== 'ready') {{
      /* Le même outil, rouvert pendant son décodage ou son chargement : un seul cadre, un seul décodage ; « Chargement… » reste à l'écran jusqu'au « load » */
      iframes[id].style.display = 'block';
      var pend = document.getElementById('module-loading');
      clearLoadError(pend);
      pend.textContent = t('loading') + '…';
      pend.classList.remove('hidden');
    }} else {{
      iframes[id].style.display = 'block';
      /* La langue suit comme le thème : un module déjà chargé qui n'est pas dans la langue de la suite passe à celle-ci, sans se recharger, par sa propre fonction de langue (celle de son drapeau) */
      try {{
        var mw = iframes[id].contentWindow;
        if (mw && typeof mw.setLang === 'function' && mw.document.documentElement.lang !== CURRENT_LANG) mw.setLang(CURRENT_LANG);
      }} catch(e) {{ console.warn('[M·P] langue du module ' + id + ' : ' + e); }}
      /* Un outil qui expose mpOnShow (le Route Planner : mode de toucher remis en Lire) est prévenu qu'on le réaffiche */
      try {{
        var mws = iframes[id].contentWindow;
        if (mws && typeof mws.mpOnShow === 'function') mws.mpOnShow();
      }} catch(e) {{ console.warn('[M·P] réaffichage du module ' + id + ' : ' + e); }}
      if (barSync[id]) barSync[id]();
      document.getElementById('module-loading').classList.add('hidden');
      try {{ mpFrameTheme(iframes[id].contentDocument, document.body.getAttribute('data-theme') || 'cw-nato'); }} catch(e) {{}}
      try {{ iframes[id].contentWindow.focus(); }} catch(e) {{}}
    }}

    activeModule = id;
    viewSeq++;
    toastPlace();
    navSync();                                                          /* une entrée à l'ouverture depuis le mur ; d'un outil à un autre, l'entrée est remplacée */
  }}

  /* Le toast du shell au-dessus de la barre basse de l'outil ouvert : il lit --mp-toast-bottom sur le document de l'outil (même origine ; l'outil la pose quand il a une barre basse visible),
     à l'affichage du toast et quand elle change (l'observateur de l'iframe ; un outil qui se recharge est ré-observé à son « load »). Sans valeur, ou à l'accueil, le toast reste à 20 px du bas. */
  function toastPlace() {{
    var root = document.documentElement, v = '';
    try {{
      var f = activeModule && iframes[activeModule], d = f && f.contentDocument;
      if (d && d.documentElement) v = d.documentElement.style.getPropertyValue('--mp-toast-bottom').trim();
    }} catch(e) {{}}
    if (!v) {{ root.style.removeProperty('--mp-toast-bottom'); return; }}
    if (root.style.getPropertyValue('--mp-toast-bottom') !== v) root.style.setProperty('--mp-toast-bottom', v);
  }}
  function toastWatch(iframe) {{
    try {{ new MutationObserver(toastPlace).observe(iframe.contentDocument.documentElement, {{ attributes: true, attributeFilter: ['style'] }}); }}
    catch(e) {{ console.warn('[M·P] toast : ' + e); }}
    toastPlace();
  }}

  /* Point d'entrée pour les modules (le Route Planner ouvre le Datacard Generator) */
  window.MP_OPEN_MODULE = openModule;

  /* Pont de la carte du Route Planner vers le Briefing Generator : le dernier payload reçu reste en mémoire du shell
     (ni postMessage, ni stockage) jusqu'à ce que le BG le prenne — à son démarrage (MP_TAKE_MAP) ou, s'il est déjà
     ouvert, tout de suite (MP_RECEIVE_MAP) */
  var pendingMap = null;
  window.MP_SEND_MAP = function(payload) {{
    pendingMap = payload;
    openModule('bg');
    var f = iframes['bg'];
    try {{
      if (f && f.contentWindow && typeof f.contentWindow.MP_RECEIVE_MAP === 'function') {{
        var p = pendingMap;
        pendingMap = null;
        f.contentWindow.MP_RECEIVE_MAP(p);
      }}
    }} catch(e) {{ console.warn('[M·P] MP_RECEIVE_MAP : ' + e); }}
  }};
  window.MP_TAKE_MAP = function() {{
    var p = pendingMap;
    pendingMap = null;
    return p || null;
  }};

  /* Le clavier de l'écran : sur les navigateurs qui ignorent interactive-widget (iOS), seul le visualViewport de cette page rétrécit ;
     le module (cadre fixe) reçoit alors la hauteur et le haut de la zone visible, et revient à inset: 0 quand le clavier se ferme */
  function fitModuleView() {{
    var mv = document.getElementById('module-view'), vv = window.visualViewport;
    if (!mv) return;
    if (vv && vv.height > 0 && vv.height < window.innerHeight - 1 && Math.abs(vv.scale - 1) < 0.01) {{       /* le clavier ne change pas l'échelle : un zoom à deux doigts, si */
      mv.style.top = vv.offsetTop + 'px';
      mv.style.bottom = 'auto';
      mv.style.height = vv.height + 'px';
    }} else {{
      mv.style.top = '';
      mv.style.bottom = '';
      mv.style.height = '';
    }}
  }}
  if (window.visualViewport) {{
    window.visualViewport.addEventListener('resize', fitModuleView);
    window.visualViewport.addEventListener('scroll', fitModuleView);
  }}

  function goHub() {{
    Object.keys(iframes).forEach(function(iid) {{ iframes[iid].style.display = 'none'; }});
    document.getElementById('module-view').style.display = 'none';
    var ldg = document.getElementById('module-loading');                /* ni « Chargement… » ni le message d'un navigateur trop ancien ne restent sur l'accueil */
    ldg.classList.add('hidden');
    if (ldg.hasAttribute('data-err')) {{ clearLoadError(ldg); ldg.textContent = t('loading') + '…'; }}
    var landing = document.getElementById('landing');
    landing.style.display = '';
    activeModule = null;
    viewSeq++;
    try {{ window.scrollTo(0, NAV.wallY); }} catch(e) {{}}               /* le mur retrouve le défilement qu'il avait à l'ouverture de l'outil */
    toastPlace();
    /* Le clavier quitte l'outil qu'on vient de fermer (le clic sur Retour l'y avait laissé) : Ctrl+S au hub est à l'accueil (Sauvegarder), pas à l'outil masqué */
    try {{
      if (document.activeElement && document.activeElement.tagName === 'IFRAME') document.activeElement.blur();
      if (!landing.hasAttribute('tabindex')) landing.setAttribute('tabindex', '-1');
      landing.focus({{ preventScroll: true }});
      window.focus();
    }} catch(e) {{}}
    /* Resync thème + langue si changé dans le module */
    try {{
      var storedTheme = localStorage.getItem(KEY_THEME);
      if (storedTheme && THEMES[storedTheme]) setTheme(storedTheme);
      var storedLang = localStorage.getItem(KEY_LANG);
      if (storedLang && storedLang !== CURRENT_LANG) setLang(storedLang);
    }} catch(e) {{}}
    trameRefresh(); mizSync();                                          /* le travail a pu changer dans l'outil quitté : les étapes faites et la mission ouverte sont relues */
    navSync();                                                          /* « ◄ » consomme l'entrée de l'outil (et celle du niveau 2 s'il y en avait une) */
  }}

{NAV_JS}
{KB_JS}
{MESSAGES_JS}
{CREDITS_JS}
{WORK_PART_JS}
{TYPES_JS}
{SUITE_JS}
/* ============= LISTES DE LA BARRE — thème de l'interface (lot mp-ui-listes) =============
   Le <select> reste dans la page (id, options, écouteurs) : il garde la valeur, mais il est masqué.
   Un <button> de mêmes classes prend sa place et porte le libellé de l'option choisie ; la liste ouverte
   est un <ul role="listbox"> posé en fin de <body> (la barre défile et couperait ce qui déborde).
   Le libellé suit toujours le <select> : mutations du DOM (options reconstruites, traduites, désactivées,
   title) et affectations par le code (value, selectedIndex) interceptées sur l'instance. */
const TBM = {{ cur: null, bound: false, swallow: false }};

function initToolbarMenus(specs) {{
  specs.forEach(sp => tbmAttach(document.getElementById(sp[0]), sp[1]));
  if (TBM.bound) return;
  TBM.bound = true;
  document.addEventListener('pointerdown', tbmOutside, true);
  window.addEventListener('click', tbmSwallowClick, true);
  window.addEventListener('resize', () => tbmClose(false));
  window.addEventListener('blur', () => tbmClose(false));
  window.addEventListener('scroll', tbmScrolled, true);
}}

function tbmAttach(sel, labelFn) {{
  if (!sel || !sel.parentNode || sel.hasAttribute('data-tbm-src')) return;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = sel.className + ' tbm-trigger';
  btn.setAttribute('aria-haspopup', 'listbox');
  btn.setAttribute('aria-expanded', 'false');
  btn.setAttribute('aria-controls', 'tbm-list-' + sel.id);
  const lbl = document.createElement('span');
  lbl.className = 'tbm-lbl';
  btn.appendChild(lbl);
  const m = {{ sel: sel, btn: btn, lbl: lbl, labelFn: labelFn, panel: null, active: -1, type: '', typeTimer: 0, x0: 0, y0: 0 }};
  sel.parentNode.insertBefore(btn, sel);
  sel.setAttribute('data-tbm-src', '');
  ['value', 'selectedIndex'].forEach(k => {{
    const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, k);
    if (!d || !d.set) return;
    Object.defineProperty(sel, k, {{
      configurable: true, enumerable: true,
      get() {{ return d.get.call(this); }},
      set(v) {{ d.set.call(this, v); tbmSync(m); }}
    }});
  }});
  new MutationObserver(() => tbmSync(m)).observe(sel, {{
    childList: true, subtree: true, characterData: true, attributes: true,
    attributeFilter: ['title', 'aria-label', 'disabled', 'label', 'selected', 'value']
  }});
  sel.addEventListener('change', () => tbmSync(m));
  ['focus', 'mouseover'].forEach(ev => btn.addEventListener(ev, () => tbmSync(m)));   /* filet : option.selected posé par le code */
  btn.addEventListener('click', () => {{ if (m.panel) tbmClose(true); else tbmOpen(m); }});
  btn.addEventListener('keydown', e => {{
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {{
      e.preventDefault();
      if (!m.panel) tbmOpen(m);
    }}
  }});
  tbmSync(m);
}}

/* Le libellé affiché = l'option choisie ; la largeur = l'option la plus large (comme le <select>) */
function tbmSync(m) {{
  const sel = m.sel, o = sel.options, i = sel.selectedIndex;
  const txt = i >= 0 && o[i] ? o[i].label : '';
  if (m.lbl.textContent !== txt) m.lbl.textContent = txt;
  const all = [];
  for (let k = 0; k < o.length; k++) all.push(o[k].label);
  const w = all.join(String.fromCharCode(10));
  if (m.lbl.getAttribute('data-w') !== w) m.lbl.setAttribute('data-w', w);
  let name = '';
  try {{ name = m.labelFn(); }} catch (e) {{ name = ''; }}
  m.btn.setAttribute('aria-label', name);
  if (sel.hasAttribute('title')) m.btn.title = sel.title; else m.btn.removeAttribute('title');
  m.btn.disabled = sel.disabled;
}}

function tbmOpen(m) {{
  if (TBM.cur) tbmClose(false);
  if (m.sel.disabled) return;
  tbmSync(m);
  const sel = m.sel, opts = sel.options, name = m.labelFn();
  const ul = document.createElement('ul');
  ul.className = 'tbm-panel';
  ul.id = 'tbm-list-' + sel.id;
  ul.setAttribute('role', 'listbox');
  ul.setAttribute('aria-label', name);
  ul.tabIndex = -1;
  const head = document.createElement('li');
  head.className = 'tbm-head';
  head.setAttribute('role', 'presentation');
  head.textContent = name;
  ul.appendChild(head);
  for (let k = 0; k < opts.length; k++) {{
    const o = opts[k], li = document.createElement('li');
    li.className = 'tbm-opt';
    li.id = 'tbm-' + sel.id + '-' + k;
    li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', k === sel.selectedIndex ? 'true' : 'false');
    li.setAttribute('data-i', String(k));
    const mark = document.createElement('span');
    mark.className = 'tbm-mark';
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    let label = o.label, note = '';
    if (o.disabled) {{
      li.setAttribute('aria-disabled', 'true');
      const j = label.indexOf(' — ');
      if (j >= 0) {{ note = label.slice(j + 3); label = label.slice(0, j); }}
    }}
    txt.textContent = label;
    li.appendChild(mark);
    li.appendChild(txt);
    if (note) {{
      const n = document.createElement('span');
      n.className = 'tbm-note';
      n.textContent = note;
      li.appendChild(n);
    }}
    ul.appendChild(li);
  }}
  ul.addEventListener('keydown', e => tbmKey(m, e));
  ul.addEventListener('click', e => {{
    const li = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!li || li.getAttribute('aria-disabled') === 'true') return;
    tbmChoose(m, Number(li.getAttribute('data-i')));
  }});
  ul.addEventListener('mousemove', e => {{
    const li = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!li || li.getAttribute('aria-disabled') === 'true') return;
    const k = Number(li.getAttribute('data-i'));
    if (k !== m.active) tbmSetActive(m, k, false);
  }});
  document.body.appendChild(ul);
  m.panel = ul;
  TBM.cur = m;
  m.btn.classList.add('tbm-trigger-open');
  m.btn.setAttribute('aria-expanded', 'true');
  tbmPlace(m);
  let k0 = sel.selectedIndex;
  if (k0 < 0 || (opts[k0] && opts[k0].disabled)) k0 = tbmFirst(m, 1);
  tbmSetActive(m, k0, 'center');
  ul.focus({{ preventScroll: true }});
}}

/* Sous le bouton (4 px), bord gauche aligné, au moins aussi large, à 8 px au moins des bords de la fenêtre */
function tbmPlace(m) {{
  const r = m.btn.getBoundingClientRect(), p = m.panel;
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const top = r.bottom + 4;
  m.x0 = r.left; m.y0 = r.top;
  p.style.minWidth = Math.max(180, r.width) + 'px';
  p.style.top = top + 'px';
  p.style.left = r.left + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.62 * vh, 440, vh - top - 12)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < 8) left = 8;
  p.style.left = left + 'px';
}}

function tbmFirst(m, d) {{
  const o = m.sel.options;
  let k = d > 0 ? 0 : o.length - 1;
  for (; k >= 0 && k < o.length; k += d) if (!o[k].disabled) return k;
  return -1;
}}

function tbmSetActive(m, k, reveal) {{
  const p = m.panel;
  if (!p) return;
  const prev = p.querySelector('.tbm-opt.active');
  if (prev) prev.classList.remove('active');
  m.active = k;
  const li = k >= 0 ? p.querySelector('.tbm-opt[data-i="' + k + '"]') : null;
  if (!li) {{ p.removeAttribute('aria-activedescendant'); return; }}
  li.classList.add('active');
  p.setAttribute('aria-activedescendant', li.id);
  if (!reveal) return;
  const t = li.offsetTop, h = li.offsetHeight;
  if (k === tbmFirst(m, 1)) p.scrollTop = 0;
  else if (t < p.scrollTop) p.scrollTop = t;
  else if (t + h > p.scrollTop + p.clientHeight) p.scrollTop = reveal === 'center' ? Math.max(0, t - (p.clientHeight - h) / 2) : t + h - p.clientHeight;
}}

function tbmStep(m, d) {{
  const o = m.sel.options;
  for (let k = m.active + d; k >= 0 && k < o.length; k += d) {{
    if (!o[k].disabled) {{ tbmSetActive(m, k, true); return; }}
  }}
}}

/* Saisie de lettres : première option qui commence par elles, remise à zéro après 0,7 s */
function tbmType(m, ch) {{
  clearTimeout(m.typeTimer);
  m.type += ch.toLowerCase();
  m.typeTimer = setTimeout(() => {{ m.type = ''; }}, 700);
  const o = m.sel.options;
  for (let k = 0; k < o.length; k++) {{
    if (!o[k].disabled && o[k].label.toLowerCase().indexOf(m.type) === 0) {{ tbmSetActive(m, k, true); return; }}
  }}
}}

function tbmKey(m, e) {{
  const k = e.key;
  if (k === 'ArrowDown' || k === 'ArrowUp') {{ e.preventDefault(); tbmStep(m, k === 'ArrowDown' ? 1 : -1); }}
  else if (k === 'Home') {{ e.preventDefault(); tbmSetActive(m, tbmFirst(m, 1), true); }}
  else if (k === 'End') {{ e.preventDefault(); tbmSetActive(m, tbmFirst(m, -1), true); }}
  else if (k === 'Enter' || k === ' ') {{ e.preventDefault(); if (m.active >= 0) tbmChoose(m, m.active); }}
  else if (k === 'Escape') {{ e.preventDefault(); e.stopPropagation(); tbmClose(true); }}
  else if (k === 'Tab') {{ tbmClose(true); }}   /* sans preventDefault : le focus part du bouton vers le contrôle suivant */
  else if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {{ e.preventDefault(); tbmType(m, k); }}
}}

/* Choisir : si la valeur change, le <select> la prend et reçoit un évènement change (qui bouillonne) */
function tbmChoose(m, k) {{
  const sel = m.sel, o = sel.options[k];
  if (!o || o.disabled) return;
  const changed = k !== sel.selectedIndex;
  tbmClose(true);
  if (!changed) return;
  sel.selectedIndex = k;
  sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
}}

function tbmClose(refocus) {{
  const m = TBM.cur;
  if (!m) return;
  TBM.cur = null;
  clearTimeout(m.typeTimer);
  m.type = '';
  if (m.panel) m.panel.remove();
  m.panel = null;
  m.active = -1;
  m.btn.classList.remove('tbm-trigger-open');
  m.btn.setAttribute('aria-expanded', 'false');
  if (refocus) {{
    const gone = m.btn.closest('[data-mp-off]');       /* le déclencheur d'origine est masqué (parti sous « ⋯ ») : le focus revient à « ⋯ », comme dans les outils */
    const f = gone && typeof UIMORE !== 'undefined' && UIMORE.btn && !UIMORE.btn.hasAttribute('data-mp-off') ? UIMORE.btn : m.btn;
    f.focus({{ preventScroll: true }});
  }}
}}

/* Exemple ▾ de la barre du haut : le même panneau que les listes (tbm-panel), deux lignes, une par groupe ; il prend la place de TBM.cur (Échap, clic ailleurs, défilement, redimensionnement le ferment comme les listes) */
function exampleMenuOpen(btn) {{
  if (TBM.cur) tbmClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel mp-ex-panel';
  ul.id = 'ex-panel';
  ul.setAttribute('role', 'menu');
  ul.setAttribute('aria-label', t('ex.load'));
  ul.tabIndex = -1;
  const head = document.createElement('div');       /* un titre, pas une ligne : ni rôle de ligne, ni focus, ni flèche */
  head.className = 'mp-ex-title';
  head.setAttribute('role', 'presentation');
  head.textContent = t('ex.load');
  ul.appendChild(head);
  ['mc', 'fl'].forEach(function(g) {{
    const row = document.createElement('div');
    row.className = 'tbm-opt';
    row.setAttribute('role', 'menuitem');
    row.tabIndex = -1;
    row.setAttribute('data-g', g);
    row.textContent = t('ex.' + g);
    ul.appendChild(row);
  }});
  const m = {{ btn: btn, panel: ul, x0: 0, y0: 0, active: -1 }};
  ul.addEventListener('click', function(e) {{
    const row = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!row) return;
    tbmClose(false);
    btn.focus({{ preventScroll: true }});
    if (window.MP_WORK_EXAMPLE) window.MP_WORK_EXAMPLE(row.getAttribute('data-g'));
  }});
  ul.addEventListener('keydown', function(e) {{
    const rows = Array.prototype.slice.call(ul.querySelectorAll('.tbm-opt'));
    const cur = rows.indexOf(document.activeElement);
    const go = function(k) {{ if (rows[k]) rows[k].focus({{ preventScroll: true }}); }};
    const k = e.key;
    if (k === 'ArrowDown' || k === 'ArrowRight') {{ e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }}
    else if (k === 'ArrowUp' || k === 'ArrowLeft') {{ e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }}
    else if (k === 'Home') {{ e.preventDefault(); go(0); }}
    else if (k === 'End') {{ e.preventDefault(); go(rows.length - 1); }}
    else if ((k === 'Enter' || k === ' ') && cur >= 0) {{ e.preventDefault(); rows[cur].click(); }}
    else if (k === 'Escape') {{ e.preventDefault(); e.stopPropagation(); tbmClose(true); }}
    else if (k === 'Tab') tbmClose(true);
  }});
  document.body.appendChild(ul);
  TBM.cur = m;
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', 'ex-panel');
  tbmPlace(m);
  ul.focus({{ preventScroll: true }});
}}

/* Check-list de la barre du haut : la même liste que celle de la marque d'un outil (rôles, étapes, états), sans « ◄ Mission Plan » ni Documentation ; un clic sur une ligne ouvre l'outil. Les lignes sont les mêmes que celles
   de uiSwFill (ui_block.py : .tb-sw-n, .tb-sw-st) ; le panneau est celui des listes (tbm-panel), il prend la place de TBM.cur comme Exemple ▾ et se refait quand un état change (mpListsRefresh). */
function clFill(ul) {{
  while (ul.firstChild) ul.removeChild(ul.firstChild);
  clRoles().forEach(function(r) {{
    const h = document.createElement('li');
    h.className = 'tbm-head tbm-group'; h.setAttribute('role', 'presentation');
    const gt = document.createElement('span'); gt.className = 'tb-sw-gt'; gt.textContent = r.name; h.appendChild(gt);
    const gc = document.createElement('span'); gc.className = 'tb-sw-count'; gc.textContent = r.count; h.appendChild(gc);
    ul.appendChild(h);
    r.rows.forEach(function(row) {{
      const li = document.createElement('li');
      li.className = 'tbm-opt'; li.setAttribute('role', 'menuitem'); li.tabIndex = -1; li.setAttribute('data-mid', row.mid); li.setAttribute('data-key', row.key); li.setAttribute('aria-label', row.aria); li.title = row.tip;
      const ic = document.createElement('span'); ic.className = 'tb-more-ic';
      const sq = document.createElement('span'); sq.className = 'tb-sw-sq'; sq.style.background = row.color; ic.appendChild(sq); li.appendChild(ic);
      const nn = document.createElement('span'); nn.className = 'tb-sw-n'; nn.textContent = String(row.n); li.appendChild(nn);
      const tx = document.createElement('span'); tx.className = 'tbm-txt'; tx.textContent = row.text; li.appendChild(tx);
      const st = document.createElement('span'); st.className = 'tb-sw-st tb-sw-' + row.etat;
      const ico = document.createElement('span'); ico.className = 'tb-sw-ico'; ico.setAttribute('aria-hidden', 'true'); ico.textContent = TRAME_ICO[row.etat]; st.appendChild(ico);
      st.appendChild(document.createTextNode(row.st)); li.appendChild(st);
      ul.appendChild(li);
    }});
  }});
}}
function clMenuRefill() {{
  const m = TBM.cur, ul = m && m.panel && m.panel.id === 'cl-panel' ? m.panel.firstChild : null;
  if (!ul) return;
  const kept = document.activeElement && document.activeElement.getAttribute ? document.activeElement.getAttribute('data-key') : null;       /* la ligne au focus : rôle:numéro d'étape (deux lignes peuvent ouvrir le même outil) */
  ul.setAttribute('aria-label', t('cl.name'));
  clFill(ul);
  m.panel.style.maxWidth = Math.min(380, document.documentElement.clientWidth - 16) + 'px';
  tbmPlace(m);
  if (kept) {{ const again = ul.querySelector('[data-key="' + kept + '"]'); if (again) again.focus({{ preventScroll: true }}); }}
}}
function checklistMenuOpen(btn) {{
  if (TBM.cur) tbmClose(false);
  const panel = document.createElement('div');
  panel.className = 'tbm-panel tb-sw-panel mp-cl-panel';
  panel.id = 'cl-panel';
  panel.tabIndex = -1;
  const ul = document.createElement('ul'); ul.className = 'tbm-list'; ul.setAttribute('role', 'menu'); ul.setAttribute('aria-label', t('cl.name')); panel.appendChild(ul);
  clFill(ul);
  const m = {{ btn: btn, panel: panel, x0: 0, y0: 0, active: -1 }};
  panel.addEventListener('click', function(e) {{
    const row = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!row) return;
    const mid = row.getAttribute('data-mid'), hand = row.getAttribute('data-key') === 'fl:4';
    tbmClose(false);
    if (hand) mpRemettre(); else openModule(mid);
  }});
  panel.addEventListener('keydown', function(e) {{
    const rows = Array.prototype.slice.call(panel.querySelectorAll('.tbm-opt'));
    const cur = rows.indexOf(document.activeElement);
    const go = function(k) {{ if (rows[k]) rows[k].focus({{ preventScroll: true }}); }};
    const k = e.key;
    if (k === 'ArrowDown') {{ e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }}
    else if (k === 'ArrowUp') {{ e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }}
    else if (k === 'Home') {{ e.preventDefault(); go(0); }}
    else if (k === 'End') {{ e.preventDefault(); go(rows.length - 1); }}
    else if ((k === 'Enter' || k === ' ') && cur >= 0) {{ e.preventDefault(); rows[cur].click(); }}
    else if (k === 'Escape') {{ e.preventDefault(); e.stopPropagation(); tbmClose(true); }}
    else if (k === 'Tab') tbmClose(true);
  }});
  document.body.appendChild(panel);
  TBM.cur = m;
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', 'cl-panel');
  tbmPlace(m);
  panel.style.maxWidth = Math.min(380, document.documentElement.clientWidth - 16) + 'px';
  tbmPlace(m);
  panel.focus({{ preventScroll: true }});
}}

/* Un toucher ou un clic hors de la liste et du bouton la ferme, sans agir ailleurs (le clic qui suit est avalé) ;
   le bouton d'une autre liste ferme celle-ci et s'ouvre ensuite par son propre clic. */
function tbmOutside(e) {{
  const m = TBM.cur;
  if (!m) return;
  const t = e.target;
  if (m.panel.contains(t) || m.btn.contains(t)) return;
  const other = t && t.closest ? t.closest('.tbm-trigger, .mp-railbtn, .tb-more-btn') : null;
  tbmClose(false);
  if (other) return;
  tbmSwallowNext();
}}

/* Le clic qui suit le toucher en cours est avalé (celui qui a fermé une liste ou le menu « ⋯ » n'agit pas sur ce qu'il touche) ; appelée aussi par le menu « ⋯ » (uiBarMoreOutside) */
function tbmSwallowNext() {{
  TBM.swallow = true;
  const rel = () => {{ document.removeEventListener('pointerup', rel, true); document.removeEventListener('pointercancel', rel, true); setTimeout(() => {{ TBM.swallow = false; }}, 350); }};
  document.addEventListener('pointerup', rel, true);
  document.addEventListener('pointercancel', rel, true);
}}

function tbmSwallowClick(e) {{
  if (!TBM.swallow) return;
  TBM.swallow = false;
  e.stopPropagation();
  e.preventDefault();
}}

/* Le défilement de la barre (ou de la page) déplace le bouton : la liste se ferme */
function tbmScrolled(e) {{
  const m = TBM.cur;
  if (!m || !m.panel) return;
  if (e.target === m.panel || (e.target.nodeType && m.panel.contains(e.target))) return;
  const r = m.btn.getBoundingClientRect();
  if (Math.abs(r.left - m.x0) > 0.5 || Math.abs(r.top - m.y0) > 0.5) tbmClose(false);
}}

{BAR_JS}
  /* La barre de l'accueil tient sur UNE ligne aux largeurs d'avant « Check-list » (≈1190 px en français, ≈1100 en anglais). Règle propre au bouton, hors de la séquence commune :
     la place manque, 1 « Check-list » ne garde que son icône et son « ▾ » (le nom reste dans l'infobulle et le nom accessible), 2 puis « Field Manual » ne garde que son icône, 3 puis « Exemple » (lot « shell-tout-effacer » : le bouton « Tout effacer » prend 52 px), 4 puis « Ouvrir… » : chacun ne garde que son icône, son nom reste dans l'infobulle et le nom accessible.
     Si même cela ne tient pas, la barre revient à son état plein et passe à la ligne comme avant ; la séquence commune (tb-st1 à tb-st9, « ⋯ ») ne change pas.
     Les classes ne bougent que si la clé de la mesure a changé : aucune bascule en régime établi. */
  var RAILFIT = {{ nl: '', force: true, busy: false, raf: 0 }};
  function railFit() {{
    RAILFIT.raf = 0;
    var rail = document.querySelector('#landing .rail'), ctrl = rail ? rail.querySelector('.ctrl') : null;
    var cl = document.getElementById('btn-checklist'), fm = document.getElementById('btn-fm'), plate = rail ? rail.querySelector('.plate') : null, ex = document.getElementById('btn-example'), wo = document.getElementById('btn-work-open');
    if (!rail || !ctrl || !cl || !fm || !ex || !wo || !plate || RAILFIT.busy) return;
    var lbl = function(e) {{ return e ? (e.textContent || '').length : 0; }};
    var nl = [document.body.getAttribute('data-theme'), CURRENT_LANG, lbl(cl), lbl(fm), lbl(document.getElementById('btn-miz-label')), lbl(document.getElementById('btn-work-open')), lbl(document.getElementById('btn-example')), /\btb-st\d\b/.test(ctrl.className) ? 1 : 0].join('|');
    if (!RAILFIT.force && nl === RAILFIT.nl) return;       /* la clé d'abord : rien de mesuré (aucune mise en page forcée) tant qu'elle n'a pas changé */
    RAILFIT.nl = nl; RAILFIT.force = false;
    RAILFIT.busy = true;
    try {{
      var set = function(k) {{ cl.classList.toggle('mp-ico', k >= 1); fm.classList.toggle('mp-ico', k >= 2); ex.classList.toggle('mp-ico', k >= 3); wo.classList.toggle('mp-ico', k >= 4); }};
      var narrow = !!(window.matchMedia && window.matchMedia('(max-width: 719.98px)').matches);
      if (narrow || /\btb-st\d\b/.test(ctrl.className) || !rail.clientWidth) {{ set(0); return; }}
      var rs = getComputedStyle(rail), avail = rail.clientWidth - (parseFloat(rs.paddingLeft) || 0) - (parseFloat(rs.paddingRight) || 0) - plate.offsetWidth - 2 * (parseFloat(rs.columnGap) || 14);
      var cg = parseFloat(getComputedStyle(ctrl).columnGap) || 8;
      var need = function() {{
        var sum = 0, n = 0;
        Array.prototype.forEach.call(ctrl.children, function(e) {{
          if (e.hasAttribute('data-mp-off')) return;
          var cs = getComputedStyle(e);
          if (cs.display === 'none') return;
          sum += e.offsetWidth + (parseFloat(cs.marginLeft) || 0) + (parseFloat(cs.marginRight) || 0); n++;
        }});
        return sum + cg * Math.max(0, n - 1);
      }};
      var pick = 0, ok = false;
      for (var k = 0; k <= 4; k++) {{ set(k); if (need() <= avail) {{ pick = k; ok = true; break; }} }}
      set(ok ? pick : 0);
    }} finally {{ RAILFIT.busy = false; }}
  }}
  /* l'écriture des classes passe par une image d'animation (jamais dans le rappel du ResizeObserver) ; force : une largeur, une police, un thème ou une langue qui change */
  function railFitLater(force) {{
    if (force) RAILFIT.force = true;
    if (!RAILFIT.raf) RAILFIT.raf = window.requestAnimationFrame(railFit);
  }}
  function railFitInit() {{
    var rail = document.querySelector('#landing .rail'), ctrl = rail ? rail.querySelector('.ctrl') : null;
    if (!rail || !ctrl) return;
    if (window.ResizeObserver) new ResizeObserver(function() {{ railFitLater(true); }}).observe(rail);
    window.addEventListener('resize', function() {{ railFitLater(true); }});
    if (window.MutationObserver) {{
      new MutationObserver(function() {{ railFitLater(false); }}).observe(ctrl, {{ childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['class', 'data-mp-off'] }});
      new MutationObserver(function() {{ railFitLater(true); }}).observe(document.body, {{ attributes: true, attributeFilter: ['data-theme'] }});
      new MutationObserver(function() {{ railFitLater(true); }}).observe(document.documentElement, {{ attributes: true, attributeFilter: ['lang'] }});
    }}
    try {{ if (document.fonts) {{ document.fonts.ready.then(function() {{ railFitLater(true); }}); document.fonts.addEventListener('loadingdone', function() {{ railFitLater(true); }}); }} }} catch (e) {{ /* sans polices : les mesures suivent */ }}
    railFit();
  }}
  /* « Charger un exemple » de l'accueil : là tant que suiteHasWork ne trouve pas de travail (la largeur est à la feuille) ; à son départ, son menu se ferme et le focus qu'il avait va au bouton de la barre */
  function homeExSync() {{
    var hb = document.getElementById('btn-example-home'), hide = suiteHasWork(suiteRead());
    if (hb.hidden === hide) return;
    var menu = hide && TBM.cur && TBM.cur.btn === hb, had = hide && (menu || document.activeElement === hb);
    if (menu) tbmClose(false);
    hb.hidden = hide;
    if (had) document.getElementById('btn-example').focus({{ preventScroll: true }});
  }}
  /* ── Init ───────────────────────────────────────────────────── */
  function init() {{
    /* La mission d'HQ ne vit que tant que son .miz est ouvert : à son démarrage le shell efface la clé, avant toute lecture et avant qu'un module s'ouvre */
    try {{ localStorage.removeItem('mission_snapshot_v1'); }} catch(e) {{}}
    suiteMigrateBriefing();                              /* le briefing sous son nom neutre, avant qu'un outil s'ouvre */
    suiteMigratePresets();                               /* les presets d'emport d'un état d'avant passent à leur bibliothèque, avant qu'un outil s'ouvre */
    SUITE.kbClean = suiteKbClean();                      /* le ménage des images du kneeboard qu'aucune ligne ne cite, avant qu'un outil s'ouvre */
    initLang();
    /* Thème : lire localStorage */
    try {{
      var storedTheme = localStorage.getItem(KEY_THEME);
      if (storedTheme && THEMES[storedTheme]) {{
        document.body.setAttribute('data-theme', storedTheme);
        document.getElementById('theme-sel').value = storedTheme;
      }}
    }} catch(e) {{}}
    /* Appliquer thème courant (stamp, foot-info) */
    var cur = document.body.getAttribute('data-theme') || 'cw-nato';
    setTheme(cur);
    applyI18n();
    updateFlagBtn();
    suiteBind();                                         /* la fenêtre du nom du fichier de travail */
    suiteSaveInit();                                     /* l'indicateur de sauvegarde (le point, le tampon, les outils) */
    suiteRrInit();                                       /* la Ready Room (détection) et le partage ouvert par son lien : le paramètre sort de l'adresse avant navInit() */
    initToolbarMenus([['theme-sel', function() {{ return t('theme.sel'); }}]]);   /* la liste du thème au thème de la landing */

    /* Clics cartes : les six cartes des deux cadres (le Field Manual n'a pas de carte : sa touche est dans la barre) */
    ['hq', 'bg', 'rs', 'rp', 'dg', 'fc'].forEach(function(id) {{
      var card = document.getElementById('card-' + id);
      card.addEventListener('click', function(e) {{ if (e.target.closest && e.target.closest('.tr-etat, .hq-wing')) return; openModule(id); }});       /* le bouton d'état coche l'étape, « Wing » ouvre sa fenêtre : la fiche n'ouvre pas l'outil pour eux */
      card.addEventListener('keydown', function(e) {{
        if (e.target !== card) return;                                  /* Entrée sur le bouton d'état est celle du bouton, pas celle de la fiche */
        if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); openModule(id); }}
      }});
    }});
    document.querySelector('#card-hq .hq-wing').addEventListener('click', function() {{ mpWing(); }});
    /* La barre du haut : le fichier de travail de la suite (Ouvrir…, Sauvegarder) et le Field Manual */
    document.getElementById('btn-work-open').addEventListener('click', function() {{ if (window.MP_WORK_OPEN) window.MP_WORK_OPEN(); }});
    document.getElementById('btn-miz-open').addEventListener('click', function() {{ if (window.MP_MIZ_OPEN) window.MP_MIZ_OPEN(); }});       /* le .miz de DCS, ouvert dans HQ sans l'afficher */
    trameBind();                                         /* la trame de l'accueil : les boutons d'état, la bande du Flight Leader, un premier rendu */
    mizSync();                                           /* le bouton du .miz : son infobulle et son nom accessible dès le démarrage */
    document.getElementById('btn-work-save').addEventListener('click', function() {{ if (window.MP_WORK_SAVE) window.MP_WORK_SAVE(); }});
    document.getElementById('btn-fm').addEventListener('click', function() {{ openModule('fm'); }});
    /* Exemple ▾ : le menu à deux lignes, une par groupe */
    var exb = document.getElementById('btn-example');
    exb.addEventListener('click', function() {{ if (TBM.cur && TBM.cur.btn === exb) tbmClose(false); else exampleMenuOpen(exb); }});
    exb.addEventListener('keydown', function(e) {{ if (e.key === 'ArrowDown' && !TBM.cur) {{ e.preventDefault(); exampleMenuOpen(exb); }} }});
    var exh = document.getElementById('btn-example-home');
    exh.addEventListener('click', function() {{ if (TBM.cur && TBM.cur.btn === exh) tbmClose(false); else exampleMenuOpen(exh); }});
    exh.addEventListener('keydown', function(e) {{ if (e.key === 'ArrowDown' && !TBM.cur) {{ e.preventDefault(); exampleMenuOpen(exh); }} }});
    new MutationObserver(homeExSync).observe(document.getElementById('mp-sv-hub'), {{ attributes: true, attributeFilter: ['data-st'] }});       /* redessiné avec l'indicateur de sauvegarde (suiteSaveLine) */
    homeExSync();
    /* Check-list : la liste des étapes de chaque rôle, avec leur état */
    var clb = document.getElementById('btn-checklist');
    clb.addEventListener('click', function() {{ if (TBM.cur && TBM.cur.btn === clb) tbmClose(false); else checklistMenuOpen(clb); }});
    clb.addEventListener('keydown', function(e) {{ if (e.key === 'ArrowDown' && !TBM.cur) {{ e.preventDefault(); checklistMenuOpen(clb); }} }});
    railFitInit();
    /* Ctrl+S / Cmd+S quand le clavier est dans le shell = Sauvegarder (rien sous une fenêtre ou une liste ouverte ; jamais « Enregistrer la page sous ») */
    document.addEventListener('keydown', function(e) {{
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || (e.key !== 's' && e.key !== 'S')) return;
      e.preventDefault();
      if (document.querySelector('.ui-modal:not([hidden])') || TBM.cur) return;
      if (window.MP_WORK_SAVE) window.MP_WORK_SAVE();
    }});

    document.getElementById('flag-btn').addEventListener('click', toggleLang);
    /* Sync inter-contextes : thème + tampon wing (srcdoc même origine) */
    window.addEventListener('storage', function(e) {{
      if (e.key === KEY_THEME && e.newValue && THEMES[e.newValue]) {{ setTheme(e.newValue); }}
      else if (e.key === 'wing_config_v1') {{ refreshWingStamps(); }}
      if (e.key === 'wing_config_v1' || e.key === null) mpCrestRefresh();
      if (e.key === 'mission_snapshot_v1' || e.key === null) mizSync();       /* une mission ouverte, changée ou retirée dans HQ : le bouton de l'accueil la suit */
    }});

    /* Le toast relit la barre basse de l'outil ouvert à son affichage */
    var toastEl = mpToastEl();
    new MutationObserver(function() {{ if (toastEl.classList.contains('show')) toastPlace(); }}).observe(toastEl, {{ attributes: true, attributeFilter: ['class'] }});
    navInit();                                                          /* l'historique, la question avant de quitter, l'adresse #<id> */
  }}

  document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>''', touch=True)


def main():
    print('=== build_mission_plan.py — DCS Mission Plan shell ===')

    print('\n[0/3] Garde du module seul dans les sept modules…')
    check_shell_only_block()

    check_suite_colors()

    print('\n[1/3] Encodage modules HTML…')
    module_html_js = build_module_html_js(MODULES)

    print('\n[2/3] Encodage images tuiles…')
    tile_uris = build_tile_uris(MODULES)

    check_no_example_menu()
    suite_examples = read_suite_examples()
    print("  [OK] aucun menu Exemple ▾ dans les cinq outils (BG, RS, RP, DG, FC) : il n'est que sur l'accueil")

    print(f'\n[3/3] Génération {OUT_FILE}…')
    suite_examples_js = json.dumps(suite_examples, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    html = build_html(module_html_js, tile_uris, suite_examples_js)
    # La garde du module seul ne figure pas dans le shell lui-même (hors des modules embarqués)
    shell_text = html.replace(module_html_js, '', 1)
    shell_only_body = build_shell_only_block().replace(SHELL_ONLY_BEGIN, '').replace(SHELL_ONLY_END, '').strip()
    for what, found in (('son marqueur de début', SHELL_ONLY_BEGIN in shell_text), ('son marqueur de fin', SHELL_ONLY_END in shell_text),
                        ('le corps du bloc', shell_only_body in shell_text), ('la balise data-lang-key', 'data-lang-key' in shell_text)):
        if found:
            raise SystemExit(f"[ERREUR] La garde du module seul figure dans le shell lui-même ({what}) — build arrêté")
    print('  [OK] Garde du module seul absente du shell lui-même')
    # Le fichier de travail : SUITE_KEYS contient toutes les clés de GS_CONTENT_KEYS (group_store_block.py), dans son ordre, puis celles du briefing, de Recon Station et des deux trames, puis SUITE_LIBS (les bibliothèques personnelles)
    gs = re.search(r"const GS_CONTENT_KEYS = \[([^\]]*)\];", group_store_block.build_block())
    sk = re.search(r"const SUITE_KEYS = \[([^\]]*)\];", shell_text)
    if not gs or not sk:
        raise SystemExit("[ERREUR] GS_CONTENT_KEYS ou SUITE_KEYS introuvable — build arrêté")
    gs_keys = re.findall(r"'([^']+)'", gs.group(1))
    suite_keys = re.findall(r"'([^']+)'", sk.group(1))
    sl = re.search(r"const SUITE_LIBS = \[([^\]]*)\];", shell_text)
    ss = re.search(r"const SUITE_SETTINGS = \[([^\]]*)\];", shell_text)
    if not sl or not ss:
        raise SystemExit("[ERREUR] SUITE_LIBS ou SUITE_SETTINGS introuvable — build arrêté")
    suite_libs = re.findall(r"'([^']+)'", sl.group(1))
    suite_settings = re.findall(r"'([^']+)'", ss.group(1))
    missing = [k for k in gs_keys if k not in suite_keys]
    if missing:
        raise SystemExit(f"[ERREUR] SUITE_KEYS ne contient pas toutes les clés de GS_CONTENT_KEYS (manque : {missing}) — build arrêté")
    own_keys = ['briefing_state_v2', 'recon_state_v1', 'trame_mc_v1', 'trame_fl_v1', 'mp_mission_v1']
    if suite_keys[:len(gs_keys)] != gs_keys or len(suite_keys) != len(gs_keys) + len(own_keys) + len(suite_libs) or suite_keys[len(gs_keys):len(gs_keys) + len(own_keys)] != own_keys or suite_keys[len(gs_keys) + len(own_keys):] != suite_libs:
        raise SystemExit("[ERREUR] SUITE_KEYS n'est pas GS_CONTENT_KEYS (dans son ordre) suivi des clés du briefing, de Recon Station, des deux trames et du rattachement, puis de SUITE_LIBS — build arrêté")
    if not suite_libs or set(suite_libs) & set(gs_keys):
        raise SystemExit("[ERREUR] SUITE_LIBS est vide, ou l'une de ses clés est dans GS_CONTENT_KEYS — build arrêté")
    print(f'  [OK] SUITE_KEYS = les {len(gs_keys)} clés de GS_CONTENT_KEYS (dans son ordre) + briefing + Recon Station + les deux trames + le rattachement + les {len(suite_libs)} de SUITE_LIBS')
    # Les groupes de l'exemple : listes de clés disjointes, leur union avec les deux réglages et le rattachement (d'aucun groupe) est exactement SUITE_KEYS ; les outils des groupes sont ceux de EX_TOOLS
    sg = re.search(r"const SUITE_GROUPS = \{(.*?)\n\};", shell_text, re.S)
    if not sg:
        raise SystemExit("[ERREUR] SUITE_GROUPS introuvable — build arrêté")
    groups = {}
    for g in ('mc', 'fl'):
        m = re.search(g + r": \{ tools: \[([^\]]*)\], keys: \[([^\]]*)\] \}", sg.group(1))
        if not m:
            raise SystemExit(f"[ERREUR] SUITE_GROUPS : le groupe {g} est illisible — build arrêté")
        groups[g] = {'tools': re.findall(r"'([^']+)'", m.group(1)), 'keys': re.findall(r"'([^']+)'", m.group(2))}
        if sorted(groups[g]['tools']) != sorted(k for k, v in EX_TOOLS.items() if v == g):
            raise SystemExit(f"[ERREUR] SUITE_GROUPS : les outils du groupe {g} ne sont pas ceux des boutons Exemple — build arrêté")
    if set(groups['mc']['keys']) & set(groups['fl']['keys']):
        raise SystemExit("[ERREUR] SUITE_GROUPS : les clés des deux groupes ne sont pas disjointes — build arrêté")
    parts = groups['mc']['keys'] + groups['fl']['keys'] + suite_settings + suite_libs + ['mp_mission_v1']       # le rattachement voyage dans le fichier, d'aucun groupe
    if len(parts) != len(set(parts)) or set(parts) != set(suite_keys) or len(parts) != len(suite_keys):
        raise SystemExit("[ERREUR] SUITE_GROUPS : l'union des deux groupes, de SUITE_SETTINGS, de SUITE_LIBS et de mp_mission_v1 n'est pas exactement SUITE_KEYS, sans recouvrement — build arrêté")
    if 'trame_mc_v1' not in groups['mc']['keys'] or 'trame_fl_v1' not in groups['fl']['keys'] or 'trame_mc_v1' in groups['fl']['keys'] or 'trame_fl_v1' in groups['mc']['keys']:
        raise SystemExit("[ERREUR] SUITE_GROUPS : trame_mc_v1 doit être dans le groupe mc et trame_fl_v1 dans le groupe fl — build arrêté")
    check_suite_examples(suite_examples, {g: groups[g]['keys'] for g in groups})
    print('  [OK] groupes de l\'exemple : clés disjointes, union avec SUITE_SETTINGS, SUITE_LIBS et le rattachement = SUITE_KEYS, sans recouvrement ; fichiers d\'exemple : format, Syria, mêmes clés FR et EN, chaque clé dans un groupe, valeurs JSON')
    # Les presets d'emport (fc_presets_v1) sont une bibliothèque personnelle (SUITE_LIBS) : dans le fichier de travail et fusionnés à l'ouverture, mais ni dans GS_CONTENT_KEYS, ni dans un groupe, ni dans un fichier d'exemple ;
    # et chaque clé de SUITE_LIBS a sa fusion dans la table SUITE_LIB_MERGE
    ex_keys = {k for lang in suite_examples for k in suite_examples[lang]['keys']}
    if 'fc_presets_v1' not in suite_libs or 'fc_presets_v1' in gs_keys or 'fc_presets_v1' in groups['mc']['keys'] + groups['fl']['keys'] or 'fc_presets_v1' in ex_keys:
        raise SystemExit("[ERREUR] fc_presets_v1 n'est pas dans SUITE_LIBS, ou est dans GS_CONTENT_KEYS, un groupe de l'exemple ou un fichier d'exemple : c'est une bibliothèque personnelle — build arrêté")
    lm = re.search(r"const SUITE_LIB_MERGE = \{([^}]*)\};", shell_text)
    lib_merge = re.findall(r"(\w+): (\w+)", lm.group(1)) if lm else []
    if not lm or [k for k, f in lib_merge] != suite_libs or any(shell_text.count('function ' + f + '(') != 1 for k, f in lib_merge):
        raise SystemExit("[ERREUR] SUITE_LIB_MERGE n'a pas exactement une fusion (une fonction du shell) par clé de SUITE_LIBS, dans son ordre — build arrêté")
    # Le briefing sous son nom neutre : la clé neuve est dans SUITE_KEYS, l'ancien nom ne figure qu'une fois dans le shell (la constante des deux reprises) et le shell migre avant d'ouvrir un outil
    old_name = re.search(r"const SUITE_OLD_BRIEFING_KEY = '([^']+)'", shell_text)
    # le bloc commun work_part_block (la lecture d'une sauvegarde) nomme lui aussi l'ancienne clé : il figure une fois, et la garde compte hors de lui
    part = build_work_part_block()
    if shell_text.count(part) != 1:
        raise SystemExit("[ERREUR] le bloc de lecture d'une sauvegarde (work_part_block) ne figure pas une fois, tel quel, dans le shell — build arrêté")
    if 'briefing_state_v2' not in suite_keys or not old_name or old_name.group(1) in suite_keys or shell_text.replace(part, '', 1).count(old_name.group(1)) != 1:
        raise SystemExit("[ERREUR] le briefing n'est pas sous son nom neutre, ou l'ancien nom figure ailleurs que dans sa constante — build arrêté")
    init_head = html.split("function init() {", 1)[1].split("initLang();", 1)[0]
    if "suiteMigrateBriefing();" not in init_head or "suiteMigratePresets();" not in init_head or "SUITE.kbClean = suiteKbClean();" not in init_head:
        raise SystemExit("[ERREUR] init() ne migre pas le briefing et les presets, ou ne fait pas le ménage du kneeboard, avant initLang() — build arrêté")
    # La règle de fusion des presets est une seule fonction (suite_file_block.build_presets_merge) : une fois dans le shell, telle quelle ; le Flight Configurator la reprend et le dit à son build
    if shell_text.count(build_presets_merge()) != 1:
        raise SystemExit("[ERREUR] la fusion des presets ne figure pas une fois, telle quelle, dans le shell — build arrêté")
    print("  [OK] fc_presets_v1 dans SUITE_LIBS, hors de GS_CONTENT_KEYS, des groupes et des exemples ; une fusion par clé de SUITE_LIBS (SUITE_LIB_MERGE) ; briefing sous briefing_state_v2, ancien nom dans sa seule constante, migré en tête de init()")
    # Les textes de l'exemple : ceux de la table, dans l'accueil (I18N : menu, infobulle, libellé) et dans le toast
    for g in ('mc', 'fl'):
        for lang in ('fr', 'en'):
            for what, want in (('ex.' + g, EX_MENU[g]), ('work.example.' + g, EX_TOAST[g][lang]), ('ex.tip', EX_BTN_TIP[lang]), ('ex.btn', EX_BTN_LABEL[lang])):
                if shell_text.count(want) < 1:
                    raise SystemExit(f"[ERREUR] le shell ne porte pas le texte {what} ({lang}) de la table — build arrêté")
    # Le toast et les feuilles communes : tels quels dans le shell ; le script de ui_block n'y entre pas
    for what, found in (('le script du toast (messages_block)', shell_text.count(build_messages_block()) == 1),
                        ('la feuille du toast (messages_block)', shell_text.count(build_messages_css()) == 1),
                        ('la feuille de ui_block', shell_text.count(build_ui_css()) == 1),
                        ('le bloc du fichier de travail', shell_text.count(build_suite_file_block()) == 1),
                        ('la fenêtre du nom', shell_text.count(build_suite_file_html()) == 1),
                        ('les couleurs de la fenêtre du nom et du toast', shell_text.count(build_suite_file_css()) == 1)):
        if not found:
            raise SystemExit(f"[ERREUR] {what} ne figure pas une fois, tel quel, dans le shell — build arrêté")
    if shell_text.count(BAR_JS_TEXT) != 1 or shell_text.count('function uiBarMore(') != 1:
        raise SystemExit("[ERREUR] la séquence de la barre et le menu « ⋯ » (build_bar_js) ne figurent pas une fois, tels quels, dans le shell — build arrêté")
    credits_verify(shell_text)
    if 'function askConfirm' in shell_text or 'function uiConfirmEl' in shell_text:
        raise SystemExit("[ERREUR] le script de ui_block figure dans le shell (il n'en prend que la feuille) — build arrêté")
    print(f'  [OK] toast et feuille de ui_block identiques à leurs blocs ; le script de ui_block n\'est pas dans le shell (empreinte {ui_fingerprint()})')
    # Retour au hub : le clavier quitte l'outil fermé (sinon Ctrl+S irait à l'outil masqué et non à Sauvegarder de l'accueil)
    if "landing.focus({ preventScroll: true })" not in html:
        raise SystemExit("[ERREUR] goHub ne rend plus le clavier au hub")
    print('  [OK] goHub rend le clavier au hub')
    # La mission d'HQ ne survit pas au rechargement : la clé s'efface en tête de init(), avant tout autre geste
    if "function init() {\n    /* La mission d'HQ ne vit que tant que son .miz est ouvert" not in html or html.index("localStorage.removeItem('mission_snapshot_v1')") > html.index("initLang();\n    /* Thème"):
        raise SystemExit("[ERREUR] init() n'efface plus mission_snapshot_v1 en tête")
    print('  [OK] init() efface mission_snapshot_v1 en tête, avant toute lecture')

    shell_bytes = len(html.encode('utf-8'))
    if shell_bytes > SHELL_BUDGET:
        raise SystemExit(f'[ERREUR] Le shell pèse {octets(shell_bytes)} octets, au-delà du budget de {octets(SHELL_BUDGET)} octets : relever le budget est une décision — build arrêté')

    out_path = os.path.join(SCRIPT_DIR, OUT_FILE)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)

    size_kb = os.path.getsize(out_path) // 1024
    print(f'\n✓ Fichier généré : {out_path}')
    print(f'  Taille : {octets(os.path.getsize(out_path))} octets ({size_kb} Ko), budget {octets(SHELL_BUDGET)} octets')
    print('\n=== Build terminé ===')


if __name__ == '__main__':
    main()
