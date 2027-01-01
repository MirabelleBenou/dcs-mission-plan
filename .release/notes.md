2 updates since v2.8.0: a flight taken from the mission keeps its base, its stands or its ship, and the pilots who signed up are offered wherever a pilot is typed.

**What's new**

- **Flights taken from the mission keep their departure.** Import a flight from HQ's mission into the Flight Configurator: its base and its stands, or its ship, come with its route, and so does its start.
- **Left alone, nothing moves.** Hand the flight back without touching its departure, and HQ keeps the mission's own, waypoint 1 and stands included; the flight says so in HQ. Pick another base, another ship or another stand, and HQ applies the new one.
- **Pilots signed up for the mission.** Opened from a mission of a Squadron Ready Room, the Datacard Generator and the Briefing Generator get a button at the end of the pilot field: your squadron first, then the others, then the "maybe". Nothing is filled in on its own.
- **Several seats, several names.** On an aircraft with several seats, the datacard takes several names, separated by " / ".

**Good to know**

- A departure from a runway or a FARP is not taken over: the Flight Configurator says so at the end of the import.
- The sign-ups need a Squadron Ready Room; without one, the pilot fields are the same as before.

The full list is in the [CHANGELOG](https://github.com/MirabelleBenou/dcs-mission-plan/blob/main/CHANGELOG.md).

**Download**

`dcs_mission_plan.html` — the whole suite in one file: open it in a browser, no install. Everything works offline except what loads from the network: the Route Planner's base maps, relief and airfield sheets, the Flight Configurator's airfield maps, and the DCS Airfield Charts pages of the kneeboard and of the briefing; without the network, the threats show their ranges only. The deck plans are in the file. Or use it online: https://mirabellebenou.github.io/dcs-mission-plan/

**Licence**

GNU AGPL-3.0-or-later, with a credit line to keep in every interface (see `LICENSE`).

## Version numbers

Each release is a GitHub release tagged `MP-V<major>.<minor>.<patch>`; the whole suite has had one version number since 2.0.0:
- **major**: a redesign, or a file format that breaks;
- **minor**: a new tool, screen or function, or a change visible everywhere;
- **patch**: fixes.

Between two releases, the hosted version shows its build number at the bottom of the home screen — `MP-V2.1.0+3` is the third update since 2.1.0. A released file shows none.
