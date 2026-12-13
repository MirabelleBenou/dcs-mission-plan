5 updates since v2.3.0: the coordinates of any point of the map in the Route Planner, the METAR assistant in English, HQ that reads the theatre from the mission and writes missing liveries, and faster close-up maps over Syria.

**What's new**

- **Route Planner.** Right-click the map, or long-press it on a touch screen, for a bubble with that point's coordinates — MGRS to 10 digits, degrees and decimal minutes as on the F10 map, degrees-minutes-seconds, and the ground elevation where Relief is on — each with its *Copy* button; on a phone, the bubble fits the map. With a mouse, a strip at the bottom right shows the MGRS under the pointer. Over Syria, close-up maps load faster.
- **Briefing Generator.** The METAR assistant speaks English when the suite does, and keeps what was typed when the language changes.
- **HQ.** Missions without a separate theatre entry open on their theatre instead of *Unknown*; a flight package writes the livery even on units that had none.
- **Flight Configurator.** Out of beta.

The full list is in the [CHANGELOG](https://github.com/MirabelleBenou/dcs-mission-plan/blob/main/CHANGELOG.md).

**Download**

`dcs_mission_plan.html` — the whole suite in one file: open it in a browser, no install. Everything works offline except what loads from the network: the Route Planner's base maps, relief and airfield sheets, the Flight Configurator's airfield maps, and the DCS Airfield Charts pages of the kneeboard and of the briefing; without the network, the threats show their ranges only. Or use it online: https://mirabellebenou.github.io/dcs-mission-plan/

**Licence**

GNU AGPL-3.0-or-later, with a credit line to keep in every interface (see `LICENSE`).

## Version numbers

Each release is a GitHub release tagged `MP-V<major>.<minor>.<patch>`; the whole suite has had one version number since 2.0.0:
- **major**: a redesign, or a file format that breaks;
- **minor**: a new tool, screen or function, or a change visible everywhere;
- **patch**: fixes.

Between two releases, the hosted version shows its build number at the bottom of the home screen — `MP-V2.1.0+3` is the third update since 2.1.0. A released file shows none.
