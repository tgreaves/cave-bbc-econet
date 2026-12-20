# 1.2.0 (in progress)

* New: The original loading sequence before login (Escape skips it).
* New: Prompts under the screen to skip the loading sequence and to restart after GOING.
* Fixed: The login and GOING screens are CAVE's, with its messages and name rules.
* Fixed: The game screen is 40-column MODE 7, with CAVE's room text.
* Fixed: Commands use CAVE's words, typing rules, messages and second prompts.
* Fixed: Fighting, creature attacks, points and ranks work as in CAVE.
* Fixed: Creatures act at CAVE's pace and may follow you.
* Fixed: Magic, FORCE, the rope, poison, vodka and darkness behave as in CAVE.
* Fixed: The cave starts from CAVE's OBJINIT, and new cavers in one of its first three rooms.
* Fixed: Dying doesn't save; a Wizard's ALIAS does.
* Fixed: Arrivals, departures and other cavers' stamina are shown as in CAVE.
* Fixed: A new room appears before the prompt, without flicker.

# 1.1.0 (2026-01-27)

* New: Admin dashboard at `/admin` to watch players, objects and creatures live, change the lights, portcullis, activity level and staff charges, and kick players.
* New: Interactive dungeon map at `/map` showing where players are, switchable with `map_available` in `config.json`.
* New: `SETSCORE` admin command; admins can also ZAP without the Staff of Merlin and teleport to magic objects and treasure.
* New: Version number on the login screen.

# 1.0.0 (2026-01-26)

First release.  A browser recreation of Cave Plus with real-time multiplayer
over WebSockets: all 157 rooms with their teletext colours and original MODE 7
graphics, the 21 creatures and their AI, objects and treasure, combat, ranks,
wizard commands, saved players with passwords, disk sounds and delays, the
GOING screen, and reconnection after a dropped connection.
