"""The parser (PROCT) and commands one caver gives alone"""

import cave_data
from commands import CommandParser

DONT_UNDERSTAND = set(cave_data.DONT_UNDERSTAND)
CANT_GO = set(cave_data.CANT_GO)


def test_typing_rules():
    case = CommandParser.cave_case
    assert case("get dagger") == "GET Dagger"
    assert case("GET DAGGER") == "GET Dagger"
    assert case("get  dagger 2x") == "GET Daggerx"      # one space, letters only
    assert case(" look") == "LOOK"
    assert len(case("a" * 40)) == 30


async def test_unknown_words(cave):
    bob = cave.join("BOB")
    for word in ("xyzzy", "who", "inventory", "attack troll", "exit", "end", "l"[0] * 2):
        bob.clear()
        await bob.do(word)
        assert bob.lines()[-1] in DONT_UNDERSTAND, word


async def test_wizard_words_mean_nothing_to_others(cave):
    bob = cave.join("BOB")
    for word in ("zap troll", "fast", "wiz", "regen", "activity", "deploy troll", "pacify troll", "alias zed", "collapse"):
        bob.clear()
        await bob.do(word)
        assert bob.lines()[-1] in DONT_UNDERSTAND, word


async def test_a_single_letter_is_a_way(cave):
    bob = cave.join("BOB", room=1)
    await bob.do("x")
    assert bob.lines()[-1] in CANT_GO
    bob.clear()
    await bob.do("s")                        # room 1: south to 2
    assert bob.player.room_id == 2
    await bob.do("north")
    assert bob.player.room_id == 1


async def test_go(cave):
    bob = cave.join("BOB", room=1)
    await bob.do("go")
    assert "I understand only North,South,West,East Up & Down" in bob.lines()
    assert bob.rooms(), "the room again after GO"
    await bob.do("go so")
    assert bob.player.room_id == 2


async def test_look_lists_cavers_then_things(cave):
    bob = cave.join("BOB", room=30)
    cave.join("ANN", room=30)
    await bob.do("look")
    lines = bob.room_lines()
    assert "The Portcullis is DOWN" in lines
    assert lines.index("ANN is here") < lines.index("A Dagger is here.")


async def test_a_wizard_sees_stamina(cave):
    merlin = cave.join("MERLIN", room=30, rank="Wizard")
    ann = cave.join("ANN", room=30)
    await merlin.do("look")
    assert f"ANN is here stamina {ann.player.published_stamina}" in merlin.room_lines()


async def test_get_and_drop(cave):
    bob = cave.join("BOB", room=30)
    await bob.do("get")
    assert bob.lines()[-1] == "TAKE What?"
    await bob.do("get dagger")
    assert bob.lines()[-1] == "Taken." and bob.player.has("Dagger")
    await bob.do("get wombat")
    assert bob.lines()[-1] == "I don't see a Wombat here."
    await bob.do("drop")
    assert bob.lines()[-1] == "I am not carrying a DROP"
    await bob.do("drop stick")
    assert bob.lines()[-1] == "I am not carrying Stick"
    await bob.do("drop dagger")
    assert bob.lines()[-1] == "Dropped." and "Dagger" in cave.objects(30)


async def test_get_all_counts_in_ten_columns(cave):
    bob = cave.join("BOB", room=5)                    # the Stick and the Poison
    await bob.do("get all")
    assert "         2 Objects picked up." in bob.lines()
    await bob.do("drop all")
    assert bob.lines()[-1] == "All dropped"
    await bob.do("drop all")
    assert bob.lines()[-1] == "I am not carrying anything"


async def test_hands_full(cave):
    bob = cave.join("BOB", room=20, items=("Stick", "Dagger", "Bow"))
    await bob.do("get knife")
    assert bob.lines()[-1] == "My hands are full-I can carry no mode."


async def test_creatures_cant_be_picked_up(cave):
    bob = cave.join("BOB", room=23)
    await bob.do("get troll")
    assert bob.lines()[-1] == "The Troll is getting annoyed"


async def test_score(cave):
    bob = cave.join("BOB", score=42)
    await bob.do("score")
    assert bob.lines()[:3] == ["Score is 42", f"Stamina is {int(bob.player.stamina)}", f"Stamina limit is {int(bob.player.max_stamina)}"]


async def test_debug(cave):
    bob = cave.join("BOB")
    await bob.do("debug")
    assert bob.lines()[-1] == "\x83BITES\x88DE\x85BOTTOM : \x83OW!!"


async def test_small_answers(cave):
    bob = cave.join("BOB")
    for command, answer in (("kill", "Life is not that simple...try HIT"), ("examine wall", "You see nothing special"),
                            ("loo", "Idiot!"), ("exa", "Idiot!"), ("hello", "HELLO!!")):
        await bob.do(command)
        assert bob.lines()[-1] == answer, command


async def test_mortuary(cave):
    bob = cave.join("BOB", room=19)
    for attack in ("hit troll", "stab troll", "kick bat", "punch ann"):
        await bob.do(attack)
        assert bob.lines()[-1] == "You can't do it here.", attack


async def test_drink(cave):
    bob = cave.join("BOB", items=("Vodka",))
    assert bob.player.vodka_level == 1                # 200 V=1
    for _ in range(4):
        await bob.do("drink vodka")
    assert bob.player.score == 4
    await bob.do("drink vodka")
    assert bob.lines()[-1] == "WWhat!! MORE Vodka?" and bob.player.score == 4
    await bob.do("drink medicine")
    assert bob.lines()[-1] == "You do not have the Medicine"


async def test_lights_and_staff_share_a_byte(cave):
    bob = cave.join("BOB", room=12)
    await bob.do("lights off")
    assert not cave.gs.lights_on
    await bob.do("lights off")
    assert bob.lines()[-1] == "The switch is already in that position"
    await bob.do("on")                                # CAVE turns it into LIGHTS, then wants "On"
    assert bob.lines()[-1] == "I can only switch the lights On or Off"
    await bob.do("lights on")
    assert cave.gs.lights_on
    cave.gs.a02 = 10                                  # charged Staff, lights on
    await bob.do("lights on")                         # the whole byte is compared: 10-1 = lights off
    assert not cave.gs.lights_on and cave.gs.staff_charges == 4


async def test_lights_only_in_room_12(cave):
    bob = cave.join("BOB", room=1)
    await bob.do("lights off")
    assert bob.lines()[-1] in DONT_UNDERSTAND


async def test_charge(cave):
    merlin = cave.join("MERLIN", room=1, rank="Wizard")
    await merlin.do("charge")
    assert merlin.lines()[-1] in CANT_GO
    await merlin.do("charge staff")
    assert merlin.lines()[-1] == "The Staff of Merlin glows in your hand." and cave.gs.staff_charges == 5
    await merlin.do("charge staff")
    assert merlin.lines()[-1] == "You are thrown against the wall."


async def test_admin_commands(cave):
    admin = cave.join("ADMIN", room=1)
    bob = cave.join("BOB", room=1)
    await admin.do("room 56")
    assert admin.player.room_id == 56
    await bob.do("room 56")
    assert bob.player.room_id == 1 and bob.lines()[-1] in DONT_UNDERSTAND
    await admin.do("setscore BOB 600")
    assert bob.player.score == 600
