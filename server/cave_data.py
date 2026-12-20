"""
CAVE's DATA file (static/intro/data), read as CAVE reads it (lines 200-270).

FNget reads strings ending in a CR. CAVE takes, three times over, one each of
G$ ("can't go that way"), H$ ("I am hit"), C$ ("vanishes"), F$ ("appears")
and E$ ("I don't understand"); then the six directions D$; then, for each of
the F=42 objects and creatures, its name A$ and its properties B$.
"""

from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "static" / "intro" / "data"

F = 42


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


def fnb(text: str) -> str:
    """FNB (line 6110): the letters only, in capitals"""
    return ''.join(c for c in text.upper() if 'A' <= c <= 'Z')
