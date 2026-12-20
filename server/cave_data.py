"""
CAVE's DATA file (static/intro/data), read as CAVE reads it (lines 200-270).

FNget reads strings ending in a CR. CAVE takes, three times over, one each of
G$ ("can't go that way"), H$ ("I am hit"), C$ ("vanishes"), F$ ("appears")
and E$ ("I don't understand"); then the six directions D$; then, for each of
the F=42 objects and creatures, its name A$ and its properties B$.
"""

from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "static" / "intro" / "data"
OBJINIT_FILE = DATA_FILE.with_name("OBJINIT")

F = 42      # objects and creatures (line 200)
Z = 15      # the last object; creatures are Z+1..F
K = 10      # the last object with a fixed place; PROCU scatters K+1..Z
B_ROOMS = 70   # b (line 200, R=70:b=R): RND(b) picks a room 1-70


def _read():
    strings = DATA_FILE.read_bytes().decode("latin-1").split("\r")
    g, h, c, f, e = [], [], [], [], []
    for t in range(3):
        for i, target in enumerate((g, h, c, f, e)):
            target.append(strings[t * 5 + i])
    directions = strings[15:21]
    names, properties = [], []
    for t in range(F):
        names.append(strings[21 + 2 * t])
        properties.append(strings[22 + 2 * t])
    return g, h, c, f, e, directions, names, properties


(CANT_GO,          # G$: PRINT G$(RND(3)) for a way that isn't there
 I_AM_HIT,         # H$: "I am hit", "I am struck", "I am thumped"
 VANISHES,         # C$: "vanishe", "dematerialise", "disappear" (+ "s")
 APPEARS,          # F$: "appear", "materialise", "appear" (+ "s")
 DONT_UNDERSTAND,  # E$: PRINT E$(RND(3)) for a command CAVE doesn't know
 DIRECTIONS,       # D$: North, South, West, East, Up, Down
 NAMES,            # A$(1..42): objects 1-15, then the creatures
 PROPERTIES,       # B$(1..42)
 ) = _read()


def rnd(n):
    """
    BBC BASIC's RND(n): n is truncated; 2 or more gives a whole number 1..n,
    1 (or 0) a fraction between 0 and 1. Checked in jsbeeb: RND(1.5) is a
    fraction, RND(2.9) is 1 or 2
    """
    import random
    k = int(n)
    return random.randint(1, k) if k >= 2 else random.random()


def fnb(text: str) -> str:
    """FNB (line 6110): the letters only, in capitals"""
    return ''.join(c for c in text.upper() if 'A' <= c <= 'Z')


def _objinit():
    """
    OBJINIT, loaded to &A00 (OSCLI"LO.OBJINIT", line 700 and REGEN): the
    activity, then four bytes for each object and creature, !T = room +
    &100 * stamina (0 for an object)
    """
    d = OBJINIT_FILE.read_bytes()
    things = []
    for t in range(1, F + 1):
        v = int.from_bytes(d[t * 4:t * 4 + 4], "little")
        things.append((v & 0xFF, v >> 8))
    return d[0], things


INITIAL_ACTIVITY, INITIAL_PLACES = _objinit()   # INITIAL_PLACES[t-1] = (room, stamina) for A$(t)


ROOM_DIR = DATA_FILE.with_name("R")


def room_text(number: int):
    """A room's description: R.<number> loaded to &7800, the text at &7840 up to its CR"""
    try:
        data = (ROOM_DIR / str(number)).read_bytes()
    except OSError:
        return None
    end = data.find(b"\r", 0x40)
    return data[0x40:end if end >= 0 else len(data)].decode("latin-1")
