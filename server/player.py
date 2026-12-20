"""
Player class for Cave-Plus
"""
import random

class Player:
    def __init__(self, name: str, websocket, saved_data: dict = None):
        self.name = name  # Login name (never changes)
        self.display_name = name  # Display name (can be changed by ALIAS for Wizards)
        self.websocket = websocket
        self.player_id = id(self)  # Unique ID for this session
        
        # Disconnect tracking
        self.is_disconnected = False
        self.disconnect_time = None
        self.disconnect_timeout = 300  # 5 minutes in seconds
        
        if saved_data:
            # Load from saved data (BBC Micro format: name, score, room)
            self.room_id = saved_data.get('room_id', 1)
            self.score = saved_data.get('score', 0)
            self.wizard = bool(saved_data.get('wizard', False))   # G, saved with the caver
            # E$, as saved (570 INPUT#Y,E$,...): a Wizard's ALIAS stays with them
            self.display_name = saved_data.get('alias') or name
            
            # Everything else starts fresh on login
            self.kills = 0
            self.deaths = 0
            self.inventory = []
            self.staff_charges = 0
            self.vodka_level = 1  # V=1 (line 200): sober is 1, drunk is more
            self.poisoned = False
            self.fast_mode = False  # BBC Micro: j=FALSE (line 200)
            self.has_magic_item = False  # BBC Micro: h=FALSE (line 200)
        else:
            # New player
            self.room_id = random.randint(1, 3)  # 270 B=RND(3)
            self.score = 0
            self.wizard = False
            self.kills = 0
            self.deaths = 0
            self.inventory = []
            self.staff_charges = 0
            self.vodka_level = 1  # V=1 (line 200): sober is 1, drunk is more
            self.poisoned = False
            self.fast_mode = False  # BBC Micro: j=FALSE (line 200)
            self.has_magic_item = False  # BBC Micro: h=FALSE (line 200)
        
        # Lines 840-890: rank, stamina limit, what you can carry and your
        # stamina, worked out once, as you come in
        self.entry_messages = self.enter_cave()
        
        # Stamina regeneration tracking (BBC Micro line 2050: i=TIME)
        import time
        self.last_command_time = time.time()
        
        # FORCE command state tracking
        self.force_state = None  # None, 'awaiting_command', 'awaiting_method'
        self.force_target = None
        self.force_command = None

        # PROCK's memory (1010-1170): f, the room last looked at in the light,
        # and n, the room whose file was last loaded; and the stamina the
        # station last published in its slot (!(A+12)=D), which USERS, PROCL
        # and a FORCE by Strength read
        self.f = 0
        self.loaded_room = 0
        self.published_stamina = int(self.stamina)
        # FNG's passes at this station (main.game_loop): none while it's busy
        self.busy = False
        self.pass_owed = 0.0
    
    def to_save_dict(self):
        """
        Convert player to dictionary for saving to disk
        BBC Micro only saves: name, score, room (B), password
        Rank is calculated from score on login
        """
        return {
            'name': self.name,
            'room_id': self.room_id,
            'score': self.score,
            'wizard': self.wizard,       # PRINT#X,E$,H,B,G,G$: G goes in the file
            'alias': self.display_name if self.display_name != self.name else None,   # and E$
        }
        
    def enter_cave(self) -> list:
        """
        Lines 840-890, at login: J (the stamina limit) is 50+H/5, and reaching
        250 makes you a Wizard for good ("You have been given the rank of
        WIZARD"). Then what you can carry (_), the rank lines CAVE prints, and
        your stamina, D=J/2+RND(J/2). None of it changes until you come back
        """
        lines = []
        H = self.score
        J = 50 + H / 5
        if J >= 250 and not self.wizard:                                 # 840
            lines.append("You have been given the rank of WIZARD")
            self.wizard = True
        capacity = 2                                                     # 860 _=2
        rank = "Novice"
        if self.wizard:
            J += 250
            capacity = 5
            rank = "Wizard"
        if H >= 500 and not self.wizard:                                 # 870
            capacity = 4
            J += 50
            rank = "Master Caver"
            lines.append("Master Caver")
        if 150 < H < 500:                                                # 880, Wizard or not
            lines.append("Warrior")
            J += 25
            capacity = 3
            if not self.wizard:
                rank = "Warrior"
        self.rank = rank
        self.max_inventory = capacity
        self.max_stamina = J
        half = J / 2
        self.stamina = half + (random.randint(1, int(half)) if half >= 1 else random.random())   # 890
        return lines

    def to_dict(self):
        """Convert player to dictionary for JSON serialization"""
        return {
            "name": self.name,
            "room_id": self.room_id,
            "stamina": int(self.stamina),  # Round to whole number for display
            "max_stamina": self.max_stamina,
            "inventory": self.inventory,
            "max_inventory": self.max_inventory,
            "score": self.score,
            "rank": self.rank,
            "kills": self.kills,
            "deaths": self.deaths,
            "staff_charges": self.staff_charges,
            "vodka_level": self.vodka_level,
            "poisoned": self.poisoned,
            "is_disconnected": self.is_disconnected
        }
    
    def mark_disconnected(self):
        """Mark player as disconnected but keep in game"""
        import time
        self.is_disconnected = True
        self.disconnect_time = time.time()
        self.websocket = None  # Clear websocket reference
    
    def reconnect(self, websocket):
        """Reconnect player with new websocket"""
        self.is_disconnected = False
        self.disconnect_time = None
        self.websocket = websocket
    
    def is_timeout_expired(self) -> bool:
        """Check if disconnect timeout has expired"""
        if not self.is_disconnected or self.disconnect_time is None:
            return False
        import time
        return (time.time() - self.disconnect_time) > self.disconnect_timeout
    
    def can_carry_more(self):
        """Check if player can carry more items"""
        return len(self.inventory) < self.max_inventory
    
    def add_item(self, item: str):
        """
        Add item to inventory
        BBC Micro line 5856: IFINSTR(Hh$,D$)<>0 h=TRUE
        Sets magic item flag if picking up a magic item
        """
        if self.can_carry_more():
            self.inventory.append(item)
            # Check if this is a magic item (BBC Micro line 5856)
            if self.is_magic_item(item):
                self.has_magic_item = True
            return True
        return False
    
    def remove_item(self, item: str):
        """
        Remove item from inventory
        BBC Micro line 6025: IFINSTR(Hh$,D$)<>0 h=FALSE
        Clears magic item flag if dropping a magic item
        """
        if item in self.inventory:
            self.inventory.remove(item)
            # Check if this was a magic item (BBC Micro line 6025)
            if self.is_magic_item(item):
                self.has_magic_item = False
            return True
        return False
    
    @staticmethod
    def is_magic_item(item: str) -> bool:
        """
        Check if an item is a magic item
        BBC Micro line 40: Hh$="CrystalAmuletStaffShieldGuardian"
        Magic items: Crystal, Amulet, Staff, Shield, Guardian
        """
        return bool(item) and item in "CrystalAmuletStaffShieldGuardian"   # INSTR(Hh$,D$)<>0
    
    def has_item(self, item: str):
        """Check if player has an item"""
        return item in self.inventory
    
    def take_damage(self, amount: int):
        """Take damage"""
        self.stamina = self.stamina - amount                            # below 0 too: 1520 IFD<=0
        return self.stamina <= 0  # Returns True if dead
    
    def heal(self, amount: int):
        """Heal player"""
        self.stamina = min(self.max_stamina, self.stamina + amount)
    
    def add_score(self, points: int):
        """Points count now; the rank they earn waits for the next login (840)"""
        self.score += points
    
    def update_rank(self):
        """Rank, limit and carrying worked out again at once (SETSCORE, not in CAVE)"""
        self.enter_cave()

    def has_staff(self) -> bool:
        """Check if player has the Staff of Merlin"""
        return self.has("Staff")

    def has(self, name: str) -> bool:
        """Carrying the object called exactly this (CAVE's A$ names)"""
        return name in self.inventory
    
    def is_drunk(self) -> bool:
        """Check if player is drunk (vodka level > 1)"""
        return self.vodka_level > 1


    def regenerate_stamina(self):
        """
        Regenerate stamina based on time elapsed since last command
        BBC Micro line 2050:
        - D=D-0.2                        : REM Stamina cost for command
        - D=D+(TIME-i)/(2000+G*1000):i=TIME  : REM Regeneration
        - IFD>J D=J                      : REM Cap at maximum
        
        TIME is in centiseconds (1/100 second)
        G is wizard flag: 0 for non-wizards, -1 for wizards
        So: (2000+G*1000) = 2000 for non-wizards, 1000 for wizards:
        a Wizard gets stamina back twice as fast
        """
        import time
        
        # Calculate time elapsed in seconds
        current_time = time.time()
        time_elapsed = current_time - self.last_command_time
        
        # Convert to centiseconds (BBC Micro TIME unit)
        centiseconds_elapsed = time_elapsed * 100
        
        # Apply command cost (0.2 stamina per command)
        self.stamina -= 0.2
        
        # Calculate regeneration
        # Wizards: divisor = 1000, non-wizards 2000
        wizard_penalty = -1 if self.wizard else 0
        divisor = 2000 + wizard_penalty * 1000
        
        regeneration = centiseconds_elapsed / divisor
        self.stamina += regeneration
        
        # Cap at maximum
        if self.stamina > self.max_stamina:
            self.stamina = self.max_stamina
        
        # Update last command time
        self.last_command_time = current_time
