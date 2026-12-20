# Cave Plus: An Authentic Recreation

Cave (and later Cave-Plus) were MUDs for the [BBC Micro](https://en.wikipedia.org/wiki/BBC_Micro), initially released back in 1985.

This is a modern-day recreation with authentic BBC Micro behavior, real-time multiplayer, combat, creatures, and original MODE 7 graphics!

![Alt text](/cave-plus-screenshot.png?raw=true "Optional Title")

I previously made a telnet recreation using the Ranvier MUD engine, and that can be found here: https://github.com/tgreaves/ranviermud-cave 

---

## Play it RIGHT NOW

https://cave.extricate.org

## Quick Start

### Option 1: Docker (Recommended)

```bash
# Build the image
docker build -t cave-bbc-econet:latest .

# Or use docker-compose to build and run
docker-compose up -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

### Option 2: Local Python

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start server
python server/main.py
```

### Open in Browser

Navigate to **http://localhost:8000**

---

## Game Features

### The Loading Sequence
Before the login screen comes everything the original showed while it loaded over the Econet, run from the original programs and files:
- **BANNER** - the XOB licence screen
- **CHEADER** - "Have you played CAVE-PLUS before?" (**Y** skips ahead), the aged caver's advice, then the cave entrance in MODE 2: a bat flies in, the Toccata plays, and a caver climbs the steps and goes in (**Q** turns its sound off)
- **CaveSt** - the title screen, with the credits scrolling until SPACE
- **MC** and **Check** - the gear check, then CAVE's own "Please wait."
- **CAVE's login screen** - its own header, prompts and messages. Names follow its rules: letters only, not the name of an object or creature, and at most 7 letters for a new caver

**Escape** skips to the login screen. The programs are translated line by line in `static/js/intro.js`, on a model of the BBC's screen, VDU drivers, sound queue and clock, and were checked against the originals running in the jsbeeb emulator. See [the loading sequence](original/cave-plus/analysed/docs/LOADING-SEQUENCE.md) for what it does, how it was checked, and what happens if you answer **T**.

### Core Systems
- **Real-time Multiplayer** - WebSocket-based with instant updates
- **157 Rooms** - Complete cave system with directional exits
- **25 Original Graphics** - BBC Micro Teletext Mode 7 graphics (PNG)
- **Teletext Colors** - Authentic color codes preserved in room descriptions
- **Authentic BBC Micro UI** - MODE 7 terminal with Bedstead font
- **Player Persistence** - Save/load with password authentication
- **Disconnect Handling** - 5-minute timeout, reconnection support
- **Interactive Map** - Real-time dungeon map with player position tracking

### Creatures & AI
- **27 Creatures** - the Dragon, Troll, Author, Spider, snakes, Goblin, Necromancer and more, from CAVE's own DATA
- **Movement** - they wander, teleport and follow you
- **Attacks** - they hit, stab, bite, burn or zap
- **Mortuary** - the dead go to room 19
- **Activity** - how lively they are (0-9), set by a Wizard

### Items & Objects
15 objects:
- **Weapons**: Stick, Dagger, Knife, Bow, Arrow, Flamethrower
- **Magic** (one at a time): Crystal, Amulet, Staff, Shield
- **Ruby**: helps you TELEPORT
- **Drinks**: Vodka, Poison, Medicine
- **Treasure**: DEPOSIT it at the bank for points

---

## Commands

CAVE's own commands, read as CAVE read them: the first word is the command and the rest names something, as in `GET Dagger`. You type letters and one space, up to 30 characters (the first word comes out in capitals, the second as a name), and CTRL-U starts the line again. A command CAVE doesn't know gets "I don't understand", "Eh?" or "Could you re-phrase that?", and the Wizards' commands mean nothing to anyone else.

### Moving
```
NORTH SOUTH EAST WEST UP DOWN   or N S E W U D
GO, WALK, RUN <direction>       move, then look again
```

### Looking
```
LOOK                    the room again
EXAMINE <anything>      "You see nothing special"
INVENT [<caver>]        what you, or a caver here, are carrying
SCORE, STATUS           score, stamina and stamina limit
USERS, CAVERS           who is in CAVE
VIEW <name>             with the Crystal: what a caver or creature can see
```

### Objects
```
GET, TAKE, LIFT, PICKUP <object> or All
DROP, THROW <object> or All
DRINK <Vodka, Poison or Medicine>
DEPOSIT Treasure        at the bank (room 56), for points
PULL Rope               rooms 29 and 30: up goes the portcullis until RETURN
LIGHTS, POWER, SWITCH On or Off    in room 12
CHARGE Staff            at the altar (room 1)
```

### Fighting
Not in the mortuary (room 19). With no name, the last name you used.
```
HIT, STRIKE, THUMP, PUNCH, KICK <name>   bare hands, or the Stick
STAB <name>             with the Dagger or Knife
SHOOT <name>            with the Bow and an Arrow
BURN <name>             with the Flamethrower
BITE <name>
POISON <caver>          with the Poison
KILL                    "Life is not that simple...try HIT"
```

### Others
```
SAY, SPEAK, ASK         then the message, to everyone in the room
TELL <caver>            then the message
HELLO
HELP                    everyone hears you calling for help
ANNOY <name>
TELEPORT <name>         to a creature or object
SUMMON <name>           a creature, object or caver to you
FORCE <caver>           make a caver do a command
EXORCISE                clear out cavers who have gone (500 points, or a Wizard)
QUIT                    save and leave
DEBUG
```

### Wizards
```
WIZ                     to the Wizard's domain (room 16)
ZAP <name>              with the Staff
FAST, SLOW              no pictures or pauses, and back
ACTIVITY                then a digit, 0-9
DEPLOY <creature>       back from the mortuary
PACIFY <creature>
REGEN                   the objects put back
ALIAS <name>            a new name
COLLAPSE                the cave falls in on everyone else
TELL All                then a message to everyone
```

### Admin
Not in CAVE: for the players listed in `config.json` (see below), typed with digits and spaces.
```
ROOM <number>           go to a room
SETSCORE <caver> <score>
```

CAVE's END, which left you at BASIC's prompt with your caver still in the cave, is left out.

---

## Departures from CAVE

Everything else follows CAVE's BASIC; these differ on purpose:
- Escape skips the loading sequence (a prompt under the screen says so, and a tap on it does the same); two lines under the login header credit this version
- A new name may have 7 letters at most, but cavers saved with longer names can still log in
- The server checks the whole password (CAVE compared the first four letters)
- END, which dropped you to BASIC leaving your caver behind, is left out
- ROOM and SETSCORE, for admins, and an admin's ZAP without the Staff and TELEPORT to anything
- The cave keeps its state while nobody is in it (CAVE started it again for a caver logging in alone)
- A caver who loses the connection has 5 minutes to come back
- The up and down arrows bring back earlier commands
- One shared world. In CAVE each station ran the creatures in its own room, so aggression and the creatures' state could differ from machine to machine until a Wizard's REGEN overwrote everyone's copy; here every creature acts everywhere (one in a room with no caver wanders as if a station there were watching it), ANNOY and PACIFY are seen by all, and REGEN resets the cave for everyone
- Creatures keep moving while a caver is part way through typing a command (CAVE's line 3480 held them back whenever the letters typed so far weren't in the exit list), and a dead creature can't be picked up
- The two lines that crashed CAVE (DEPOSIT at line 3344, a successful BITE at 5540) do what they were meant to
- A FORCEd caver sees the room they were forced into straight away, not at their next RETURN
- A caver who has lost the connection can't be hit, SUMMONed, FORCEd or caught in a COLLAPSE

## Server Administration

### Configuration File (`config.json`)

The server uses a JSON configuration file for administrative settings:

```json
{
  "admins": [
    "PLAYERNAME1",
    "PLAYERNAME2"
  ],
  "map_available": true,
  "intro_licensee": "cave.extricate.org",
  "version": "1.2.0"
}
```

**Configuration Options:**

- **`admins`** (array of strings) - List of player names with admin privileges
  - Admin privileges include:
    - Use `SETSCORE` command to modify any player's score
    - Use `ZAP` command without Staff of Merlin (unlimited charges)
    - Teleport to magic objects and Treasure (bypasses restrictions)
  - Player names must be uppercase (e.g., "MEWCENARY")
  
- **`map_available`** (boolean) - Controls map button visibility
  - `true` - MAP button visible to all players
  - `false` - MAP button hidden
  - Changes require server restart
  
- **`intro_licensee`** (string) - The name on the licence screen at the start of the loading sequence ("... is pleased to be licensed to present CAVE-PLUS"). Defaults to `cave.extricate.org`

- **`version`** (string) - Server version displayed on login screen

### Admin Dashboard

Access the admin dashboard at **http://localhost:8000/admin**

**Features:**
- Real-time game state monitoring
- View all players, objects, and creatures
- Environment controls (lights, portcullis, activity level, staff charges)
- Kick players from the game
- Requires admin credentials (player login + password)

### SETSCORE Command

Admin-only command to modify player scores:

```bash
# Format
SETSCORE <playername> <score>

# Example
SETSCORE FOOBAR 1500
```

**Effects:**
- Updates player's score immediately
- Recalculates rank based on new score
- Recalculates max stamina based on new rank
- Sets current stamina to max
- Sends real-time update to connected players
- Works on any player in the game (including the admin themselves)

**Ranks** (as CAVE works them out at login, lines 840-880; points earned in play count from the next login):
- Under 151 points: no rank; carry 2
- Warrior: 151-499 points; carry 3
- Master Caver: 500 or more; carry 4
- Wizard: the first login with 1000 or more ("You have been given the rank of WIZARD"), and for good after that; carry 5

The stamina limit is 50 + score/5, plus 250 for a Wizard, 50 for a Master Caver and 25 for a Warrior.

### Player Data Tool

Use the `player_data_tool.py` script to manage player data files offline:

```bash
# Show player information
python scripts/player_data_tool.py show player_data/PLAYERNAME.json

# Set player score (rank calculated automatically)
python scripts/player_data_tool.py set-score player_data/PLAYERNAME.json 1000

# Set player room
python scripts/player_data_tool.py set-room player_data/PLAYERNAME.json 16

# Fix checksum and clean up file
python scripts/player_data_tool.py fix-checksum player_data/PLAYERNAME.json
```

**Player Data Format:**

Player files are stored in `player_data/` as JSON with only essential fields:
```json
{
  "name": "PLAYERNAME",
  "score": 1000,
  "room_id": 1,
  "wizard": true,
  "password_hash": "...",
  "checksum": "..."
}
```

`wizard` is CAVE's G, saved with the caver: once a Wizard, always one. Rank, stamina, inventory, kills and deaths are worked out or reset at login. Dying doesn't save (CAVE went straight to GOING), so a caver who dies comes back as they were at their last QUIT.

---

## Tests

```bash
pip install -r requirements-dev.txt
pytest                                  # the server: commands, several cavers at once, logging in
node --test tests/js/*.test.cjs         # the browser side: typing rules, teletext, the loading sequence
```

The server tests log cavers in (some through the real WebSocket endpoint) and check what each one's screen is sent: who hears a SAY, what a victim and an attacker are told, where things end up. The expected messages are CAVE's own, from its BASIC. `scripts/intro-reference/` checks the loading sequence against the original programs running in jsbeeb.

## Key Locations

- **Room 1** - Main Entrance / Altar (charge Staff of Merlin here)
- **Room 12** - Green Room (light switch)
- **Room 16-20** - Wizard's Domain (restricted to Wizards)
- **Room 19** - Mortuary (dead creatures)
- **Room 20** - Armoury (defensive items)
- **Room 29-30** - Portcullis (use PULL command)
- **Room 56** - Bank (deposit treasure for points)
- **Room 72** - Hall of Knowledge (tutorial)

---

## Architecture

```
Browser (WebSocket Client)
    ↕ JSON messages
FastAPI Server (Python)
    ↕ Game state updates
Game State (Rooms, Players, Objects, Creatures)
    ↕ Async game loop (1 second tick)
Creature AI (Movement, Targeting, Attacks)
```

### Project Structure

```
cave-plus-web/
├── server/
│   ├── main.py          - FastAPI WebSocket server
│   ├── game_state.py    - Game state management
│   ├── player.py        - Player class with stats
│   ├── creature.py      - Creature AI and behavior
│   ├── commands.py      - CAVE's commands (PROCT and the procedures it calls)
│   ├── cave_data.py     - CAVE's DATA file: its messages, directions, objects and creatures
│   ├── player_data.py   - Save/load system
│   └── admin.py         - Admin dashboard backend
├── static/
│   ├── index.html       - Game UI (MODE 7 terminal)
│   ├── admin.html       - Admin dashboard
│   ├── map.html         - Interactive dungeon map
│   ├── css/             - BBC Micro MODE 7 styling
│   ├── js/              - WebSocket clients, and intro.js (the loading sequence)
│   ├── intro/           - The original files the loading sequence runs from
│   ├── fonts/           - Bedstead font (BBC Micro)
│   └── graphics/        - 25 room graphics (PNG)
├── player_data/         - Saved player files (JSON)
├── config.json          - Server configuration
├── rooms-parsed.yml     - 157 rooms with Teletext colors
├── requirements.txt     - Python dependencies
├── Dockerfile           - Docker image definition
├── docker-compose.yml   - Docker orchestration
├── scripts/             - Utility scripts
│   ├── player_data_tool.py  - Manage player data offline
│   ├── parse_rooms.py       - Parse room files
│   ├── teletext_to_png.py   - Convert graphics
│   ├── list_basic.py        - List tokenised BBC BASIC, teletext codes kept
│   └── intro-reference/     - Check the loading sequence against the original in jsbeeb
└── original/            - Original BBC Micro files
    ├── cave/            - Original CAVE game
    └── cave-plus/       - Original CAVE-PLUS game
```

---

## Technical Details

### Backend
- **FastAPI** - Modern Python web framework
- **Uvicorn** - ASGI server
- **WebSockets** - Real-time bidirectional communication
- **PyYAML** - YAML data parsing
- **Asyncio** - Asynchronous game loop (1 second tick)
- **bcrypt** - Password hashing

### Frontend
- **Vanilla JavaScript** - No frameworks
- **WebSocket API** - Real-time server communication
- **CSS Grid** - MODE 7 terminal layout (40×25 characters)
- **Bedstead Font** - Authentic BBC Micro font
- **Teletext Colors** - HTML spans with CSS color classes

### Data Format
- **YAML** - Room definitions with Teletext color markup
- **JSON** - Player save files and WebSocket messages
- **PNG** - Converted Teletext graphics (320×64 pixels)

### BBC Micro Authenticity
- **MODE 7** - Teletext display mode (40×25 characters)
- **Color Codes** - 0x81-0x87 (Red, Green, Yellow, Blue, Magenta, Cyan, White)
- **VDU Codes** - Beep sounds, screen control
- **ECONET** - Original multiplayer networking (recreated with WebSockets)
- **Disk Timing** - Simulated disk access delays with authentic sounds
- **GOING Screen** - Authentic exit screen with banner

---

## Credits

- **Original Game**: GJL WOTWECP (1985), XOB (1988)
- **Platform**: BBC Micro with ECONET networking
- **Recreation**: Based on complete source code analysis
- **Graphics**: Converted from Teletext Mode 7 format
- **Font**: Bedstead by Ben Harris
- **Modern Version**: Tristan Greaves (2026)

