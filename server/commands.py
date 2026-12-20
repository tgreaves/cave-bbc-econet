"""
CAVE's commands, translated from the BASIC (original/cave-plus/original/Cave;
listed by scripts/list_basic.py). parse() is PROCT, lines 2190-2810, in
CAVE's order; each handler names the procedure and lines it follows. The
words are listed in the README. Not in CAVE: ROOM and SETSCORE (admins).
"""

import random
from typing import Dict
from player import Player
from game_state import GameState
import cave_data

class CommandParser:
    def __init__(self, game_state: GameState, config: dict = None):
        self.game_state = game_state
        self.config = config or {}
        
        # Direction mappings
        self.directions = {
            'n': 'north', 'north': 'north',
            's': 'south', 'south': 'south',
            'e': 'east', 'east': 'east',
            'w': 'west', 'west': 'west',
            'u': 'up', 'up': 'up',
            'd': 'down', 'down': 'down'
        }
        
        # Invalid direction messages (from OBJINIT/DATA file)
        # BBC Micro line 200: G$(1-3) loaded from DATA file
        # Used when player tries to go in a blocked direction (line 2230: PRINTG$(RND(3)))
        self.invalid_direction_messages = [
            "I am sorry, but I cannot go in that direction.",
            "I cannot see how I can go that way."
        ]
        
        # Invalid command messages (from OBJINIT/DATA file)
        # BBC Micro line 200: E$(1-3) loaded from DATA file
        # Note: Using only semantically appropriate messages for unknown commands
        self.invalid_messages = [
            "I don't understand",
            "Could you re-phrase that?"
        ]
    
    @staticmethod
    def add_article(name: str) -> str:
        """Add 'A' or 'An' before a name based on first letter"""
        vowels = "AEIOU"
        first_letter = name[0].upper() if name else ""
        article = "An" if first_letter in vowels else "A"
        return f"{article} {name}"
    
    # ------------------------------------------------------------------
    # PROCT (lines 2190-2810): what CAVE does with a command
    # ------------------------------------------------------------------

    LETTER_DIRECTIONS = {'N': 'north', 'S': 'south', 'W': 'west', 'E': 'east', 'U': 'up', 'D': 'down'}
    ATTACKS = {'HIT', 'SHOOT', 'BURN', 'ZAP', 'STAB', 'BITE', 'STRIKE', 'THUMP', 'PUNCH', 'KICK'}

    @staticmethod
    def cave_case(command: str) -> str:
        """
        A command as CAVE's line editor makes it (PROCS, lines 1880-2020):
        letters and one space only, the first word in capitals, and after the
        space a capital then small letters ("GET Dagger"), 30 characters at most
        """
        out = ''
        for ch in command:
            if ch == ' ':
                if out and ' ' not in out:
                    out += ' '
                continue
            if not ch.isascii() or not ch.isalpha() or len(out) >= 30:
                continue
            if ' ' not in out:
                out += ch.upper()
            elif out.index(' ') < len(out) - 1:
                out += ch.lower()
            else:
                out += ch.upper()
        return out.rstrip()

    def dont_understand(self) -> Dict:
        return {"message": random.choice(cave_data.DONT_UNDERSTAND)}

    def is_admin(self, player: Player) -> bool:
        return player.name in self.config.get("admins", [])

    async def parse(self, player: Player, command: str) -> Dict:
        """Parse and execute a command, in the order CAVE tries them (PROCT)"""
        # A second prompt (FNK's line, FNG's key) waiting for its answer
        pending = getattr(player, "pending_input", None)
        if pending:
            player.pending_input = None
            return await pending(command)
        # Not in CAVE: the admin commands, typed with digits and spaces (see README)
        word, _, rest = command.strip().partition(' ')
        if word.upper() == 'ROOM' and self.is_admin(player):
            return await self.room(player, rest.strip())
        if word.upper() == 'SETSCORE' and self.is_admin(player):
            return await self.setscore(player, rest.strip())
        command = self.cave_case(command)
        if not command:
            return {"message": ""}
        # Line 2070: C$ is the first word, D$ the rest (D$=C$ when there is no rest)
        C, _, D = command.partition(' ')
        args = D                       # '' when there was only one word
        if not D:
            D = C
        G = player.rank == "Wizard"

        # Holding the rope (line 3730): RETURN lets go, sent by the client as RELEASE
        if C == 'RELEASE' and getattr(player, 'holding_rope', False):
            return await self.release(player)

        # 2210: no fighting in the mortuary
        if player.room_id == 19 and C in self.ATTACKS:
            return {"message": "You can't do it here."}
        # 2220-2240: a direction, in full or by its letter; any other single letter is a way that isn't there
        for name in cave_data.DIRECTIONS:
            if cave_data.fnb(name) == C:
                C = C[0]
        if len(C) == 1:
            if C in self.LETTER_DIRECTIONS:
                return await self.move(player, self.LETTER_DIRECTIONS[C])
            return {"message": random.choice(cave_data.CANT_GO)}
        if C == 'KILL':                                                    # 2250
            return {"message": "Life is not that simple...try HIT", "beeps": 1}
        if C in ('GET', 'TAKE', 'LIFT', 'PICKUP'):                         # 2260
            return await self.get_item(player, args)
        if C in ('ON', 'OFF') and C == D:                                  # 2270: ON or OFF alone means the lights
            C = 'LIGHTS'
        if (C in ('POWER', 'SWITCH') or C.startswith('LIGHT')) and player.room_id == 12:   # 2280
            return await self.lights(player, D)
        if C in ('GO', 'WALK', 'RUN'):                                     # 2290
            return await self.go(player, D)
        if C == 'DEBUG':                                                   # 2300
            return {"message": "\x83BITES\x88DE\x85BOTTOM : \x83OW!!"}
        if C in ('DROP', 'THROW'):                                         # 2310
            return await self.drop_item(player, D)
        if C == 'PULL' and D == 'Rope':                                    # 2320
            return await self.pull(player, D)
        if C == 'SUMMON':                                                  # 2330
            return await self.summon(player, args)
        if C == 'EXAMINE':                                                 # 2340
            return {"message": "You see nothing special"}
        if C in ('EXA', 'LOO'):                                            # 2350
            return {"message": "Idiot!"}
        if C == 'DEPOSIT':                                                 # 2355
            return await self.deposit(player, D)
        if C == 'HELLO':                                                   # 2360
            return await self.hello(player)
        if C == 'FAST' and G:                                              # 2370
            return await self.fast(player)
        if C == 'VIEW':                                                    # 2380
            return await self.view(player, args)
        if C == 'SLOW':                                                    # 2390
            return await self.slow(player)
        if C == 'FORCE':                                                   # 2400
            return await self.force(player, args)
        if C == 'DEPLOY' and G:                                            # 2410
            return await self.deploy(player, args)
        if C == 'TELEPORT':                                                # 2420
            return await self.teleport(player, args)
        if C == 'PACIFY' and G:                                            # 2430
            return await self.pacify(player, args)
        if C == 'ANNOY':                                                   # 2440
            return await self.annoy(player, args)
        # 2450 END (back to BASIC, leaving a ghost) is left out on purpose
        if C == 'DRINK':                                                   # 2460
            return await self.drink(player, D)
        if C == 'ALIAS' and G:                                             # 2470
            return await self.alias(player, args)
        if C in ('USERS', 'CAVERS'):                                       # 2480
            return await self.who(player)
        if C == 'SHOOT':                                                   # 2490
            return await self.shoot(player, args)
        if C == 'BURN':                                                    # 2500
            return await self.burn(player, args)
        if C == 'ZAP' and G:                                               # 2510
            return await self.zap(player, args)
        if C == 'STAB':                                                    # 2520
            return await self.stab(player, args)
        if C == 'EXORCISE':                                                # 2530
            return await self.exorcise(player)
        if C == 'LOOK':                                                    # 2540
            return await self.look(player)
        if C == 'ACTIVITY' and G:                                          # 2550
            return await self.activity(player, args)
        if C in ('SPEAK', 'SAY', 'ASK'):                                   # 2560
            return await self.say(player, args)
        if C == 'HELP':                                                    # 2570
            return await self.help(player)
        if C == 'REGEN' and G:                                             # 2580
            return await self.regen(player)
        if C in ('SCORE', 'STATUS'):                                       # 2590
            return await self.score(player)
        if C == 'INVENT':                                                  # 2600
            return await self.inventory(player, D if args else player.display_name)
        if G and C == 'WIZ':                                               # 2610
            return await self.wiz(player)
        if C == 'COLLAPSE' and G:                                          # 2620
            return await self.collapse(player)
        if C == 'BITE':                                                    # 2630
            return await self.bite(player, args)
        if C in ('HIT', 'STRIKE', 'THUMP', 'PUNCH', 'KICK'):               # 2640
            return await self.hit(player, args)
        if C == 'POISON':                                                  # 2650
            return await self.poison(player, args)
        if C == 'TELL':                                                    # 2660
            return await self.tell(player, args)
        if C == 'CHARGE':                                                  # 2665
            return await self.charge_staff(player, D)
        if C != 'QUIT':                                                    # 2670
            return self.dont_understand()
        return await self.quit_game(player)                                # 2680-2810

    def procg(self, player: Player, verb: str, args: str):
        """
        PROCG (line 3960) and what follows it: with no name, the last one used
        (R$), said aloud; "Myself???" for your own; then FND. Returns
        (name, kind, found, lines, beeps): kind is None when there's no one
        """
        lines, beeps = [], 0
        D = args
        if not args:
            D = getattr(player, "last_name", player.display_name)
            lines.append(f"{verb} {D}")
        player.last_name = D                                            # 3980 R$=D$
        myself = cave_data.fnb(D) == cave_data.fnb(player.display_name)
        if myself:
            lines.append("Myself???")
            beeps += 1
        kind, found = self.find(player, D)
        if kind is None and D != "All":                                 # 4000 VDU21 hides FND's complaint for All
            lines.append(found["message"])
            beeps += found.get("beeps", 0)
        if myself:                                                      # 4002 IFFNB(D$)=E$ T=&A00
            kind = None
        return D, kind, found, lines, beeps

    async def go(self, player: Player, D: str) -> Dict:
        """
        GO, WALK or RUN (PROCt, line 5700): D$ names a direction, or the start
        of one; then, moved or not, the room again (line 2290: PROCt:PROCK)
        """
        letter = ''
        for name in cave_data.DIRECTIONS:
            if name.startswith(D):
                letter = D[0]
        if not letter:
            result = {"message": "I understand only North,South,West,East Up & Down", "beeps": 1}
        else:
            result = await self.move(player, self.LETTER_DIRECTIONS[letter.upper()])
        if not result.get("moved"):
            result["look_after"] = True
        return result

    async def move(self, player: Player, direction: str) -> Dict:
        """
        A way out (2240 and PROCP, 6380). Before you go, an aggressive live
        creature here may follow you (6410): RND(1)<follow/1000. It leaves
        first ("The X has left" on your own status line, PROCB), and you're
        told "The X follows you!"
        """
        can_move, next_room = self.game_state.can_move(player, direction)
        if not can_move:
            return {"message": random.choice(cave_data.CANT_GO)}       # 2230 PRINTG$(RND(3))
        result = {"moved": True, "old_room": player.room_id, "direction": direction}
        followers = []
        for creature in sorted(self.game_state.get_creatures_in_room(player.room_id), key=lambda c: c.index):
            if creature.is_dead or creature.behavior != 'A':
                continue
            if random.random() < creature.follow_chance / 1000:
                walked = await self.game_state.walk_creature(creature, direction)
                if walked:
                    followers.append(creature.name)
                    result.setdefault("room_note", []).append((walked["old_room"], f"The {creature.name} has left"))
                    result.setdefault("room_note", []).append((walked["new_room"], f"The {creature.name} has just wandered in"))
                    result.setdefault("status", []).append(f"The {creature.name} has left")
        if followers:
            result["message"] = "\n".join(f"The {name} follows you!" for name in followers)
        player.room_id = next_room
        return result

    @staticmethod
    def article(name: str) -> str:
        """PROCV (line 1220): "A", and an "n" for each capital vowel in the name"""
        return "A" + "n" * sum(1 for v in "AEIOU" if v in name) + " " + name

    def thing_order(self, name: str) -> int:
        return cave_data.NAMES.index(name) if name in cave_data.NAMES else len(cave_data.NAMES)

    def room_text(self, player: Player, room: int = None, lit: bool = False) -> str:
        """
        PROCK (lines 1010-1190): the description, or "It is too dark to see";
        the portcullis (PROCX); the cavers here, with their stamina for a
        Wizard (PROCL); then the objects and creatures in CAVE's order (PROCN)
        """
        gs = self.game_state
        where = player.room_id if room is None else room
        room = gs.get_room(where)
        if not room:
            return ""
        if not lit and not gs.lights_on and not player.has("Crystal"):   # 1060
            return "It is too dark to see"
        lines = [room["description"].rstrip("\n")]
        if where in (29, 30):                                          # 1300
            lines.append("The Portcullis is " + ("UP" if gs.portcullis_up else "DOWN"))
        for p in gs.get_players_in_room(where):                       # 1330-1360
            if p.name == player.name:
                continue
            line = f"{p.display_name} is here"
            if player.rank == "Wizard":
                line += f" stamina {p.published_stamina}"               # 1350 !(T+12)
            lines.append(line)
        things = [(self.thing_order(o), o) for o in gs.get_objects_in_room(where)]
        things += [(c.index - 1, c.name) for c in gs.get_creatures_in_room(where)]
        for _, name in sorted(things, key=lambda t: t[0]):            # 1380 PROCN
            lines.append(f"{self.article(name)} is here.")
        return "\n".join(lines)

    async def look(self, player: Player) -> Dict:
        """LOOK (line 2540): PROCK"""
        return {"look": True}

    def find(self, player: Player, name: str):
        """
        FND (line 4390): a creature of that name here, else anywhere, else a
        caver ("I don't know who that is"). Returns ('creature', c),
        ('player', p) or (None, message)
        """
        gs = self.game_state
        here = [c for c in gs.get_creatures_in_room(player.room_id) if c.name == name]
        if here:
            return 'creature', here[0]
        anywhere = [c for c in gs.creatures.values() if c.name == name]
        if anywhere:
            return 'creature', anywhere[0]
        wanted = cave_data.fnb(name)
        for p in gs.players.values():
            if cave_data.fnb(p.display_name) == wanted and not p.is_disconnected:   # $T; a ghost runs no station
                return 'player', p
        return None, {"message": "I don't know who that is", "beeps": 1}

    def carried(self, p: Player):
        return sorted(p.inventory, key=self.thing_order)

    async def inventory(self, player: Player, name: str) -> Dict:
        """INVENT (PROCd, line 6280): what a caver is carrying, one to a line"""
        kind, found = self.find(player, name)
        if kind is None:
            return found
        if kind == 'creature':
            return {"message": " "}                                      # 6310 PRINT: one blank line
        if found.room_id != player.room_id and not (player.rank == "Wizard" or player.score >= 500):
            return {"message": f"But {name} is not here.", "beeps": 1}  # 6320
        return {"message": "\n".join(self.carried(found))}

    async def get_item(self, player: Player, D: str) -> Dict:
        """
        GET, TAKE, LIFT or PICKUP (PROC_, line 5770). CAVE's "Sorry - I can't"
        (5830) can't be reached: its test reads the byte after the last
        creature, which is always 0, so an unknown word isn't "here" either
        """
        gs = self.game_state
        if not D:
            return {"message": "TAKE What?"}                             # 5770
        if D == "All":                                                  # 5890
            taken = 0
            for name in sorted(gs.get_objects_in_room(player.room_id), key=self.thing_order):
                if not player.can_carry_more():
                    break
                if player.has_magic_item and player.is_magic_item(name):
                    continue
                gs.remove_object_from_room(player.room_id, name)
                player.add_item(name)
                taken += 1
            return {"message": f"{taken:>10} Object{'' if taken == 1 else 's'} picked up.\n", "inventory_changed": True}
        creature_here = any(c.name == D for c in gs.get_creatures_in_room(player.room_id))
        if D not in gs.get_objects_in_room(player.room_id) and not creature_here:
            return {"message": f"I don't see a {D} here."}                # 5800
        if creature_here:
            return {"message": f"The {D} is getting annoyed", "beeps": 1}   # 5840
        if not player.can_carry_more():
            return {"message": "My hands are full-I can carry no mode.", "beeps": 1}   # 5850
        if player.has_magic_item and player.is_magic_item(D):
            return {"message": "One magic item only !", "beeps": 1}     # 5855
        gs.remove_object_from_room(player.room_id, D)
        player.add_item(D)
        return {"message": "Taken.", "inventory_changed": True}          # 5857

    async def drop_item(self, player: Player, D: str) -> Dict:
        """DROP or THROW (PROCa, line 5940)"""
        gs = self.game_state
        if D == "All":                                                  # 6060
            if not player.inventory:
                return {"message": "I am not carrying anything", "beeps": 1}
            for name in list(player.inventory):
                player.remove_item(name)
                gs.add_object_to_room(player.room_id, name)
            return {"message": "All dropped", "inventory_changed": True}
        if D not in cave_data.NAMES:
            return {"message": f"I am not carrying a {D}", "beeps": 1}  # 5960
        if not player.has(D):
            return {"message": f"I am not carrying {D}", "beeps": 1}    # 6010
        player.remove_item(D)
        gs.add_object_to_room(player.room_id, D)
        return {"message": "Dropped.", "inventory_changed": True}        # 6026

    async def say(self, player: Player, args: str) -> Dict:
        """SPEAK, SAY or ASK (PROCHA, line 3830): the message on a line of its own"""
        async def answer(text: str) -> Dict:
            if not text:
                return {"message": "Not Sent"}
            return {"broadcast": text}                                  # 3860 PROCD(1,B,E$+": "+M$)
        player.pending_input = answer
        return {"message": "Enter Message to everyone in this room", "input": "text", "max": 31}     # 4350 IFLENT$>30: 31 letters

    async def who(self, player: Player) -> Dict:
        """USERS or CAVERS (PROCH, line 5630)"""
        lines = ["These people are in CAVE"]
        for p in self.game_state.players.values():
            line = p.display_name
            if player.rank == "Wizard":                                 # 5650 TAB(8);" stamina ";...;TAB(22);"stn ";...
                line = line + " " * (8 - len(line)) if len(line) <= 8 else line + "\n" + " " * 8
                line += f" stamina {p.published_stamina}"               # !(T+12), as their slot has it
                col = len(line.split("\n")[-1])
                line = line + " " * (22 - col) if col <= 22 else line + "\n" + " " * 22
                line += f"stn {getattr(p, 'station', 0)}"
            lines.append(line)
        return {"message": "\n".join(lines) + "\n"}                     # 5670 PRINT

    async def score(self, player: Player) -> Dict:
        """SCORE or STATUS (line 2590)"""
        return {"message": f"Score is {player.score}\nStamina is {int(player.stamina)}\nStamina limit is {int(player.max_stamina)}\n"}

    async def help(self, player: Player) -> Dict:
        """HELP (line 2570): everyone, the caller too, hears it"""
        return {"broadcast_all": f"{player.display_name} is calling for help!"}

    # ------------------------------------------------------------------
    # Fighting: PROCIA (HIT), PROCz (STAB), PROCy (BURN), PROCo (SHOOT),
    # PROCFA (ZAP), PROCAA (BITE), PROCe (POISON). A creature is hurt here;
    # a caver is sent the blow ("attack"), which main.py's receive_attack
    # deals with as the victim's station did (lines 1610-1760)
    # ------------------------------------------------------------------

    @staticmethod
    def rnd(n) -> float:
        """RND(n), as the BBC does it (cave_data.rnd)"""
        return cave_data.rnd(n)

    def creature_points(self, creature) -> int:
        """3320: Q=VAL(MID$(B$,20,3))/30:?&A01=1+RND(Q)+Q"""
        q = creature.max_stamina / 30
        return int(1 + self.rnd(q) + q) & 0xFF

    def creature_dies(self, player: Player, creature, out: Dict):
        """PROCE (3290): the mortuary, and the points"""
        gs = self.game_state
        if creature.room_id in gs.creatures_by_room and creature.obj_id in gs.creatures_by_room[creature.room_id]:
            gs.creatures_by_room[creature.room_id].remove(creature.obj_id)
        dead_in = creature.room_id
        creature.room_id = 19
        creature.stamina = 0
        creature.is_dead = True
        gs.creatures_by_room.setdefault(19, []).append(creature.obj_id)
        if creature.name == "Dragon":                                  # 3290: everyone hears
            out["broadcast_all"] = "The Dragon is Slain!!"
        else:
            out.setdefault("room_note", []).append((dead_in, f"The {creature.name} has passed away"))   # 3310
            out.setdefault("status", []).append(f"The {creature.name} is dead.")
        player.kills += 1
        out["credit"] = self.creature_points(creature)                  # FNG: "You are credited with N points"

    def fight(self, player: Player, verb: str, args: str):
        """PROCG, then who: (D, kind, found, out) with out ready to return"""
        D, kind, found, lines, beeps = self.procg(player, verb, args)
        out = {"message": "\n".join(lines), "beeps": beeps}
        return D, kind, found, out

    def say_line(self, out: Dict, text: str, beeps: int = 0):
        out["message"] = "\n".join(filter(None, [out.get("message"), text]))
        out["beeps"] = out.get("beeps", 0) + beeps

    def creature_here(self, player: Player, creature, D: str, out: Dict) -> bool:
        """FNC (5070): "But the X isn't here" """
        if creature.room_id != player.room_id:
            self.say_line(out, f"But the {D} isn't here", 1)
            return False
        return True

    def caver_here(self, player: Player, target: Player, D: str, out: Dict) -> bool:
        """FNA (5040): "But X isn't here" """
        if target.room_id != player.room_id:
            self.say_line(out, f"But {D} isn't here", 1)
            return False
        return True

    def hurt_creature(self, player: Player, creature, damage: int, out: Dict, report) -> Dict:
        """PROCJ(T,"A"): it turns on you; then its stamina, or PROCE"""
        creature.make_aggressive()
        creature.target_player = player.name
        creature.stamina -= damage
        if creature.stamina <= 0:
            self.creature_dies(player, creature, out)
        else:
            out.setdefault("status", []).append(report(creature))
        return out

    async def hit(self, player: Player, args: str) -> Dict:
        """HIT, STRIKE, THUMP, PUNCH or KICK (PROCIA, 4490)"""
        D, kind, found, out = self.fight(player, "Hitting", args)
        stick = player.has("Stick")
        if kind == 'creature':                                          # PROCCA (4560)
            if self.creature_here(player, found, D, out):
                damage = random.randint(1, 3) + (3 if stick else 0)
                self.hurt_creature(player, found, damage, out, lambda c: f"The {D} is HIT! stamina now {c.stamina}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        by = f"{player.display_name} using the Stick" if stick else player.display_name      # 4530
        out["attack"] = {"victim": found.name, "kind": "hit", "damage": random.randint(1, 3) + (3 if stick else 0), "by": by}
        return out

    async def stab(self, player: Player, args: str) -> Dict:
        """STAB (PROCz, 5150): with the Dagger or the Knife"""
        if not player.has("Dagger") and not player.has("Knife"):
            return {"message": "But you do not have the dagger", "beeps": 1}
        D, kind, found, out = self.fight(player, "STABbing ", args)
        if kind == 'creature':                                          # PROCq (5220)
            if self.creature_here(player, found, D, out):
                self.hurt_creature(player, found, random.randint(1, 4) + 6, out, lambda c: f"The {D}'s Stamina={c.stamina}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        out["attack"] = {"victim": found.name, "kind": "stab", "damage": 6 + random.randint(1, 4), "by": player.display_name}
        return out

    async def burn(self, player: Player, args: str) -> Dict:
        """BURN (PROCy, 4780): with the Flamethrower"""
        if not player.has("Flamethrower"):
            return {"message": "With what?", "beeps": 1}
        D, kind, found, out = self.fight(player, "BURNing", args)
        if kind == 'creature':                                          # PROCp (4850)
            if self.creature_here(player, found, D, out):
                self.hurt_creature(player, found, random.randint(1, 10) + 50, out, lambda c: f"The {D}'s Stamina={c.stamina}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        out["attack"] = {"victim": found.name, "kind": "burn", "damage": random.randint(1, 10) + 50, "by": player.display_name}
        return out

    async def shoot(self, player: Player, args: str) -> Dict:
        """SHOOT (PROCo, 4620): the Bow and an Arrow, which ends up with the target"""
        if not player.has("Bow"):
            return {"message": "You have nothing to SHOOT with.", "beeps": 1}
        if not player.has("Arrow"):
            return {"message": "You have no Arrow", "beeps": 1}
        D, kind, found, out = self.fight(player, "SHOOTing", args)
        gs = self.game_state
        if kind == 'creature':                                          # PROCh (4710)
            if self.creature_here(player, found, D, out):
                player.remove_item("Arrow")                             # 4730 !&A18=B: it falls in the room
                gs.add_object_to_room(player.room_id, "Arrow")
                out["inventory_changed"] = True
                self.hurt_creature(player, found, random.randint(1, 10) + 30, out, lambda c: f"The {D} is SHOT stamina now {c.stamina}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        player.remove_item("Arrow")                                     # 4680 !&A18=T*&100: the target has it
        found.inventory.append("Arrow")                                 # even with full hands
        out["inventory_changed"] = True
        out["attack"] = {"victim": found.name, "kind": "shoot", "damage": random.randint(1, 10) + 30, "by": player.display_name}
        return out

    async def zap(self, player: Player, args: str) -> Dict:
        """
        ZAP (PROCFA, 4910): Wizards, with the Staff and a charge (FNH). Not
        in CAVE: an admin needs neither
        """
        gs = self.game_state
        if not self.is_admin(player):                                   # 4971 FNH
            if not player.has("Staff"):
                return {"message": "You do not have the Staff of Merlin."}
            if gs.staff_charges == 0:
                return {"message": "Nothing happens."}
            gs.a02 = (gs.a02 - 2) & 0xFF                                # 4975 ?&A02=?&A02-2
        D, kind, found, out = self.fight(player, "!ZAPPING!", args)
        if kind == 'creature':                                          # PROCDA (4980)
            if self.creature_here(player, found, D, out):
                self.hurt_creature(player, found, random.randint(1, 40) + 100, out, lambda c: f"The {D} is !ZAPPED! stamina now {c.stamina}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        if found.has("Shield"):                                         # 4950: it comes back at you
            player.take_damage(random.randint(1, 40) + 100)
            out["tell_target"] = found.name
            out["tell_message"] = f"Your shield protects you from a ZAP from{player.display_name}. His stamina is {int(player.stamina)}"
            return out
        out["attack"] = {"victim": found.name, "kind": "zap", "damage": random.randint(1, 40) + 100, "by": player.display_name}
        return out

    async def bite(self, player: Player, args: str) -> Dict:
        """BITE (PROCAA, 5470): a third of the time; a poisoned biter passes it on"""
        D, kind, found, out = self.fight(player, "BITEing", args)
        if kind == 'creature':                                          # PROCr (5560)
            if self.creature_here(player, found, D, out):
                found.make_aggressive()
                found.target_player = player.name
                if random.randint(1, 3) != 1:
                    self.say_line(out, f"The {D} dodges away")
                    return out
                damage = 3 + random.randint(1, 3)
                left = found.stamina - damage
                self.hurt_creature(player, found, damage, out, lambda c: f"The {D}'s Stamina={c.stamina}")
                if left <= 0:                                           # no ENDPROC after PROCE: PROCM too
                    out.setdefault("status", []).append(f"The {D}'s Stamina={int(left)}")
            return out
        if kind is None:
            self.say_line(out, f"But {D} isn't here", 1)               # FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        if random.randint(1, 3) != 1:                                   # 5510
            out["tell_target"] = found.name
            out["tell_message"] = f"{player.display_name} tries to BITE you!"
            self.say_line(out, f"{D} dodges away")
            return out
        out.setdefault("status", []).append(f"{player.display_name} is BITEn")   # 5520 PROCB on the biter's own screen
        if player.poisoned:
            out["attack"] = {"victim": found.name, "kind": "poison", "damage": 0, "by": player.display_name}
        else:
            out["attack"] = {"victim": found.name, "kind": "bite", "damage": 3 + random.randint(1, 3), "by": player.display_name}
        return out

    async def poison(self, player: Player, args: str) -> Dict:
        """POISON (PROCe, 5380): with the Poison"""
        if not player.has("Poison"):
            return {"message": "You do not have the poison", "beeps": 1}
        out = {"message": "", "beeps": 0}
        D = args
        if not args:                                                    # 5400 IFD$=C$D$=R$:PRINT"POISONing ";D$
            D = getattr(player, "last_name", player.display_name)
            self.say_line(out, f"POISONing {D}")
        player.last_name = D
        kind, found = self.find(player, D)
        if kind == 'creature':
            self.say_line(out, f"The cave {D} thrives on POISON!!", 1)  # 5410
            return out
        if kind is None:
            self.say_line(out, found["message"], found.get("beeps", 0))
            self.say_line(out, f"But {D} isn't here", 1)               # 5440 FNA(&A00)
            return out
        if not self.caver_here(player, found, D, out):
            return out
        out["attack"] = {"victim": found.name, "kind": "poison", "damage": 0, "by": player.display_name}
        return out

    async def teleport(self, player: Player, D: str) -> Dict:
        """
        TELEPORT (PROCw, 3110): to an object or a creature. Not in CAVE: an
        admin may go to the magic objects and the Treasure
        """
        gs = self.game_state
        if D not in cave_data.NAMES:
            return {"message": "Known OBJECTS & CCMS only!"}
        admin = self.is_admin(player)
        if D in "CrystalAmuletStaffShieldGuardian" and not admin:      # 3135 INSTR(Hh$,D$)
            return {"message": "A magical force prevents this.", "beeps": 1}
        if D == "Treasure" and not admin:
            return {"message": "Not allowed !!", "beeps": 1}
        index = cave_data.NAMES.index(D) + 1                            # the first of that name, as CAVE's loop finds
        creature = next((c for c in gs.creatures.values() if c.index == index), None)
        if creature:
            room = creature.room_id
        else:
            room = next((r for r, objs in gs.objects.items() if D in objs), 0)
        if room == 0:                                                   # 3140: carried
            return {"message": "That object is being carried by a CAVER"}
        G = player.rank == "Wizard"
        if not G and 15 < room < 21:
            return {"message": "That is in the WIZARD's domain"}
        if not G and random.randint(1, 50 // self.z(player)) > 1 + (4 if player.has("Ruby") else 0):   # 3160
            return {"message": "Nothing happens"}
        return self.vanish_to(player, room)                             # 3170 PROCY(?T)

    async def summon(self, player: Player, args: str) -> Dict:
        """
        SUMMON (PROCZ, 2100): a creature, or a caver, to you. The Ruby helps;
        an Amulet on the caver blocks it (FNI)
        """
        D, kind, found, out = self.fight(player, "SUMMONing", args)
        gs = self.game_state
        if player.rank != "Wizard" and self.rnd(20 / self.z(player)) > 1 + (3 if player.has("Ruby") else 0):
            self.say_line(out, "Nothing Happens")                       # 2130
            return out
        if kind == 'creature':
            if found.room_id != 19:                                     # 2140 PROCO(T,?T,B)
                old = found.room_id
                await gs.move_creature(found, player.room_id)
                out["creature_moved"] = {"name": found.name, "old_room": old, "new_room": player.room_id}
                out.setdefault("status", []).append(f"The {found.name} is here.")
            return out
        if kind is None:                                                # 2160
            self.say_line(out, f"Sorry...wasted effort...{D} is not\nin CAVE")
            return out
        if found.has("Amulet"):                                         # 2165 FNI
            self.say_line(out, "Your magical powers are blocked !!!", 1)
            return out
        out["summon_player"] = found.name                               # 2170 PROCC(8,...,CHR$B): PROCY at their end
        out["summon_to_room"] = player.room_id
        out["summon_old_room"] = found.room_id
        return out

    async def deploy(self, player: Player, args: str) -> Dict:
        """DEPLOY (PROCb, 3190): a creature back from the mortuary, stronger than new"""
        if not args:
            return {"message": "DEPLOY What?"}
        gs = self.game_state
        dead = [c for c in gs.get_creatures_in_room(19) if c.name == args]   # FND as if in room 19
        kind, found = ('creature', dead[0]) if dead else self.find(player, args)
        if kind != 'creature':
            return found if kind is None else {"message": ""}
        if found.room_id != 19:
            return {"message": "CCM must be in mortuary"}
        hi = found.max_stamina                                          # 3220 !T=B+&100*(HI+RND(HI/2))
        found.stamina = int(hi + self.rnd(hi / 2))
        found.is_dead = False
        await gs.move_creature(found, player.room_id)
        return {"message": "Deployed."}

    async def regen(self, player: Player) -> Dict:
        """
        Regenerate all objects and creatures to initial state
        Based on REGEN command from original game (line 2580)
        Wizard-only command - resets the entire game world
        Original: IFC$="REGEN"AND G OSCLI"LO.OBJINIT":PROCU:ENDPROC
        No message is shown in the original
        """
        await self.game_state.load_objinit(self.game_state.players.values())
        # No message in original - just silently regenerates
        return {
            "message": "",
            "regen": True,
            "inventory_changed": True  # Flag to update inventory display
        }
    
    async def charge_staff(self, player: Player, D: str = "") -> Dict:
        """
        CHARGE (PROCf, 5031): "CHARGE Staff" at the altar. CAVE doesn't check
        that you're holding it
        """
        gs = self.game_state
        if D != "Staff":
            return {"message": random.choice(cave_data.CANT_GO)}
        if player.room_id != 1:
            return {"message": "With what ??"}
        charges = gs.staff_charges
        if (gs.a02 >> 1) != 0:                                          # 5034 (?&A02DIV2)AND7<>0: AND binds last
            player.take_damage(self.rnd(charges) * 5)
            return {"message": "You are thrown against the wall."}
        gs.a02 |= 10                                                    # 5035: five charges
        return {"message": "The Staff of Merlin glows in your hand."}

    def vanish_to(self, player: Player, room: int) -> Dict:
        """
        PROCY (1770): off you go to the room; main.py tells both rooms
        (C$/F$) and shows you the new one (PROCK)
        """
        old = player.room_id
        player.room_id = room
        return {"message": "\nYou vanish " + random.choice(["", "in a puff of smoke"]), "beeps": 2,
                "room_changed": True, "teleport": True, "old_room": old}

    def z(self, player: Player) -> int:
        """z: 2 for a Master Caver (line 870), else 1"""
        return 2 if player.rank == "Master Caver" else 1

    async def wiz(self, player: Player) -> Dict:
        """WIZ (2610): PROCY(16), the Wizard's domain"""
        return self.vanish_to(player, 16)

    async def room(self, player: Player, room_number: str) -> Dict:
        """
        Admin command (config.json "admins"): go to a room by its number.
        Not in CAVE. Usage: ROOM 21
        """
        
        # Parse room number
        if not room_number:
            return {"message": "ROOM <number> - Teleport to room number"}
        
        try:
            target_room = int(room_number)
        except ValueError:
            return {"message": "Invalid room number"}
        
        # Check if room exists
        if target_room not in self.game_state.rooms:
            return {"message": f"Room {target_room} does not exist"}
        
        # Teleport to the room (same messaging as TELEPORT)
        old_room = player.room_id
        player.room_id = target_room
        
        return {
            "message": "You concentrate... and suddenly find yourself elsewhere!",
            "room_changed": True,
            "teleport": True,
            "old_room": old_room
        }
    
    async def hello(self, player: Player) -> Dict:
        """
        Say hello and broadcast to room
        Based on line 2360 from original game: PRINT"HELLO!!":PROCD(1,B,E$+" says HELLO!")
        """
        return {
            "message": "HELLO!!",
            "broadcast": "says HELLO!",
            "broadcast_raw": True  # Flag to use raw broadcast without adding "says:"
        }
    
    async def drink(self, player: Player, D: str) -> Dict:
        """DRINK (PROCn, 5300): Vodka (a point, and stamina, to a limit), Poison, Medicine"""
        if D == "Vodka" and player.has("Vodka"):
            player.vodka_level += 1                                     # 5300 V=V+1:?&A01=1:D=D+5+RND(2)
            player.stamina += 5 + random.randint(1, 2)                  # uncapped until the next 2050
            if player.vodka_level > 5:                                  # 5320
                player.vodka_level -= 1
                player.take_damage(7)
                return {"message": "WWhat!! MORE Vodka?", "beeps": 1, "vodka_level": True}
            return {"credit": 1, "vodka_level": True}
        if D == "Poison" and player.has("Poison"):                      # 5340
            player.poisoned = True
            return {"message": "It tastes terrible!", "beeps": 1, "poisoned": True}
        if D == "Medicine" and player.poisoned and player.has("Medicine"):
            player.poisoned = False                                     # 5350
            return {"message": "You are cured", "cured": True}
        if D == "Medicine" and player.has("Medicine"):
            return {"message": "YUCK!"}                                 # 5360
        return {"message": f"You do not have the {D}", "beeps": 1}      # 5370

    async def examine(self, player: Player, item_name: str) -> Dict:
        """
        Examine an object
        Based on line 2340: IFC$="EXAMINE"PRINT"You see nothing special":ENDPROC
        Always returns the same message regardless of what is examined
        """
        return {"message": "You see nothing special"}
    
    async def pull(self, player: Player, D: str) -> Dict:
        """PULL Rope (PROCu, 3700), in rooms 29 and 30; RETURN lets go"""
        gs = self.game_state
        if player.room_id not in (29, 30):
            return {"message": "What Rope?"}
        if gs.portcullis_up:
            return {"message": "But the Rope is already pulled"}
        gs.portcullis_up = True
        player.holding_rope = True
        return {"message": "You pull the rope and the Portcullis    goes up!!\nPress <RETURN> to let go",
                "portcullis_raised": True, "holding_rope": True}

    async def release(self, player: Player) -> Dict:
        """
        Release rope (lower portcullis)
        BBC Micro line 3770: Player releases RETURN key
        - ?&A03=0 (lower portcullis)
        - PRINT"The portcullis falls as you let go of the rope"
        - PROCD(1,29,"The portcullis FALLS")
        - PROCD(1,30,"The portcullis FALLS")
        """
        # Only works if portcullis is currently up
        if not self.game_state.portcullis_up:
            return {"message": ""}  # Silent - no error
        
        # Lower portcullis
        self.game_state.portcullis_up = False
        player.holding_rope = False
        
        return {
            "message": "The portcullis falls as you let go of   the rope",
            "portcullis_lowered": True
        }

    async def activity(self, player: Player, args: str) -> Dict:
        """ACTIVITY (PROCGA, line 2820): one key, a digit or else"""
        async def answer(key: str) -> Dict:
            if len(key) == 1 and "0" <= key <= "9":
                self.game_state.activity_level = int(key)               # 2850 PRINTA$:?&A00=VALA$
                return {"message": key, "append": True}
            return {"message": str(self.game_state.activity_level), "append": True}   # PRINT;?&A00
        player.pending_input = answer
        return {"message": "Enter CCM activity (0-9) ", "inline": True, "single_key": True}

    async def setscore(self, player: Player, args: str) -> Dict:
        """
        Set a player's score (Admin-only)
        Format: SETSCORE <playername> <score>
        Example: SETSCORE FOOBAR 1500
        
        Updates target player's:
        - Score
        - Rank (based on new score)
        - Max stamina (based on new rank)
        - Current stamina (set to max)
        
        Target player must be in game (connected or disconnected but not timed out)
        Admin can use on themselves
        """
        # Check if player is an admin
        admins = self.config.get("admins", [])
        if player.name not in admins:
            return {"message": "Only administrators can use SETSCORE!", "beeps": 1}
        
        # Parse arguments
        if not args:
            return {"message": "Format: SETSCORE <playername> <score>", "beeps": 1}
        
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            return {"message": "Format: SETSCORE <playername> <score>", "beeps": 1}
        
        target_name = parts[0].upper()
        try:
            new_score = int(parts[1])
        except ValueError:
            return {"message": "Score must be a number!", "beeps": 1}
        
        # Validate score (non-negative)
        if new_score < 0:
            return {"message": "Score must be non-negative!", "beeps": 1}
        
        # Find target player in game
        target_player = self.game_state.get_player(target_name)
        if not target_player:
            return {"message": f"{target_name} is not in the game!", "beeps": 1}
        
        # Set new score
        target_player.score = new_score
        
        # Rank, limit and carrying again at once (lines 840-880)
        target_player.update_rank()
        
        # Set current stamina to max
        target_player.stamina = target_player.max_stamina
        
        # Send player_update to target if they're connected
        if not target_player.is_disconnected and target_player.websocket:
            from main import send_to_player
            await send_to_player(target_player, {
                "type": "player_update",
                "player": target_player.to_dict()
            })
            
            # Notify target player
            await send_to_player(target_player, {
                "type": "message",
                "text": f"Your score has been set to {new_score} by {player.display_name}!",
                "style": "combat"
            })
        
        # Confirm to admin
        return {
            "message": f"Set {target_name}'s score to {new_score} (Rank: {target_player.rank}, Stamina: {target_player.max_stamina})"
        }
    
    async def deposit(self, player: Player, item_name: str) -> Dict:
        """
        Deposit treasure at bank (room 56)
        Based on PROCW (lines 3341-3345):
        3341: IFD$<>"Treasure"PRINT"You can't.":ENDPROC
        3343: IF!(&A00+15*4)<>A*&100PRINT"But you have no treasure !":VDU7:ENDPROC
        3344: IFB<>56PRINT"Not here I'm afraid.":ENDPROC
        3345: N=20+RND(20):PRINT"...";N;" points.":H=H+N
        3345: REPEATN=RND(b):UNTILN>20ORN<16:!(&A00+15*4)=N:U=U-1:ENDPROC
        """
        if item_name != "Treasure":                                    # 3341 D$<>"Treasure"
            return {"message": "You can't."}
        if not player.has("Treasure"):                                  # 3343
            return {"message": "But you have no treasure !", "beeps": 1}
        if player.room_id != 56:                                        # 3344
            return {"message": "Not here I'm afraid."}
        points = 20 + random.randint(1, 20)                             # 3345
        player.add_score(points)
        player.remove_item("Treasure")
        self.game_state.objects.setdefault(self.game_state.random_room(), []).append("Treasure")
        return {
            "message": f"You deposit the treasure, which vanishesand you get credited with {points} points.",
            "inventory_changed": True
        }
    
    async def tell(self, player: Player, args: str) -> Dict:
        """TELL (PROCBA, line 4030): who on the command line, the message on a line of its own"""
        D, kind, found, lines, beeps = self.procg(player, "Sending message to", args)
        def done(extra=None, more_beeps=0, **result):
            text = "\n".join(lines + ([extra] if extra else []))
            return {"message": text, "beeps": beeps + more_beeps, **result}
        if D == "All" and player.rank != "Wizard":
            return done("Only Wizards can do that!!", 1)                # 4030
        if D != "All" and kind is None:                                 # 4070
            return done()
        async def answer(text: str) -> Dict:
            if not text:
                return {"message": "Not Sent"}                          # 4080
            if kind == 'creature':
                return {"message": f"The {D} takes no notice"}          # 4100
            if D == "All":                                              # 4110: the message alone, to everyone
                return {"message": "Done.", "tell_all": True, "tell_message": text}
            return {"tell_target": found.name, "tell_message": f"{player.display_name}:{text}"}   # 4120
        player.pending_input = answer
        return done("Enter Message", input="text", max=40 if D == "All" else 31)   # 4350: 30-(D$="All")*9

    async def annoy(self, player: Player, args: str) -> Dict:
        """ANNOY (PROCm, 3590): a creature here turns on you; a caver is told"""
        D, kind, found, out = self.fight(player, "ANNOY", args)
        if kind is None:
            return out
        if kind == 'creature' and found.room_id == player.room_id:
            found.make_aggressive()                                     # 3620 PROCJ(T,"A"), silently
            return out
        if kind == 'creature' or found.room_id != player.room_id:
            self.say_line(out, f"But {D} isn't here!!", 1)              # 3630
            return out
        out["tell_target"] = found.name                                 # 3640
        out["tell_message"] = f"{player.display_name} is ANNOYing you!"
        return out

    async def pacify(self, player: Player, args: str) -> Dict:
        """PACIFY (PROCc, 3650): a creature anywhere calms down; not a caver"""
        D, kind, found, out = self.fight(player, "PACIFY", args)
        if kind is None:
            return out
        if kind == 'player':
            self.say_line(out, f"SORRY- You'll have to talk/TELL {D}\nout of it")
            return out
        found.make_passive()                                            # 3690 PROCJ(T,"B")
        return out

    async def lights(self, player: Player, D: str) -> Dict:
        """
        The switch in room 12 (PROC`, line 2950). CAVE compares the whole of
        ?&A02, Staff charges and all, so with the Staff charged the switch can
        misbehave, as it did
        """
        gs = self.game_state
        if (D == "On" and gs.a02 == 0) or (D == "Off" and gs.a02 == 1):
            return {"message": "The switch is already in that position"}
        if D == "On":
            gs.a02 = (gs.a02 - 1) & 0xFF
            text = "The Lights come ON"
        elif D == "Off":
            gs.a02 = (gs.a02 + 1) & 0xFF
            text = "The Lights go OFF"
        else:
            return {"message": "I can only switch the lights On or Off"}
        return {"lights_broadcast": text, "lights_changed": True}

    async def exorcise(self, player: Player) -> Dict:
        """
        Exorcise ghost (disconnected) players from the game
        Based on PROCR from original game (lines 3000-3100)
        
        Original logic:
        3000: IFGGOTO3040 (Wizards always succeed)
        3020: IFH<500PRINT"Insufficient Experience":ENDPROC (Need 500+ points)
        3030: IFRND(5)<>1PRINT"Concentrate!!":VDU7:ENDPROC (1/5 chance to succeed)
        3040: PROCH:PRINT"Beware of the one called ECONET"
        3060: Check for ghost players and remove them (silently)
        3070: PRINT"You incant the ritual words"
        3070: PRINT"The ghosts are EXORCISEd?"
        3070: Broadcast "The ground trembles!!" to all players (always)
        3070: Move ghost players' objects to armoury (room 20)
        3100: PRINT"And their objects moved to the Armoury"
        
        Note: Messages are always shown, regardless of whether ghosts were found
        """
        import random
        
        # Check success conditions
        is_wizard = (player.rank == "Wizard")
        
        # Line 3000: Wizards always succeed
        if not is_wizard:
            # Line 3020: Need 500+ points
            if player.score < 500:
                return {"message": "Insufficient Experience"}
            
            # Line 3030: 1/5 chance to succeed (RND(5)<>1 means 4/5 fail)
            if random.randint(1, 5) != 1:
                return {"message": "Concentrate!!", "beeps": 1}
        
        # Line 3040: PROCH, then this
        message = (await self.who(player))["message"] + "Beware of the one called ECONET\n"
        
        # Find and remove ghost (disconnected) players
        ghost_players = []
        for p in list(self.game_state.players.values()):
            if p.is_disconnected:
                ghost_players.append(p)
        
        # Remove ghosts silently (lines 3040-3070)
        for ghost in ghost_players:
            # Move all their objects to the armoury (room 20)
            for item in ghost.inventory[:]:
                ghost.remove_item(item)
                if 20 not in self.game_state.objects:
                    self.game_state.objects[20] = []
                self.game_state.objects[20].append(item)
            
            # Not saved: CAVE just cleared the ghost's slot
            
            # Remove from game
            self.game_state.remove_player(ghost)
        
        # Line 3070: Always print these messages (regardless of ghosts found)
        message += "You incant the ritual words\n"
        message += "The ghosts are EXORCISEd?\n"
        # Line 3100: Always print this
        message += "And their objects moved to the Armoury\n"
        message += (await self.who(player))["message"]               # 3100 PROCH
        
        # Line 3070: Always broadcast "The ground trembles!!" to all players
        return {
            "message": message,
            "exorcise_success": True,
            "broadcast_all": "The ground trembles!!"
        }
    
    async def collapse(self, player: Player) -> Dict:
        """
        Trigger cave collapse - kills all OTHER players in the cave
        Based on line 2620 from original game (Wizard-only)
        
        Original logic:
        2620: IFC$="COLLAPSE"ANDGFORX=1TO10:?&7700=3:PROCA(&7700,&7701):A$=INKEY$10:NEXT:PROCH:?&7700=0
        
        - Wizard-only command
        - Sends "Cave collapses" message once to all players
        - Shows player list after collapse (PROCH)
        - Event 3 handler (line 1620): PRINT"Cave collapses":PROCF:*GOING
        - All OTHER players see "Cave collapses", data is saved, kicked to GOING screen
        - The wizard who issues the command survives
        """
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can collapse the cave!"}
        
        # Return collapse flag to trigger the collapse sequence
        # The server will handle broadcasting to all players and the death sequence
        return {
            "collapse": True,
            "wizard_name": player.name
        }

    async def fast(self, player: Player) -> Dict:
        """
        Enable fast mode - skip delays and graphics
        BBC Micro line 2370: IFC$="FAST"ANDG j=TRUE:ENDPROC
        
        Wizard-only command
        When enabled (j=TRUE):
        - Line 1050: Skips room entry delay (REPEATUNTILTIME>s+100+20*V)
        - Line 1080: Skips graphics display (IFjORn=B n=B:ENDPROC)
        
        No message shown - just sets the flag
        """
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can use fast mode!"}
        
        player.fast_mode = True
        return {"message": ""}  # No message in original
    
    async def slow(self, player: Player) -> Dict:
        """
        Disable fast mode - restore normal delays and graphics
        BBC Micro line 2390: IFC$="SLOW"j=FALSE:ENDPROC
        
        Anyone can use this command
        No message shown - just sets the flag
        """
        player.fast_mode = False
        return {"message": ""}  # No message in original

    async def view(self, player: Player, args: str) -> Dict:
        """
        VIEW (PROCv, 6450): with the Crystal, the room a caver or creature is
        in, its text only (no picture), lights or no lights
        """
        if not player.has("Crystal"):
            return {"message": "You stare into your hands."}
        glows = "You concentrate, and the crystal ball   glows, "
        kind, found = self.find(player, args or "VIEW")                 # VDU21 hides FND's complaint
        if kind is None:
            return {"message": glows + "then fades."}
        room = found.room_id
        return {"message": glows + "and you see the following :-\n\n",
                "view_room": room, "view_message": self.room_text(player, room=room, lit=True), "disc_sound": True}

    async def force(self, player: Player, args: str) -> Dict:
        """
        FORCE (PROCl, 4130): a caver made to do a command. CAVE goes on after
        "NYI" for a creature and sends the command to whatever station the
        creature's record happens to hold; here it stops at "NYI"
        """
        D, kind, target_player, out = self.fight(player, "FORCE", args)
        if kind is None:
            return out
        if kind == 'creature':
            self.say_line(out, "NYI")                                    # 4160 PROCg
            return out
        # Store target and initiate interactive prompting
        player.force_target = target_player.name
        player.force_name = D
        player.force_state = 'awaiting_command'
        
        # Line 4170: PRINT"Enter command to FORCE"'"!!";
        # ' = newline, '" = empty string + newline, "!!" = print !!, ; = no newline
        return {
            "message": "\n".join(filter(None, [out.get("message"), "Enter command to FORCE\n"])),
            "inline_prompt": "!!",  # User types on same line as this
            "force_prompt": True
        }

    async def alias(self, player: Player, args: str) -> Dict:
        """ALIAS (PROCx, 3880): a Wizard takes a new name"""
        if not args:
            return {"message": "What new name?", "beeps": 1}
        if args in cave_data.NAMES:                                     # 3900
            return {"message": "Already known", "beeps": 1}
        name = cave_data.fnb(args)
        if any(cave_data.fnb(p.display_name) == name or p.name == name for p in self.game_state.players.values()):
            return {"message": "Already known", "beeps": 1}             # 3902
        if not 0 < len(name) <= 7:
            return {"message": "Incorrect length", "beeps": 1}          # 3920
        player.display_name = name
        return {"message": f"Hello {name}"}                             # 3940

    async def quit_game(self, player: Player) -> Dict:
        """QUIT (2670-2810): not drunk, not poisoned; main.py does the rest"""
        if player.is_drunk():
            return {"message": "Unable to QUIT while under the influence", "beeps": 1}
        if player.poisoned:
            return {"message": "I need some medical help for the POISON", "beeps": 1}
        return {"quit_sequence": True, "weak": player.stamina < 6}      # 2700: too weak counts as killed
