# 1.2.0 (in progress)

* New: The original loading sequence before login, from the XOB licence banner and the animated cave entrance to the gear check (Escape skips it).
* New: CAVE's own login screen, with its colours, messages and name rules (7 letters at most for new names, no object or creature names).
* Fixed: The GOING screen is the original's, colours and BASIC prompt included.
* Fixed: Commands are CAVE's words, tried in CAVE's order, typed under its rules (letters and one space, CTRL-U), with its messages.
* Fixed: SAY, TELL and ACTIVITY ask for the message or digit on a second prompt.
* Fixed: Cavers arriving, leaving, vanishing and appearing are announced as in CAVE.
* Fixed: The Crystal and the Staff have CAVE's names.
* Fixed: Fighting as in CAVE: its damage, messages and points, the Arrow left with the target, double damage to a Wizard, a ZAP turned back by the Shield.
* Fixed: Creatures' attacks are CAVE's ("I am struck by The Troll"), and only the victim sees them.
* Fixed: CHARGE gives the Staff CAVE's five charges, kept with the lights in one byte.
* Fixed: TELEPORT, SUMMON, DEPLOY, ANNOY, PACIFY, ALIAS, DRINK, VIEW, FORCE, EXORCISE, COLLAPSE, PULL and QUIT as in CAVE.
* Fixed: The cave starts as CAVE's OBJINIT has it (the Dragon at 784 stamina, the dead Bat in the Armoury), with things scattered over rooms 1-70.
* Fixed: Logging in lists everyone in CAVE, and your rank, as CAVE did.
* Fixed: Blows read "You are STABbed by BOB", not "by by"; dead creatures are seen where they lie; VIEW's first line shows.
* Fixed: The game screen is 40 columns, as MODE 7, with CAVE's own room text and the row of asterisks under the status lines.
* Fixed: Ranks as CAVE gives them at login: "You have been given the rank of WIZARD" at 1000 points and a Wizard for good, Warrior from 151, what each can carry, and no Adventurer.
* Fixed: Dying doesn't save, as in CAVE: you come back as you were at your last QUIT.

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
