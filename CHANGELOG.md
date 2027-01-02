# Changelog

All notable changes to the **DCS Mission Plan** suite, newest first.

Further down, *Before v2.0.0* keeps the history of each tool up to v1.24.0, when every tool still had its own version. Format loosely follows [Keep a Changelog](https://keepachangelog.com).

### Version numbers

Each release is a GitHub release tagged `MP-V<major>.<minor>.<patch>`; the whole suite has had one version number since 2.0.0:
- **major**: a redesign, or a file format that breaks;
- **minor**: a new tool, screen or function, or a change visible everywhere;
- **patch**: fixes.

Between two releases, the hosted version shows its build number at the bottom of the home screen — `MP-V2.1.0+3` is the third update since 2.1.0. A released file shows none.

## Unreleased

### Briefing Generator and Datacard Generator

**Full screen you can read, on a phone**
- On a phone, the full-screen preview opens at a readable size: drag the page, pinch, double-tap or use the − and + buttons; *Whole page* brings it back.
- The button that leaves the full screen no longer covers the page.
- The briefing preview keeps its size when it was redrawn while another tool was open.

### Route Planner

**Labels that do not cover each other**
- Route Planner: point names, reference names and leg boxes no longer cover each other; a box moved by hand stays in place.
- Names and times stay away from the other points when there is room.

**The map or the panel, on a phone**
- On a phone, a *Map* tab gives the whole screen to the map; the other tabs give it to the panel.
- Tapping a point’s number in the panel opens the map on it.

**Several objects in the same place**
- Route Planner: touching several objects in the same place opens a short list to pick from.

**Dropping an object on another one**
- With the mouse, dropping a point or a reference on another object no longer adds a point or a reference.

### Recon Station
- The tabs at the bottom are those of the other tools.

### All tools

**The example mission, on a phone**
- On a phone, the home screen has a *Load an example* button while nothing has been entered.

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number, `MP-V2.9.0+7` for this one; a downloaded release shows none.

## MP-V2.9.0 — 2027-01-01

2 updates since v2.8.0: a flight taken from the mission keeps its base, its stands or its ship, and the pilots who signed up are offered wherever a pilot is typed.

### Datacard Generator and Briefing Generator

**Pilots signed up for the mission**
- Opened from a Ready Room mission, a button at the end of the pilot field lists who signed up: your squadron first, then the others, then the “maybe”. Nothing is filled in on its own.
- On an aircraft with several seats, the datacard takes several names, separated by “ / ”.

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

### Flight Configurator

**Flights taken from the mission keep their departure**
- A flight imported from HQ’s mission brings its base and its spots, or its ship, and its start.
- Left alone, the mission keeps its own departure when the package comes back to HQ; pick another base, another ship or another spot, and the new one applies.

### HQ
- A flight whose departure comes unchanged from the mission says so, and its waypoint 1 and spots stay as they are.

## MP-V2.8.0 — 2027-01-01

3 updates since v2.7.1: a flight can now start from a ship. Pick an aircraft carrier or a helicopter carrier as its departure base, and HQ puts it on the deck of that ship in the mission.

### Flight Configurator

**Starting from a ship**
- The list of departure bases also has the ships of DCS: helicopter carriers, aircraft carriers and the pads of other ships, with buttons to show one kind. Ten decks have a deck plan that shows the spot each aircraft should get: DCS fills a deck in the order of the aircraft in the mission, so a spot cannot be chosen.
- The flight package carries the ship and the “Back to the ship” box.

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

### HQ

**Starting from a ship**
- A flight that the Flight Configurator starts from a ship now starts from a ship of the mission of that type: HQ asks which one when there are several, and offers another ship when there is none. Waypoint 1 becomes the ship, and HQ shows the spot each aircraft should get, counting those of the mission that start from this ship before it.
- With the “Back to the ship” box, the route ends with a deck landing. The list of the mission’s groups says “on deck” for a group that starts from a ship.

## MP-V2.7.1 — 2026-12-31

3 updates since v2.7.0: the mission time is printed as the local time it is, a tab left open no longer writes old work over new, and Mission Generator can open the briefing ready filled.

### All tools

**A work file from another page**
- Another page, such as Mission Generator, can open the suite and hand it a work file: the briefing opens ready filled. With work in progress, it asks first, as *Open…* does. How to do it is described in `formats/`.

**Two tabs on the same work**
- The Briefing Generator, Recon Station and the layers of the Route Planner follow a change made in another tab, as the other tools already did: a tab left open no longer writes its old version over the new one. Typing in two tabs at the same time is still not supported.

**The mission time is local**
- A mission time such as 08:00 is now printed 08:00L, local time, instead of 08:00Z: on the briefing, on the datacard and in the line of the HQ mission. The start time of a DCS mission is the local time of its theatre. For a Zulu time, type 08:00Z: it is printed as typed.

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

### Briefing Generator

- Advanced format: a flight without a squadron now shows its aircraft beside its group, as the Standard format already did.

## MP-V2.7.0 — 2026-12-30

6 updates since v2.6.0: a flight is handed over in one step, opening someone else's work no longer costs you yours, and the home screen says what each tool makes.

### All tools

**Opening someone else's work**
- Opening a work file over unsaved work, or a shared work over work in progress, now asks first: add its flights to yours, one by one, with their route, radios, loadout and datacard, or replace your work.
- The last work replaced or cleared is kept: *Open…* offers to go back to it.

**Hand over my flight**
- *Export* in the Flight Configurator becomes *Hand over*, and step 4 of the Flight Leader opens it directly. The flight package still leaves as a file; opened from a Ready Room, it can also go straight to a mission, kneeboard pages included. Handing the same flight over again replaces the first one.
- In HQ, opened from a Ready Room, *Flight packages* lists the packages handed over to the mission, with who sent them and when, and loads the ones you tick.
- *Share with the mission* stays, to give your whole work to someone else; it no longer completes step 4.

**Clock times travel with a flight**
- A flight package now carries the clock times of its route: the time of each point, and the ones you fixed or labelled. Importing it in the Flight Configurator, the Route Planner or the Datacard Generator brings them back. A route without times stays as it was, and HQ never writes them into the mission.

**File formats**
- The files the suite shares (work file, flight package, map layers) are described in `formats/`, with model files that other tools can test against.

**Preparing a mission from its event**
- Opened from an event of a Ready Room, the suite gets ready for that mission: its title and theatre are filled in, the home screen says which mission the work is for, and the mission is already picked when you share the work, hand over a flight or send the briefing.
- With work in progress, it asks first: keep it for this mission, take back the work you shared with it, or start afresh. The work you leave stays under *Open…*.

**The tools introduce one another**
- On the home screen, each card says in one short line what the tool makes and where it goes; no theme or screen width cuts it any more.
- HQ's card says it writes the final `.miz`, and has a *Wing* button that opens the wing setup directly (hidden when a Ready Room provides the wing).
- *Hand over my flight* says who the exported file is for, and links to Mission Map, which opens it too.
- The family's name at the bottom of the home screen leads to its site, and is easier to read in the *Chart room · day* theme.

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

### Route Planner

- On Syria and Cold War Germany, *DCS map* switches to the DCS Olympus tiles when our map server does not answer, and comes back to ours when it does.

### HQ

- A flight package refused because its flight is on the other side in the mission now says so, instead of "a group of this name already exists".

### Briefing Generator

- Under *Date* and *Time*, a button takes both from the mission open in HQ; it shows only when the mission knows them and the header says something else.

## MP-V2.6.0 — 2026-12-27

24 updates since v2.5.0: a new *Archives* theme, a briefing sent straight to a Squadron Ready Room, satellite backgrounds, and screens that read and touch better on a tablet or a phone.

### All tools

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

**Credits**
- The credits of the home screen, and the credit of the loadout drawing in the Flight Configurator, are behind an “i” that opens them in a small window.

**A new theme: Archives**
- The theme list has two more entries, *Archives · day* and *Archives · night*; in the list, day now comes before night. The home screen becomes an open folder with the list of tools in working order; the Briefing Generator's panel becomes a numbered form, and its Standard briefing an operation order in five paragraphs, with annexes.
- The panels of the other tools are numbered forms too, with lettered sections and joined boxes. The six other themes do not change.
- The datacard follows: same blocks, same sizes, drawn in line with numbered blocks, day and night, on screen, in the exports and on the kneeboard.

**A lighter file**
- The fonts shared by the tools are stored once: the file is 1.7 MB lighter. Nothing changes on screen.

**Text sizes**
- No text of the interface is under 12 px any more, and every tool uses the same seven sizes. Documents, map labels and exports do not change.
- In the bar, the next step takes the place of the tool's subtitle. In the Route Planner and the Datacard Generator, “Time label” is shortened to “Label”.

**Check boxes and messages**
- Check boxes and radio buttons are larger (24 px) and drawn in the colours of the theme, in every tool.
- An error message at the bottom of the screen closes with a click or a tap.

**Phones and tablets**
- Every tool changes layout at the same widths: phone below 720 px, tablet below 1,024 px, two columns from there.
- On a tablet held upright, the home screen shows three cards per row.
- At 1,024 px, the bar of every tool keeps the words of its file buttons (Open, Save, Export); the other buttons shrink to their icon first.

**Easier to read**
- Small labels, units and notes in the panels use one sand colour in the four Cold War and Modern themes; under *Cold War Soviet* and *Modern Eastern Bloc* they were too dark.

**Easier to touch, continued**
- On a touch screen, the speed lock (phone and upright tablet; a little narrower on the smallest phones), the number and the × of a reference point, and the handle between the two columns are 44 px wide.

**Small corrections**
- The Route Planner and the Datacard Generator have their own colours in the tool list and in the Field Manual: petrol blue and lavender. HQ and the Route Planner no longer share a green.
- Field labels are no longer in capitals (points, HQ filters, Recon Station). A few English words left in the French interface are translated, and the last two emoji are gone.
- In the Briefing Generator and the Datacard Generator, the full-window button no longer covers the page.
- Route Planner: the backgrounds are in two even rows, and the example opens with the small leg boxes. Briefing Generator: the classification and AM/FM are darker on paper under *Cold War NATO*.

### Route Planner

**Satellite backgrounds**
- Two satellite backgrounds, on every theatre: DCS sat (our captures, Syria for now) and Real sat (Esri).

**Airfield charts**
- On a large screen, the airfield chart window takes the height of the screen and the shape of the page.

**Point names**
- The first and last points of a route take the name of the airfield they are placed on or moved to (within 3 km), and their number again when they leave it. A typed name never changes.

**DCS map**
- The Route Planner opens without waiting for its map tiles. When the DCS Olympus server stops answering, a tile is given up after 5 seconds, and after eight in a row the server is left alone for 5 minutes.

**Symbols**
- In the Display menu, symbols are drawn as NATO symbols or as silhouettes (a tank, a helicopter, a radar…) in a badge whose shape tells the side. The choice stays on the device and applies to exports; files do not change.

**A position that cannot be read**
- Coordinates, a heading or a distance that cannot be read stay in their field, with the reason below; the point does not move. Esc, or emptying the field, brings its value back.

**Phone**
- The search field opens below the mode bar (Waypoint, Ref., Read, Draw, Ruler) instead of behind it.
- From 480 px wide, a waypoint takes three rows instead of five.

### Flight Configurator

**Kneeboard**
- The Charts window shows a preview of each page of the chosen airfield, and the datacard window shows its pages.

### Briefing Generator

**Charts**
- The Charts window shows a preview of each page of the chosen airfield.

**Send to the Ready Room**
- Opened from a Ready Room, the Export window sends the chosen pages, as a single PDF, to the page of one of your upcoming missions. Sending again replaces it.

**Weather**
- The METAR assistant writes the QNH and the visibility on four digits and separates the phenomena; it reads the whole METAR of an HQ mission, and an unknown dew point stays empty.

**Typing on the page**
- With a mouse, a click anywhere in a block opens the nearest value, as in the Datacard Generator; the date and the time are typed on the page too.
- An empty value is offered on the page while the mouse is over the preview (*+ Operation*, *+ Situation*…). These labels are never printed or exported.

### Datacard Generator

**Weather**
- The METAR assistant of the Briefing Generator is available under the METAR field.
- *Take from HQ mission* fills the weather, date and time of the displayed card from the mission open in HQ; *Restore* brings the previous ones back.
- The METAR assistant writes the QNH and the visibility on four digits and separates the phenomena; it reads the whole METAR of an HQ mission, and an unknown dew point stays empty.

**Point names**
- The first and last points of the linked route follow the same rule as in the Route Planner when their position is typed.

**Archives theme**
- The empty lines of the times and of the tables are dotted in ink, like the other lines to fill in by hand.

### HQ

**Weather**
- The METAR of the mission starts with the ICAO code of the airfield most player groups leave from; without a known code, it starts with the date.

### Field Manual

**Easier to read**
- Section titles, tool descriptions and chapter subtitles are darker on paper and lighter on the dark bands.

## MP-V2.5.0 — 2026-12-23

41 updates since v2.4.0: a path to follow role by role, a calmer look with dark fields and a new *Chart room* theme, one *Open* and one *Save* for the whole work, and routes, times and departure bases that stay in step between the tools.

### All tools

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

**Easier to read**
- The save state is written in words under *Save*: *Never saved*, *Unsaved since 14:32* or *Saved at 14:32*; when the bar has no room left for the button names, it moves to a line below the bar. The orange dot and the home screen's stamp are gone.
- Texts that were too faint now read at 4.5:1 or more: the tool titles in the bar, the active tab of the bottom bar, the subtitles and stamps of the Soviet and Modern Eastern Bloc themes, and the section bands of the briefing preview.
- The Briefing Generator's fields and lists use Roboto Mono; the typewriter face stays in the briefing itself.
- The × buttons of the Briefing and Datacard Generators are outlined, rust only on hover.
- A field that takes a default value when left empty says so: *default: CAESAR-1*; in the Route Planner, the speed field keeps the number alone and its tooltip says *Default speed: 220 km/h*.
- In English, the home screen's footer, the package file names and an unlinked datacard's tag are in English, and the fourth theme is *Modern Eastern Bloc* everywhere; in French, the themes read *Cold War soviétique* and *Bloc de l'Est moderne*.
- Without a wing set in HQ, the briefing's title reads *BRIEFING*, with no placeholder wing name; an operation name that already starts with "Operation" is no longer doubled.

**Cleaner signs, easier to touch**
- The ░ sign is gone from the tools' subtitles, section titles, briefing pages and stamps; where it joined two names, a middle dot (·) takes its place.
- The bottom bar of the Briefing Generator, the Datacard Generator and the Route Planner uses line icons, like the top bar, instead of emoji.
- With a finger, check boxes and the Route Planner's route and reference points answer over 44 px; what they look like does not change.
- Opening a tool without entering anything no longer marks the work as *Never saved*.
- Screen readers announce a change of the save state.
- The last faint texts of the Soviet and Modern Eastern Bloc themes, in the Datacard Generator, the Flight Configurator and the Recon Station, now read at 4.5:1 or more.

**Easier on the eyes at night**
- In every tool, fields and lists are dark with light text, in all four themes; the paper look stays for the documents.
- The Briefing Generator's *Display* menu offers *Day* or *Night* for the briefing, like the Datacard Generator: at night the pages are dark with cream ink, and the PDF, the PNG pages and the kneeboard pages come out as you see them.

**A calmer, clearer look**
- Amber now marks only what you act on: *Save* is the one filled button of each bar, and the fold triangles, the active tab, the chosen options and the focus keep it; the other buttons, titles and labels are cream or light grey.
- One typeface less on screen: the typewriter face stays in the documents; tool names, section titles and labels use Oswald, the stencil face is kept for large titles, and field labels are no longer forced into capitals. Section titles are all in capitals, at one size, in every tool.
- The tool name at the start of the bar has a framed ▾ that opens the list of tools; on a phone too, the full name stays as long as it fits, and gives way to the initials (B·G) only when it does not.
- On a tablet held sideways, from 1024 px wide, every tool keeps its desktop layout: the Briefing Generator, the Datacard Generator and the Recon Station show the editor and the preview side by side, the Route Planner its list and the map; the bottom tabs start below 1024 px.
- The home screen is lighter: one pin per card, no tape, clip or dotted frame, a single *Declassified* stamp next to the title, and the six pictures share the same colour grading. Each card's button reads *Open the tool*; the tool's colour stays on its initials only.
- The Soviet theme uses a grey-beige paper instead of lemon yellow and army green instead of navy blue; the briefing's main band is brick, and the stamps stay red.

**A new theme: Chart room**
- Two new entries in the theme list, *Chart room · night* and *Chart room · day*: a navy or chart-white interface on a map grid, set in B612 and Barlow Condensed.
- In this theme, the home screen shows each tool with a line pictogram, and every tool's panel drops its frames and section numbers.
- When a home-screen card is narrow, as on a tablet in landscape, its *Open the tool* button moves under the status line and stays inside the card.
- The briefing page follows the theme: a three-column header with the date and time, the flights titled, frequencies and airfields in tables, the weather under the airfields and a one-line footer. It takes the interface's colour by default; *Display › Day | Night* still changes it, and the export follows *Display*.
- The datacard follows the theme too: no box frames, each title on a light band with a gold dot, the classification as a tag and a one-line footer. Like the briefing page, it takes the interface's colour by default; *Display › Day | Night* still changes it, and the export follows *Display*.
- In the briefing's radio annex, squadron and group names read as you typed them.
- Maps and route sheets keep their paper look for now.

**The tool list**
- In the list that opens from a tool's name, the Field Manual has a heading of its own, *Documentation*, and no longer looks like a Flight Leader tool.

**A path to follow, role by role**
- The home screen numbers each role's steps: the Mission Commander prepares the photos if needed, writes the briefing, then writes the final .miz in HQ; the Flight Leader configures the flight, plots the route, issues the datacard if needed, then hands the flight to the Mission Commander. The cards follow that order, and so does the tool list.
- Each step says *Done*, *To do* or *Next step*, and the role's tab counts the steps done; a step is ticked from your work and can be unticked or ticked by hand.
- A button next to *Open…*, on the home screen's bar, opens the DCS mission (.miz) without leaving the home screen, then shows its name; HQ can still open one itself.
- Under each tool's name, *Step N · XX ▶* leads to the next step; on a phone or a tablet, it is a button next to the name.
- On a phone, when the bar runs out of room, *Display* moves into the *⋯* menu, after the other settings.
- The tool list, under each tool's name, is also the checklist: each step shows its number and its state, each role its count; *Checklist*, on the home screen's bar, opens the same list.
- The datacard is a step *if needed*, like the photos: the Flight Leader counts three steps.
- The step to work on now reads *To do now* (no arrow), on the home screen and in the checklist; each step says, when hovered, what makes it done; the Flight Configurator's step is done as soon as a group has a name; opening a work file checks every step against the work again, and a step ticked or unticked by hand says so.
- *Clear everything*, a bin on the home screen's bar between the theme and the language, clears all the work, the Mission Commander's and the Flight Leader's, after asking; on a phone, it is in the *⋯* menu. Your templates, presets, settings and theatre stay; the open .miz is closed, and *Restore* brings the work back, not the .miz. If HQ has unsaved changes to the mission, the question says how many are lost.
- The Field Manual has a new page, *Preparing a mission: the minimum*: each step in one sentence, what it produces, and whether it is needed.
- The scroll bars of the side panels, previews and windows follow the theme, in every tool and in the Field Manual; on a touch screen, they stay the system's.

**Open and Save: the whole work**
- *Open…* and *Save*, in each tool's bar, open and save the whole work, as on the home screen; HQ keeps *Open .miz* and *Save .miz*.
- A tool's own files and the imports from other tools sit under *Import*, in the section that uses them: a route, or the routes of the briefing, HQ or a package, in the Route Planner's Route section, and layers in its Layers section; groups in the Flight Configurator's Groups section; datacards in the Datacard Generator; a briefing in the Briefing Generator's header.
- *Import* given a work file takes only what its button says, and leaves the rest of your work alone: the routes or layers you check in the Route Planner, the datacards you check in the Datacard Generator, the briefing in the Briefing Generator. It used to open the whole file.

### Briefing Generator

**Typing in the preview needs a mouse**
- Typing straight into the preview now needs a mouse or a trackpad. On a touch screen, touching a text of the preview opens it in the editor, so the on-screen keyboard no longer hides the preview.

### Datacard Generator

**No page for empty reference points**
- A datacard without reference points no longer gets a page 2 for their empty box alone: when page 1 is full, the empty box is left out.

**Typing in the datacard needs a mouse**
- Typing straight into the datacard now needs a mouse or a trackpad. On a touch screen, touching a value of the datacard opens it in the editor, so the on-screen keyboard no longer hides the datacard.

**Take-off, RTB and start-up**
- Take-off always follows the route's first waypoint and RTB its last. Start-up is typed and turns red when it does not come before take-off.

**Labelled times**
- A Times line follows the route waypoint that carries its label, and choosing a waypoint for a line labels it in the Route Planner. A time missing because of a leg without a speed says so.

**Times in the Navigation**
- The *Times* section is gone: under each waypoint of the linked route, the Route Planner's *Position* line (coordinates, heading, distance) and its time line (*Time*, padlock, *Time label*); *Take-off* and *RTB* stay on the first and last waypoints, and a typed time always goes to the route.
- *Start-up* heads the Navigation; times without a waypoint sit at its foot, under *Other times*.
- An orange stretch can be applied from the Datacard Generator (*Apply*).
- Fixed: the padlock clicked right after typing a time lost its click.

**Imported datacards**
- A datacard imported from a work file no longer lists twice the reference points the Route Planner already has.

**Route points as in the Route Planner**
- Navigation: the points are entered on the same rows as in the Route Planner, speed included, with the same default speed and speed margin. The arrows and the note of a point are gone.
- Printed navigation table: a speed column replaces the note column.

### Flight Configurator

**The routes' letters**
- Each Route Planner route offered to a group shows its letter in its colour, as on the Route Planner's map.

**Departure base and route**
- Picking a departure base moves the first point of the route onto it, in the Route Planner too; moving that point to another airfield changes the base of the route's groups. Distances and times are now those of the real departure.
- When a base and a route disagree in an older file, the Flight Configurator says so and offers to move the start.

**Default radio channels**
- A unit created in the Flight Configurator, or whose type changes, starts with the channels the mission editor sets by default for that type; they can be changed. A unit read from a mission keeps its own. Changing the type no longer asks for confirmation when the radios are still the defaults.

**HF radio**
- The HF radio of the Mi-24P and Mi-8MT, which the mission does not set, is greyed out.

**One way to import groups**
- *Import groups…* reads HQ's mission, the current briefing, a flight package or a work file; the three sources are always shown, in the Route Planner and the Datacard Generator too.
- A flight package brings its departure base and parking spots along with its route.
- *Import a configuration…* is gone.

**Loadout**
- *Copy to the other units of the group* gives the loadout, its settings and the equipment options to the units of the same type; *Restore* brings the previous ones back.
- A preset also keeps fuel, flares, chaff, gun and equipment options; older presets still change the stations only.

### HQ

**The Flight Configurator's departure on an existing flight**
- With the *Route* box, a flight already in the mission now starts where the Flight Leader set it: on a base, waypoint 1 becomes the stand's point and the units are placed on their stands. Without a base in the package, or without a free stand, the mission's departure is kept, and the report says so in plain words.
- Loading a package replaces any loaded package for the same group, with no warning; a package whose flights are all written leaves the list.

**A created flight without a route**
- A flight the mission lacks is created without a route when it starts on its stands: its only waypoint is its stand. The Flight Configurator no longer warns about a missing route for a group with a departure base.

**Where each group starts**
- The list of the mission's groups shows where each one starts from (airfield, FARP or ship) and how: on the stand, on the runway, on the ground or in the air.

### Route Planner

**A clearer route on the map**
- A new route starts with its leg boxes on *Minimal*; the routes you already have keep their setting.
- Your route is drawn in black ink on a cream outline, with its waypoints, minute ticks, turn arcs and leg boxes, on every background, in every theme and in the exported strip; the *Route line* and *Minute marks* settings are gone.
- On the *Paper*, *Dark paper* and *Topo* backgrounds, which already print the town names, the towns layer keeps its dots and drops its names.
- With leg boxes on *None*, each waypoint's name and time move clear of the route and of each other, with a thin leader line when they sit further from their point; a name longer than 16 characters is cut, in full in its tooltip. The heading and distance of each leg move aside the same way. *Minimal* and *Full* leg boxes are unchanged.
- Each route of the set has its own letter, A for the first, B for the second and so on, at the start of the route, in the route list and in the legend. Your route stays in black ink; each other route takes a colour and a line pattern of its own (ochre dashes, green dash-dot, plum dots, and so on), never red or blue.
- A *Routes* legend at the bottom left of the map lists them, with their line, letter and name; untick a route to hide it from the map until you tick it again or reload. It folds into a small tag, folded from the start on a small map.

**A quieter base map**
- *DCS map* is the default base map; *Topo* stays one of the choices.
- *Intensity*, under *Base map* in *Display*, softens the base map and its relief from 20 to 100%; the grid, routes, threats and labels keep their full strength.
- When the base map cannot be reached, a small neutral tag says *Base map unavailable: grid only* and why (offline, or no answer after 5 s) instead of a banner.
- The grid always carries a simple coastline: the game's own sea on Syria, Natural Earth elsewhere.

**Fewer buttons on the map**
- The + and − buttons are gone: zoom with the wheel, a pinch, the + and − keys, or a double click in *Read* mode. The search and *Map on the whole window* buttons keep their place.
- The sources and credits of the base map and its data sit behind a small *i* at the bottom right of the map.

**The DCS Battleground layer**
- Opened from a Squadron Ready Room, the Route Planner shows the server's DCS Battleground drawings as a read-only layer: points, zones, routes with their point names, circles, lines, borders, recon reports and missions, each with its author.
- In Read mode, an object's sheet shows its note, the links to a recon report's photos and a mission's tasks; ⟳ in the Layers section reloads the layer, which is never kept in the browser nor in the work file.
- Light colours of this layer, such as white or yellow, get a dark outline so that they read on the map.
- An object of this layer can carry images: the first one shows as a thumbnail in its sheet, and a touch opens them full size, where they zoom by pinching, a double tap, the wheel, a double click or the − and + buttons; an image that is gone shows as *Image unavailable*.
- On a phone, a tall sheet stays below the mode buttons.
- *Map on the whole window*, once pressed, reads in every theme, Chart room included.
- *Open a route or layers…* also reads a `dcs-layers-v1` layers file.

**Relief and imported layers**
- With Relief on, in Read mode, tapping or clicking a point of an imported layer (a point, a symbol, a recon report, a mission) opens its sheet again, as for an airfield; its zones, lines, routes and circles still show the ground elevation.

**Paper maps on every theatre we serve**
- *Paper* and *Dark paper* are offered on every theatre that has a paper map online, no longer only on Caucasus, Cold War Germany and Syria; on a theatre whose paper map is not online yet, they turn grey once tried and the map goes back to the DCS map.

**Cold War Germany on our DCS map**
- *DCS map* on Cold War Germany now shows our own captures of the game's F10 map, as on Syria, sharper up to the airfields; *Satellite* stays as it was.

**Legs without a speed**
- The default ground speed can be left empty. A leg without a speed takes the speed that meets the times at both its ends, written into the route and shown in italics; it turns red when one of its waypoints has no time.

**Times and labels in the Route tab**
- Each waypoint has a time line in the Route tab: its time, its padlock and a label (IP, TGT or your own). The map shows the label before the time (TOT for a TGT), the Navigation as a tag, and the Datacard Generator picks it up in its Times.
- The default speed moves above the waypoints and fills the speed fields: a typed speed is in bold, a computed one in amber italics. Legs in error are outlined in red, and several of them share one message.

**Times at hand**
- The orange and red speed banners, with *Apply*, now head the Route tab, under the default speed, and the Navigation, above its settings.
- The first and last waypoints carry the labels *Take-off* and *RTB*, set automatically and read-only, in the Route tab and the Navigation.

**Typing a waypoint's position**
- Under each waypoint and each reference point, a Position line shows its coordinates (MGRS), then the heading and distance from the previous waypoint; typing coordinates (MGRS, DMS, DDM or decimal), a heading or a distance moves the point.
- *+ Waypoint* adds a waypoint after the chosen one, or at the end; *+ Ref.* sits at the foot of the reference points. The *Add* box is gone.
- The column titles now head each waypoint and each reference point.
- The *Label* field under each waypoint is now *Time label*.

## MP-V2.4.0 — 2026-12-13
5 updates since v2.3.0: the coordinates of any point of the map in the Route Planner, the METAR assistant in English, HQ that reads the theatre from the mission and writes missing liveries, and faster close-up maps over Syria.

### All tools

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

### Briefing Generator

**The METAR assistant in English**
- In English, the METAR assistant now shows its fields and its buttons in English (*Calm*, *Speed*, *Gusts*, *Visibility*, *Clouds*, *Dew point*, *More*, *Insert into METAR*); they were left in French.
- Changing the language with the assistant open redraws it in the new language and keeps what was typed.

### Flight Configurator

**Out of beta**
- The README no longer marks the Flight Configurator as *Beta*.

### HQ

**Missions without a theatre entry**
- When a .miz has no separate theatre entry, as in some missions built by scripts, HQ now reads the theatre from the mission itself: it no longer opens them as *Unknown*, and the Flight Configurator accepts their groups.

**Liveries on units that have none**
- Applying a flight package now writes the livery even when the unit in the mission has no livery line yet; HQ used to warn and leave it out.

### Route Planner

**Coordinates of any point**
- Right-click the map, or long-press it on a touch screen, to open a bubble with that point's coordinates: MGRS to 10 digits, degrees and decimal minutes (as on the F10 map), degrees, minutes and seconds, and the ground elevation where Relief is on; each line has its *Copy* button.
- With a mouse, a strip at the bottom right of the map shows the MGRS under the pointer.
- On a narrow map, such as on a phone held upright, each coordinate takes two lines, so the bubble and its *Copy* buttons stay inside the map.

**Faster close-up maps over Syria**
- On Syria, the DCS map and the Satellite background ask for their close-up tiles (zoom 16 and above) only where they were captured, around the airfields and the detailed areas: scrolling at high zoom no longer waits behind requests for tiles that do not exist.
- What the map shows does not change.

## MP-V2.3.0 — 2026-12-10
16 updates since v2.2.0: share the work with a mission from a Ready Room, your own briefing templates, DCS Airfield Charts pages in the briefing, stores ranked by category in the Flight Configurator, and the Germany Cold War map as in DCS 2.9.32 with the Afghanistan map's airfields.

### All tools

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

**A dot when the work is not saved**
- An orange dot on *Save* shows work changed since the last work file saved or opened, on the home screen and in the Briefing Generator, Recon Station, Route Planner, Datacard Generator and Flight Configurator; HQ, whose *Save* writes the .miz, has none.
- The home screen says it in full, on a stamp: *Unsaved since 14:32*, *Saved at 14:32* or *Never saved*. A loaded Example is not saved.

**The work file carries your loadout presets and kneeboard pages**
- *Save* now also writes your loadout presets and the images of the kneeboard pages taken from Charts and from files. *Open* adds the file's presets to yours (a name already taken for the same aircraft keeps yours) and puts its kneeboard images back into this browser: the work moves to another browser or address without losing anything.
- Each kneeboard page weighs about half a megabyte in the file. Older work files open as before.
- A file that carries only presets or templates adds them and keeps the work.
- Presets or templates in a file that cannot be read are ignored and yours stay: the message on opening now says *unreadable, ignored*, no longer *started empty*.

**Share the work with a mission, from a Ready Room**
- When Mission Plan is opened from a Ready Room, the *Save* window gains *Share with the mission*: pick one of your upcoming missions where you are present, and the work file goes to that mission, kneeboard images included. The pilots signed up for it open it from the mission page with *Open in Mission Plan*, as *Open* would.
- Sharing again on the same mission replaces your earlier share. A share holds up to 10 MB and is deleted 30 days after the mission. Opened anywhere else, Mission Plan does not change.

**Germany (Cold War) as in DCS 2.9.32**
- The Germany Cold War map now has the airfields, stands, radio beacons and towns of DCS 2.9.32: 20 new airfields (Stuttgart, Ahlhorn, Bremerhaven, Lahr, Strasbourg Entzeim…), new stands on 73 airfields, the positions the game moved on 15 others (Gutersloh by 165 m), the runway of Worms now 06/24, and 73 more towns and landmarks on the map.
- Ten of the new airfields have today's ICAO code in the Datacard Generator.
- On Germany, Syria and Caucasus, the instrument landing beacons of an airfield now name their runway.
- The stand lists know five more aircraft types (A-4E-C, ATL2, Decoy, E-8 JSTARS, EA-6B Prowler); the C-130J-30 takes stands of 35 m, as in the mission editor.

**Afghanistan**
- The Afghanistan map now has its 26 airfields and their 1,381 stands, from pydcs: the Route Planner shows them, the Flight Configurator offers them as departure bases with their stands, and 21 of them have today's ICAO code in the Datacard Generator. They have no radio beacons yet.
- Routes on the Afghanistan map now go both ways with DCS, as on the other maps with a DCS projection: the Route Planner reads and writes them, the Flight Configurator and the Datacard Generator read a flight's route, and the Route Planner's headings there are grid headings.

### Briefing Generator

**Your own briefing templates**
- *Open ▾* gains a *Templates* heading: *Save as template…* keeps the frame of the current briefing — format, classification, airfields, radio plan, threats and missions (title, aircraft, subgroup, execution, notes); *New from a template…* starts a briefing from one, after confirmation.
- A template leaves out what dates a mission: operation, number, date, time, reference, cover, SITAC, METAR, objectives, targets, crews, and every image.
- Templates can be renamed and deleted. They travel in the work file: *Open* adds the file's templates to yours without removing any, and neither *Clear* nor an *Example* touches them.

**Charts from DCS Airfield Charts**
- The *Charts* section gains *+ Charts…*: it lists every airfield and heliport of the mission's theatre, the search narrows the list by name or ICAO code, and those without a chart yet are greyed out; pick one, tick its pages, and each becomes a chart of the briefing, named after the airfield and the page, its image kept in the briefing. The pages come from the suite's public host, as in the Flight Configurator's kneeboard.
- A row of the fourteen theatres at the top of the window shows the airfields of another theatre than the mission's, which carries a dot; the window always opens on the mission's theatre.
- The Standard format now has a *Charts* section too, after *Photos*: the same charts as the Advanced format, one page each at the end of the briefing.

### Flight Configurator

**Full fuel shows the rounded maximum**
- After a full tank, the fuel field in kg shows the same whole number as its note and its limit (10246 for the F-15E); the mission still gets the exact maximum.

**Stores by category, as in the DCS editor**
- Each station's list ranks its stores by category, in the DCS mission editor's order and names: BOMBS, AG MISSILES, ROCKETS, AA MISSILES, FUEL TANKS, PODS, then OTHER; *NO PYLON* stays at the top, ungrouped.
- A list of more than 12 stores has a search. When it also mixes two categories or more, it opens with a row of categories, ALL first: choosing one keeps only its stores, alongside the search.

**Every airfield in + Charts…**
- *+ Charts…* opens on the list of every airfield and heliport of the theatre, in alphabetical order, with how many have charts; those without a chart yet are greyed out. The search narrows the list by name or ICAO code, with no limit on the results.
- A theatre without any chart yet says so, where the window reported an unreachable host; the Briefing Generator's *+ Charts…* does the same.

### HQ

**A created flight faces its first leg**
- A flight that HQ creates on parking spots now faces the first leg of its route, as the DCS mission editor sets it; a flight without a second point keeps heading 0.

### Recon Station

**The photo goes to the briefing without a file**
- Export becomes Export ▾. *To the briefing* sends the annotated photo to the Briefing Generator, which opens and asks where to place it: a photo page in the Standard format, the documents of mission 1 in the Advanced format, or a new annex page when the briefing has no mission yet.
- The photo sent is a JPEG of at most 2,000 px on its longer side, titled with the target; *PNG image…* is the full-resolution export as before.

### Route Planner

**The briefing image says JPEG**
- In Export ▾, *Image for the briefing…* now shows JPEG beside it, the format the map is sent in; it said PNG.

**An airfield without a chart says so**
- On a theatre without any chart yet, touching an airfield in Read mode shows *No sheet*, where it said the sheet server was not responding.

## MP-V2.2.0 — 2026-12-06
57 updates since v2.1.0: the suite now works on a phone, the Route Planner gains relief, threats read from the game, a ground profile and real times, the datacard and the briefing are edited on the page itself, and the Flight Configurator knows every flyable aircraft of the game and builds kneeboards.

### All tools

**Build number on the hosted version**
- Between two releases, the bottom of the home screen shows the build number; a downloaded release shows none.

**Resize the editor and the preview**
- On a screen wider than 1,100 px, the Briefing Generator, the Datacard Generator, the Route Planner and Recon Station have a handle between the editor and the preview (or the map): drag it, or use the arrow keys; a double-click restores the original width. Each tool keeps its own width.
- The briefing preview scales down when the page no longer fits.

**Easier-to-read drop-down lists**
- Their header, the chosen line and the line under the pointer have stronger contrast in every theme.

**Aircraft types under their designation**
- Types are shown as F/A-18C rather than FA-18C_hornet; packages, missions and the work file still store the game’s type name.
- Type lists are grouped (helicopters, then planes) and can be searched.

**A toolbar that no longer scrolls on a phone**
- What does not fit moves into a “⋯” menu at its right end, last item first; the back arrow, the abbreviation, the file buttons and Display always stay.

**Back closes one level at a time on a phone**
- The back gesture or button closes an open menu or window first, then the tool, back to the suite's home screen; only from the home screen does it leave Mission Plan.
- The address names the open tool, so reloading reopens it. Pull-to-refresh is off.

**Easier to touch with a finger**
- On a touch screen, every button, list and field is at least 44 px tall and wide; with a mouse nothing changes.
- On a touch screen, the tool's name and its ▾ at the start of the toolbar are at least 44 px wide too.
- On a phone, fields use 16 px text, so the page no longer zooms in when you type (between 520 and 760 px wide, the Route Planner’s waypoint rows still use smaller text).

**Greyed-out commands say why**
- In the “⋯” menu, a command that cannot be used shows the reason under it, such as HQ’s Example when the Wing configuration is provided by another tool.

**Switch tools from the toolbar**
- The tool’s name or abbreviation at the start of the toolbar, with ▾, opens the list of tools in the home screen’s order, the open one marked; one more touch opens another tool, which keeps its work.

**Seven tabs at the bottom on a phone**
- In the Briefing Generator and the Datacard Generator, the editor’s tabs all fit at the bottom of the screen, seven of the same width, in both formats of the briefing; a tab that groups several sections shows each of them, foldable, without repeating its title.

**Switching tools: finishing touches**
- With the list of tools or “⋯” open, a touch on another menu of the toolbar opens it; the tool’s name follows a language change at once and screen readers hear the name shown.

**The tab bar steps aside for the keyboard**
- On a phone, while the on-screen keyboard is open, the tab bar at the bottom of the Briefing Generator, the Datacard Generator and the Route Planner hides, so the field you type in stays in view; in the Route Planner, a search on the map gets the whole height.

**The Squadron Ready Room family insignia**
- Every page of the suite carries the family's icon in the browser tab and when pinned to a phone's home screen.
- The default wing logo, in HQ and the Briefing Generator, is now the Squadron Ready Room insignia; a wing still on the former “WG” logo shows the new one and still counts as not set up.

**Fixed: “⋯” on very narrow screens**
- Below 345 px wide, after the toolbar was scrolled, “⋯” could end up off the screen; it now stays in view.

**Menus easier to read from the keyboard**
- In the toolbar's menus, the line reached with the arrow keys now has enough contrast in every theme.

**Menus: the “Delete” line stands out**
- In the Datacard Generator's and the Route Planner's menus, the “Delete” line under the pointer or reached with the arrow keys now turns red with dark text, readable in every theme.

**The “⋯” menu from the keyboard**
- The arrow keys move through the “⋯” menu, like the other toolbar menus.

**Export in one tap**
- With a list or a menu open, one tap on Export closes it and opens the export window, as the toolbar menus already did.

**Bottom tabs from the keyboard**
- On a narrow screen, the arrow keys move between the bottom tabs, and each tab is tied to its section for screen readers.

**Fixed: every file is read safely**
- In every tool, special keys such as __proto__ in a work file, a package, a route, a datacard file, a mission or what the browser kept are now ignored, as the Briefing Generator already did.

**Headings follow the game's north**
- True headings in the Route Planner, the Datacard Generator and the Flight Configurator are now grid headings, measured from the game's north like the mission editor's ruler; magnetic headings follow, so they match the cockpit compass. Away from the middle of a map they can change by several degrees (up to about ten on Germany Cold War); positions, distances and drawings do not change.
- On the Mariana Islands (WWII), Iraq and Afghanistan maps, headings stay geodesic.

**A lighter Mission Plan file**
- The Mission Plan file is about three times lighter (about 6 MB instead of 17) and opens about twice as fast; each tool is unpacked when you open it.
- It needs Safari or iOS 16.4, Chrome or Edge 80, Firefox 113, or later; an older browser shows a message instead of opening a tool.

**Radios and loadouts as in the game**
- Radio names and frequency ranges now come from the game's mission editor, as in Mission Tools: the UH-1H shows its single UHF radio, the Ka-50 its R-828 and ARK-22, and seventeen more aircraft types are known. The Mi-24P and Mi-8MT keep their HF radio.
- Loadouts follow the game too: more weapons and their names, and an empty “NO PYLON” choice where the game offers one; the F-4E's clean pylons are now called “NO PYLON”.
- The MB-339 PAN front view shows its outer stations 2 and 9.
- Stores the game's mission editor does not offer are no longer proposed; one already on a loadout stays, marked “(not offered by DCS)”, at 0 kg.
- Stations carry the names of the game's mission editor, in the Flight Configurator and on the datacard: on the Mi-24P, MSL, 1 to 4, L MG and R MG. The mission file still numbers them.

### Home screen

**The top bar fits on a phone**
- What does not fit, theme and language, moves into a “⋯” menu at its right end, as in the tools; the theme name is no longer cut.

**The Mission Plan insignia**
- The home screen shows the Mission Plan insignia beside its title — on a phone, as a seal on the title's corner — and the family's icon in the top bar; when the Squadron Ready Room opens Mission Plan, your wing's emblem takes its place.
- A *Squadron Ready Room family* line sits above the credits.

**Fixed: keyboard focus after choosing a theme**
- After choosing a theme from “⋯” with the keyboard, or closing the list with Escape, the focus goes back to “⋯”.

**Credits for the threats' figures**
- The credits name where the threats' figures come from: DCS World and pydcs, and Goldwolf's DCS Threats Guide for the Flak 38 ceiling; they were compared with [107th] Whiskey 188's DCS SAM Threat Guide and Goldwolf's DCS Threats Guide.

### HQ

**Dynamic Spawn enabled by HQ**
- The Dynamic Spawn window can now enable Dynamic Spawn on an airfield or FARP that lacks it, with the game’s stock aircraft list; the mission editor adds mod aircraft the next time it saves the mission.
- A base whose Dynamic Spawn is on but whose list lacks the template’s type gets that type added.

**Kneeboard pages from the flight package**
- A new “Kneeboard” checkbox writes the package’s pages into the mission’s kneeboard for each aircraft type of the group; importing again replaces them and leaves every other kneeboard file alone.

**No more “Application title” field in the Wing window**
- No tool used it; a Wing configuration that has one still opens and keeps it.

**Liveries of every aircraft type in the Wing window**
- The Wing window offers the game liveries of every aircraft type found in DCS (68 types), not only the four of the Flight Configurator.
- Its “Add a type…” list can be searched.

**Create a flight that the mission lacks**
- Tick “Create this flight in the mission”, pick the country (and the coalition if the package has none) and start in the air or on the ground at the route’s first waypoint.
- A flight without a route, or mixing helicopters and airplanes, is not created and HQ says why.

**Created flights start as the Flight Configurator set them**
- On their stands, cold or engines running, or at the route's first waypoint.
- A stand already taken in the mission is replaced by the nearest free one that fits, which you can change.

**Loadouts keep what the Flight Configurator does not set**
- Applying a flight package keeps the gun ammunition belt chosen in the mission editor and the restricted weapons as they were.

**Equipment options written to each aircraft**
- The options set in the Flight Configurator are written to each aircraft, in found and created flights; the mission's own options go to the Flight Configurator with the loadout.

**A warning before leaving with a mission open**
- The browser asks before the page is closed, reloaded or left: the mission is not kept after that.

**The Wing button keeps its place**
- The Wing button now always sits between Flight packages and Example, whether or not the wing is set up; until it is, the button stays highlighted.

**A clearer warning on a created flight**
- When a package creates a flight, a waypoint that pointed to a unit of the package’s mission is reported as removed, no longer as to be checked.

### Flight Configurator

**Fixed: the fuel maximum**
- In kilograms, the note and the refusal show the maximum fuel rounded to the kilogram, and typing that rounded maximum is accepted (the exact maximum is written).

**Preview a kneeboard page**
- Touch a page in the Kneeboard box to see it as it will go in the package; Previous and Next go through the group’s pages.
- The fuel, flares, chaff and gun fields of the Loadout box line up, whatever the length of their labels.

**A kneeboard for each group**
- The new Kneeboard box, under Groups, builds the pages each pilot will find in DCS: Briefing and Datacard pages (made at export), DCS Airfield Charts pages, images and PDF files.
- With at least one page, the package becomes a .zip that carries the pages as JPEG images; without any, it is the same .json as before.
- Pages from Charts and from files are kept in this browser, outside the work file.
- The Groups section folds like the other boxes.

**Every flyable aircraft of the game (75 types)**
- Any of them can be configured, imported and kept as a preset, not only the Mi-24P, Mi-8MTV2, F-4E and Mirage F1EE.
- What a type lacks is said on screen: no radio preset in the mission editor, radio band not checked, no loadout, no front view, no game livery.

**As many radio channels as the mission editor**
- Each radio offers as many channels as the mission editor writes for the type.

**Start from an airfield**
- Pick the departure base, the start (on the stand, cold or engines running; or at the route's first waypoint) and a stand for each aircraft, from a list or on the airfield map drawn by DCS Airfield Charts.

**Take-off mass like the DCS mission editor**
- Gun rounds count at the gun percentage, and so do the aircraft's equipment options (IR exhaust suppressors, extra armour, cargo door, water or MW-50 tanks, solo flight…), which you can now set for each aircraft.
- The gun field only shows on aircraft that have a gun (#6).

**Fold or unfold everything at once**
- In a group of two units or more, the icon at the right of a unit’s header folds or unfolds all the units of the group.
- The icon at the right of a group’s header folds or unfolds all the groups, now even when there is only one.

**A warning when exporting a flight without a route**
- HQ will not be able to create it if the mission lacks it.

**Folded groups stay folded**
- A group you fold, on its own or with Fold all, is still folded when you come back or reload.

**Fixed: countermeasure limits without chaff**
- For an aircraft that carries no chaff, such as the Mi-8MT, the limit now reads “max 128” instead of a formula with “chaff × 0”.

**The Kord on both doors is reported**
- A Mi-24P loadout received with something on both doors — from a file, a preset or a copy — now shows the conflict under both doors, like any other rule.

**Fixed: the chaff field of an aircraft without chaff**
- For an aircraft that carries no chaff, such as the Mi-8MT, the greyed chaff field now reads “not carried” instead of the flare limit.

### Briefing Generator

**Line breaks show on the briefing**
- A line break typed in a situation point, an objective, the threats note, a phase objective or notes, or a picture caption now shows in the preview, the exports and the print, as typed.
- Each situation point and objective is a box of several lines in the editor, which grows with its text.

**Aircraft names recognised in the radio plan**
- Every aircraft name the suite shows (F/A-18C, Mirage 2000C, AJS-37, Ka-50 III…) and every DCS type name is now recognised when typed in the radio plan; an aircraft with no known radio sets still shows none, and “Mirage” alone, which could be an F1 or a 2000C, is no longer taken for an F1.

**Send pages to the kneeboard**
- In the suite, the export window offers “Kneeboard”: the chosen pages go to the Flight Configurator’s selected group.
- The PNG export is described as a high-definition print (2,000 × 2,828).

**Aircraft types under their designation**
- Like in the other tools; the briefing still stores the game’s type name.

**The same radios as in the other tools**
- The radios offered for each aircraft are the same as in the Flight Configurator and the Datacard Generator (ten types had different radio names).
- Changing the aircraft of a radio plan updates the radios offered at once.

**Radio names picked from the suite’s list**
- The name of a radio in a radio plan is picked from the suite’s own list, with search, instead of the browser’s list; “Other radio…” still lets you type any name, and a name typed earlier stays.

**Fixed: a custom aircraft name hid the radio plan editor**
- A name such as “constructor” no longer stops the radio plan editor from showing.

**Restore after opening a briefing**
- Open a briefing… now offers Restore for 12 seconds, like the other tools: it brings back the briefing you had before.

**Fixed: briefing files are read safely**
- A briefing file, or a briefing kept by the browser, can no longer change how the page works through special keys such as __proto__.

**The briefing on the whole window**
- A button at the top left of the preview gives the briefing pages the whole window, at every screen size, and larger on a big screen; the same button or Esc brings the editor back. The export and the print are unchanged.

**Type in the briefing pages**
- A click on a text of the preview — the document line, a title, the narrative, a point of the situation, an objective, a step of a mission, a threat, a line of a table (target, airfield, frequency, pilot, channel, flight), the title or caption of an image — opens it for typing right there, as in the Datacard Generator, also on the whole window; Enter confirms a short text, Ctrl+Enter a long one, Esc cancels, Tab moves along the line, and the editor follows. Images, choices, a channel linked to the radio plan and computed values open the editor at their section. On a phone, touch a block, then **Edit**. The export and the print are unchanged.
- The operation title entered in the editor is now printed in the cover banner; left empty, the banner still shows the operation code.

### Route Planner

**The map on the whole window**
- A button under the magnifier hides the panel and gives the map the whole window, at every screen size; the same button or Esc brings the panel back.

**Changes made in another tool are always picked up**
- Coming back to the Route Planner, it reads again the theatre, units, heading settings, routes and flight groups that another tool changed, even when the browser did not tell it at the time; a change the Datacard Generator made to a route other than the active one is no longer overwritten.

**Ground elevation read exactly in every browser**
- The relief’s elevation tiles are read byte for byte, so browsers that blur what a page reads from an image (Brave, Firefox in private mode) no longer put stray points on the threat layer or a wrong figure under the pointer.
- Ground below sea level counts as 0 m everywhere, and the ground profile’s scale never goes below 0.

**Small fixes on a tablet and a phone**
- Turning a tablet between landscape and portrait keeps the map’s centre and zoom, with the Route Planner shown or not.
- When the map is too short for the Threats box (a phone held sideways), the box becomes the folded pill; its title is easier to read on a light map.
- The threats’ checked height gives 20,000 ft as 6,100 m, like the ground profile.

**Our map tiles, always current**
- On Syria, the DCS map and Satellite follow each new edition of our tiles without clearing the browser’s cache, and show each zoom level where it is served.

**Map strips for the kneeboard**
- Export ▾ › Map strips… draws each leg track up, to scale (1:50,000, 1:100,000 or 1:250,000), on A4 sheets: the map as shown, the route, its minute marks, its waypoints and grid north.
- The sheets go to the Flight Configurator’s kneeboard, or download as a .zip.

**Opens in Read mode**
- A tap on the map no longer adds a waypoint by mistake; choose Waypoint to lay the route.
- In Read mode, waypoints and reference points no longer move when dragged; choose Waypoint or Ref. to move them.

**Relief**
- New “Relief” option in the Display menu: the terrain as DCS sees it, shaded in relief over any base map, on Caucasus, Cold War Germany and Syria.
- With it on, the ground elevation is shown next to the mouse pointer (on a phone, tap the map in Read mode), in the altitude unit you chose; in Read mode, tapping or clicking an imported layer shows the elevation instead of the layer's details — untick Relief to read them.

**DISS-15 values for the Mi-24P and Mi-8MTV2**
- The Navigation section can show each waypoint’s DISS-15 values (forward or aft, left or right, in km from the first waypoint, map angle 000), with the north and the KM-2 value to set.

**Map controls for the finger**
- On a touch screen, zoom, search and the Point · Ref. · Read · Draw · Ruler modes are 44 px, and so is the handle between map and panel.

**Tabs at the bottom on a phone**
- On a phone or tablet, the map stays in view above the panel, which now has four tabs at the bottom of the screen — Route, Ref., Layers and Nav. — in the same bar as the Briefing and Datacard Generators; map and panel start at about half the screen each, and the handle still resizes them.
- Below 520 px wide, a waypoint row takes two lines, the name on the first, altitude, speed and reference on the second; with a finger, its text is 16 px.

**“Clear everything”, as in the other tools**
- In English, the button of the Clear window now reads “Clear everything”.

**Fixed: the map height after typing**
- On a phone, moving the handle while the on-screen keyboard is open no longer keeps the map small once the keyboard closes.

**Threats layer**
- A hostile SAM, AAA or radar symbol can be given its system, among the game’s 57 air defence systems; with Threats ticked in Display, the map shows where an aircraft at the checked height above the ground is seen and within firing range, masked by DCS’s relief, with the firing and detection ranges. On a theatre without relief, only the ranges are drawn.
- Where the route is seen at its planned altitude, it is outlined in yellow, and the navigation sheet says by which threat and over what distance.
- The checked height goes up to 20,000 ft (6,100 m) at least, whatever the ceilings; above a system’s ceiling, that system no longer tints.
- Ceilings now come from Whiskey 188’s DCS SAM Threat Guide, taken from the game’s files, for the systems it covers; otherwise from Goldwolf’s DCS Threats Guide.
- Seven more systems have a ceiling: Chaparral, Linebacker, Stinger, Igla and Igla-S, and the 55G6 Tall Rack radar, from Goldwolf’s DCS Threats Guide; the Tor M2 takes the Tor’s.

**More map while exporting or drawing on a phone**
- On a phone or a small tablet, the map takes the whole height while you frame an export or draw; the export buttons sit under the frame. Everything comes back when you finish.

**Threats: the height control on a phone**
- On a phone, the Threats height control sits at the bottom right, above the map credits, and starts folded: ± shows − and +, ‹ folds it again. Unticking Threats hides it.
- The Threats height control never sits over the map's mode buttons (Point, Ref., Read, Draw, Ruler). When the map is too short to keep it above the credits, it moves up just below those buttons, over the end of the credits; when even that does not fit, as on a phone held sideways with the ground profile open, it hides until the map is tall enough again. The threat zones stay drawn.
- The wide Threats panel no longer covers the zoom buttons, the search or the full-map button: when the map is too short for both, it becomes the small folded control at the bottom right.

**The map keeps its centre when it grows**
- On a phone, the map keeps the same centre when it takes the whole height to export or draw, and when it comes back.
- Going to another tool and coming back no longer moves the map.

**Ground profile under the route**
- New “Ground profile” option in the Display menu, on Caucasus, Cold War Germany and Syria: a strip under the map shows the ground under the chosen route, read in DCS, and a straight line from each waypoint to the next at its planned altitude; ▾ folds it.
- For each leg, the strip and the navigation sheet give the highest point under the route and a safety altitude (the highest ground within 5 NM, plus 300 m); both are indications, without warnings.
- With Threats ticked, the strip also shows in red where an aircraft is seen and within firing range, up to the ceiling, and marks under its axis where the route is seen; hovering over or touching it shows the distance, the ground and the threats that see that point, and the same point on the map.
- A slider on the right of the graph sets its top, up to 20,000 ft: higher to see the threats up to their ceiling, lower to look at the ground up close; AUTO goes back to the automatic scale, as each new route does. It is absent when the graph is too low.
- The bottom of the graph now sits just under the lowest ground or point drawn, by a small margin, instead of 500 m below it rounded to the step; altitudes read above sea level.
- The legend now sits next to the title whenever it fits, on a second line under it otherwise, instead of being hidden on a narrow strip; it is hidden when the strip is folded. The unit of the vertical axis is read on its top graduation (“3,000 m”) and no longer overlaps the first waypoint’s name.

**Real times on the route**
- In the Navigation section, touch a waypoint's time to type a real time (in the datacard's time reference): the other waypoints' times follow from the route's speeds, the map shows times instead of elapsed time, and the total adds the arrival time.
- A padlock keeps a time fixed. When two fixed times cannot both be met at the route's speeds, the later one turns red with ⚠ and the panel says by how much; exports show plain times, and ask first if a red time remains.
- When two fixed times cannot both be met, the Route Planner works out the speeds that would meet them, within a margin set next to the ground speed (±15 % by default): the legs turn orange with their recommended speed, and Apply writes those speeds into the route — and into the mission.
- A padlock inside each speed field keeps that leg's speed as it is; beyond the margin, or with every speed locked, the time turns red and the panel says why.
- The Route Planner no longer misses a route that the Datacard Generator has just written: it reads the stored route again when it is shown, and never overwrites a newer one with its own older copy.

**Waypoint rows for the finger**
- On a touch screen, a waypoint's number and its × are at least 44 px, so a missed tap no longer deletes a waypoint.

**Turns drawn to scale**
- Choose a bank angle (15°, 30° or 45°) in the Navigation tab: each turn shows its arc and where to start turning, from the leg's ground speed; the navigation table gives the turn's radius and lead distance.
- Timings are unchanged (point to point).

**Paper base maps**
- Two new base maps in the Display menu, “Paper” and “Dark paper”, on Caucasus, Cold War Germany and Syria: a vector map with towns, roads, rivers, forests and relief, under the Route Planner’s own grid; with Relief ticked, DCS’s relief replaces the map’s own.
- The image for the briefing keeps it. On another theatre, or in a browser that cannot draw it, both lines are greyed out.

**Sharper DCS map over Cold War Germany**
- Where the finest DCS map tiles are missing, the map now shows the next level down instead of a blurred, much coarser one.

**Freehand lines**
- In Draw mode, choose Line, then Freehand in the hint bar: drag to draw. With a finger, one finger draws and two fingers move and zoom the map.
- Each stroke becomes an ordinary line, simplified, with the usual colour, width and type; it is edited and exported like any line.

**Draw mode for the finger on narrow phones**
- On a touch screen below 440 px wide, the drawing tools sit on two rows, each at least 44 px; below 400 px, the mode buttons no longer cover the zoom buttons.

**Our own DCS map over Syria**
- On Syria, the DCS map and the Satellite background now show our own captures of the game's F10 map (up to zoom 15, enlarged beyond), with today's airfields; outside the captured area they show nothing.
- Other theatres are unchanged.

**Threats from the game itself**
- The firing and detection ranges, the ceilings and a new floor of each air defence system now come from what DCS World declares; below a system's floor, the tint no longer shows it.
- The threat sheet and the Field Manual table give the floor.

**Threats: a smoother bottom to the zone**
- Behind a nearby rise, the bottom of a threat's zone no longer climbs and drops in a saw-tooth, on the map and on the ground profile: the line of sight now starts from the launcher's exact position and follows the ground smoothly between elevation points. Checked against DCS on three sites, the layer stays on the cautious side.

### Datacard Generator

**One rule for editing on the datacard**
- When the editor is beside the preview, a click anywhere in a box opens the nearest value in place, on its text or beside it, in every box: the group fields too (name, callsigns, board numbers, frequencies, channel names and modulations), which say they are shared with the Flight Configurator, and the coordinates; a choice list opens as a list on the cell.
- The title of a box opens its section in the editor, to add, remove or move a row. A calculated value does not open: a tooltip says where to change it.

**Edit the lists on the datacard, and the datacard on the whole window**
- When the editor is beside the preview, a click on a text cell of a list — crew, navigation, reference points, radios, airfields, mission steps, threats, loadout — edits it in place, like the simple values; the outline shows the cell, and Tab moves to the next cell of the row.
- A button at the top left of the preview gives the datacard the whole window, at every screen size, and larger on a big screen; the same button or Esc brings the editor back.

**Changes made in another tool are always picked up**
- Coming back to the Datacard Generator, it reads again the theatre, units, heading settings, routes and flight groups that another tool changed, even when the browser did not tell it at the time.

**Send pages to the kneeboard**
- In the suite, the export window offers “Kneeboard”: the chosen pages go to the Flight Configurator’s selected group.
- The PNG export is described as a high-definition print (2,000 × 2,828).

**DISS-15 values on Mi-24P and Mi-8MTV2 datacards**
- New “Heading / distance + DISS” display: each waypoint’s DISS-15 values next to heading and distance; the block title tells the map angle, the north and the KM-2 value.

**Runways into the wind**
- The airfield's runway list marks the runway into the wind and those with a tailwind, from the Weather box; a runway chosen with a tailwind of 1 kt or more is flagged under its row.

**Take-off mass like the Flight Configurator**
- Gun rounds and equipment options count.

**Any of the 75 types on a crew line**
- From the same grouped list with search, on a free datacard too.

**The folded Radio section shows its channel count**
- Like the other sections, it says how many channels the datacard prints.

**“For the whole mission” marks only Heading and Variation**
- In the Navigation settings, these two are shared with the Route Planner; Display stays per datacard.

**Fixed: a free card kept its last aircraft**
- When every crew line of a free card goes back to “to pick”, the Aircraft and Count fields empty instead of keeping the last aircraft found.

**Edit on the datacard itself**
- With the editor beside the preview, click a simple value on the datacard (header, objective, times, weather, fuel, notes) to change it in place: Enter confirms, Esc cancels, and the editor follows.
- A list (crew, navigation, radios, airfields…) opens its editor section at the clicked row; on a phone, touch a box and then “Edit”.

**Airfield beacons**
- On Caucasus, Cold War Germany and Syria, a “Beacons — airfields” block lists the game's beacons of the departure, arrival and alternate airfields (NDB, RSBN, PRMG, TACAN, VOR, DME, ILS), after the reference points.

**Times from the route**
- A Times row can follow a waypoint of the linked route: its time is computed, can be typed and locked, as in the Route Planner; “Take-off” follows the first waypoint once the route has times.
- With route times, the TOS column of the navigation is computed (to the nearest minute) and can be typed too.
- A time the route's speeds can meet within the margin shows in orange; apply the speeds in the Route Planner.

### Field Manual

**Route Planner: the Threats pill**
- The page says the Threats box becomes a pill whenever the map is short or narrow.

**The kneeboard**
- The Flight Configurator, HQ, Briefing Generator and Datacard Generator pages explain the kneeboard, and the Flight Configurator plate shows its box.

**Links in the manual’s ink**
- Links in the text take the manual’s ink instead of the browser’s blue; the Route Planner and Flight Configurator drawings show the new behaviour.

**DISS-15 explained**
- The Route Planner and Datacard Generator chapters explain the DISS-15 values; the Flight Configurator drawing shows the fold icon on a single group.

**The HQ screen drawn with the Wing button in its place**
- The two drawings of the HQ screen show the toolbar in its new order.

**The home screen drawn with its insignia**
- The two drawings of the home screen show the insignia and the family's icon.

**The phone drawing of the home screen in the right order**
- The title plate now sits under the toolbar buttons, as on screen.

**Threats**
- The Route Planner page explains the threats layer and lists the game’s air defence systems with their ranges and ceilings.

**What needs the network**
- The index's introduction and the *Open Mission Plan* page say exactly what is loaded from the network: the Route Planner's map backgrounds, relief (and with it the ground profile and the threats' terrain masking) and airfield chart sheets, and the Flight Configurator's airfield maps and kneeboard chart pages.

**Easier to touch, and in English**
- On a touch screen, the entries of the contents are at least 44 px tall.
- In English, the *Where to start* plate of the index is announced in English.

### For maintainers

**Unused screenshots removed**
- `docs/screenshots/` keeps only the README's images; the README's home screen and Briefing Generator screenshots show the current insignia.

**A read-only "Mission Map" build of the Route Planner**
- `python3 build_route_planner.py --profile mission-map --out <file>` builds a separate page from the same source: routes can be read and drawn on but not edited (no Save, Export, Clear, Theme, Point and Ref. modes, no Route, Ref. and Nav. sections, no phone tab bar), it opens on its own, and it offers a small programming interface, `window.RPMM`, to the page that embeds it. It keeps its own saved state, apart from the suite's. `--add-css`, `--add-js` and `--title` add that page's own blocks. The hosted suite and its files are unchanged.

## MP-V2.1.0 — 2026-11-16
A small release after v2.0.0: the Field Manual now draws every screen of the suite, and a few fixes in HQ and the Route Planner.

#### HQ
- When the Wing configuration is provided by another tool, the Wing window shows it read-only, with a note saying where to edit it; Import, Reset and the Example are then off, Export still works. The custom liveries and default liveries boxes fold like the squadron cards, closed when the page opens.

#### Route Planner
- **Open ▾ › Open a route or layers…** now says that it also reads CombatFlite layers (.cf).
- In Read mode, an airfield inside a CombatFlite zone opens its chart sheet again, instead of the zone's sheet.

#### Field Manual
- Every tool chapter, and the home page in "Where to start", now opens its gestures with a drawing of the screen: numbered bubbles point to each area, and the numbered legend below says what it does; on a phone, a tall version of the drawing. The windows without a drawing (HQ's Wing, flight packages, Dynamic Spawn) keep a short text after the legend. The build checks that every label drawn exists in its tool.
- The manual's top bar now has Index and Contents: Contents opens a panel listing every page and its sections, one touch away; each chapter ends with the previous and next chapters. The in-page Index button is gone, and Mission Plan's back button says, in its tooltip, that it leads to the Mission Plan home.

## MP-V2.0.0 — 2026-11-15
Mission Plan v2 is one suite with one version number. The home page is now the only way in: a tool opened on its own shows a line pointing to it. All your work lives in one work file that **Save** writes and **Open** reads back. The suite follows a circuit: the Mission Commander prepares the mission (HQ, Briefing Generator, Recon Station), the Flight Leader prepares the flights (Route Planner, Datacard Generator and the new Flight Configurator), and the flights go back to the mission in HQ. The suite is now under the GNU AGPL-3.0 licence.

#### All tools
- **One work file** for the whole suite: **Save** in any tool, or on the home page, writes the briefing, recon, groups, routes, layers, datacards, theatre and settings into one `.json`. **Open… › Open a work file…** brings it all back, and **Restore** undoes it for a few seconds. A part of a file that cannot be read is reported. The Wing configuration and the mission open in HQ are not part of it. Old briefing, datacard, route and configuration files still open.
- **One example mission**, STEPPE WIND over Cyprus, loaded from the **Example ▾** menu of the home page, which has two lines: the Mission Commander line fills the Briefing Generator and Recon Station, the Flight Leader line fills the Route Planner, Datacard Generator and Flight Configurator. The tools no longer have this menu. It follows the interface language and keeps your units and heading settings. HQ keeps its own **Example** button, which loads a demonstration wing.
- **Groups are shared** by the Flight Configurator, Route Planner and Datacard Generator: create, rename or re-route a group in one and the others follow. A DCS group is now called a group, not a flight; a flight package is still a flight package. Deleting a route removes it from the groups that follow it, removing a group removes its datacard, and a route you named is never replaced by an imported one.
- **HQ mission line**: when a mission is open in HQ, the Briefing Generator, Flight Configurator, Route Planner and Datacard Generator show a line under the toolbar with its date, start time and file.
- **One top bar** in every tool, the Field Manual included: the tool's name and purpose, the file buttons in one order (Open, Save, Import, Export, Example, Clear) with one icon each, then the settings and a drawn language flag. When space runs short the bar gives up, in this order, the decorative stamp, list labels, the Display label and the button labels. On phones the file buttons come first. Buttons are 44 pixels high, contrast is readable in every theme, and the keyboard focus is visible.
- **The same words everywhere**: **Open** and **Save** for the tool's own file, **Import** and **Export** to exchange with another tool or make the final document, **Clear** to empty a tool. In the Flight Configurator, Route Planner and Datacard Generator, Clear empties groups, routes and datacards after one confirmation.
- **Every file asks for its name** first, with the usual name filled in. A document keeps one name whatever the format, and kneeboard PNG pages have one size, 2000 × 2828, in the Briefing Generator and the Datacard Generator. On tablets, files open the share menu.
- **One message style**: a single toast at the bottom, green for success and red for errors, which stay at least five seconds. Errors are in plain words.
- **One way to confirm and fold**: questions open in the suite's own window and their button says what will happen. Loading the example or a file over your work offers **Restore** instead of asking. Sections fold with the same arrow, a folded section shows a one-line summary, and each tool remembers what you folded. **Fold all** is an icon in each section header.
- Every drop-down list works the same: a search field on long lists, keyboard navigation, placement above the on-screen keyboard. “Side” is now “Coalition”.
- **Radios** are named and ordered as DCS does (A-10C II, C-130J, M-2000C, OH-58D, Gazelles, F-15E, AV-8B); the Mirage F1CE and F1BE have their own radio names and bands (TRAP 136 and 137B), like the F1EE.
- The language you choose in one tool carries over to the others. **Ctrl+S** saves in every tool.
- **Magnetic variation follows DCS** for every date: the IGRF model up to 1984, the WMM 1985 for 1985, then each year uses the previous five-year WMM file.
- An import window says when a file cannot be read. On phones and tablets, the on-screen keyboard no longer hides the bottom of the open tool.

#### Landing page
- Two frames, **Mission Commander** and **Flight Leader**, with smaller cards. **Open**, **Save**, **Example ▾** and the Field Manual are in the top bar. The open tool takes the keyboard focus, so Ctrl+S reaches it.
- The foot of the page shows the suite's version, its name and the licence. On a new browser profile, the page and its example follow the browser's language.
- The credits name the embedded fonts and their licences (SIL OFL 1.1, Apache 2.0), whose texts are in the repository (`fonts/`); html2canvas and JSZip are credited too.

#### HQ
- **Example** loads a demonstration wing (Task Force Kestrel, three squadrons); your own configuration is kept and **Restore** brings it back.
- The mission is shared with the other tools only while it is open in HQ; after a page reload HQ starts empty.
- The page is laid out around the mission: **Open .miz**, **Save .miz**, **Flight packages** and **Wing** in the top bar. Changes add up, with a counter, and **Save .miz** checks the mission and downloads it once. **Discard** takes it back to how it was when opened or last saved. **Clear** removes the open mission, with a warning if changes are not saved.
- **Flight packages**: export groups of the loaded mission (route, radios, loadout, livery) and apply packages to a mission. Each group is found by its name and side; you choose what to apply, and a report lists what was written. A group may mix aircraft types. Packages are recognised by content, not file name. The HF radio of the Mi-24P and Mi-8MT, which missions do not preset, is skipped. Applying a package the mission already carries says there is nothing to change.
- **Dynamic Spawn**: make a single-aircraft group a template and link it, in three steps, to bases of its coalition that already have it enabled; a panel lists each base offering it.
- **Delete groups** from the mission: review what still points to them, then save without them. Triggers, tasks and scripts that name them are listed, not changed.
- **Wing configuration**: pick each squadron's aircraft from the game's 75 flyable types, with “Other type (mod)…”; add custom liveries and a default livery per type. A configuration the browser refuses to store now says so. Radios are named and numbered as in the cockpit.

#### Flight Configurator
- **New tool.** A Flight Leader prepares a group and exports it as a flight package that HQ applies to the mission. Each aircraft has its own type, so a group can mix types.
- **Radios**: every radio of the aircraft, with the bands of the game (the Mi-24P's R-863 goes up to 399.9 MHz), up to five frequencies for the Mi-24P and Mi-8MT HF radio, and a box on each channel to print it on the datacard.
- **Loadout** built on the aircraft's front view, with the rules of Mission Tools' Loadout Editor: a weapon that cannot go with the rest is greyed out. Sliders for fuel and gun, flares and chaff within the aircraft's capacity, and an estimated take-off weight. Keep your presets under **My presets**: Open, Example and Clear never touch them.
- A **Route** block shows the Route Planner's route for the group as a paper sketch, with each leg's magnetic heading and distance.
- **Import** reads the mission in HQ, a briefing or a flight package, with Side, Type and Name filters. A flight package carries the date and theatre of the mission.
- The theatre is picked in the top bar and shared with the Route Planner and Datacard Generator.

#### Briefing Generator
- **Standard** (one mission page plus photo pages, now the default) or **Advanced** (eleven sections) is chosen in **Display ▾**. Empty fields hint at what to type instead of showing sample values.
- The briefing opens on a **Header** (operation, mission, date, time in Zulu); classification and reference move to the last section, folded. The time is printed in Zulu beside the date, on the briefing and on the datacard.
- **Export** is one window: format, pages and file name. **Take from HQ mission** in the METAR assistant takes weather, date and start time from the mission open in HQ; the tool's own `.miz` import is gone. A `.miz` the assistant cannot read shows a message in the interface language.
- **Open** only accepts a briefing; any other file is refused and your briefing is kept. The Wing tab no longer imports the wing configuration: HQ is where it is set.
- In Standard, aircraft are picked from the game's list. The map image can come from the Route Planner. On the printed briefing, the classification stamp no longer covers the reference line.

#### Recon Station
- **Example** loads a demonstration photo with markers, shapes, magnifier and info block (USDA NAIP aerial image, public domain). **Open ▾**, **Save**, **Export** and **Clear** are in the top bar.
- It shows the Wing logos set in HQ by itself, and still lets you add your own. Empty mission, date and classification fields come from the current briefing.
- Classification uses the Briefing Generator's six levels. A value too long for the info block is drawn smaller, then cut with “…”. Messages no longer cover the drawing bar, and the image stays when you switch language.

#### Route Planner
- **Several routes**, one per group, in a route list; the others are drawn faintly. **Import** (the mission in HQ, a briefing, a flight package `.json` or `.zip`) turns groups into routes with Side, Type and Name filters, bringing their aircraft, radios, loadouts and liveries.
- **Ruler** mode: tap to measure segment by segment, with heading, distance and total; taps snap to waypoints, reference points and airfields.
- **Groups…** picks the groups that follow a route, or creates one. **Save** is a menu (selected route, all routes); **Clear** lets you pick what to clear.
- **Display ▾** holds the base map and the units; **Export ▾** exports the image for the briefing or the Route Tool file.
- Each route keeps its theatre; switching theatre hides the routes of the others, and they return with it. Theatre, units and course settings are shared with the Datacard Generator.

#### Datacard Generator
- **One datacard per group**, shared with the Flight Configurator and Route Planner. A group's name, coalition, aircraft and radio frequencies follow on either side. **+** creates a group, “…” offers a free card, and earlier datacards open as free cards.
- One **Group and crew** box: the group, then one card per aircraft (callsign, type, board number, pilot). When every aircraft has a type, the header reads “2 × Mi-24P · CAS”. Rarely used sections start folded.
- The datacard keeps all its blocks, even empty ones, so it can be filled in by hand.
- **Import** reads the mission in HQ, a flight package, a briefing, a route or all routes at once, one datacard each, with filters; you pick the radio channels, and HQ's date, time and weather come with them.
- **Airfields** are picked from the theatre's list, filling the runway, tower frequency and ICAO code.
- The navigation is the route's: a waypoint changed here changes in the Route Planner. Fuel and take-off weight come from the Flight Configurator, and changing the mass unit converts them.
- A group's datacard shows the Flight Configurator loadout as a table, one line per station.
- **Display ▾** holds Day | Night (Jour | Nuit in French) and the units. Export is one window.

#### Field Manual
- **Rewritten as a how-to**: a “Where to start” page with the two roles, the order of the tools, a map of what each tool takes and gives, the work file and the common gestures; then one chapter per tool.
- New **Flight Configurator** chapter, and every chapter updated.

#### For maintainers
- **Releases are published by a workflow.** Pushing a branch `release/MP-V<x.y.z>` with the release text, the files and a manifest runs six checks, then creates the release and its tag. A branch `release/essai-<name>` runs the same checks and creates nothing.
- Finished branches are deleted by a daily scheduled workflow once they are seven days old.
- The tags `v2.0.0`, `v2.1.0` and `v2.1.1` are from the former Briefing Generator.
- The repository no longer ships one wing's configuration file, nor six squadron logos that no tool used.
- **Licence**: from this release, DCS Mission Plan is licensed under the GNU AGPL-3.0-or-later instead of MIT: any use, commercial included, must publish its source under the same licence, hosted services included. An additional term (section 7(b)) requires every interface to keep the credit line *Based on Mission Plan by MirabelleBenou and the 4th VEAW virtual wing*, shown at the bottom of the landing page. Releases up to v1.24.0 remain under MIT. The pydcs tables (LGPL-3.0-or-later) and Goldwolf's drawings keep their own terms.

## Before v2.0.0 — one version per tool

### Mission Plan — landing

- Operational **"situation board" landing page** that embeds the live tools (HQ, Briefing Generator, Recon Station) in isolated frames and stages the upcoming ones as *Coming soon*.
- **4 themes** (Cold War NATO / Soviet, Modern NATO / Eastern Bloc) and **FR/EN** carried across the whole suite from the board.
- **Online and offline** — published as a hosted page and as a single offline HTML file.
- **Tablet & mobile** first-class target (touch, drag, rotation-safe).
- Wing configuration shared automatically across embedded tools.

#### `v1.24.0`
##### Added
- Embeds **Field Manual v1.3.0** — a Route Planner chapter (see below).
##### Changed
- Embeds **Route Planner v1.13.1** — airfield chart sheets say they are loading and fetch their other pages in the background (see below).

#### `v1.23.0`
##### Added
- Embeds **Route Planner v1.13.0** — tap an airfield or heliport in Read mode to open its chart sheet (see below).

#### `v1.22.0`
##### Added
- Embeds **Briefing Generator v2.6.0** — an optional radio name and channel on each frequency of the quick brief (see below).
##### Changed
- The board shows its tools in a new order: HQ, Route Planner, Briefing Generator, Datacard Generator, Recon Station, Field Manual.

#### `v1.21.1`
##### Changed
- Embeds **Route Planner v1.12.1** — a *Display* menu, and the map stays fixed below 1,100 px wide in every orientation (see below).

#### `v1.21.0`
##### Added
- Embeds **Route Planner v1.12.0**, **Briefing Generator v2.5.0** and **Field Manual v1.2.4** — send the framed map view from the Route Planner to the briefing (see below).
- The board relays the map image from the Route Planner to the Briefing Generator, in memory only.

#### `v1.20.0`
##### Added
- Embeds **Route Planner v1.11.0** — NATO military symbols (APP-6) in drawn layers (see below).

#### `v1.19.1`
##### Fixed
- Embeds **Briefing Generator v2.4.7** — neutral example reference, and remove buttons that stay inside editor rows (see below).

#### `v1.19.0`
##### Added
- Embeds **Route Planner v1.10.0** — Flappie's navigation chart as a background on the Caucasus, and DCS map tiles served from a public host before DCS Olympus (see below).

#### `v1.18.1`
##### Changed
- Embeds **Route Planner v1.9.1** — the map/panel divider also in short landscape windows (see below).

#### `v1.18.0`
##### Added
- Embeds **Route Planner v1.9.0** — the DCS map can come from a tile mirror on the hosting server, with DCS Olympus as fallback (see below).

#### `v1.17.1`
##### Fixed
- Embeds **Route Planner v1.8.1** and **Datacard Generator v1.5.1** — magnetic variation before 1985 like DCS (see below).

#### `v1.17.0`
##### Added
- Embeds **Route Planner v1.8.0** and **Datacard Generator v1.5.0** — magnetic headings computed like DCS (see below).

#### `v1.16.1`
##### Changed
- Drop-down lists in the tools' forms follow the UI theme too — no more white system menus on tablets (see below).
- Embeds **Briefing Generator v2.4.6**, **Datacard Generator v1.4.2**, **Recon Station v1.1.1** and **Route Planner v1.7.1**.

#### `v1.16.0`
##### Added
- Embeds **Recon Station v1.1.0** — annotations drawn by touch (see below).

#### `v1.15.0`
##### Added
- Embeds **Route Planner v1.7.0** — orbits, kill boxes, curves, FLOT and corridors by touch (see below).

#### `v1.14.0`
##### Added
- Embeds **Route Planner v1.6.0** — touch drawing in layers, resizable map in portrait (see below).

#### `v1.13.0`
##### Added
- Embeds **Route Planner v1.5.0** — DCS towns and map search (see below).

#### `v1.12.0`
##### Added
- Embeds **Route Planner v1.4.0** — CombatFlite layers (see below).

#### `v1.11.0`
##### Added
- Embeds **Route Planner v1.3.0** — leg boxes, ground speed and minute marks (see below).

#### `v1.10.0`
##### Added
- Embeds **Route Planner v1.2.0** — DCS Route Tool import and export (see below).

#### `v1.9.1`
##### Changed
- Toolbar drop-down lists follow the UI theme on the board and in every tool — no more white system menus on tablets (see below). Released together with v1.9.0.
- Embeds **Briefing Generator v2.4.5**, **Datacard Generator v1.4.1**, **HQ v0.1.1**, **Recon Station v1.0.1** and **Route Planner v1.1.1**.

#### `v1.9.0`
##### Added
- Embeds **Route Planner v1.1.0** — typed waypoints, reference points, place names, DCS airfields (see below).
- Embeds **Datacard Generator v1.4.0** — reference points block (see below).

#### `v1.8.0`
##### Added
- Embeds **Route Planner v1.0.0** — lay a route on a map and send it to the datacard (see below).
- Embeds **Datacard Generator v1.3.0** — imports a route from the Route Planner (see below).
##### Changed
- Six tools on the board: **Route Planner** joins the live tools, before Recon Station; the *Coming soon* row is gone.
- Cards appear in reading order, and each card tilts its own way on hover.
- Embeds **Briefing Generator v2.4.4**.

#### `v1.7.0`
##### Added
- Embeds **Datacard Generator v1.2.0** — waypoints placed by heading and distance (see below). Released together with v1.5.3 and v1.6.0.
##### Changed
- Embeds **Field Manual v1.2.3**.

#### `v1.6.0`
##### Added
- Embeds **Datacard Generator v1.1.0** — navigation coordinates (see below).
##### Changed
- Embeds **Briefing Generator v2.4.3** and **Field Manual v1.2.2**.

#### `v1.5.3`
##### Fixed
- Embeds **Datacard Generator v1.0.2** — back to the validated layout (see below).

#### `v1.5.2`
##### Fixed
- Embeds **Briefing Generator v2.4.2** — sharp logos in PNG export (see below). Released together with v1.5.1.

#### `v1.5.1`
##### Fixed
- Embeds **Briefing Generator v2.4.1**, **Datacard Generator v1.0.1** and **Field Manual v1.2.1** — real bold headings and sharper PNG exports (see below).

#### `v1.5.0`
##### Changed
- Embeds **Briefing Generator v2.4.0** — map, threats and targets in the quick brief, targets in the full brief, overflow pages (see below).
- Embeds **Field Manual v1.2.0** — Briefing Generator chapter updated for v2.4 (see below).

#### `v1.4.0`
##### Changed
- Embeds **Field Manual v1.1.0** — Datacard Generator chapter, zoomable images and diagrams, more readable colours (see below).
- Embeds **Briefing Generator v2.3.2** — the quick-brief editor follows the language switch (see below).

#### `v1.3.0`
##### Added
- **Datacard Generator** is live on the board, right after Briefing Generator (see below). Field Manual stays the last live tool.
##### Changed
- Embeds **Briefing Generator v2.3.1** — scrollable toolbar on tablets and phones (see below).
- The *Kneeboard Generator* placeholder is replaced by the Datacard Generator, on the board and in Field Manual; Route Planner is the only tool still *Coming soon*.

#### `v1.2.0`
##### Changed
- Embeds **Briefing Generator v2.3.0** — full or quick brief, blank start (see below).

#### `v1.1.0`
##### Added
- **Field Manual** — a new in-app documentation tool, staged on the board like the others: one illustrated chapter per module (HQ, Briefing Generator, Recon Station), line-art diagrams, FR/EN, fully offline.
- **Live theme propagation** — changing the theme on the board (or in a tool) now updates every open tool instantly.
- **Wing stamp in toolbars** — each tool's top bar shows the wing short name with a pulsing accent dot, read from the shared wing config.
##### Changed
- The board now stages **4 live tools** (HQ, Briefing Generator, Recon Station, Field Manual) in a 2×2 layout; canonical tile order HQ · BG · RS · FM.
##### Internal
- Briefing Generator build **unified** into a single `build_briefing_generator.py` (output renamed `dcs_briefing_generator.html`); the read-only-wing (P1.B) sources were reconstructed against the published build — **no functional change** (byte-identical output).

---

### HQ

#### `v0.1.1` (beta)
##### Changed
- The theme list opens as a themed drop-down (dark olive panel, amber marks, 44 px rows), by touch or keyboard; its title follows the language.

#### `v0.1.0` (beta)
Initial release. Command post for the suite.
##### Added
- **Wing hub** — single source for wing branding, squadrons and callsigns; consumed automatically by Briefing Generator and Recon Station.
- **Experimental `.miz` engine** — read a mission, export a mission snapshot (JSON), and apply **surgical patches**: scalar deltas (radio, group frequency, livery) and structural replacements (routes & payloads).
- 4 themes, FR/EN.

##### Notes
- Advanced flight-package / Commander UI is **in development** (dev-gated).
- In-game `.miz` validation in DCS is **pending** — hence the **beta** label.

---

### Briefing Generator

#### `v2.6.0`
##### Added
- **Radio name and channel on each frequency of the quick brief**, both optional: under each frequency line of the editor, then in a column between the label and the frequency on the mission page (`R-863 · CH 3`; a channel made of digits only is shown as `CH 3`). The column appears only when at least one line has a radio or a channel — otherwise the page is unchanged. The full brief keeps both fields without showing them.

#### `v2.5.0`
##### Added
- **Receive a map from the Route Planner**: a window asks where to place it — in the quick brief, the map · threats · targets page or a photo page; in the full brief, the SITAC map, the cover map, a mission's documents or a new annex page. A map already in place is replaced only after confirmation.
##### Fixed
- A full browser storage is now reported (a toast) instead of failing silently to save the briefing.

#### `v2.4.7`
##### Fixed
- The example placeholder of the document reference field and the reference of the loaded example are now neutral (`FH-M3-1989`); the example's phases no longer carry a squadron that the default wing config does not have.
- The × remove button no longer overflows the right edge of airfield and radio-item rows in the editor — airfields on tablets and desktops, radio items on phones — in both the full and the quick format; the button keeps its 44 px touch size.

#### `v2.4.6`
##### Changed
- Form drop-down lists (classification, threat, units, radio items, airfield role, imagery, altitude reference…) open as a themed list instead of the system menu, in the field's own font — touch and keyboard; a list near the bottom of the screen opens upwards.

#### `v2.4.5`
##### Changed
- The theme list opens as a themed drop-down instead of the system menu — touch and keyboard (arrows, Home/End, type-ahead, Esc).

#### `v2.4.4`
##### Fixed
- On a scrolling toolbar (tablet, phone), the edge fades now blend into the bar instead of showing as two dark bands.

#### `v2.4.3`
##### Fixed
- In the editor, a card's number tag (“FLIGHT 1”, “PHOTO 1”…) no longer overlaps the label above the list.

#### `v2.4.2`
##### Fixed
- **Sharp logos in PNG export** — the wing and squadron logos were painted as CSS backgrounds at their on-screen size (64 px) and came out blurry in the 2× PNG; they are now real images, drawn at full resolution. On screen and in the PDF, nothing changes.

#### `v2.4.1`
##### Fixed
- **No more faux bold** — page headings, table headers and flight names used *Impact*, a system font with a single weight that the browser thickened artificially (smudgy on Windows, a different font on Android). They now use the embedded **Oswald 600/700**, identical everywhere: preview, PDF and PNG. The editor chrome no longer asks for weights that aren't embedded either.
- **PNG export at 2×** — **1588 × 2246** px per page instead of 794 × 1123, whatever the screen.

#### `v2.4.0`
##### Added
- **Map, threats and targets in the quick brief** — the Situation section takes a map (the full brief's SITAC map) and the threat fields (tanks, APC, AAA, SAM, note); the Mission section takes a **targets** list (number, type, position, remark). They print on a **“MAP ░ THREATS ░ TARGETS”** page right after the mission page, only when there is something to show; its banner names what it holds.
- **Targets in the full brief** — the same list, shared by both formats, prints as a table under the objectives of the Mission overview page.
- **Overflow pages** — when a mission page no longer fits, the blocks that don't fit move to a following page instead of being cut off. Page measurement no longer depends on images loading.
##### Changed
- **Threats on one line per category** — category and threats side by side, in both formats; the quick brief only shows the categories filled in.
##### Fixed
- A long *Departure* or *Aircraft* value no longer runs off the flights table.
- Missing tooltip translation on a frequency's “show in overview” box.

#### `v2.3.2`
##### Fixed
- **Quick brief follows the language** — switching FR ↔ EN now also re-labels the quick-brief editor (flights, radio items, photo cards), not only the full brief.

#### `v2.3.1`
##### Fixed
- **Scrollable toolbar** — on tablets (portrait or landscape) and phones, the top bar now scrolls sideways instead of running off-screen; a soft fade marks the hidden side, and every control (theme, language) stays reachable.

#### `v2.3.0`
##### Added
- **Full or quick brief** — a toolbar switch between the full dossier (unchanged) and a new **quick brief**: one page with the situation, the mission and a flight table (flight, aircraft, task, departure), frequencies, airfields and weather, followed by recon photo pages, two photos per page. Both modes share the same data, so switching never loses anything.
- **Example** button — loads the former demonstration briefing.
- Optional mission time (Z) in the quick-brief banner.
##### Changed
- **Blank start** — the tool now opens on an empty briefing, in quick mode; **Reset** clears to a blank page. Existing briefings open unchanged, in full mode.

#### `v2.2.0`
##### Added
- **Bilingual UI** — full FR/EN internationalization.
- **Radio plan**, **METAR assistant**, **import METAR from a `.miz`**, structured airfields.
- **Per-page PNG export** and PDF size optimization.
##### Changed
- Wing branding is now **consumed from HQ** (the dedicated wing tab became read-only).

#### `v2.0.0`
##### Added
- Initial offline briefing generator: multi-section editor (cover, SITAC, charts, annexes, phases).
- 4 graphic themes, native PDF export, multi-wing management via JSON.

---

### Recon Station

#### `v1.1.1`
##### Changed
- Form drop-down lists (classification, threat, units, radio items, airfield role, imagery, altitude reference…) open as a themed list instead of the system menu, in the field's own font — touch and keyboard; a list near the bottom of the screen opens upwards.

### Recon Station

#### `v1.1.0`
##### Added
- **Annotate by touch** — a drawing bar sits on the image: *Select · Frame · Ellipse · Polyline · Arrow · Bracket · Text · Loupe*. One tap places, large handles adjust: frames and magnifiers resize by their four edges and their four corners (the opposite side or corner stays put), frames rotate by their own handle, the magnifier's inset keeps the proportions of its source and stays inside the image. *Settings*, *Copy*, *Delete* and *OK* on the bar, as in the Route Planner; settings can be changed while you create.
- The image is never hidden under the drawing bar, on a computer as on a tablet.

##### Changed
- *Add a magnifier* moves from the *Legend* section to *Shapes*.
- The export is unchanged: the same annotations give the same PNG.

### Recon Station

#### `v1.0.1`
##### Changed
- The theme list opens as a themed drop-down instead of the system menu — touch and keyboard.

#### `v1.0.0`
##### Added
- Turn a screenshot into a **reconnaissance analysis photo**; native **Canvas 2D** engine (preview = export); **lossless full-resolution PNG**.
- **Sensor looks** — EO, IR white-hot, IR black-hot, SAR (stylizations, not radiometric data).
- **Image effects** — greyscale, contrast, vignette, grain, scanlines.
- **Annotations** — numbered movable markers, magnifier/loupe, shapes (ellipse, rectangle, polygon, arrow, bracket), labels (stamp, cursive, plain).
- **Editable info block** (9 fields) and **classification banner** (4 levels).
- **Wing logos** — manual upload or shared from HQ; colour / grey / white modes.
- 4 themes, FR/EN.

---

### Datacard Generator

#### `v1.5.1`
##### Fixed
- Before 1985, the magnetic variation extends the 1985 model back in time with its secular variation, like DCS, instead of staying at its 1985 values (Cold War Germany, 1961: about −4° instead of −1°). From 1985 on, nothing changes.

#### `v1.5.0`
##### Added
- **Magnetic variation computed like DCS**: with the magnetic heading, a new *Variation* setting — *Computed* or *Entered*. Computed uses the World Magnetic Models DCS World ships (epochs 1985–2025), leg by leg at each leg's start point, for the year of the card's *Date* field (1985 when empty).
- The printed navigation header shows the year and the range: *NAVIGATION · MAGNETIC HEADING · VAR 1989 (−1.6 to −0.2°)*.
- A route sent from the Route Planner brings its variation mode, and its year when the card's *Date* is empty.
##### Changed
- A card saved with a typed variation opens in *Entered* mode, unchanged.

#### `v1.4.2`
##### Changed
- Form drop-down lists (classification, threat, units, radio items, airfield role, imagery, altitude reference…) open as a themed list instead of the system menu, in the field's own font — touch and keyboard; a list near the bottom of the screen opens upwards.

#### `v1.4.1`
##### Changed
- The theme list opens as a themed drop-down instead of the system menu — touch and keyboard.

#### `v1.4.0`
##### Added
- **Reference points** — up to 12 per datacard (name, coordinates in any format, altitude, note), edited in their own section and printed in a **Reference points** block, lettered A, B, C…, in MGRS or DMS like the navigation.
- **Cascading layout** — the navigation keeps its place on page 1 while it fits; the reference points then move to page 2 on their own, and both move there only when the navigation no longer fits. A datacard without reference points lays out exactly as before.
- A route imported from the Route Planner brings its reference points along.

#### `v1.3.0`
##### Added
- **Import a route** from the Route Planner — the current route or a route file — into the navigation of the datacard shown, or into a new datacard: waypoint names, MGRS coordinates, altitudes (AGL noted), units and heading reference; headings and distances are computed from the coordinates.
##### Changed
- The toolbar's **Import** button (formerly *From briefing*) takes a briefing or a route; **Import JSON** recognises route files.
- On a scrolling toolbar, the edge fades blend into the bar.

#### `v1.2.0`
##### Added
- **Waypoints placed by heading and distance** — a waypoint without coordinates, next to a placed one, gets its coordinates from the heading and distance of the leg between them, forwards (from the previous waypoint) or backwards (from the next one), in a chain; shown in MGRS and DMS like typed coordinates, and flagged as estimated in the editor only.
- **Dotted DMS input** — `36.49.30N/34.44.29E` (with `/`, a comma or spaces; hemisphere before or after) is recognised.
##### Changed
- The navigation display list says **DMS**; a one-line hint lists the accepted coordinate formats.

#### `v1.1.0`
##### Added
- **Navigation coordinates** — each waypoint takes coordinates, pasted as shown by the F10 map or an aircraft: MGRS, degrees-minutes-seconds, degrees-decimal minutes or decimal degrees; the editor tells whether they were recognised.
- **Three ways to show the navigation**, chosen per datacard: **heading / distance** (computed between two waypoints that have coordinates, otherwise as typed), **MGRS** (10 digits) or **degrees, minutes, seconds**.
- **True or magnetic heading** — with the variation typed in the datacard (read on the A-10C CDU, the F-16 DED or the F/A-18 HSI); the block title says which, and the variation used.
##### Changed
- The deck's move-up / move-down buttons are gone: one datacard per flight.

#### `v1.0.2`
##### Fixed
- **Back to the validated layout** — text sizes, letter-spacing and line heights follow the design again (body text had grown 2–3 px larger and crowded the values); the weather block gets back its two-column grid (a value no longer runs into the next label), fuel values their dotted rules, threat chips fit on one line.
##### Changed
- **Radio** — alternating rows restart with each radio set (the first channel of each set is highlighted) and a thin rule separates two sets.

#### `v1.0.1`
##### Fixed
- **PNG export at 2×** — **2000 × 2828** px per page instead of 1000 × 1414; the toolbar's bold labels use an embedded Oswald 700.

#### `v1.0.0`

Initial release. One-page flight datacards for the cockpit kneeboard.

##### Added
- **One datacard per flight** — mission, times, crew, navigation, radio, airfields, weather, fuel & loadout, threats & notes; navigation moves to a second page when it does not fit.
- **Day & Night** versions, readable in VR; the suite themes only change the editor.
- **From scratch or from a briefing** — import flights from the Briefing Generator (current briefing or its JSON file), or only its general data (frequencies, airfields, METAR, objectives) when it has no flights.
- **Fully generic** — no built-in aircraft tables: radios, loadouts and units (kg/lb, km/NM, m/ft) are yours.
- **Exports** — PNG at 1000 × 1414 (drop it in DCS's kneeboard folder), ZIP for several pages, PDF (one A4 page per datacard page), and JSON import/export of the whole pack.
- Example values in empty fields, FR/EN, 4 editor themes, tablet and phone layout with scrollable bars, fully offline.

---

### Route Planner

#### `v1.13.1`
##### Changed
- Airfield chart sheets: a loading message while the sheet and its page arrive; the other pages are fetched in the background once the first one is shown, so switching tabs is immediate.

#### `v1.13.0`
##### Added
- **Airfield and heliport sheets**: in Read mode, tapping an airfield or a heliport opens its chart from **DCS Airfield Charts**, served by the wing's server — one tab per page (10-9, 10-9A…), pinch to zoom, double-tap to reframe; a heliport opens on its box of the heliport directory. When a field has no sheet, the viewer says so; when the server does not answer, it says the sheets are unavailable. Point and Ref. modes are unchanged.

#### `v1.12.1`
##### Added
- **Display menu** in the top bar: show or hide the route, reference points, drawings, NATO symbols, imported layers, MGRS grid, towns, airfields and places — it replaces the four toggle buttons; a dot marks the button when something is hidden. A hidden element comes back when you switch to the mode that edits it, and the choices are remembered.
##### Changed
- Below 1,100 px wide, **the map stays fixed in every orientation** (short landscape windows included — e.g. unfolded phones) and only the panel scrolls; the divider sets the map height (140 px minimum in short landscape). While typing in the panel with the on-screen keyboard up, the map shrinks to its minimum and comes back afterwards.

#### `v1.12.0`
##### Added
- **→ To the briefing**: frame the map (3:2 landscape or 2:3 portrait, pan and zoom under the frame) and export what the screen shows — background, grid, route, leg boxes, minute ticks, layers and NATO symbols — as a 1,600 px JPEG with a caption band (route name, theatre, scale bar in the route's distance unit), a north arrow and the background's attribution. In the suite it goes straight to the Briefing Generator; standalone, the image is downloaded.

#### `v1.11.0`
##### Added
- **NATO military symbols (APP-6)** in drawn layers — a ninth drawing tool, *Symbol*: tap the map to place it, then set it in its sheet: side (friend, hostile, neutral, unknown), style (filled in APP-6 colours, or outlined in the side's colour), size (S, M, L, fixed on screen), the symbol itself from a catalogue — units (infantry, mechanised infantry, armour, recon, artillery, air defence, helicopters, engineers, logistics) with their echelon (platoon to division) and higher formation, equipment (tank, IFV, SAM, AAA, radar), aircraft (fixed-wing, fighter, attack, bomber, transport, helicopter, attack helicopter) and the FARP — and its designation.
- A new symbol starts from the settings of the last one; symbols are copied, moved and deleted like the other objects, open their card in *Read* mode (with *→ Reference point*), add a route point when tapped in *Point* mode, and are saved and exported with the layers.
- Symbols are drawn with [milsymbol](https://github.com/spatialillusions/milsymbol) (MIT), embedded in a reduced build.

#### `v1.10.0`
##### Added
- **Flappie's navigation chart on the Caucasus** — a new *Background* choice, *Navigation chart (Flappie)*, offered on the Caucasus only: roads, railways, rivers, towns, forests, airfields and navaids drawn like an aeronautical chart, sharp up to zoom 12 and enlarged beyond. Credit *Map © Flappie* at the bottom of the map — many thanks to him. The chart already prints town names, so the *Towns* button is greyed out under it; your setting comes back on any other background.

##### Changed
- **DCS map tiles from a public host first** — opened outside a hosting page (the hosted page on GitHub, or the offline file), the *DCS map* now asks a public copy of the DCS Olympus tiles first (with their agreement), then DCS Olympus tile by tile; Germany Cold War gains zoom 16 there too. Inside a hosting page that provides its own tile mirror, nothing changes.

#### `v1.9.1`
##### Changed
- **The map/panel divider in short landscape windows too** (under 1,100 px wide and under 600 px high — a foldable phone unfolded and turned, for instance): the page still scrolls, and the divider sets the map height between 220 px and 85% of the window below the top bar. Its height is remembered apart from the portrait one (`rp_split_land_v1`), so turning the device keeps both; a double tap restores the original height. Portrait and wide layouts are unchanged.

#### `v1.9.0`
##### Added
- **DCS map tiles from a mirror on the hosting server.** When the page that hosts the suite provides a same-site tile mirror (`localStorage` key `map_layers_v1`, `{"configSchemaVersion":1,"dcs":{"url":"/…/{key}/{z}/{x}/{y}.png"}}`), the *DCS map* layer asks the mirror for each tile and falls back to DCS Olympus tile by tile when the mirror does not have it. If the mirror fails repeatedly without a single success (an expired session, say), the page goes straight to Olympus until it is reloaded. Without that key — the hosted page, or the file opened locally — tiles come from DCS Olympus as before.
- **Cold War Germany at level 16** through the mirror only: one more layer, sharper from zoom 16; where a level-16 tile is missing, level 15 shows underneath.

#### `v1.8.1`
##### Fixed
- Before 1985, the magnetic variation extends the 1985 model back in time with its secular variation, like DCS, instead of staying at its 1985 values (Bitburg, June 1965: −4.9° instead of −2.2°). From 1985 on, nothing changes.

#### `v1.8.0`
##### Added
- **Magnetic variation computed like DCS**: in the Navigation panel, *Variation — Computed · Entered*. Computed uses the World Magnetic Models DCS World ships (epochs 1985–2025), leg by leg at each leg's start point — matching the mission editor's readings to 0.1°.
- The year comes from the mission loaded in HQ when it is on the same theatre, otherwise from the *Year* field; *Override* puts the typed year first; 1985 by default. The panel says where the year comes from.
- Each point of the navigation table shows its variation; the title shows the year and the range: *NAVIGATION — MAGNETIC HEADING · VAR 1985 (−2.1 to −0.7°)*.
##### Changed
- A route saved with a typed variation opens in *Entered* mode, unchanged. Headings typed for *+ Point* by heading & distance use the variation of the point you start from.

#### `v1.7.1`
##### Changed
- Form drop-down lists (classification, threat, units, radio items, airfield role, imagery, altitude reference…) open as a themed list instead of the system menu, in the field's own font — touch and keyboard; a list near the bottom of the screen opens upwards.

### Route Planner

#### `v1.7.0`
##### Added
- **Orbits** and **kill boxes** in *Draw* mode. An orbit is set by its two ends and its width; drag the width handle to the side you want to turn to. A kill box shows its grid (3 × 3 by default, set in *Settings*), resizes by its four edges and its four corners — the opposite side or corner stays put, live size in NM — and rotates by its own handle.
- **Curves, FLOT and corridors** — a zone can be drawn straight or curved, a line can be a plain line, a FLOT or a corridor; chosen in *Settings*, the corridor's width is dragged on the map.
- **Settings while you create** — choosing a tool opens the settings of the shape to come, placed above the message so the map stays visible.

### Route Planner

#### `v1.6.0`
##### Added
- **Draw mode** — a fourth button next to *Waypoint · Ref. · Read*: draw your own layers by touch — circles, zones, lines, typed points (target, DMPI, exit point, LZ…) and text. One tap places, a handle adjusts: drag a circle's radius (shown live in NM), move vertices, tap a "+" to insert one, move the whole shape. *Settings* for name, colour, line style and fill; *Copy* and *Delete*. The route fades while you draw and stays untouched.
- **Your own layers** — create and name layers, choose the one you draw in; CombatFlite layers stay read-only, and *Copy to draw* turns one into an editable copy. Drawn layers are saved in the browser and travel in the exported file.
- **Resizable map in portrait** — drag the bar between the map and the panel to give the map more or less room; double-tap it to restore the default. The size is remembered.

##### Changed
- The "map unavailable" banner no longer slides under the tap-mode control on phones.

#### `v1.5.0`
##### Added
- **DCS towns** — the names of the towns of the DCS maps (Caucasus, Germany Cold War, Syria) appear from zoom 10, without overlapping each other or your route: towns close to the route first, major towns in bold. They work offline. A **Towns** button turns them on or off. Tap a town to make it a waypoint or a reference point, like an airfield.
- **Map search** — a magnifier under the zoom buttons: type two letters to find a town, an airfield or helipad, a waypoint, a reference point or a layer item (accents ignored); pick a result to centre the map on it, marked by a pulsing ring.

##### Changed
- In *Read* mode the leg insertion "+" handles are hidden; a CombatFlite ring without altitude no longer shows "0".

#### `v1.4.0`
##### Added
- **CombatFlite layers** — *Open* now also reads a CombatFlite mission file (`.cf`): pick the layers you want and they are drawn on the map, read-only — threat rings, zones (lines, curves, FLOT, corridors), orbits, kill boxes with their grid, targets and other points, text boxes — with CombatFlite's colours (fills softened so the route stays readable). The theatre follows the file.
- A **Layers** section lists them: show or hide each one, remove one or all. Layers are kept in your browser, apart from the route.
- **Read** mode on the map switch (*Waypoint · Ref. · Read*): tap a layer item to read its card; a point's card can turn it into a reference point. In *Waypoint* or *Ref.* mode, layers let taps through, and a tapped target becomes a waypoint or a reference point named after it — like an airfield.
- **Export** lets you choose what the route file carries: the route, and any of the layers. A file with layers and no route adds its layers without touching your route.

#### `v1.3.0`
##### Added
- **Leg boxes** — a house-shaped box on each leg: the name of the waypoint it leads to, heading, distance, ground speed, altitude and ETE (*Full*), or heading and distance only (*Minimal*). Each box lies along its leg with its roof pointing the way you fly, text always upright; drag it out of the way and it keeps its place, even when the leg moves. *None* brings back the plain heading · distance label.
- **Ground speed** — one default speed for the route and an optional speed per leg, in km/h or knots following the distance unit.
- **Minute marks** — a tick at every minute of each leg, longer every five minutes, and the **elapsed time** under each waypoint (`00+21+05`); ETE per leg and total time on the navigation sheet.
- **Route line** and **minute marks** in the route colour or in black — your choice, kept in your browser.
##### Changed
- The route file (`dcs-route-v1`) also keeps the ground speeds, the box style and where each box was dragged; older files open with the defaults.

#### `v1.2.0`
##### Added
- **DCS Route Tool** — *Open* now also reads a Route Tool file (`Saved Games\DCS\Config\RouteToolPresets\<map>.lua`): pick the theatre (guessed from the file name) and one of its routes. **Export to the Route Tool** adds the route to your existing `<map>.lua` — every other route kept byte for byte — or writes a new file; no timing is written, DCS computes it. Coordinates use each map's DCS projection (11 theatres, from [pydcs](https://github.com/pydcs/dcs)); reference points are not exported.
##### Changed
- **Portrait tablets and phones**: the map stays in place and only the panel below it scrolls, the on-screen keyboard included.
- *Open* accepts any file and recognises it by its content.

#### `v1.1.1`
##### Changed
- The **Map**, **Theatre** and theme lists open as themed drop-downs instead of the system menu — touch and keyboard; *DCS map* shows greyed out with its reason on theatres it does not cover. Tapping the map while a list is open only closes the list.

#### `v1.1.0`
##### Added
- **Type a waypoint** — by coordinates (MGRS, DMS, DDM or decimal) or by heading and distance from the last waypoint (true or magnetic, km or NM).
- **Reference points** — up to 12 lettered diamonds (A, B, C…) off the route: a *Waypoint · Ref.* switch on the map chooses what a tap adds; listed in their own section and on the navigation sheet, saved in the route file, and sent to the datacard.
- **Place names** overlay (Esri World Boundaries and Places) over any layer.
- **DCS airfields and helipads** for 11 theatres (names and positions from [pydcs](https://github.com/pydcs/dcs), LGPL-3.0) — runways from zoom 7, helipads from zoom 10; tap one to add a waypoint or a reference point named after it.
##### Changed
- The toolbar scrolls at every width when it overflows.

#### `v1.0.0`
Initial release. Lay a route on a map, read it, send it to the datacard.
- **Map layers** — **DCS map** (the DCS map tiles shared by the [DCS Olympus](https://github.com/Pax1601/DCSOlympus) team, on the eight theatres they cover), **topographic** (OpenTopoMap), **satellite** (Esri World Imagery) or **grid only**; the choice is yours, and offline the map falls back to grid only by itself.
- **MGRS grid** over any layer — zones and bands, 100 km squares with their letters, then 10 km and 1 km lines as you zoom in.
- **The route** — tap the map to add a waypoint, drag it to move it, a leg's "+" inserts one; name, altitude and AGL / MSL per waypoint; up to 30 waypoints, numbered from 0 like DCS.
- **Navigation sheet** — per leg, true or magnetic heading (typed variation) and distance; per waypoint, MGRS (10 digits) and DMS; total distance. Distance in km or NM, altitude in m or ft, chosen separately.
- **To the datacard** — one button opens the Datacard Generator on the route import.
- **JSON** save and open, an example route, 14 theatres, 4 themes, FR/EN, tablet and phone layouts.

### Field Manual

#### `v1.3.0`
##### Added
- **Route Planner chapter** — theatre and base maps, tap modes, building the route, reference points, leg boxes, navigation and magnetic variation (with the DCS editor ruler caveat), airfield chart sheets, drawing layers and NATO symbols, CombatFlite layers, hand-off to the Datacard and Briefing Generators, DCS Route Tool, tablet layout; two new diagrams.
##### Changed
- Datacard Generator chapter: importing navigation from the Route Planner.

#### `v1.2.4`
##### Changed
- Briefing Generator chapter: the map can come from the Route Planner.

#### `v1.2.3`
##### Changed
- Datacard Generator chapter: waypoints placed by heading and distance.

#### `v1.2.2`
##### Changed
- Datacard Generator chapter: navigation coordinates and display modes; the deck buttons.

#### `v1.2.1`
##### Changed
- Export sizes updated (Datacard Generator PNG: 2000 × 2828 px); the quick brief's overflow pages described exactly.

#### `v1.2.0`
##### Changed
- **Briefing Generator chapter** updated for v2.4: the quick brief's map, threats and targets, the “map, threats, targets” page, targets in the full brief, overflow pages; the *what feeds what* diagram gains a **Map · threats · targets** box (C·S).

#### `v1.1.0`
##### Added
- **Datacard Generator chapter** — what the tool does, what a briefing import fills in, day and night, units, exports; with an *anatomy of a datacard* diagram and a *what feeds the datacard* diagram.
- **Zoom** — click or tap any image or diagram to open it full screen; zoom up to 4× (wheel, pinch, buttons, double-tap) and pan. Diagrams stay vector-sharp.
##### Changed
- **Briefing Generator chapter** updated for v2.3: full or quick brief, blank start, the editor tabs on narrow screens; its *what feeds what* diagram now tags each section **C** (full brief) and/or **S** (quick brief).
- **Readability** — module colours now mark (bars, borders, tints) while text is written in ink: headings, links and diagram labels reach a 4.5:1 contrast in all four themes; diagram panels are lighter.
- French typography — non-breaking thin spaces before high punctuation and inside quotes.

#### `v1.0.0`
##### Added
- **In-app suite documentation** — opens on the board like the other tools. One illustrated chapter per module (Recon Station, HQ, Briefing Generator); upcoming tools (Route Planner, Kneeboard) stubbed as *coming*.
- **No screenshots** — line-art SVG diagrams (one per chapter) and reused board tiles, on a "paper" surface.
- 4 themes, FR/EN, fully offline.
