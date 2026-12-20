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
        Move player in a direction
        BBC Micro line 2230: IFLENC$=1ANDINSTR(F$,C$)=0PRINTG$(RND(3)):ENDPROC
        Shows random invalid direction message if can't move
        """
        can_move, next_room = self.game_state.can_move(player, direction)
        
        if not can_move:
            # BBC Micro: PRINTG$(RND(3)) - random invalid direction message
            return {"message": random.choice(cave_data.CANT_GO)}
        
        old_room = player.room_id
        player.room_id = next_room
        
        return {
            "moved": True,
            "old_room": old_room,
            "direction": direction
        }
    
    @staticmethod
    def article(name: str) -> str:
        """PROCV (line 1220): "A", and an "n" for each capital vowel in the name"""
        return "A" + "n" * sum(1 for v in "AEIOU" if v in name) + " " + name

    def thing_order(self, name: str) -> int:
        return cave_data.NAMES.index(name) if name in cave_data.NAMES else len(cave_data.NAMES)

    def room_text(self, player: Player) -> str:
        """
        PROCK (lines 1010-1190): the description, or "It is too dark to see";
        the portcullis (PROCX); the cavers here, with their stamina for a
        Wizard (PROCL); then the objects and creatures in CAVE's order (PROCN)
        """
        gs = self.game_state
        room = gs.get_room(player.room_id)
        if not room:
            return ""
        if not gs.lights_on and not player.has("Crystal"):           # 1060
            return "It is too dark to see"
        lines = [room["description"].rstrip("\n")]
        if player.room_id in (29, 30):                                 # 1300
            lines.append("The Portcullis is " + ("UP" if gs.portcullis_up else "DOWN"))
        for p in gs.get_players_in_room(player.room_id):              # 1330-1360
            if p.name == player.name:
                continue
            line = f"{p.display_name} is here"
            if player.rank == "Wizard":
                line += f" stamina {int(p.stamina)}"
            lines.append(line)
        things = [(self.thing_order(o), o) for o in gs.get_objects_in_room(player.room_id)]
        things += [(c.obj_id - 1, c.name) for c in gs.get_creatures_in_room(player.room_id)]
        for _, name in sorted(things, key=lambda t: t[0]):            # 1380 PROCN
            lines.append(f"{self.article(name)} is here.")
        return "\n".join(lines)

    async def look(self, player: Player) -> Dict:
        """LOOK (line 2540): PROCK"""
        return {"message": self.room_text(player)}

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
            if cave_data.fnb(p.display_name) == wanted or p.name == wanted:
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
            return {"message": "\n"}                                     # 6310 PRINT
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
        return {"message": "Enter Message to everyone in this room", "input": "text", "max": 30}

    async def who(self, player: Player) -> Dict:
        """USERS or CAVERS (PROCH, line 5630)"""
        lines = ["These people are in CAVE"]
        for p in self.game_state.players.values():
            line = p.display_name
            if player.rank == "Wizard":                                 # 5650 TAB(8);" stamina ";...;TAB(22);"stn ";...
                line = line + " " * (8 - len(line)) if len(line) <= 8 else line + "\n" + " " * 8
                line += f" stamina {int(p.stamina)}"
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
        return {"broadcast_all": f"{player.display_name} is calling for help!", "beeps": 1}

    # ------------------------------------------------------------------
    # Fighting: PROCIA (HIT), PROCz (STAB), PROCy (BURN), PROCo (SHOOT),
    # PROCFA (ZAP), PROCAA (BITE), PROCe (POISON). A creature is hurt here;
    # a caver is sent the blow ("attack"), which main.py's receive_attack
    # deals with as the victim's station did (lines 1610-1760)
    # ------------------------------------------------------------------

    @staticmethod
    def rnd(n) -> float:
        """RND(n): 1 to n for n of 1 or more, else a fraction"""
        return random.randint(1, int(n)) if n >= 1 else random.random()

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
            out["beeps"] = out.get("beeps", 0) + 1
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
        if kind is None or not self.caver_here(player, found, D, out):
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
        if kind is None or not self.caver_here(player, found, D, out):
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
        if kind is None or not self.caver_here(player, found, D, out):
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
        if kind is None or not self.caver_here(player, found, D, out):
            return out
        player.remove_item("Arrow")                                     # 4680 !&A18=T*&100: the target has it
        found.add_item("Arrow")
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
        if kind is None or not self.caver_here(player, found, D, out):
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
                self.hurt_creature(player, found, 3 + random.randint(1, 3), out, lambda c: f"The {D}'s Stamina={c.stamina}")
            return out
        if kind is None or not self.caver_here(player, found, D, out):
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
            return out
        if not self.caver_here(player, found, D, out):
            return out
        out["attack"] = {"victim": found.name, "kind": "poison", "damage": 0, "by": player.display_name}
        return out

    async def teleport(self, player: Player, target_name: str) -> Dict:
        """
        Teleport to an object or creature
        Based on original game logic (PROCw/PROCp - lines 3110-3170)
        Success depends on player rank, level (score), and Ruby possession
        
        Restrictions (in order):
        3135: IFINSTR(Hh$,D$)<>0PRINT"A magical force prevents this." (MODIFIED: Wizards can teleport to magic items)
        3136: IFD$="Treasure"PRINT"Not allowed !!"
        3140: IF?T=0PRINT"That object is being carried by a CAVER"
        3150: IFG=FALSEAND?T>15AND?T<21PRINT"That is in the WIZARD's domain"
        """
        if not target_name:
            return {"message": "Teleport to what?"}
        
        target_name_lower = target_name.lower()
        
        # Search for object in rooms
        target_room = None
        target_object = None
        
        # Check all rooms for the object
        for room_id, room in self.game_state.rooms.items():
            objects = self.game_state.objects.get(room_id, [])
            for obj in objects:
                if target_name_lower in obj.lower():
                    target_room = room_id
                    target_object = obj
                    break
            if target_room:
                break
        
        # Check creatures
        if not target_room:
            for creature in self.game_state.creatures.values():
                if target_name_lower in creature.name.lower() and not creature.is_dead:
                    target_room = creature.room_id
                    target_object = creature.name
                    break
        
        if not target_room:
            return {"message": "Known OBJECTS & CREATURES only!"}
        
        # Check if player is an admin
        admins = self.config.get("admins", [])
        is_admin = player.name in admins
        
        # Line 3135: Check if trying to teleport to a magic item
        # IFINSTR(Hh$,D$)<>0PRINT"A magical force prevents this.":VDU7:ENDPROC
        # MODIFICATION: Non-admin wizards CANNOT teleport to magical objects
        # Admin wizards CAN teleport to magical objects
        if target_object and Player.is_magic_item(target_object):
            if not is_admin:
                return {"message": "A magical force prevents this.", "beeps": 1}
        
        # Line 3136: Check if trying to teleport to Treasure
        # IFD$="Treasure"PRINT"Not allowed !!":VDU7:ENDPROC
        # MODIFICATION: Admins CAN teleport to Treasure
        if target_object and "treasure" in target_object.lower():
            if not is_admin:
                return {"message": "Not allowed !!", "beeps": 1}
        
        # Line 3140: Check if object is being carried by another player
        # IF?T=0PRINT"That object is being carried by a CAVER":ENDPROC
        for other_player in self.game_state.players.values():
            if other_player.name != player.name:
                for item in other_player.inventory:
                    if target_name_lower in item.lower():
                        return {"message": "That object is being carried by a CAVER"}
        
        # Line 3150: Check if in Wizard's domain (rooms 16-20) and player is not a wizard
        # IFG=FALSEAND?T>15AND?T<21PRINT"That is in the WIZARD's domain":ENDPROC
        if player.rank != "Wizard" and 16 <= target_room <= 20:
            return {"message": "That is in the WIZARD's domain"}
        
        # Calculate success chance (Line 3160)
        # IFG=FALSEANDRND(50/z)>1-4*((A*&100)=!&A28)PRINT"Nothing happens":ENDPROC
        # &A28 = &A00 + 10*4 = Object 10 (Ruby)
        # BBC BASIC TRUE = -1, so: 1-4*TRUE = 1-4*(-1) = 1+4 = 5
        # Wizards always succeed
        if player.rank == "Wizard":
            success = True
        else:
            # Determine player level (1 or 2 based on score)
            # Line 870: IFH>=500ANDNOTG z=2 (Master Caver only)
            if player.rank == "Master Caver":
                player_level = 2
            else:
                player_level = 1
            
            # Check if player has Ruby (improves TELEPORT success)
            # Line 3160: (A*&100)=!&A28 checks if Ruby (object 10 at &A28) is carried
            has_ruby = any("ruby" in item.lower() for item in player.inventory)
            
            # Formula checks for FAILURE: if roll > threshold, print "Nothing happens"
            # So SUCCESS when: roll <= threshold
            import random
            roll = random.randint(1, 50 // player_level)
            threshold = 5 if has_ruby else 1  # 1-4*(-1)=5 with Ruby, 1-4*0=1 without
            
            # If roll > threshold, it FAILS
            if roll > threshold:
                success = False
            else:
                success = True
        
        if not success:
            return {"message": "Nothing happens"}
        
        # Teleport successful!
        old_room = player.room_id
        player.room_id = target_room
        
        return {
            "message": "You concentrate... and suddenly find yourself elsewhere!",
            "room_changed": True,
            "teleport": True,
            "old_room": old_room
        }
    
    async def summon(self, player: Player, target_name: str) -> Dict:
        """
        Summon an object or creature to player's location
        Based on PROCZ from original game (line 2100)
        Wizards always succeed, others have chance based on level and Amulet
        """
        import random
        
        if not target_name:
            return {"message": "Summon what?"}
        
        target_name_lower = target_name.lower()
        is_wizard = (player.rank == "Wizard")
        
        # Check if player has the Amulet (increases success chance)
        has_amulet = any("amulet" in item.lower() for item in player.inventory)
        
        # Find the target (creature or object)
        target_creature = None
        target_object = None
        target_player = None
        target_room = None
        
        # Search for creatures first
        for creature in self.game_state.creatures.values():
            if target_name_lower in creature.name.lower() and not creature.is_dead:
                target_creature = creature
                target_room = creature.room_id
                break
        
        # If not a creature, search for objects
        if not target_creature:
            for room_id, objects in self.game_state.objects.items():
                for obj in objects:
                    if target_name_lower in obj.lower():
                        target_object = obj
                        target_room = room_id
                        break
                if target_object:
                    break
        
        # If not object or creature, search for players (line 4450: FND searches players)
        if not target_creature and not target_object:
            target_player = self.game_state.get_player(target_name)
            if target_player and target_player.name != player.name:
                target_room = target_player.room_id
        
        # Check if target exists
        if not target_creature and not target_object and not target_player:
            return {"message": f"Sorry...wasted effort...{target_name} is not in CAVE"}
        
        # Non-wizards have a chance to fail
        if not is_wizard:
            # Calculate success chance: RND(20/z) > 1-3*(has_amulet)
            # z = player level (1 or 2), assume 1 for now
            player_level = 2 if player.score >= 500 else 1
            success_threshold = 1 - (3 if has_amulet else 0)
            
            if random.random() * (20 / player_level) > success_threshold:
                return {"message": "Nothing Happens"}
        
        # Summon creature
        if target_creature:
            # Don't summon from mortuary (room 19)
            if target_creature.room_id == 19:
                return {"message": "Nothing Happens"}
            
            # Move creature to player's room
            old_room = target_creature.room_id
            await self.game_state.move_creature(target_creature, player.room_id)
            
            # BBC Micro format: "The [creature] is here." in status area
            return {
                "message": f"The {target_creature.name} is here.",
                "combat": True,  # Send to status area
                "summoned": True
            }
        
        # Summon object
        if target_object:
            # Remove from old room
            if target_room in self.game_state.objects:
                if target_object in self.game_state.objects[target_room]:
                    self.game_state.objects[target_room].remove(target_object)
            
            # Add to player's room
            if player.room_id not in self.game_state.objects:
                self.game_state.objects[player.room_id] = []
            self.game_state.objects[player.room_id].append(target_object)
            
            return {
                "message": f"The {target_object} appears!",
                "summoned": True
            }
        
        # Summon player (line 2170: PROCC(8,?(T+8),CHR$B) - event 8 = teleport)
        if target_player:
            old_room = target_player.room_id
            # DON'T change room here - let main.py handle it after broadcasting messages
            
            return {
                "message": f"{target_player.display_name} has been summoned!",
                "summon_player": target_player.name,
                "summon_old_room": old_room,
                "summon_to_room": player.room_id,
                "summoned": True
            }
    
    async def deploy(self, player: Player, target_name: str) -> Dict:
        """
        Deploy (resurrect) a creature from the mortuary
        Based on PROCb from original game (line 3190)
        Wizard-only command
        """
        import random
        
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can deploy creatures!"}
        
        if not target_name:
            return {"message": "DEPLOY What?"}
        
        target_name_lower = target_name.lower()
        
        # Search for creature in mortuary (room 19)
        mortuary_creatures = self.game_state.get_creatures_in_room(19)
        
        target_creature = None
        for creature in mortuary_creatures:
            if target_name_lower in creature.name.lower():
                target_creature = creature
                break
        
        if not target_creature:
            return {"message": "CCM must be in mortuary"}
        
        # Resurrect creature with random health (50-100% of max)
        new_health = target_creature.max_stamina + random.randint(0, target_creature.max_stamina // 2)
        target_creature.stamina = new_health
        target_creature.is_dead = False
        target_creature.is_aggressive = False
        target_creature.target_player = None
        
        # Move from mortuary to player's room
        if 19 in self.game_state.creatures_by_room:
            if target_creature.obj_id in self.game_state.creatures_by_room[19]:
                self.game_state.creatures_by_room[19].remove(target_creature.obj_id)
        
        target_creature.room_id = player.room_id
        if player.room_id not in self.game_state.creatures_by_room:
            self.game_state.creatures_by_room[player.room_id] = []
        self.game_state.creatures_by_room[player.room_id].append(target_creature.obj_id)
        
        return {
            "message": "Deployed.",
            "deployed": True
        }
    
    async def regen(self, player: Player) -> Dict:
        """
        Regenerate all objects and creatures to initial state
        Based on REGEN command from original game (line 2580)
        Wizard-only command - resets the entire game world
        Original: IFC$="REGEN"AND G OSCLI"LO.OBJINIT":PROCU:ENDPROC
        No message is shown in the original
        """
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can regenerate!"}
        
        # Clear all player inventories to prevent object duplication
        for p in self.game_state.players.values():
            p.inventory = []
        
        # Reload creatures (this will reset all creatures to initial positions)
        await self.game_state.load_creatures(clear_existing=True)
        
        # Reload objects (reset to initial positions, clearing existing)
        await self.game_state.load_initial_objects(clear_existing=True)
        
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
        if charges != 0:                                                # 5034
            player.take_damage(self.rnd(charges) * 5)
            return {"message": "You are thrown against the wall."}
        gs.a02 |= 10                                                    # 5035: five charges
        return {"message": "The Staff of Merlin glows in your hand."}

    async def wiz(self, player: Player) -> Dict:
        """
        Wizard command to teleport to room 16 (Wizard's domain)
        Based on line 2610 from original game
        """
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can use this command!"}
        
        # Teleport to room 16
        old_room = player.room_id
        player.room_id = 16
        
        return {
            "message": "You vanish in a puff of smoke!",
            "room_changed": True,
            "teleport": True,
            "old_room": old_room
        }
    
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
    
    async def drink(self, player: Player, item_name: str) -> Dict:
        """
        Drink vodka, poison, or medicine
        Based on PROCn (lines 5300-5370)
        """
        if not item_name:
            return {"message": "Drink what?", "beeps": 1}
        
        item_name_lower = item_name.lower()
        
        # Check if player has the item
        found_item = None
        for item in player.inventory:
            if item_name_lower in item.lower():
                found_item = item
                break
        
        if not found_item:
            return {"message": f"You do not have the {item_name}", "beeps": 1}
        
        # Determine what was drunk
        item_lower = found_item.lower()
        
        if "vodka" in item_lower:
            result = player.drink_vodka()
            print(f"Player {player.name} drank vodka. Vodka level now: {player.vodka_level}")
            # Vodka stays in inventory (original behavior - not consumed)
            return result
        
        elif "poison" in item_lower:
            result = player.drink_poison()
            # Poison stays in inventory (original behavior - not consumed)
            return result
        
        elif "medicine" in item_lower:
            result = player.drink_medicine()
            # Medicine stays in inventory (original behavior - not consumed)
            return result
        
        else:
            return {"message": f"You can't drink the {found_item}!", "beeps": 1}
    
    async def examine(self, player: Player, item_name: str) -> Dict:
        """
        Examine an object
        Based on line 2340: IFC$="EXAMINE"PRINT"You see nothing special":ENDPROC
        Always returns the same message regardless of what is examined
        """
        return {"message": "You see nothing special"}
    
    async def pull(self, player: Player, item_name: str) -> Dict:
        """
        Pull rope to raise portcullis (rooms 29-30)
        BBC Micro lines 3700-3770 (PROCu):
        - Line 3700: IFB<>29 AND B<>30PRINT"What Rope?":ENDPROC
        - Line 3720: IF?&A03=1PRINT"But the Rope is already pulled":ENDPROC
        - Line 3730: ?&A03=1 (raise portcullis)
        - Line 3730: PRINT"You pull the rope and the Portcullis goes up!!"
        - Line 3730: PRINT'"Press <RETURN> to let go"
        - Line 3730: PROCD(1,29,"The portcullis goes UP")
        - Line 3730: PROCD(1,30,"The portcullis goes UP")
        - Line 3730: REPEATUNTILFNG=CHR$13 (wait for RETURN)
        - Line 3730: ?&A03=0 (lower portcullis)
        - Line 3770: PRINT"The portcullis falls as you let go of the rope"
        - Line 3770: PROCD(1,29,"The portcullis FALLS")
        - Line 3770: PROCD(1,30,"The portcullis FALLS")
        
        Note: In web version, we'll auto-release after a short time instead of waiting for RETURN
        """
        # Check if in rooms 29 or 30
        if player.room_id not in [29, 30]:
            return {"message": "What Rope?"}
        
        # Check if target is "Rope"
        if not item_name or "rope" not in item_name.lower():
            return {"message": "Pull what?"}
        
        # Check if already pulled
        if self.game_state.portcullis_up:
            return {"message": "But the Rope is already pulled"}
        
        # Raise portcullis
        self.game_state.portcullis_up = True
        
        return {
            "message": "You pull the rope and the Portcullis goes up!!\n\nPress <RETURN> to let go",
            "portcullis_raised": True,
            "holding_rope": True,  # Special flag to tell client to wait for RETURN
            "beeps": 1
        }
    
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
        
        return {
            "message": "The portcullis falls as you let go of the rope",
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
        
        # Update rank based on new score
        target_player.update_rank()
        
        # Recalculate max stamina based on new rank
        target_player.calculate_stamina()
        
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
        import random
        
        # Must be depositing treasure
        if not item_name or "treasure" not in item_name.lower():
            return {"message": "You can't."}
        
        # Must have treasure in inventory
        has_treasure = any("treasure" in item.lower() for item in player.inventory)
        if not has_treasure:
            return {"message": "But you have no treasure !", "beeps": 1}
        
        # Must be in room 56 (the bank)
        if player.room_id != 56:
            return {"message": "Not here I'm afraid."}
        
        # Award points (20-40)
        points = 20 + random.randint(1, 20)
        player.add_score(points)
        
        # Remove treasure from inventory
        for item in player.inventory[:]:
            if "treasure" in item.lower():
                player.remove_item(item)
                break
        
        # Respawn treasure in random room (not in wizard's domain 16-20)
        # Line 3345: REPEATN=RND(b):UNTILN>20ORN<16
        max_room = max(self.game_state.rooms.keys())
        while True:
            new_room = random.randint(1, max_room)
            if new_room > 20 or new_room < 16:
                break
        
        # Add treasure to new room
        if new_room not in self.game_state.objects:
            self.game_state.objects[new_room] = []
        self.game_state.objects[new_room].append("Treasure")
        
        return {
            "message": f"You deposit the treasure, which vanishes and you get credited with {points} points.",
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
        return done("Enter Message", input="text", max=39 if D == "All" else 30)

    async def annoy(self, player: Player, target_name: str) -> Dict:
        """
        Annoy a creature (makes it aggressive) or player (sends message)
        Based on DEFPROCm (lines 3590-3640)
        
        Original logic:
        3590: PROCG("ANNOY"):IFT=&A00ENDPROC
        3620: IFT>&A00AND?T=BPROCJ(T,"A"):ENDPROC  : REM Set aggressive
        3630: IFT>&A00OR?(T+9)<>BPRINT"But ";D$;" isn't here!!":VDU7:ENDPROC
        3640: PROCC(1,?(T+8),E$+" is ANNOYing you!")  : REM Tell other player
        """
        if not target_name:
            return {"message": "ANNOY what?"}
        
        target_name_lower = target_name.lower()
        
        # Check for creatures in room first
        creatures = self.game_state.get_creatures_in_room(player.room_id)
        for creature in creatures:
            if target_name_lower in creature.name.lower():
                # Found creature - make it aggressive
                if creature.is_dead:
                    return {"message": f"The {creature.name} is dead."}
                
                # Line 3620: PROCJ(T,"A") - make aggressive
                creature.make_aggressive()
                creature.target_player = player.name
                
                return {
                    "message": f"The {creature.name} is now aggressive!",
                    "annoyed_creature": True
                }
        
        # Check for players in room
        target_player = None
        for p in self.game_state.players.values():
            if p.name != player.name and p.room_id == player.room_id:
                if target_name_lower in p.name.lower():
                    target_player = p
                    break
        
        if target_player:
            # Line 3640: PROCC(1,?(T+8),E$+" is ANNOYing you!")
            # Send message to player (appears in status area)
            return {
                "message": f"You annoy {target_player.display_name}",
                "annoy_player": target_player.name,
                "annoy_message": f"{player.display_name} is ANNOYing you!"
            }
        
        # Not found
        return {"message": f"But {target_name} isn't here!!", "beeps": 1}
    
    async def pacify(self, player: Player, target_name: str) -> Dict:
        """
        Pacify a creature (makes it passive) - opposite of ANNOY
        Based on DEFPROCc (lines 3650-3690)
        
        Original logic:
        3650: PROCG("PACIFY"):IFT=&A00ENDPROC (print "PACIFY", check if target exists)
        3680: IFT<&A00PRINT"SORRY- You'll have to talk/TELL ";D$;" out of it":ENDPROC (error if player)
        3690: PROCJ(T,"B"):ENDPROC (set creature to passive behavior)
        
        Wizard-only command
        """
        # Must be a wizard
        if player.rank != "Wizard":
            return {"message": "Only wizards can pacify creatures!"}
        
        if not target_name:
            return {"message": "PACIFY what?"}
        
        target_name_lower = target_name.lower()
        
        # Line 3650: PROCG("PACIFY") - print the command
        # Line 3650: IFT=&A00ENDPROC - check if target exists
        
        # Check for players first (line 3680: IFT<&A00)
        target_player = None
        for p in self.game_state.players.values():
            if target_name_lower in p.name.lower():
                target_player = p
                break
        
        if target_player:
            # Line 3680: PRINT"SORRY- You'll have to talk/TELL ";D$;" out of it"
            return {"message": f"SORRY- You'll have to talk/TELL {target_player.name} out of it"}
        
        # Check for creatures in room
        creatures = self.game_state.get_creatures_in_room(player.room_id)
        target_creature = None
        
        for creature in creatures:
            if target_name_lower in creature.name.lower():
                target_creature = creature
                break
        
        if not target_creature:
            return {"message": f"But {target_name} isn't here!!", "beeps": 1}
        
        # Line 3690: PROCJ(T,"B") - set creature to passive (behavior "B")
        target_creature.is_aggressive = False
        target_creature.target_player = None
        
        # No message in original - just sets the flag
        return {"message": ""}
    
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
        
        # Line 3040: PROCH (show player list) - we'll skip this for now
        # Line 3040: Always print this message
        message = "Beware of the one called ECONET\n"
        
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
            
            # Save their data before removing
            from player_data import save_player
            save_data = ghost.to_save_dict()
            if hasattr(ghost, 'password_hash'):
                save_data['password_hash'] = ghost.password_hash
            save_player(save_data)
            
            # Remove from game
            self.game_state.remove_player(ghost)
        
        # Line 3070: Always print these messages (regardless of ghosts found)
        message += "You incant the ritual words\n"
        message += "The ghosts are EXORCISEd?\n"
        # Line 3100: Always print this
        message += "And their objects moved to the Armoury"
        
        # Line 3070: Always broadcast "The ground trembles!!" to all players
        return {
            "message": message,
            "exorcise_success": True,
            "broadcast_all": "The ground trembles!!",
            "beeps": 1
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

    async def view(self, player: Player, target_name: str) -> Dict:
        """
        Use Crystal Ball to view remote location
        BBC Micro lines 6450-6570 (PROCv)
        
        Line 6450: IF!(&A00+4*12)<>A*&100PRINT"You stare into your hands.":ENDPROC
        Line 6470: PRINT"You concentrate, and the crystal ball glows, ";
        Line 6470: VDU21:N=FND(D$):VDU6
        Line 6470: IFN>=&A00ANDN<(&A04+Z*4)PRINT"then fades.":ENDPROC
        Line 6500: IFN<&A00 N=?(N+9)ELSEIFN>=Z*4+&A00 N=?NELSEPRINT"then fades.":ENDPROC
        Line 6501: Display room description, exits, objects, creatures
        """
        # Check if player has Crystal Ball (object 12 at &A30)
        has_crystal_ball = player.has("Crystal")
        
        if not has_crystal_ball:
            return {"message": "You stare into your hands."}
        
        if not target_name:
            return {"message": "View what?"}
        
        target_name_lower = target_name.lower()
        target_room = None
        target_type = None
        
        # Search for target: player, creature, or object
        # Line 6470: N=FND(D$) - find target
        
        # Check for player first
        target_player = self.game_state.get_player(target_name)
        if target_player and target_player.name != player.name:
            target_room = target_player.room_id
            target_type = "player"
        
        # Check for creature
        if not target_room:
            for creature in self.game_state.creatures.values():
                if target_name_lower in creature.name.lower() and not creature.is_dead:
                    target_room = creature.room_id
                    target_type = "creature"
                    break
        
        # Check for object (but can't view objects - line 6470)
        if not target_room:
            for room_id, objects in self.game_state.objects.items():
                for obj in objects:
                    if target_name_lower in obj.lower():
                        # Line 6470: IFN>=&A00ANDN<(&A04+Z*4)PRINT"then fades.":ENDPROC
                        return {"message": "You concentrate, and the crystal ball glows, then fades."}
        
        # Target not found
        if not target_room:
            return {"message": "You concentrate, and the crystal ball glows, then fades."}
        
        # Line 6501: Display the remote room
        room = self.game_state.get_room(target_room)
        if not room:
            return {"message": "You concentrate, and the crystal ball glows, then fades."}
        
        # Build the immediate message (BBC Micro line 6470: PRINT"You concentrate, and the crystal ball glows, ";)
        immediate_message = "You concentrate, and the crystal ball glows, "
        
        # Build the delayed message (shown after disc sound and graphics)
        delayed_message = "and you see the following :-\n\n"
        
        # Room description
        delayed_message += room["description"]
        
        # Add objects (one per line with A/An)
        objects = self.game_state.get_objects_in_room(target_room)
        if objects:
            delayed_message += "\n"
            for obj in objects:
                delayed_message += f"\n{self.add_article(obj)} is here."
        
        # Add creatures (one per line with A/An)
        creatures = self.game_state.get_creatures_in_room(target_room)
        if creatures:
            delayed_message += "\n"
            for creature in creatures:
                delayed_message += f"\n{self.add_article(creature.name)} is here."
        
        # Add players (one per line)
        other_players = [
            p for p in self.game_state.get_players_in_room(target_room)
            if p.name != player.name
        ]
        if other_players:
            delayed_message += "\n"
            for other_player in other_players:
                delayed_message += f"\n{other_player.display_name} is here"
        
        # Return with immediate message, delayed message, disc sound and graphics
        # BBC Micro line 6501: OSCLI"LO.R."+STR$(N) - loads room (disc sound)
        return {
            "message": immediate_message,  # Sent immediately
            "view_room": target_room,  # Trigger graphics display for target room
            "view_message": delayed_message,  # Sent after disc sound and delays
            "disc_sound": True  # Play disc loading sound
        }

    async def force(self, player: Player, target_name: str) -> Dict:
        """
        Force another player to execute a command
        BBC Micro lines 4130-4250 (PROCl)
        
        Interactive command with multiple prompts:
        1. Get target player
        2. Ask for command to force
        3. Ask for method (Magic or Strength) - wizards skip this
        4. Execute force attempt
        
        Blocked commands: QUIT, FORCE, TELL, SAY, ACTIVITY, COLLAPSE
        """
        # Check if target is specified
        if not target_name:
            return {"message": "Force who?"}
        
        target_name_lower = target_name.lower()
        
        # Find target (player or creature)
        target_player = self.game_state.get_player(target_name)
        target_creature = None
        
        # Prevent forcing yourself
        if target_player and target_player.name == player.name:
            return {"message": "You can't force yourself!"}
        
        # Check for creature
        if not target_player:
            creatures = self.game_state.get_creatures_in_room(player.room_id)
            for creature in creatures:
                if target_name_lower in creature.name.lower() and not creature.is_dead:
                    target_creature = creature
                    break
        
        # Line 4160: IFT>&A00PROCg - Force creature (NYI)
        if target_creature:
            return {"message": "NYI"}
        
        # Target not found
        if not target_player:
            return {"message": f"I don't know who that is", "beeps": 1}
        
        # Store target and initiate interactive prompting
        player.force_target = target_player.name
        player.force_state = 'awaiting_command'
        
        # Line 4170: PRINT"Enter command to FORCE"'"!!";
        # ' = newline, '" = empty string + newline, "!!" = print !!, ; = no newline
        return {
            "message": "Enter command to FORCE\n",
            "inline_prompt": "!!",  # User types on same line as this
            "force_prompt": True
        }

    async def alias(self, player: Player, new_name: str) -> Dict:
        """
        Change wizard's display name (alias/nickname)
        BBC Micro lines 3880-3940 (PROCx)
        
        Line 2470: IFC$="ALIAS"ANDGPROCX - Wizard-only command
        Line 3880: IFC$=D$PRINT"What new name?" - Prompt if no name given
        Line 3900: Check if name already in use by objects
        Line 3902: Check if name already in use by players
        Line 3920: Check name length (1-7 characters)
        Line 3940: $A=D$ - Change display name
        Line 3940: E$=D$ - Update E$ variable
        
        NOTE: This does NOT change the login name or save file name!
        It only changes how the wizard appears to other players.
        """
        # Line 2470: Wizard-only check
        if player.rank != "Wizard":
            return {"message": "You are not powerful enough"}
        
        # Line 3880: Check if name provided
        if not new_name:
            return {"message": "What new name?", "beeps": 1}
        
        # Line 3902: Process name (FNB - uppercase, letters only)
        new_name = ''.join(c.upper() for c in new_name if c.isalpha())
        
        # Line 3920: Check length (1-7 characters)
        if len(new_name) == 0 or len(new_name) > 7:
            return {"message": "Incorrect length", "beeps": 1}
        
        # Line 3900: Check if name is already in use by objects (F=42 objects)
        # A$(T) is the object name array
        object_names = [
            "VODKA", "POISON", "MEDICINE", "STICK", "SWORD", "FLAMETHROWER",
            "LAMP", "ROPE", "TREASURE", "CRYSTAL", "RUBY", "SHIELD",
            "AMULET", "STAFF", "GUARDIAN"  # Plus more objects...
        ]
        if new_name.upper() in [obj.upper() for obj in object_names]:
            return {"message": "Already known", "beeps": 1}
        
        # Line 3902: Check if name already in use by another player (FND function)
        # Check all players in game
        for other_player in self.game_state.players.values():
            if other_player.name != player.name:  # Don't check against self
                if other_player.display_name.upper() == new_name.upper():
                    return {"message": "Already known", "beeps": 1}
        
        # Line 3940: Change display name
        old_name = player.display_name
        player.display_name = new_name
        
        # Line 3940: Broadcast change to network
        # !(A+8)=B*&100+?I:!(A+12)=D:PROCA(A,A+15)
        # This updates the player record on the network
        
        # Line 3940: Confirm change (no broadcast message in original)
        return {
            "message": f"Hello {new_name}"
        }

    async def quit_game(self, player: Player) -> Dict:
        """
        Quit and save player data
        Based on original game QUIT command (lines 2680-2810)
        
        Original sequence:
        2680: IFV>1PRINT"Unable to QUIT while under the influence"
        2690: IFMPRINT"I need some medical help for the POISON"
        2700: IFD<6 (too weak to quit)
        2720: PRINT"Hold on";
        2740: PRINT".."; (save file) PRINT"."
        2810: PRINT"Saved." then *GOING
        """
        # Check if player is drunk (line 2680)
        if player.is_drunk():
            return {
                "message": "Unable to QUIT while under the influence",
                "quit_denied": True,
                "beeps": 1
            }
        
        # Check if player is poisoned (line 2690)
        if player.poisoned:
            return {
                "message": "I need some medical help for the POISON",
                "quit_denied": True,
                "beeps": 1
            }
        
        # Check if stamina is too low (line 2700)
        if player.stamina < 6:
            return {
                "message": "You are too weak to quit safely. Rest first!",
                "quit_denied": True,
                "beeps": 1
            }
        
        # Return quit_sequence flag to trigger multi-stage quit process
        # The server will handle the delayed messages
        return {
            "quit_sequence": True,
            "player": player
        }
