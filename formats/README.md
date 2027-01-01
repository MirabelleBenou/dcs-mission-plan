# Shared file formats

The files DCS Mission Plan exchanges with other tools, with one model file each. The work in the models is invented.

| Model | Format | Written by |
|---|---|---|
| [`flight-package-v2.json`](flight-package-v2.json) | `dcs-flight-package-v2` | the suite itself: Flight Configurator, Export |
| [`flight-package-v2-ship.json`](flight-package-v2-ship.json) | `dcs-flight-package-v2`, a flight starting from a ship | the suite itself: Flight Configurator, Export |
| [`work-v1.json`](work-v1.json) | `dcs-mission-plan-work-v1` | the suite itself: Save |
| [`flight-package-v1.json`](flight-package-v1.json) | `dcs-flight-package-v1` (read only) | by hand |
| [`layers-v1.json`](layers-v1.json) | `dcs-layers-v1` | by hand |

To use them: copy the models into your tests, open them with your reader, and compare what you get with what this page says.

## Compatibility rule

- A new key is optional and does not change the format name.
- A reader ignores what it does not know.
- A change that breaks a reader takes a new name (`-v3`), and the old format is still read.

## Conventions

- `x`, `y`: metres in the projection of the theatre; `x` points north, `y` points east. Theatres: `Afghanistan`, `Caucasus`, `Falklands`, `GermanyCW`, `Kola`, `MarianaIslands`, `Nevada`, `Normandy`, `PersianGulf`, `SinaiMap`, `Syria`, `TheChannel`.
- `lat`, `lon`: decimal degrees.
- Altitudes: metres.
- Speeds: metres per second in a flight package (`speed`), kilometres per hour in a Route Planner route (`gs`, `groundSpeed`).
- Radio frequencies: MHz.
- Clock times: `HH:MM:SS`, in the time reference of the datacard, with no time zone; after midnight they start again at `00:00:00`.

In the tables, "yes" under Required means that the suite's reader needs the key, or that the suite always writes it.

## Flight package, `dcs-flight-package-v2`

One or more flights to put into a mission: route, departure, radios, loadout, livery.

- Written by: Flight Configurator (Export); HQ (export of the flights of a loaded mission).
- Read by: HQ; the import window of the Flight Configurator, the Route Planner and the Datacard Generator; Squadron Ready Room, which reads the planned route there (`groupName`, `aircraftType`, `units.type`, `route.points`, `route.times`).
- Ignore: unknown keys, at every level.

With kneeboard pages the package file is a `.zip`: `package.json` at the root (this format) and `kneeboard/<name>.jpg`. A package handed over to a Ready Room mission stays one JSON file, which carries the same images in `kneeboardImages`. HQ and the import window read the JSON; only HQ takes the images.

### Root

| Key | Type | Required | Meaning |
|---|---|---|---|
| `format` | text | yes | `dcs-flight-package-v2` |
| `createdAt` | text | no | ISO 8601 date and time |
| `createdBy` | text | no | `Flight Configurator` or `HQ` |
| `theatre` | text | yes | theatre of every coordinate of the file |
| `missionDate` | text | no | `YYYY-MM-DD`, date of the mission the routes come from |
| `sourceMission` | object | no | HQ only: `filename`, `fingerprint` of the mission |
| `flights` | list | yes | the flights; a flight without `groupName` is skipped, and a package with no readable flight is refused |
| `kneeboardImages` | object | no | only in a package handed over to a Ready Room mission, never in the `package.json` of a `.zip`: `{ "<file>": "<JPEG in base64>" }`, `<file>` being a name that `kneeboard` cites (letters, digits, `_`, `.`, `-`, ending in `.jpg`); an entry HQ cannot read as a JPEG is ignored |

### Flight

| Key | Type | Required | Meaning |
|---|---|---|---|
| `groupName` | text | yes | name of the group |
| `coalition` | text or null | no | `blue`, `red`, or none |
| `groupFrequency` | null, or object | no | null from the Flight Configurator; HQ writes `{ value, modulation }` from the mission. HQ, when it creates a group, uses it only if it is a number (MHz) |
| `route` | object or null | no | `points`, and `times` when the route has clock times; null: leave the route alone |
| `departure` | object | no | written by the Flight Configurator, see below |
| `units` | list | yes | the aircraft; the Flight Configurator, the Route Planner and the Datacard Generator take four at most |
| `kneeboard` | list | no | with pages only: `{ file, title }`, in page order; `file` is a name under `kneeboard/` in a `.zip`, or a key of `kneeboardImages` |

### `route.points`

An object keyed `"1"`, `"2"`, ... in route order. Each value is a waypoint as a DCS mission holds it. HQ copies every key of a point into the mission, so **add nothing of your own to a point**.

| Key | Type | Required | Meaning | Unit |
|---|---|---|---|---|
| `x`, `y` | number | yes | position | m |
| `alt` | number | no | altitude | m |
| `alt_type` | text | no | `BARO` (MSL) or `RADIO` (AGL) | |
| `speed` | number | no | speed on the leg that arrives at the point | m/s |
| `name` | text | no | waypoint name | |
| `type`, `action` | text | no | DCS waypoint type (`Turning Point`, `TakeOffParking`, `TakeOffParkingHot`, ...) | |
| `airdromeId` | integer | no | airfield of a take-off point | |
| `ETA`, `ETA_locked`, `speed_locked`, `formation_template`, `task` | | no | DCS mission fields; HQ copies them | |

### `route.times`

Optional, beside `points` and with the same keys. A point with nothing to say has no entry. HQ does not read `times`, so nothing of it goes into a mission.

```json
"times": { "1": { "t": "06:12:40" }, "3": { "t": "06:45:00", "fixed": "locked", "label": "TOT", "speed": "locked" } }
```

| Key | Type | Required | Meaning |
|---|---|---|---|
| `t` | text | no | clock time at the point, `HH:MM:SS` |
| `fixed` | text | no | `locked`: the pilot locked this time. `reference`: the only time the pilot set without locking it. Absent: the time is computed |
| `label` | text | no | name of the time, 1 to 12 characters (`IP`, `TOT`, ...) |
| `speed` | text | no | what `points` does not say about the leg that arrives at the point: `locked` (speed locked), `auto` (speed derived from the times), `unset` (no speed on the point and no default speed; `points` then carries 220 km/h) |

`times` is present only if at least one point has a time set by the pilot or a label. The suite, when it imports a package, keeps the times with `fixed`, the labels and the speed states, and recomputes the other times.

**`times` is authoritative.** A reader that recomputes times from the positions and speeds of the package may find a few seconds of difference, more if the departure point was moved far from the departure base (point 1 of the package then sits on the base).

### `departure`

| Key | Type | Required | Meaning | Unit |
|---|---|---|---|---|
| `start` | text | yes | `air`, `ground`, `parking`, `parkingHot` | |
| `airdromeId` | integer or null | for `parking*` | DCS airfield id | |
| `airdrome` | text or null | no | airfield name | |
| `x`, `y` | number or null | for `parking*` | airfield position | m |
| `stands` | list | no | stands every type of the flight fits on: `parking` (integer), `parking_id` (text), `x`, `y` | m |
| `ship` | object | no | the flight starts from a ship: `type` (DCS type of the ship), `name` (in English), `back` (true: the route ends with a deck landing). `start` is then `parking` or `parkingHot`, `airdromeId`, `airdrome`, `x`, `y` are null and `stands` is empty | |
| `mission` | true | no | only when the departure is that of the mission the flight comes from, unchanged: HQ keeps the departure of the flight already in the mission (waypoint 1 and stands); for a flight the mission lacks, the departure applies as usual | |

What HQ does with a departure from a ship:

- `ship`: HQ takes a ship of the mission of that `type`, in the flight’s coalition (the user chooses when there are several, or takes another ship when there is none), and waypoint 1 becomes that ship.
- DCS chooses the deck spots, in the order of the aircraft in the mission: HQ writes no spot number and shows the spot each aircraft should get.
- `back`: true, the route ends with a deck landing on that ship, unless its last point is a landing on an airfield.

### Unit

| Key | Type | Required | Meaning |
|---|---|---|---|
| `type` | text | yes | DCS aircraft type (`Mi-24P`, `Mi-8MT`, ...) |
| `name` | text | no | unit name |
| `callsign` | number, object or null | no | a number, `{ name }`, or the callsign table of a mission |
| `onboardNum` | text | no | board number |
| `liveryId` | text or null | no | livery folder name; null: leave as it is |
| `radios` | list or null | no | `{ radioIndex, channels }`; `channels` maps a channel number (as text) to a frequency in MHz |
| `payload` | object or null | no | the `payload` table of a DCS unit: `pylons` (`{ CLSID, settings? }` by station), `fuel` (kg), `chaff`, `flare` (counts), `gun` (%), and keys proper to the type (`ammo_type`, `restricted`) |
| `AddPropAircraft` | object | no | equipment options of the mission editor |
| `stand` | object or null | no | stand asked for this aircraft: `parking`, `parking_id`, `x`, `y` (m); null when the flight starts from a ship |

A part that is null or absent is not applied: HQ leaves what the mission has.

## Flight package, `dcs-flight-package-v1`

An earlier form, still read by the same readers, never written any more. Same as v2, except:

| Key | Level | Type | Required | Meaning |
|---|---|---|---|---|
| `aircraftType` | flight | text | yes | type of the flight; a unit without `type` takes it. A flight without it is skipped |

The model also has no `departure`, no `times` and no unit `type`.

## Work file, `dcs-mission-plan-work-v1`

Everything the user has prepared, to keep it or move it to another browser.

- Written by: Save.
- Read by: Open (the suite replaces its work); the import windows (groups); the Route Planner (routes, layers); the Datacard Generator (datacards, routes, briefing); the Briefing Generator (briefing); Squadron Ready Room, which reads the planned route there (`groupName`, `aircraftType`, `units.type`, `route.points`, `route.times`).
- Refused if `format` differs, if `keys` is not an object, or if one of its values is not text.

| Key | Type | Required | Meaning |
|---|---|---|---|
| `format` | text | yes | `dcs-mission-plan-work-v1` |
| `createdAt` | text | no | ISO 8601 date and time |
| `version` | text | no | version of the suite that wrote the file |
| `theatre` | text or null | no | copy of `mp_theatre_v1` |
| `keys` | object | yes | storage keys of the suite; each value is a **JSON text**, to parse on its own |
| `kneeboard` | object | no | images of the kept kneeboard pages: `{ <id>: { title, jpeg } }`, `jpeg` in base64 |

### Keys

A key with nothing to keep is absent. Open removes from the browser the keys the file does not have, except the settings (`mp_units_v1`, `mp_nav_v1`) and the two libraries (`bg_templates_v1`, `fc_presets_v1`), which are merged.

| Key in `keys` | Content |
|---|---|
| `fc_state_v1` | Flight Configurator screen state (selected flight and unit) |
| `flight_set_v1` | the flights, described below |
| `flight_set_v1_illisible` | copy of a flight list that could not be read |
| `route_set_v1` | all the routes of the Route Planner, described below |
| `route_state_v1` | the active route and the route settings, described below |
| `route_layers_v1` | map layers, in the `dcs-layers-v1` format |
| `datacard_state_v1` | datacards (`dcs-datacard-v1`) |
| `mp_theatre_v1` | current theatre, described below |
| `mp_units_v1` | units shown: `mass`, `distance`, `altitude` |
| `mp_nav_v1` | heading reference and magnetic declination settings |
| `briefing_state_v2` | the briefing, described below |
| `recon_state_v1` | Recon Station annotations (not the source image) |
| `trame_mc_v1` | progress in the Mission Commander steps of the home screen |
| `trame_fl_v1` | progress in the Flight Leader steps of the home screen |
| `bg_templates_v1` | briefing templates |
| `fc_presets_v1` | the user's loadout presets |
| `mp_mission_v1` | the Ready Room mission this work is prepared for: `event_id`, `occ_date` (`YYYY-MM-DD`), `titre`, `debut` (ISO 8601, UTC); absent otherwise |

Only the five keys described below are meant for other tools.

### `flight_set_v1`

```
{ "format": "dcs-flight-set-v1", "theatre": "Syria", "flights": [ flight, ... ] }
```

Flight:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `fcId` | text | yes | stable identifier of the group; a flight without it, or with a duplicate, is skipped |
| `name` | text | yes | group name |
| `coalition` | text | no | `blue`, `red` or empty |
| `route` | object or null | no | copy of the route: `points` (as in a package), `missionDate` (`YYYY-MM-DD`), `times` |
| `routeLink` | object | no | the Route Planner route followed: `rid`, `name` |
| `units` | list | yes | aircraft, possibly empty |
| `base` | integer or null | no | airfield id of the departure base |
| `baseTh` | text | no | theatre of `base` |
| `start` | text | no | `air`, `ground`, `parking`, `parkingHot` |
| `depFrom` | object or null | no | `x`, `y` of the departure before it moved, until the Flight Configurator has taken it into account |
| `ship` | text | no | DCS type of the ship the group starts from (`base` is then null); unknown or unreadable: as absent |
| `shipBack` | false | no | only when the group starts from a ship and the route does not end with a deck landing |
| `depMission` | text | no | the group (name, side) and its departure as the Flight Configurator took it from HQ’s mission, in readable form; while the group still reads the same, the package carries `departure.mission` |
| `radioPrint` | object | no | channels to print: `"type\|radio\|channel"` to `{ on, label, mod }` |
| `kneeboard` | list | no | pages: `id`, `src` (`bg`, `dg`, `ac`, `pdf`, `img`, `sent`), `title`, and keys proper to the source |

`route.times` in this copy holds only what the pilot set: `t` always comes with `fixed`; computed times are not stored.

In this copy, point 1 stays a plain waypoint. When the group has a departure base, the package turns it into the take-off point: position and name of the airfield, take-off `type` and `action`, `airdromeId`.

Unit:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `type` | text | yes | DCS aircraft type, empty if not chosen |
| `name` | text | no | unit name, empty for the default (`<group>-<n>`) |
| `callsign` | text | no | callsign as typed |
| `csRaw` | | no | callsign table of an imported mission |
| `onboard` | text | no | board number |
| `livery` | text | no | livery, empty for automatic |
| `radios` | object | no | `{ "<radio>": { "<channel>": MHz, as number or text } }` |
| `loadout` | object or null | no | `key`, `label`, `src`, `modified`, `pylons`, `fuel`, `flare`, `chaff`, `gun` (texts), `base` (the source loadout) |
| `payloadIn` | object | no | raw imported `payload`, until the Flight Configurator converts it |
| `props` | object | no | equipment options; `{}`: game defaults |
| `addPropIn` | object | no | raw imported `AddPropAircraft`, until the Flight Configurator converts it |
| `stand` | integer or null | no | `parking` number at the departure base |
| `folded` | true or false | no | card folded on screen |

Ignore unknown keys of a flight and of a unit; the suite keeps them.

### `route_set_v1`

```
{ "format": "dcs-route-set-v1", "active": 0, "routes": [ route, ... ] }
```

`active` is the rank of the active route. A route:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `rid` | text | yes | stable identifier, 6 to 32 characters `a-z0-9` |
| `name` | text | yes | route name |
| `points` | list | yes | points, see `route_state_v1`; 30 at most |
| `flight` | object or null | no | flight the route was taken from: `groupName`, `coalition`, `source` (`filename`, `fingerprint`) |
| `theatre` | text | yes | theatre of the route; 12 routes at most per theatre |
| `missionDate` | text | no | `YYYY-MM-DD` |

For the active route, `route_state_v1` is authoritative.

### `route_state_v1`

The active route and the settings of the Route Planner. **It is authoritative for the active route.**

| Key | Type | Required | Meaning | Unit |
|---|---|---|---|---|
| `format` | text | yes | `dcs-route-v1` | |
| `name` | text | yes | route name | |
| `theatre` | text | yes | theatre | |
| `units` | object | no | `distance` (`km`, `nm`), `altitude` (`m`, `ft`): display only | |
| `navDisplay` | object | no | `ref`, `decl`, `mode`, `year`, `force`: heading settings | |
| `groundSpeed` | number | no | default speed; 0: empty; absent: 220 | km/h |
| `speedMargin` | integer | no | tolerance on speeds to hold a time, 1 to 50; absent: 15 | % |
| `legBoxes` | text | no | `none`, `min`, `full` | |
| `turnBank` | number | no | bank angle used to draw turns | degrees |
| `missionDate` | text | no | `YYYY-MM-DD` | |
| `points` | list | yes | the points | |
| `refs` | list | no | reference points: `name`, `lat`, `lon`, `alt`, `altRef`, `pid`; 12 at most | |
| `ui` | object | no | map display settings | |

Point:

| Key | Type | Required | Meaning | Unit |
|---|---|---|---|---|
| `name` | text | no | waypoint name | |
| `lat`, `lon` | number | yes | position | degrees |
| `alt` | number | no | altitude | m |
| `altRef` | text | no | `MSL` or `AGL` (default) | |
| `pid` | text | no | stable identifier of the point | |
| `gs` | number | no | speed on the leg that arrives here; absent: the default speed | km/h |
| `gsLock` | true | no | `gs` is locked | |
| `gsAuto` | true | no | `gs` was derived from the times | |
| `t` | text | no | clock time, `HH:MM:SS` | |
| `tLock` | true | no | the time is locked; a route has at most one `t` without it | |
| `tl` | text | no | label of the time, 1 to 12 characters | |
| `box` | object | no | place of the leg box on the map | |
| `dcs` | object | no | the mission waypoint the point came from: `raw`, `orig` | |

### `briefing_state_v2`

The briefing of the Briefing Generator. It has no `format` key. Texts are plain text; images are data URLs, empty when there is none. A missing key takes its empty value.

`meta.time` is the local time of the theatre: `05:40` is printed `05:40L`. Any other text is printed as it is, so write `05:40Z` for a Zulu time. A flight without a squadron takes its aircraft from `aircraft`.

| Key | Type | Meaning |
|---|---|---|
| `meta` | object | `operation`, `mission`, `date`, `time`, `format` (`simple`, `full`; absent: `full`), `classification` (`unclassified`, `confidential`, `secret`, `top-secret`, `nato-restricted`, `nato-secret`), `docRef`, `mode` (`night`, `day`; optional) |
| `cover` | object | `title`, `narrative`, `mapImage` |
| `sitac` | object | `date`, `points` (list of texts), `metar`, `mapImage` |
| `mission.objectives` | list | texts |
| `mission.farp` | list | airfields: `icao`, `name`, `isFarp`, `rwy`, `atc` |
| `mission.threats` | object | `tanks`, `apc`, `aaa`, `sam`, `note` |
| `mission.targets` | list | `num`, `nature`, `position`, `remark` |
| `radioPlan.items` | list | `id`, `label`, `frequency`, `modulation`, `showOnOverview`, and two optional texts: `radio`, the radio set, and `channel`, its channel (digits alone are printed as `CH 3`) |
| `radioPlan.aircraftPlans` | list | `aircraft`, `image`, `radios`: each `name`, `channels` (`channel`, `mode` `item` or `custom`, `itemId`, and for `custom`: `label`, `frequency`, `modulation`) |
| `phases` | list | flights or phases: `title`, `objective`, `execution` (`text`, `subtasks`), `flightPlan`, `threatLevel` (`low`, `moderate`, `high`), `notes`, `images` (`title`, `data`, `caption`), `squadron`, `aircraft`, `subgroup`, `guestSquadron` (`name`, `subgroup`, `aircraft`), `count`, `departure` |
| `charts` | list | `name`, `img` |
| `annexes` | list | `title`, `img`, `caption` |
| `roster.groups` | list | `missionKey`, `pilots` (`name`, `callsign`) |
| `photos` | list | `title`, `img`, `caption` |

### `mp_theatre_v1`

`{ "theatre": "Syria" }`: the theatre shared by the tools.

### Send a work file from another page

A web page can open the suite and hand it a work file; the Briefing Generator then opens, filled in. The user is asked first whenever there is work in progress, saved or not, unless the file holds the same content. Nothing is sent to a server.

Open the suite from your page at its address followed by `#recevoir=bg` (`bg`, the Briefing Generator, is the only value):

```
https://mirabellebenou.github.io/dcs-mission-plan/#recevoir=bg
```

Three messages, plain objects sent with `postMessage`:

| Direction | Message |
|---|---|
| the suite to your page | `{ "type": "dcs-mission-plan-ready", "tool": "bg" }` |
| your page to the suite | `{ "type": "dcs-mission-plan-work", "name": "...", "text": "<the JSON text of a work file>" }`; `name` is optional |
| the suite to your page | `{ "type": "dcs-mission-plan-received", "ok": true }`, or `"ok": false` with `"reason"`: `"origin"` or `"work"` |

- **Who is heard**: only the page that opened the suite, served from the same origin as the suite or from `https://mirabellebenou.github.io`. A file opened from disk (origin `null`) is always refused.
- **One work file**: once the suite has taken one, it stops listening. A file it cannot read, or larger than 10 MB, is answered with `"reason": "work"`, and the suite keeps listening. So is a file that holds only briefing templates or loadouts (`bg_templates_v1`, `fc_presets_v1`): it is refused.
- `"ok": true` means the file was accepted, not that the user has chosen to open it: they can still add only its flights, or cancel. Nothing is written yet either: a full browser storage is said on screen, not to your page.
- The name is shown to the user, cut at 80 characters.

For your page:

- Open the suite directly in the click handler, without `noopener`: the suite needs `window.opener`.
- Start listening before you open it: `ready` is sent once.
- **If no `received` has come after 20 s, or if it says `"ok": false`, give the user the file to save**, to be opened with *Open…*. An older suite does not answer, and the first opening after an update can be slow.

## Map layers, `dcs-layers-v1`

Drawings shown on the Route Planner map, apart from the route.

- Written by: the Route Planner (its drawn and CombatFlite layers, under `route_layers_v1` in the work file); other tools, for a picture of the ground (`battleground` layers).
- Read by: the Route Planner.
- Ignore: unknown keys. An item of unknown type, or without a valid position or size, is skipped.

| Key | Type | Required | Meaning |
|---|---|---|---|
| `format` | text | yes | `dcs-layers-v1` |
| `layers` | list | yes | the layers |

Layer:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `id` | text | no | a layer with the same `id` replaces the previous one |
| `name` | text | no | layer name |
| `visible` | true or false | no | shown unless `false` |
| `source` | object | no | `kind`: `drawn`, `combatflite` or `battleground`; `file` (CombatFlite file name); `server`, `updated` (ISO date) for `battleground`. Absent: `combatflite` |
| `items` | list | yes | the items |

`battleground` layers stay in memory: the suite never stores them nor writes them in a work file.

Items: every item has `id` (optional), `type` (required) and `name`. Colours are `#rrggbb`; opacities run from 0 to 1; lengths are in nautical miles, bearings in true degrees.

| `type` | Required | Optional |
|---|---|---|
| `zone` | `points` (list of `[lat, lon]`, two at least) | `kind` (`lines`, `curve`, `flot`, `corridor`), `closed`, `filled`, `widthNm` (corridor width), `color`, `lineOpacity`, `fillOpacity`, `lineWidth`, `dash` (`solid`, `dot`, `dash`) |
| `circle` | `lat`, `lon`, `radiusNm` | `filled`, `color`, `lineOpacity`, `fillOpacity`, `lineWidth`, `dash`, `maxAlt`, `showName` |
| `orbit` | `lat`, `lon`, `lat2`, `lon2` (the two ends) | `brg`, `widthNm`, `clockwise`, `kind`, `minAlt`, `maxAlt`, `frq`, `color` |
| `box` | `lat`, `lon`, `brg`, `lengthNm`, `widthNm` | `gridH`, `gridV`, `showGrid`, `kind`, `minAlt`, `maxAlt`, `color`, `lineWidth`, `filled`, `fillOpacity` |
| `point` | `lat`, `lon` | `kind` (`target`, `dmpi`, `exit`, `lz`, `other`; also read: `recon`, `mission`), `note`, `color` |
| `text` | `lat`, `lon` | `text`, `bg`, `fg`, `size`, `bold`, `border`, `filled` |
| `symbol` | `lat`, `lon`, `sidc` (15 characters, APP-6) | `style` (`fill`, `line`), `size` (`s`, `m`, `l`), `formation`, `threat` (id of a threat system) |

`minAlt`, `maxAlt` and `frq` are free texts.

Extra keys, read on any item:

| Key | Type | Meaning |
|---|---|---|
| `author` | text | 80 characters at most |
| `note` | text | free note |
| `time` | text | ISO date and time |
| `links` | list | `https://` addresses, 10 at most |
| `images` | list | `battleground` only: `{ sha256, type, url }`, 10 at most; `url` must be `/api/calques/battleground/images/<sha256>` |
| `tasks` | list | on a `point`: `{ title, slots, note, status }`, 20 at most |
| `labels` | list | on a `zone`: one text per vertex |
