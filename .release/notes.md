41 updates since v2.4.0: a path to follow role by role, a calmer look with dark fields and a new *Chart room* theme, one *Open* and one *Save* for the whole work, and routes, times and departure bases that stay in step between the tools.

**What's new**

- **All tools.** The home screen numbers each role's steps and says what is done and what comes next; the same checklist opens from every tool. *Open…* and *Save* handle the whole work, and *Import* takes only what its button says. Fields are dark, amber marks only what you act on, and the *Chart room* theme comes by night or by day.
- **Route Planner.** A clearer route in black ink, with a letter for each route and a legend; a quieter base map with an *Intensity* setting; positions typed under each waypoint; fixed times, labels, and legs whose speed is worked out from their times. Cold War Germany now has our own captures of the F10 map, and *Paper* maps are offered on every theatre that has one online. Opened from a Squadron Ready Room, it shows the server's DCS Battleground drawings.
- **Datacard Generator.** Route points are entered as in the Route Planner, speeds and times included; the printed navigation table has a speed column.
- **Flight Configurator.** The departure base and the first waypoint of the route move together, in both directions. Copy a loadout to the other units of the group, keep fuel and countermeasures in a preset, start with the mission editor's default radio channels, and import groups from one window.
- **HQ.** A flight package can move an existing flight to its base and stands; the list of groups shows where each one starts.
- **Briefing Generator.** Day or night pages; on a touch screen, touching the preview opens the text in the editor.
- **Field Manual.** A new page, *Preparing a mission: the minimum*.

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
