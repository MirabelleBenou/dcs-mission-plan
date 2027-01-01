3 updates since v2.7.1: a flight can now start from a ship. Pick an aircraft carrier or a helicopter carrier as its departure base, and HQ puts it on the deck of that ship in the mission.

**What's new**

- **Start from a ship.** In the Flight Configurator, the list of departure bases also has the ships of DCS: aircraft carriers, helicopter carriers and the pads of other ships. The flight package carries the ship to HQ.
- **The deck plan, with the expected spots.** DCS chooses the deck spots itself, in the order of the aircraft in the mission, so a spot cannot be picked. Ten decks have a plan, drawn from DCS Airfield Charts, that shows the spot each aircraft should get.
- **HQ finds the ship.** HQ looks for a ship of that type in the mission, on the flight's side. It asks which one when there are several, and offers another ship when there is none. Waypoint 1 becomes the ship, and HQ shows the spot each aircraft should get, counting the aircraft of the mission that start from the same ship before it.
- **Back to the ship.** The box is ticked by default: the route ends with a deck landing, unless it already ends at an airfield.

**Good to know**

- The spots are expected ones: in our tests DCS filled the decks this way every time, but a mission with players who join one after the other, or a late activation, has not been tested.
- In our tests DCS put no Mi-24P on some ships, such as the Essex: the Flight Configurator says so.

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
