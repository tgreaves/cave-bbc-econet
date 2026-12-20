"""
Creature System for Cave-Plus
Based on original BBC Micro game logic
"""

import random
from typing import Dict, Optional

class Creature:
    """Represents a creature/monster in the game"""
    
    # Attack type constants
    ATTACK_MESSAGE = 1
    ATTACK_HIT = 2
    ATTACK_CAVE_COLLAPSE = 3
    ATTACK_AWARD_POINTS = 4
    ATTACK_POISON = 5
    ATTACK_STAB = 6
    ATTACK_UPDATE = 7
    ATTACK_TELEPORT = 8
    ATTACK_FORCE_COMMAND = 9
    ATTACK_BITE = 10
    ATTACK_BURN = 11
    ATTACK_ZAP = 12
    ATTACK_SHOOT = 13
    
    ATTACK_NAMES = {
        ATTACK_HIT: "hits",
        ATTACK_STAB: "stabs",
        ATTACK_BITE: "bites",
        ATTACK_BURN: "burns",
        ATTACK_ZAP: "zaps",
        ATTACK_SHOOT: "shoots"
    }
    
    def __init__(self, obj_id: int, name: str, properties: str, room_id: int, initial_stamina: int = 0):
        self.obj_id = obj_id
        self.name = name
        self.room_id = room_id
        self.target_player = None  # Player being targeted
        
        # Parse properties string (22 characters)
        # Format: BAAASSTTFFAADDDHHHH
        # B = Behavior (A=Aggressive, B=Passive)
        # AAA = Attack chance (0-999)
        # SS = Secondary attack chance
        # TT = Teleport chance (0-999, *100)
        # FF = Follow chance (0-999, /1000)
        # AA = Attack type (01-13)
        # DDD = Base damage
        # H = 'H' marker
        # HHH = Health points
        
        if len(properties) >= 22:
            self.behavior = properties[0]  # 'A' or 'B'
            self.attack_chance = int(properties[1:4])  # 0-999
            self.secondary_attack = int(properties[4:7])  # 0-999
            self.teleport_chance = int(properties[7:10])  # 0-999
            self.follow_chance = int(properties[10:13])  # 0-999
            self.attack_type = int(properties[13:15])  # 01-13
            self.base_damage = int(properties[15:18])  # Base damage
            self.max_stamina = int(properties[19:22])  # Max stamina
        else:
            # Default values for invalid data
            self.behavior = 'B'
            self.attack_chance = 0
            self.secondary_attack = 0
            self.teleport_chance = 0
            self.follow_chance = 0
            self.attack_type = self.ATTACK_HIT
            self.base_damage = 1
            self.max_stamina = 10
        
        # Current stamina (use initial stamina if provided, otherwise max stamina)
        self.stamina = initial_stamina                                  # OBJINIT's, uncapped (the Dragon starts at 784)
        
        # State flags
        self.is_aggressive = (self.behavior == 'A')  # Aggressive by default?
        self.is_dead = self.stamina <= 0                                # !T<256: lies dead where it is (the Bat, in room 20)
        self.last_action_tick = 0
    
    def is_passive(self) -> bool:
        """Check if creature is currently passive"""
        return not self.is_aggressive
    
    def make_aggressive(self):
        """Make creature aggressive (e.g., when attacked) - PROCJ(T,"A")"""
        self.is_aggressive = True
        self.behavior = 'A'  # Update behavior flag (BBC: B$=A$+RIGHT$(B$,LEN(B$)-1))
    
    def make_passive(self):
        """Make creature passive - PROCJ(T,"B")"""
        self.is_aggressive = False
        self.behavior = 'B'  # Update behavior flag
    
    def should_attack(self, activity_level: int = 0) -> bool:
        """
        Determine if creature should attack this tick
        Based on BBC Micro lines 2890-2910:
        - Line 2890: Q=RND(attack_chance):IFQ<=activity_level ANDQ>=1 PROCQ
        - Line 2910: Q=RND(secondary_attack):IFLEFT$(K$,1)="A"ANDQ<=activity_level ANDQ>=1 PROCQ
        
        Aggressive creatures (behavior='A') get TWO attack chances per tick
        """
        if self.is_dead:
            return False
        
        # First attack chance (line 2890) - all creatures
        if self.attack_chance > 0:
            roll = random.randint(1, self.attack_chance)
            if roll <= activity_level and roll >= 1:
                return True
        
        # Second attack chance (line 2910) - only if behavior flag is 'A'
        # BBC: IFLEFT$(K$,1)="A"ANDQ<=activity_level ANDQ>=1PROCQ
        if self.behavior == 'A' and self.secondary_attack > 0:
            roll = random.randint(1, self.secondary_attack)
            if roll <= activity_level and roll >= 1:
                return True
        
        return False
    
    def should_teleport(self, activity_level: int = 0) -> bool:
        """
        Determine if creature should teleport this tick
        Based on BBC Micro line 2920:
        Q=RND(100*teleport_chance):IFQ<=activity_level ANDQ>=1 PROCO(...)
        """
        if self.is_dead:
            return False
        if self.teleport_chance == 0:
            return False
        # Line 2920: RND(100*teleport_chance)
        roll = random.randint(1, 100 * self.teleport_chance)
        return roll <= activity_level and roll >= 1
    
    def should_walk(self, activity_level: int = 0) -> bool:
        """
        Determine if creature should walk to adjacent room this tick
        Based on BBC Micro line 2930:
        Q=RND(10*teleport_chance):IFQ<=activity_level ANDQ>=1 PROCI(...)
        Note: Uses teleport_chance, not a separate walk chance
        """
        if self.is_dead:
            return False
        if self.teleport_chance == 0:
            return False
        # Line 2930: RND(10*teleport_chance) - 10x more likely than teleport
        roll = random.randint(1, 10 * self.teleport_chance)
        return roll <= activity_level and roll >= 1
    
    def should_follow(self, target_player) -> bool:
        """Determine if creature should follow a player"""
        if self.is_dead:
            return False
        if not target_player:
            return False
        roll = random.randint(0, 999)
        return roll < self.follow_chance
    
    def calculate_damage(self) -> int:
        """Calculate damage for an attack (base + random(base/2))"""
        return self.base_damage + random.randint(0, self.base_damage // 2)
    
    def get_attack_verb(self) -> str:
        """Get the verb for this creature's attack type"""
        return self.ATTACK_NAMES.get(self.attack_type, "attacks")
    
    def take_damage(self, damage: int) -> bool:
        """
        Apply damage to creature
        Returns True if creature died
        """
        self.stamina -= damage
        if self.stamina <= 0:
            self.stamina = 0
            self.is_dead = True
            return True
        return False
    
    def to_dict(self) -> Dict:
        """Convert creature to dictionary for client"""
        return {
            "id": self.obj_id,
            "name": self.name,
            "room_id": self.room_id,
            "stamina": self.stamina,
            "max_stamina": self.max_stamina,
            "is_aggressive": self.is_aggressive,
            "is_dead": self.is_dead,
            "attack_type": self.get_attack_verb()
        }


# The creatures' names, properties and starting places come from CAVE's DATA
# and OBJINIT files: see cave_data.py and GameState.load_creatures.
