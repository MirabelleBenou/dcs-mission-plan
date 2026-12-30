6 updates since v2.6.0: a flight is handed over in one step, opening someone else's work no longer costs you yours, and the home screen says what each tool makes.

**What's new**

- **Hand over my flight.** *Export* in the Flight Configurator becomes *Hand over*, and step 4 of the Flight Leader opens it directly. The flight package leaves as a file, and now carries the clock times of its route.
- **Opening without losing.** Opening a work file over unsaved work asks first: add its flights to yours, one by one, or replace your work. The last work replaced or cleared is kept under *Open…*.
- **Home screen.** Each card says in one short line what the tool makes and where it goes. HQ's card has a *Wing* button that opens the wing setup directly.
- **Briefing Generator.** A button takes the date and time from the mission open in HQ.
- **HQ.** A flight package refused because its flight is on the other side in the mission now says so.
- **Route Planner.** On Syria and Cold War Germany, *DCS map* switches to the DCS Olympus tiles when our map server does not answer.
- **For other tools.** The files the suite shares (work file, flight package, map layers) are described in [`formats/`](https://github.com/MirabelleBenou/dcs-mission-plan/tree/main/formats), with model files to test against.
- **With a Squadron Ready Room**, a plus, not needed: a flight can go straight to a mission, HQ lists the packages handed over to it, and the suite can open ready for an event.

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
