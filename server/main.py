#!/usr/bin/env python3
"""
Cave-Plus Web Recreation - Main Server
FastAPI + WebSocket server for real-time multiplayer
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Dict, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn

import random
import cave_data
from game_state import GameState
from player import Player
from commands import CommandParser

app = FastAPI(title="Cave-Plus Recreation")

# Game state
game_state = GameState()

# Load configuration
CONFIG_FILE = Path(__file__).parent.parent / "config.json"

def load_config():
    """Load configuration from config.json"""
    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"⚠️  Config file not found: {CONFIG_FILE}")
        return {"admins": [], "version": "1.2.0", "map_available": True}
    except json.JSONDecodeError as e:
        print(f"⚠️  Error parsing config file: {e}")
        return {"admins": [], "version": "1.2.0", "map_available": True}

config = load_config()

# CAVE's name rules (lines 340-400): FNB keeps the letters only, in capitals;
# the names of the objects and creatures (A$ in its DATA file) are refused
# ("Try Again"), as are ALL and QUIT; and a new name may have 7 letters at most
fnb = cave_data.fnb

RESERVED_NAMES = {fnb(n) for n in cave_data.NAMES} | {"ALL", "QUIT"}
MAX_NEW_NAME = 7

# Create command parser with config
command_parser = CommandParser(game_state, config)

# Active WebSocket connections
active_connections: Dict[str, WebSocket] = {}
admin_connections: Dict[str, WebSocket] = {}

@app.on_event("startup")
async def startup_event():
    """Initialize game and start game loop"""
    await game_state.initialize()
    asyncio.create_task(game_loop())
    print("🎮 Cave-Plus server started!")
    print("📍 Navigate to http://localhost:8000")

# The blows a station received (FNG, lines 1610-1760): what the victim sees,
# with its bells, and what the attacker is told back. A Wizard takes twice
# the damage (D=D-(?&7702*(G*-1+1)), G being -1), except from a ZAP
RECEIVED = {
    "hit":   (None,                  2, "{victim} IS HIT! stamina down to {stamina}"),
    "stab":  ("You are STABbed by",  1, "{victim} is STABbed. Stamina={stamina}"),
    "bite":  ("You are BITEn by",    0, None),
    "burn":  ("You are BURNed by",   2, "{victim} is Frazzled"),
    "zap":   ("\x8dYou are\x88ZAPped\x89by ", 3, "{victim} is ZAPped. Stamina={stamina}"),
    "shoot": ("You are SHOT by",     1, "{victim} is SHOT. Stamina now={stamina}"),
}

async def credit_points(player: Player, points: int):
    """?&A01, read by FNG (1630): "You are credited with N points" """
    player.add_score(points)
    await send_to_player(player, {"type": "message", "text": f"You are credited with {points} points", "style": "combat", "beeps": 1})
    await send_to_player(player, {"type": "player_update", "player": player.to_dict()})

async def receive_attack(victim: Player, kind: str, damage: int, by: str, attacker: Player = None):
    """
    A blow arriving at the victim's station. `by` is who it's from as the
    victim sees it ("BOB", "BOB using the Stick", "The Troll"); `attacker`
    the caver to answer, if it was one (creatures don't hear back)
    """
    if victim.is_disconnected:                                          # a ghost's station runs nothing
        return
    victim.last_attacker = attacker.name if attacker else None          # g=?&7701: a creature's blow sends 0
    if kind == "poison":                                                # 1640 M=TRUE, silently
        victim.poisoned = True
        await send_to_player(victim, {"type": "player_update", "player": victim.to_dict()})
        return
    if kind == "zap" and victim.has("Shield"):                          # 1710: the Shield stops it
        return
    seen, bells, reply = RECEIVED[kind]
    if kind == "hit":
        text = f"{random.choice(cave_data.I_AM_HIT)} by {by}"         # 1610 H$(RND(3))+" by "+$&7703
    elif kind == "zap":
        text = f"{seen}{by}"
    else:
        text = f"{seen} {by}"
    victim.take_damage(damage if kind == "zap" else damage * (2 if victim.rank == "Wizard" else 1))
    await send_to_player(victim, {"type": "message", "text": text, "style": "combat", "beeps": bells})
    await send_to_player(victim, {"type": "player_update", "player": victim.to_dict()})
    if attacker and reply:
        await send_to_player(attacker, {"type": "message", "text": reply.format(victim=victim.display_name, stamina=int(victim.stamina)),
                                        "style": "combat", "beeps": 1})
    await check_death(victim)                                           # 1520, at the victim's next pass

async def procf(player: Player, credit_killer: bool = False):
    """
    PROCF (3790): everyone hears you've gone, and what you carried stays in
    the room. Dying (1520), or quitting too weak (2700), also puts
    10+RND(H/20) points in your last attacker's ?&A01
    """
    await broadcast_to_all({"type": "message", "text": f"{player.display_name} has departed.", "style": "action", "beeps": 1},
                           exclude=player.name)                          # PROCA(&7700,&77FE): the others
    for item in list(player.inventory):
        player.remove_item(item)
        game_state.add_object_to_room(player.room_id, item)
    killer = game_state.get_player(getattr(player, "last_attacker", None) or "")
    if credit_killer and killer and killer.name != player.name:
        await credit_points(killer, int(10 + cave_data.rnd(player.score / 20)) & 0xFF)

async def handle_player_death(player: Player, skip_death_message: bool = False):
    """
    Handle player death with authentic BBC Micro death sequence
    Based on line 1520: PRINT'"Life is slipping away...You are going";:PROCF:...:PRINT"..":*GOING
    
    Args:
        player: The player who is dying
        skip_death_message: If True, skip "Life is slipping away" message (for cave collapse, etc.)
    """
    try:
        # Save player data before death
        from player_data import save_player
        
        print(f"🪦 Starting death sequence for {player.name} (skip_message={skip_death_message})")
        
        # Disable command input immediately
        await send_to_player(player, {
            "type": "disable_input"
        })
        
        if not skip_death_message:
            # Line 1520: "Life is slipping away...You are going"
            # PRINT'"..." means: blank line, then the message
            # This appears in main screen area (PRINT, not PROCB)
            await send_to_player(player, {
                "type": "message",
                "text": "\nLife is slipping away...You are going",
                "style": "normal"  # Main screen, not status area
            })
            
            print(f"   Sent 'Life is slipping away' message, waiting 1.5s...")
            # Longer delay to let player process what's happening
            await asyncio.sleep(1.5)
        
        await procf(player, credit_killer=not skip_death_message)

        # 1520: no save. *GOING straight away, so you come back as you were
        # when you last QUIT
        
        if not skip_death_message:
            print(f"   Sending '..' message, waiting 1.5s...")
            # Line 1520: ".." (appends to previous line)
            await send_to_player(player, {
                "type": "message",
                "text": "..",
                "style": "normal"  # Main screen, not status area
            })
            
            # Longer final delay before GOING
            await asyncio.sleep(1.5)
        
        print(f"   Sending disconnect message for GOING screen")
        # Send disconnect to trigger GOING screen
        await send_to_player(player, {
            "type": "disconnect",
            "message": "You have died."
        })
        
        # Small delay to ensure message is sent before closing
        await asyncio.sleep(0.2)
        
        print(f"   Closing websocket for {player.name}")
        # Close connection
        await player.websocket.close()
        
        print(f"✅ Death sequence complete for {player.name}")
        
    except Exception as e:
        print(f"❌ Error in death sequence for {player.name}: {e}")
        import traceback
        traceback.print_exc()

# FNG (1420-1570) loops while a station waits for a key. Timed in jsbeeb
# with CAVE's own lines (scripts/fng-timing/passes.mjs): a pass takes 88 ms with no
# creature in the room, and each live creature there adds 46 ms for
# PROCEA's rolls (one creature: 7.4 passes a second; four snakes: 3.7). A
# station runs no passes while it's busy with a command, PROCK's wait included
PASS_SECONDS = 0.0877
PASS_SECONDS_PER_CREATURE = 0.046
TICK = 0.05
MAX_CAVERS = 15

def pass_seconds(room_id: int) -> float:
    live = sum(1 for c in game_state.get_creatures_in_room(room_id) if not c.is_dead)
    return PASS_SECONDS + PASS_SECONDS_PER_CREATURE * live

async def check_death(player: Player):
    """1520: IFD<=0, whatever lowered D"""
    if player.stamina <= 0 and player.name in game_state.players and not player.is_disconnected:
        player.deaths += 1
        game_state.reset_creatures_targeting_player(player.name)
        await handle_player_death(player)
        game_state.remove_player(player)
        active_connections.pop(player.name, None)

async def station_pass(player: Player):
    """One pass of FNG for a caver (1460-1520)"""
    if player.vodka_level > 1:                                          # 1460 IFV>1 V=V-.001
        player.vodka_level -= 0.001
    old = player.stamina                                                # 1480 OH=D:IFM D=D-0.05
    if player.poisoned:
        player.stamina -= 0.05
        if int(player.stamina) < int(old):                              # 1500, PROCB: no bell
            await send_to_player(player, {"type": "message", "text": "I am poisoned", "style": "combat"})
            await send_to_player(player, {"type": "player_update", "player": player.to_dict()})
    if player.stamina < 5 and random.randint(1, 20) == 1:               # 1510 ...:SOUND1,-10,0,1
        await send_to_player(player, {"type": "message", "text": "You are almost dead", "style": "combat",
                                      "sound": {"channel": 1, "amplitude": -10, "pitch": 0, "duration": 1}})
    await check_death(player)

async def announce_moves(moves):
    for movement in moves:
        name, old_room, new_room = movement["creature_name"], movement["old_room"], movement["new_room"]
        if movement["type"] == "walk":                                  # PROCI (3460)
            await broadcast_to_room(old_room, {"type": "message", "text": f"The {name} has left", "style": "action", "beeps": 1})
            await broadcast_to_room(new_room, {"type": "message", "text": f"The {name} has just wandered in", "style": "action", "beeps": 1})
        else:                                                           # PROCO (3350)
            await broadcast_to_room(old_room, {"type": "message", "style": "action", "beeps": 1,
                                    "text": f"The {name} {movement['disappear_msg']}s " + random.choice(["", " into thin air"])})
            await broadcast_to_room(new_room, {"type": "message", "style": "action", "beeps": 1,
                                    "text": f"The {name} {movement['appear_msg']}s!"})

async def fng_pass(player: Player):
    """One pass of FNG at a caver's station: 1460-1520, then PROCEA and the blow it left (1530-1550)"""
    await station_pass(player)
    if player.name not in game_state.players:
        return
    events = await game_state.station_procea(player)
    await announce_moves(events["movements"])
    attack = events["attack"]
    if attack and attack.get("kind") and player.name in game_state.players:   # PROCQ: to this caver alone
        await receive_attack(player, attack["kind"], attack["damage"], f"The {attack['creature']}")

_wander_owed = 0.0

async def run_passes(dt: float):
    """
    dt seconds of FNG at every station, each at its own pace; and the
    creatures no station sees wander as if one with a creature in the room did
    """
    global _wander_owed
    watched = set()
    for player in list(game_state.players.values()):
        if player.is_disconnected or player.name not in game_state.players:
            continue
        watched.add(player.room_id)
        if player.busy:
            player.pass_owed = 0.0
            continue
        player.pass_owed += dt
        while player.pass_owed >= pass_seconds(player.room_id) and not player.busy \
                and player.name in game_state.players:
            player.pass_owed -= pass_seconds(player.room_id)
            await fng_pass(player)
    _wander_owed += dt
    while _wander_owed >= PASS_SECONDS + PASS_SECONDS_PER_CREATURE:
        _wander_owed -= PASS_SECONDS + PASS_SECONDS_PER_CREATURE
        await announce_moves(await game_state.wander(watched))

async def game_loop():
    """FNG's passes at each station (pass_seconds), and the housekeeping"""
    since_admin = 0.0
    while True:
        try:
            await asyncio.sleep(TICK)
            since_admin += TICK
            if since_admin >= 1.0:
                since_admin = 0.0
                from admin import broadcast_game_state_to_admins
                if admin_connections:
                    await broadcast_game_state_to_admins(admin_connections, game_state, active_connections)
            # Not in CAVE: the reconnect grace runs out. A ghost, not saved;
            # what it carried goes to the Armoury, as EXORCISE leaves it
            for player in [p for p in game_state.players.values() if p.is_timeout_expired()]:
                for item in list(player.inventory):
                    player.remove_item(item)
                    game_state.add_object_to_room(20, item)
                game_state.remove_player(player)
            await run_passes(TICK)
        except Exception as e:
            print(f"Game loop error: {e}")
            import traceback
            traceback.print_exc()

@app.websocket("/ws/admin/{admin_name}")
async def admin_websocket_endpoint(websocket: WebSocket, admin_name: str):
    """WebSocket endpoint for admin connections"""
    from admin import broadcast_game_state_to_admins, handle_admin_command
    
    await websocket.accept()
    
    # Apply BBC Micro name processing
    admin_name = ''.join(c.upper() for c in admin_name if c.isalpha())
    
    # Validate admin name
    if not admin_name or len(admin_name) < 2:
        await websocket.send_json({
            "type": "error",
            "message": "Invalid admin name"
        })
        await websocket.close()
        return
    
    # Wait for password
    try:
        auth_data = await websocket.receive_json()
        password = auth_data.get("password", "").strip()
    except:
        await websocket.send_json({
            "type": "error",
            "message": "Authentication failed"
        })
        await websocket.close()
        return
    
    # Verify admin credentials
    from player_data import load_player
    result = load_player(admin_name, password)
    if result is None:
        await websocket.send_json({
            "type": "error",
            "message": f"Invalid credentials for {admin_name}"
        })
        await websocket.close()
        return
    
    # Check if user is in admin list
    if admin_name not in config.get("admins", []):
        await websocket.send_json({
            "type": "error",
            "message": f"{admin_name} is not authorized as an administrator"
        })
        await websocket.close()
        return
    
    print(f"👑 Admin {admin_name} connected")
    
    # Add to admin connections
    admin_connections[admin_name] = websocket
    
    # Send auth success
    await websocket.send_json({
        "type": "auth_success"
    })
    
    # Send initial game state
    await broadcast_game_state_to_admins(admin_connections, game_state, active_connections)
    
    try:
        while True:
            # Receive commands from admin
            data = await websocket.receive_json()
            await handle_admin_command(data, game_state, active_connections, broadcast_to_all)
            
            # Broadcast updated state to all admins
            await broadcast_game_state_to_admins(admin_connections, game_state, active_connections)
            
    except WebSocketDisconnect:
        print(f"👑 Admin {admin_name} disconnected")
        if admin_name in admin_connections:
            del admin_connections[admin_name]
    except Exception as e:
        print(f"Admin WebSocket error for {admin_name}: {e}")
        if admin_name in admin_connections:
            del admin_connections[admin_name]

@app.websocket("/ws/{player_name}")
async def websocket_endpoint(websocket: WebSocket, player_name: str):
    """WebSocket endpoint for player connections"""
    await websocket.accept()
    
    from player_data import player_exists

    # CAVE's name rules (see RESERVED_NAMES)
    player_name = fnb(player_name)
    refusal = None
    if not player_name or len(player_name) > 20:
        refusal = ("bad_name", "That name will not do")
    elif player_name in RESERVED_NAMES:
        refusal = ("try_again", "Try Again")
    elif len(player_name) > MAX_NEW_NAME and not player_exists(player_name) and player_name not in game_state.players:
        refusal = ("too_long", "Please call yourself something smaller!")
    if refusal:
        await websocket.send_json({"type": "error", "code": refusal[0], "message": refusal[1]})
        await websocket.close()
        return
    
    # Check if player is already in game (disconnected but still active)
    existing_player = game_state.players.get(player_name)
    if existing_player and existing_player.is_disconnected:
        # Reconnection! Need to verify password first
        print(f"🔄 {player_name} attempting reconnection (was disconnected for {time.time() - existing_player.disconnect_time:.1f}s)")
        
        # Wait for password from client
        try:
            auth_data = await websocket.receive_json()
            password = auth_data.get("password", "").strip()
        except:
            await websocket.send_json({
                "type": "error",
                "code": "auth_failed",
                "message": "Authentication failed"
            })
            await websocket.close()
            return
        
        # Verify password
        from player_data import verify_password
        if not hasattr(existing_player, 'password_hash') or not verify_password(password, existing_player.password_hash):
            await websocket.send_json({
                "type": "error",
                "code": "wrong_password",
                "message": f"Sorry, I know someone called {player_name} and that is not the password."
            })
            await websocket.close()
            return
        
        # Password verified - reconnect!
        print(f"✅ {player_name} reconnected successfully")
        existing_player.reconnect(websocket)
        active_connections[player_name] = websocket
        player = existing_player
        
        # Send welcome-style message to trigger UI transition
        await send_to_player(player, {
            "type": "welcome",
            "message": "Reconnected! You are still in the cave.",
            "player_list": "",  # No player list on reconnect
            "player": player.to_dict(),
            "new_player": False,
            "admin": player.name in config.get("admins", [])
        })
        
        # Announce to room
        await broadcast_to_room(player.room_id, {
            "type": "message",
            "text": f"{player.display_name} has reconnected.",
            "style": "action"
        }, exclude=player_name)
        
        # Send current room state, the picture again too
        player.loaded_room = 0
        await send_room_update(player)
        
    elif player_name in game_state.players:
        # 730: already in. CAVE found that after the password and the welcome
        from player_data import verify_password
        try:
            password = (await websocket.receive_json()).get("password", "").strip()
        except Exception:
            password = ""
        if not verify_password(password, getattr(existing_player, "password_hash", "")):
            await websocket.send_json({"type": "error", "code": "wrong_password",
                                       "message": f"Sorry, I know someone called {player_name} and that is not the password."})
        else:
            await websocket.send_json({"type": "error", "code": "already_in", "message": "Sorry - According to my records you are already in the CAVE!!!",
                                       "welcome": "wizard" if existing_player.wizard else "again"})
        await websocket.close()
        return
    else:
        # New connection - normal login flow
        # Wait for password from client
        try:
            auth_data = await websocket.receive_json()
            password = auth_data.get("password", "").strip()
        except:
            await websocket.send_json({
                "type": "error",
                "code": "auth_failed",
                "message": "Authentication failed"
            })
            await websocket.close()
            return
        
        if not password or len(password) < 4:
            await websocket.send_json({
                "type": "error",
                "code": "short_password",
                "message": "That is too short !"
            })
            await websocket.close()
            return
        
        # Try to load existing player or create new one
        from player_data import load_player, player_exists, create_player, save_player, hash_password
        
        saved_data = None
        is_new_player = False
        # 800: fifteen slots (&910-&9F0)
        cave_full = len(game_state.players) >= MAX_CAVERS
        
        if player_exists(player_name):
            # Existing player - verify password
            # Send disk activity notification
            await websocket.send_json({
                "type": "disk_activity",
                "operation": "read"
            })
            
            result = load_player(player_name, password)
            if result is None:
                await websocket.send_json({
                    "type": "error",
                    "code": "wrong_password",
                    "message": f"Sorry, I know someone called {player_name} and that is not the password."
                })
                await websocket.close()
                return
            
            saved_data, disk_time = result
            print(f"📀 Loaded player {player_name} (disk time: {disk_time:.2f}s)")
            if cave_full:
                await websocket.send_json({"type": "error", "code": "cave_full", "message": "CAVE FULL",
                                           "welcome": "wizard" if saved_data.get("wizard") else "again"})
                await websocket.close()
                return
        elif cave_full:
            await websocket.send_json({"type": "error", "code": "cave_full", "message": "CAVE FULL", "welcome": "new"})
            await websocket.close()
            return
        else:
            # New player - create account
            print(f"Creating new player: {player_name}")
            saved_data = create_player(player_name, password)
            saved_data['password_hash'] = hash_password(password)
            
            # Send disk activity notification
            await websocket.send_json({
                "type": "disk_activity",
                "operation": "write"
            })
            
            # Save immediately
            success, disk_time = save_player(saved_data)
            if not success:
                await websocket.send_json({
                    "type": "error",
                    "code": "save_failed",
                    "message": "Fail(F)"
                })
                await websocket.close()
                return
            
            is_new_player = True
            print(f"✅ New player {player_name} created and saved (disk time: {disk_time:.2f}s)")
        
        # Create player object
        player = Player(player_name, websocket, saved_data)
        player.password_hash = saved_data['password_hash']  # Store for saving later
        # A station number, as the Econet gave each machine (USERS shows it to a Wizard)
        used = {getattr(p, 'station', 0) for p in game_state.players.values()}
        player.station = next(n for n in range(1, 255) if n not in used)
        game_state.add_player(player)
        active_connections[player_name] = websocket
        
        # Send welcome message (matching original BBC Micro game). 630 IFG: the
        # flag as saved, before this login's promotion (840)
        if saved_data.get("wizard"):
            welcome_msg = "Welcome Powerful Wizard"
        elif not is_new_player:
            welcome_msg = "Welcome again to CAVE"
        else:
            welcome_msg = "Welcome new caver"
        
        # 630-890: the welcome; "You are the only caver here." (700); the rank
        # (860-880); then PROCH, everyone in CAVE, you included
        other_players = [p for p in game_state.players.values() if p.name != player_name]
        lines = [welcome_msg]
        if len(other_players) == 0:
            # CAVE's line 700 also reloaded OBJINIT here, starting the cave
            # again; this one keeps its state while no one is in it (agreed)
            lines.append("You are the only caver here.")
        lines += player.entry_messages                                  # 840-880: "...rank of WIZARD", "Master Caver", "Warrior"
        welcome_msg = "\n".join(lines)
        player_list_msg = (await command_parser.who(player))["message"]   # PROCH, its blank line too (5670)
        
        await send_to_player(player, {
            "type": "welcome",
            "message": welcome_msg,
            "player_list": player_list_msg,
            "player": player.to_dict(),
            "new_player": is_new_player,
            "admin": player.name in config.get("admins", [])
        })
        
        # Line 890: PRINT"Your stamina is ";INTD
        # Show player's stamina after the player list
        await send_to_player(player, {
            "type": "message",
            "text": f"Your stamina is {int(player.stamina)}",
            "style": "normal"
        })
        
        # 970 PROCK: the room, and (f=0) the room told you've arrived
        await send_room_update(player)
    
    try:
        while True:
            # Receive command from client
            data = await websocket.receive_json()
            await handle_command(player, data)
            
    except WebSocketDisconnect:
        # Check if this was an intentional quit
        if hasattr(player, 'is_quitting') and player.is_quitting:
            print(f"👋 {player_name} quit normally")
            # Player already removed in QUIT handler, nothing more to do
            return
        
        # Player disconnected unexpectedly - keep them in game for 5 minutes
        print(f"🔌 {player_name} disconnected - keeping in game for {player.disconnect_timeout}s")
        
        # If portcullis is up, lower it (player let go of rope)
        if game_state.portcullis_up:
            print(f"🪢 {player_name} disconnected while holding rope - lowering portcullis")
            game_state.portcullis_up = False
            
            # Broadcast to rooms 29 and 30
            await broadcast_to_room(29, {
                "type": "message",
                "text": "The portcullis FALLS",
                "style": "action"
            })
            await broadcast_to_room(30, {
                "type": "message",
                "text": "The portcullis FALLS",
                "style": "action"
            })
            # No need to refresh room display - the message is enough
        
        player.mark_disconnected()
        del active_connections[player_name]
        
        # Announce to other players (they're still in the game, just disconnected)
        await broadcast_to_room(player.room_id, {
            "type": "message",
            "text": f"{player.display_name} has lost connection (still in cave).",
            "style": "action"
        })
        
    except Exception as e:
        print(f"WebSocket error for {player_name}: {e}")
        if player_name in active_connections:
            del active_connections[player_name]
        
        # If portcullis is up, lower it (player let go of rope)
        if game_state.portcullis_up:
            print(f"🪢 {player_name} error while holding rope - lowering portcullis")
            game_state.portcullis_up = False
            
            # Broadcast to rooms 29 and 30
            await broadcast_to_room(29, {
                "type": "message",
                "text": "The portcullis FALLS",
                "style": "action"
            })
            await broadcast_to_room(30, {
                "type": "message",
                "text": "The portcullis FALLS",
                "style": "action"
            })
            # No need to refresh room display - the message is enough
        
        # Mark as disconnected but don't remove from game
        if player_name in game_state.players:
            game_state.players[player_name].mark_disconnected()

async def execute_force(player: Player, method: str) -> dict:
    """
    FORCE once the command is in (4200-4250). A Wizard's is "Magic!" and
    can't fail; Magic otherwise works from anywhere, like TELEPORT (4240);
    Strength needs the caver here (FNA, 4210) and beats them only if your
    stamina limit, less 10, reaches the stamina their slot shows (4220).
    The Amulet blocks it all (FNI, 4250)
    """
    target_player = game_state.get_player(player.force_target)
    if not target_player:
        return {"message": ""}
    # I$, what the victim is told forced them: "Magic!", "Magic", or the name
    player.force_by = method if method in ("Magic!", "Magic") else player.display_name
    if method == "Magic":
        if random.randint(1, 20 // command_parser.z(player)) > 1 + (3 if player.has("Ruby") else 0):
            return {"message": "Nothing Happens"}                        # 4240
    elif method == "Strength":
        if target_player.room_id != player.room_id:
            return {"message": f"But {player.force_name} isn't here", "beeps": 1}
        if (player.max_stamina - 10) < target_player.published_stamina or random.randint(1, 3) == 1:
            target_player.published_stamina = int(target_player.stamina)  # PROCC(7,...): they publish again (1660)
            return {"message": "Failure"}
    if target_player.has("Amulet"):                                     # 4250 FNI
        return {"message": "Your magical powers are blocked !!!", "beeps": 1}
    return {"message": "", "force_success": True}


async def run_force(player: Player, method: str):
    """The forcer's end of it, then the victim's station (event 9, line 1680)"""
    result = await execute_force(player, method)
    if result.get("message"):
        await send_to_player(player, {"type": "message", "text": result["message"], "beeps": result.get("beeps", 0)})
    target = game_state.get_player(player.force_target) if result.get("force_success") else None
    by, command = player.force_by, player.force_command or ""
    player.force_state = player.force_target = player.force_command = None
    if target and not target.is_disconnected:
        await forced(target, by, command)


async def forced(target: Player, by: str, command: str):
    """
    1680: PRINT''"You are being FORCEd by "+$&7702:VDU7,7, the command after
    the victim's prompt (PROCk), PROCT, "You regain control..." and a blank
    line, then the victim's own prompt and what they'd typed (left to the
    client). A command that asks a second question (a Wizard can FORCE SAY)
    hands back control once it's answered
    """
    await send_to_player(target, {"type": "message", "text": f"\nYou are being FORCEd by {by}", "beeps": 2})
    command = command_parser.cave_case(command)
    await send_to_player(target, {"type": "message", "text": ("____*" if target.wizard else "*") + command})
    target.busy = True                                                  # 1680 is a GOSUB out of FNG
    try:
        result = await command_parser.parse(target, command) if command else {}
        await process_result(target, result)
        await after_command(target)      # the room shown now, not at the victim's next RETURN
    finally:
        target.busy = False
    if getattr(target, "pending_input", None):
        target.regain_after = True
    elif target.name in game_state.players:
        await send_to_player(target, {"type": "message", "text": "You regain control...\n"})


async def handle_command(player: Player, data: dict):
    """
    A line (or for FNG, a key) from a caver's keyboard, then "prompt": the
    browser shows the prompt again only now, after the room (970 PROCK
    comes before 980 PROCS)
    """
    player.busy = True                     # FNG isn't running: no passes at this station
    try:
        await run_command(player, data)
    finally:
        player.busy = False
    if player.name in game_state.players and not getattr(player, "is_quitting", False) \
            and not getattr(player, "holding_rope", False):             # 3730: no prompt till RETURN
        await send_to_player(player, {"type": "prompt"})


async def run_command(player: Player, data: dict):
    command = data.get("command", "").strip()

    # FNJ (4270): one key, M for Magic, anything else (RETURN too) Strength
    if player.force_state == 'awaiting_method':
        await run_force(player, "Magic" if command[:1].upper() == 'M' else "Strength")
        await after_command(player)
        return

    # 3730 REPEATUNTILFNG=CHR$13: holding the rope, only RETURN (RELEASE) counts
    if getattr(player, "holding_rope", False):
        if command.upper() == "RELEASE":
            await process_result(player, await command_parser.release(player))
            await after_command(player)
        return

    # PROCS ends at line 2050 as RETURN is pressed (FNK's lines don't):
    # D=D-0.2:D=D+(TIME-i)/(2000+G*1000):i=TIME:IFD>J D=J
    pending = getattr(player, "pending_input", None)
    if not pending:
        player.regenerate_stamina()

    # 4170-4190: the command to FORCE. A Wizard's goes straight to 4250
    if player.force_state == 'awaiting_command':
        player.force_command = command
        word = command_parser.cave_case(command).partition(' ')[0]
        if player.wizard:
            await run_force(player, "Magic!")
        elif word in ('QUIT', 'FORCE', 'TELL', 'SAY', 'ACTIVITY', 'COLLAPSE'):
            player.force_state = player.force_target = player.force_command = None
            await send_to_player(player, {"type": "message", "text": "NOT THAT ONE!"})
        else:
            player.force_state = 'awaiting_method'
            await send_to_player(player, {"type": "message", "text": "Use Magic or Strength (M/S)?",
                                          "single_key": True, "force_prompt": True})
        await after_command(player)
        return

    if not command and not pending:                                     # 1920: PROCT("") does nothing
        await after_command(player)
        return
    result = await command_parser.parse(player, command)
    await process_result(player, result)
    if pending and not getattr(player, "pending_input", None) and getattr(player, "regain_after", False):
        player.regain_after = False
        await send_to_player(player, {"type": "message", "text": "You regain control...\n"})
    await after_command(player)


async def after_command(player: Player):
    """980: IFf<>B THEN 970 (PROCK); and D<=0 is noticed straight away"""
    if player.name not in game_state.players or getattr(player, "is_quitting", False):
        return
    if player.f != player.room_id and not getattr(player, "pending_input", None):
        await send_room_update(player)
    await check_death(player)


async def process_result(player: Player, result: dict):
    """What a command did, at this station and the others"""
    # Handle QUIT sequence with delays (matching BBC Micro timing)
    if result.get("quit_sequence"):                                     # 2700-2810
        await send_to_player(player, {"type": "disable_input"})
        if result.get("weak"):                                          # 2700: PROCF, and your attacker is credited
            await procf(player, credit_killer=True)
        await send_to_player(player, {"type": "clear_screen"})         # 2710 VDU26,12
        if player.score > 4000:
            player.score = 4000
            await send_to_player(player, {"type": "message", "text": "Aren't you fed up with CAVE?", "style": "system"})
        await send_to_player(player, {"type": "message", "text": "Hold on", "style": "system"})
        if not result.get("weak"):
            await procf(player)
        await asyncio.sleep(0.8)
        await send_to_player(player, {"type": "message", "text": "..", "style": "system"})
        from player_data import save_player
        save_data = player.to_save_dict()
        if hasattr(player, 'password_hash'):
            save_data['password_hash'] = player.password_hash
        await send_to_player(player, {"type": "disk_activity", "operation": "write"})
        success, disk_time = save_player(save_data)
        await asyncio.sleep(0.3)
        await send_to_player(player, {"type": "message", "text": ".", "style": "system"})
        await asyncio.sleep(0.8)
        if not success:
            await send_to_player(player, {"type": "message", "text": "Fail(F)", "style": "system"})
        else:
            await send_to_player(player, {"type": "message", "text": "Saved.", "style": "system"})
        await asyncio.sleep(1.0)
        await send_to_player(player, {"type": "disconnect", "message": "Goodbye!"})   # 2810 *GOING
        player.is_quitting = True
        game_state.remove_player(player)
        active_connections.pop(player.name, None)
        await player.websocket.close()
        return
    
    # Handle QUIT command (old style, shouldn't be reached)
    if result.get("quit"):
        # Send goodbye message
        await send_to_player(player, {
            "type": "message",
            "text": result.get("message", "Your progress has been saved. Farewell!"),
            "style": "system"
        })
        
        # Disconnect player
        if result.get("disconnect"):
            await send_to_player(player, {
                "type": "disconnect",
                "message": "Goodbye!"
            })
            # Close will be handled by the disconnect exception
            await player.websocket.close()
        return
    
    # Handle holding rope - tell client to wait for RETURN (BEFORE sending the message)
    if result.get("holding_rope"):
        await send_to_player(player, {
            "type": "holding_rope"
        })
    
    # Send result to player
    if result.get("message"):
        # Determine style - check for combat flag or explicit style
        if result.get("combat"):
            style = "combat"
        else:
            style = result.get("style", "normal")
        
        # Get beep count (VDU7 simulation)
        beeps = result.get("beeps", 0)
        
        # Skip sending message immediately if this is a VIEW command
        # (message will be sent after disc sound and graphics in view_room handler)
        if not result.get("view_room"):
            print(f"DEBUG: Sending message: '{result['message']}' with style: {style}")
            
            message_data = {
                "type": "message",
                "text": result["message"],
                "style": style,
                "beeps": beeps
            }
            
            # Add inline prompt if present (for FORCE command)
            if result.get("inline_prompt"):
                message_data["inline_prompt"] = result["inline_prompt"]
            # Second prompts: a line in FNK's rules, or one key (FNG); text that
            # stays on the line, or joins the one before
            for key in ("input", "max", "single_key", "inline", "append"):
                if result.get(key):
                    message_data[key] = result[key]
            
            await send_to_player(player, message_data)
    
    # Send status_message separately (for commands like ZAP that have both main and status messages)
    if result.get("status_message"):
        print(f"DEBUG: Sending status_message: '{result['status_message']}'")
        await send_to_player(player, {
            "type": "message",
            "text": result["status_message"],
            "style": "combat"  # Status messages always go to status area
        })
    
    # Send player update if vodka/poison/medicine was consumed or player state changed
    if result.get("healed") or result.get("poisoned") or result.get("cured") or result.get("vodka_level"):
        print(f"Sending player_update for {player.name}. Vodka level: {player.vodka_level}")
        await send_to_player(player, {
            "type": "player_update",
            "player": player.to_dict()
        })
    
    # A way out (PROCP) only changes B: the main loop's PROCK shows the room
    # and tells the rooms (after_command). LOOK, and GO, WALK and RUN moved
    # or not (2290), call PROCK themselves
    if result.get("look") or result.get("look_after"):
        await send_room_update(player)

    # PROCY (1770): WIZ, TELEPORT, ROOM. f=d, so no "has arrived" (PROCL)
    if result.get("room_changed"):
        player.f = player.room_id
        await send_room_update(player)
        
        # Announce to old room if teleport flag is set
        if result.get("teleport") and result.get("old_room") and result["old_room"] != player.room_id:
            await broadcast_to_room(result["old_room"], {
                "type": "message",
                "text": vanish_text(player),
                "style": "action",
                "beeps": 1
            })
        
        # Announce to new room if teleport flag is set
        if result.get("teleport") and result.get("old_room") != player.room_id:
            await broadcast_to_room(player.room_id, {
                "type": "message",
                "text": appear_text(player),
                "style": "action",
                "beeps": 1
            }, exclude=player.name)
    
    # Broadcast to all players (HELP command - BBC Micro PROCA(&7700,&77FE))
    if result.get("broadcast_all"):
        message_text = result.get("broadcast_all")
        await broadcast_to_all({
            "type": "message",
            "text": message_text,
            "style": "action",  # Goes to status area
            "beeps": 1          # every message from the network rings the bell (1580)
        })
    
    # Broadcast chat messages (to room only)
    if result.get("broadcast"):
        # Check if this is a raw broadcast (like HELLO command)
        if result.get("broadcast_raw"):
            broadcast_text = f"{player.display_name} {result['broadcast']}"
        else:
            broadcast_text = f"{player.display_name}: {result['broadcast']}"   # PROCHA: E$+": "+M$
        
        await broadcast_to_room(player.room_id, {
            "type": "message",
            "text": broadcast_text,
            "style": "action",
            "beeps": 1
        }, exclude=player.name)
    
    # Handle TELL messages (line 4120: PROCC(1,?(T+8),E$+":"+M$))
    if result.get("tell_all"):
        # Broadcast to all players (Wizard only)
        message_text = result.get("tell_message")
        await broadcast_to_all({
            "type": "message",
            "text": message_text,
            "style": "combat",  # PROCC type 1 = status area
            "beeps": 1
        })
    elif result.get("tell_target"):
        # Send to specific player
        target_name = result.get("tell_target")
        target_player = game_state.get_player(target_name)
        if target_player:
            message_text = result.get("tell_message")
            await send_to_player(target_player, {
                "type": "message",
                "text": message_text,
                "style": "combat",  # PROCC type 1 = status area (appears in status window)
                "beeps": 1
            })
    
    # Handle ANNOY messages (line 3640: PROCC(1,?(T+8),E$+" is ANNOYing you!"))
    if result.get("annoy_player"):
        target_name = result.get("annoy_player")
        target_player = game_state.get_player(target_name)
        if target_player:
            message_text = result.get("annoy_message")
            await send_to_player(target_player, {
                "type": "message",
                "text": message_text,
                "style": "combat"  # PROCC type 1 = status area
            })
    
    # Handle LIGHTS broadcast (line 2970/2980: "The Lights come ON/OFF")
    if result.get("lights_broadcast"):
        # Broadcast to all players (not just room)
        await broadcast_to_all({
            "type": "message",
            "text": result.get("lights_broadcast"),
            "style": "action",
            "beeps": 1
        })
        # Nobody's room is drawn again: the dark is found at the next PROCK
    
    # Handle VIEW command - display remote room (BBC Micro line 6501: OSCLI"LO.R."+STR$(N))
    if result.get("view_room"):
        view_room_id = result.get("view_room")
        view_room = game_state.get_room(view_room_id)
        
        if view_room:
            # 6470: "You concentrate, and the crystal ball glows, ..." first
            await send_to_player(player, {"type": "message", "text": result["message"], "style": "normal"})
            # Send disk activity notification (BBC Micro: OSCLI"LO.R." loads from disk)
            if result.get("disc_sound"):
                await send_to_player(player, {
                    "type": "disk_activity",
                    "operation": "read"
                })
                
                # Simulate disk read delay
                await asyncio.sleep(0.15)
            
            # PROCv loads R.<room>, the text alone: no picture
            # Add delay before showing text (like LOOK command)
            await asyncio.sleep(0.2)
            
            # Now send the delayed message (after disc sound and graphics)
            if result.get("view_message"):
                style = result.get("style", "normal")
                beeps = result.get("beeps", 0)
                
                await send_to_player(player, {
                    "type": "message",
                    "text": result["view_message"],
                    "style": style,
                    "beeps": beeps
                })
    
    # Handle PULL rope (portcullis) - line 3730: raise portcullis temporarily
    if result.get("portcullis_raised"):
        # Broadcast to rooms 29 and 30
        await broadcast_to_room(29, {
            "type": "message",
            "text": "The portcullis goes UP",
            "style": "action",
            "beeps": 1
        }, exclude=player.name)
        await broadcast_to_room(30, {
            "type": "message",
            "text": "The portcullis goes UP",
            "style": "action",
            "beeps": 1
        }, exclude=player.name)
        # No need to refresh room display - the message is enough
    
    # Handle RELEASE rope (portcullis lowered) - line 3770
    if result.get("portcullis_lowered"):
        # Broadcast to rooms 29 and 30
        await broadcast_to_room(29, {
            "type": "message",
            "text": "The portcullis FALLS",
            "style": "action",
            "beeps": 1
        }, exclude=player.name)
        await broadcast_to_room(30, {
            "type": "message",
            "text": "The portcullis FALLS",
            "style": "action",
            "beeps": 1
        }, exclude=player.name)
        # No need to refresh room display - the message is enough
    
    # Handle COLLAPSE command (line 2620: Wizard triggers cave collapse for all players)
    if result.get("collapse"):
        wizard_name = result.get("wizard_name")
        print(f"💥 {wizard_name} triggered COLLAPSE - killing all other players!")
        
        # Get list of players to kill (everyone except the wizard who issued the command)
        players_to_kill = [p for p in list(game_state.players.values())
                           if p.name != wizard_name and not p.is_disconnected]   # a ghost's station isn't running
        
        # Disable input for all players who will die
        for p in players_to_kill:
            await send_to_player(p, {
                "type": "disable_input"
            })
        
        # 1620: each other station prints "Cave collapses", PROCF, *GOING
        for p in players_to_kill:
            await send_to_player(p, {"type": "message", "text": "Cave collapses", "style": "normal"})
        
        # Small pause before death sequence
        await asyncio.sleep(1.0)
        
        # Kill all players except the wizard (matching line 1620: PROCF:*GOING)
        for p in players_to_kill:
            p.deaths += 1
            
            # Make all creatures forget about this player
            game_state.reset_creatures_targeting_player(p.name)
            
            # Handle death sequence (save and GOING screen, but skip "Life is slipping away" message)
            # Cave collapse goes straight to PROCF:*GOING without the death message
            await handle_player_death(p, skip_death_message=True)
            
            # Remove player from game state
            game_state.remove_player(p)
            if p.name in active_connections:
                del active_connections[p.name]
        
        # 2620: then PROCH for the Wizard
        await send_to_player(player, {"type": "message", "text": (await command_parser.who(player))["message"], "style": "normal"})
        print(f"✅ COLLAPSE complete - {len(players_to_kill)} players killed, {wizard_name} survives")
        return
    
    # Handle SUMMON player (line 2170: PROCC(8,?(T+8),CHR$B) - event 8 = teleport)
    if result.get("summon_player"):
        target_name = result.get("summon_player")
        target_player = game_state.get_player(target_name)
        if target_player:
            summon_room = result.get("summon_to_room")
            old_room = result.get("summon_old_room")  # Get old room from result, not from player
            
            print(f"🔮 SUMMON: {player.name} (room {player.room_id}) summoning {target_player.name} (room {old_room}) to room {summon_room}")
            
            # Their station does PROCY (1670): "You vanish", both rooms told, the new room shown
            await send_to_player(target_player, {"type": "message", "text": "\nYou vanish " + random.choice(["", "in a puff of smoke"]),
                                                 "style": "normal", "beeps": 2})
            await broadcast_to_room(old_room, {"type": "message", "text": vanish_text(target_player), "style": "action", "beeps": 1},
                                    exclude=target_player.name)
            target_player.room_id = target_player.f = summon_room       # PROCY: f=d:B=d, then PROCK
            await send_room_update(target_player)
            await broadcast_to_room(summon_room, {"type": "message", "text": appear_text(target_player), "style": "action", "beeps": 1},
                                    exclude=target_player.name)
    
    # A creature summoned (PROCO, 3350): its old room and its new one are told
    if result.get("creature_moved"):
        moved = result["creature_moved"]
        await broadcast_to_room(moved["old_room"], {"type": "message", "style": "action", "beeps": 1,
                                "text": f"The {moved['name']} {random.choice(cave_data.VANISHES)}s " + random.choice(["", " into thin air"])},
                                exclude=player.name)                     # PROCD skips your own slot
        await broadcast_to_room(moved["new_room"], {"type": "message", "style": "action", "beeps": 1,
                                "text": f"The {moved['name']} {random.choice(cave_data.APPEARS)}s!"}, exclude=player.name)

    # Update inventory
    if result.get("inventory_changed"):
        await send_to_player(player, {
            "type": "inventory",
            "items": player.inventory
        })
    
    # Fighting (commands.py): your own status lines (PROCB), the room told
    # (PROCD), points (?&A01), and a blow for another caver to take
    for text in result.get("status", []):
        await send_to_player(player, {"type": "message", "text": text, "style": "combat"})
    for room_id, text in result.get("room_note", []):
        await broadcast_to_room(room_id, {"type": "message", "text": text, "style": "action", "beeps": 1}, exclude=player.name)
    if result.get("credit"):
        await credit_points(player, result["credit"])
    if result.get("attack"):
        a = result["attack"]
        victim = game_state.get_player(a["victim"])
        if victim:
            await receive_attack(victim, a["kind"], a["damage"], a["by"], attacker=player)

async def send_room_update(player: Player):
    """
    PROCK (lines 1010-1190). Coming into a room publishes where you are and
    your stamina (1010). The room's file comes off the disc when it isn't the
    one loaded (1030), and unless FAST the station waits 1+V/5 seconds from
    there (1050). In the dark that's all ("It is too dark to see"), and f
    stays behind, so the main loop looks again after every command (980).
    In the light: the room, the cavers here, who is told you've arrived and
    left (PROCL, 1366), the things; the picture only when the room changed
    """
    room = game_state.get_room(player.room_id)
    if not room:
        return
    B = player.room_id
    if player.f != B:                                                   # 1010 !(A+12)=D
        player.published_stamina = int(player.stamina)
    start = time.monotonic()
    if player.loaded_room != B:                                         # 1030 OSCLI"LO.R."
        await send_to_player(player, {"type": "disk_activity", "operation": "read"})
        await asyncio.sleep(0.15)
    if not player.fast_mode:                                            # 1050 REPEATUNTILTIME>s+100+20*V
        await asyncio.sleep(max(0.0, (100 + 20 * player.vodka_level) / 100 - (time.monotonic() - start)))
    lit = game_state.lights_on or player.has("Crystal")                 # 1060
    if not lit:
        await send_to_player(player, {"type": "room", "player": player.to_dict(), "room": {
            "id": B, "text": "It is too dark to see", "exits": room["exits"], "has_graphic": False, "graphic_url": None}})
        return
    came_from, player.f = player.f, B                                   # 1080 f=B
    has_graphic = player.loaded_room != B and B in game_state.rooms_with_graphics and not player.fast_mode
    player.loaded_room = B                                              # n=B
    await send_to_player(player, {
        "type": "room",
        "room": {
            "id": B,
            "text": command_parser.room_text(player),
            "exits": room["exits"],
            "has_graphic": has_graphic,
            "graphic_url": f"/graphics/room_{B}.png" if has_graphic else None,
        },
        "player": player.to_dict(),
    })
    if came_from != B:                                                  # 1366-1367 PROCL(B,TRUE)
        await broadcast_to_room(B, {"type": "message", "text": f"{player.display_name} has arrived.",
                                    "style": "action", "beeps": 1}, exclude=player.name)
        await broadcast_to_room(came_from, {"type": "message", "text": f"{player.display_name} has just left.",
                                            "style": "action", "beeps": 1}, exclude=player.name)

def vanish_text(player: Player) -> str:
    """PROCY (1770): E$+" "+C$(RND(3))+"s "+LEFT$(O$,LENO$*(RND(2)-1)), O$=" into thin air" """
    return f"{player.display_name} {random.choice(cave_data.VANISHES)}s " + random.choice(["", " into thin air"])

def appear_text(player: Player) -> str:
    """PROCY (1770): E$+" "+F$(RND(3))+"s from thin air" """
    return f"{player.display_name} {random.choice(cave_data.APPEARS)}s from thin air"

async def send_to_player(player: Player, message: dict):
    """Send a message to a specific player"""
    if player.name in active_connections:
        try:
            await active_connections[player.name].send_json(message)
        except Exception as e:
            print(f"Error sending to {player.name}: {e}")

async def broadcast_to_room(room_id: int, message: dict, exclude: str = None):
    """Broadcast a message to all players in a room"""
    players = game_state.get_players_in_room(room_id)
    
    for player in players:
        if exclude and player.name == exclude:
            continue
        await send_to_player(player, message)

async def broadcast_to_all(message: dict, exclude: str = None):
    """Broadcast a message to all connected players"""
    for player_name, websocket in list(active_connections.items()):
        if player_name == exclude:
            continue
        try:
            await websocket.send_json(message)
        except Exception as e:
            print(f"Error broadcasting to {player_name}: {e}")

# Serve static files
import os
from pathlib import Path

# Get the directory containing this file
BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app.mount("/graphics", StaticFiles(directory=str(STATIC_DIR / "graphics")), name="graphics")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/admin")
async def admin_page():
    """Serve the admin dashboard page"""
    return FileResponse(str(STATIC_DIR / "admin.html"))

@app.get("/map")
async def map_page():
    """Serve the dungeon map page"""
    return FileResponse(str(STATIC_DIR / "map.html"))

@app.get("/rooms-parsed.yml")
async def rooms_yaml():
    """Serve the rooms YAML file for the map"""
    return FileResponse(str(BASE_DIR / "rooms-parsed.yml"))

@app.get("/api/config")
async def get_config():
    """API endpoint to get client-facing config values"""
    return {
        "map_available": config.get("map_available", True),
        "version": config.get("version", "1.2.0"),
        "intro_licensee": config.get("intro_licensee", "cave.extricate.org")
    }

@app.get("/api/name-check/{name}")
async def name_check(name: str):
    """Whether a caver of this name is saved: CAVE's 7-letter limit is for new names only"""
    from player_data import player_exists
    name = fnb(name)
    return {"exists": bool(name) and (player_exists(name) or name in game_state.players)}

@app.get("/")
async def root():
    """Serve the main game page"""
    return FileResponse(str(STATIC_DIR / "index.html"))

@app.get("/health")
async def health():
    """Health check endpoint"""
    return {
        "status": "ok",
        "players": len(game_state.players),
        "rooms": len(game_state.rooms)
    }

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )
