24 updates since v2.5.0: a new *Archives* theme, a briefing sent straight to a Squadron Ready Room, satellite backgrounds, and screens that read and touch better on a tablet or a phone.

**What's new**

- **All tools.** A new theme, *Archives*, by day or by night: the home screen becomes an open folder, the panels numbered forms. No text of the interface is under 12 px, small labels are easier to read, check boxes are larger, and every tool changes layout at the same widths. The file is lighter.
- **Route Planner.** Two satellite backgrounds: *DCS sat* (our captures, Syria for now) and *Real sat*. Symbols can be drawn as NATO symbols or as silhouettes. The first and last points take the name of their airfield. A position that cannot be read stays in its field, with the reason below.
- **Briefing Generator.** Click anywhere in a block to type on the page, date and time included. Opened from a Squadron Ready Room, it sends the chosen pages, as a single PDF, to one of your upcoming missions.
- **Datacard Generator.** The METAR assistant is under the METAR field, and can take the weather, date and time from the mission open in HQ.
- **Flight Configurator.** The Charts and datacard windows of the kneeboard show a preview of each page.
- **HQ.** The METAR of the mission starts with the ICAO code of the airfield most player groups leave from.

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
