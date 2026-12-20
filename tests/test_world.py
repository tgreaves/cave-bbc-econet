"""The cave as OBJINIT starts it, and the commands that move things about in it"""

import cave_data
from conftest import rigged


async def test_objinit(cave):
    gs = cave.gs
    assert cave.creature("Dragon").stamina == 784 and cave.creature("Dragon").room_id == 38
    bat = cave.creature("Bat")
    assert bat.is_dead and bat.room_id == 20                        # dead in the Armoury
    assert cave.creature("Guardian").stamina == 65535
    assert gs.activity_level == 2 and gs.lights_on and gs.staff_charges == 0
    for name in ("Shield", "Crystal", "Staff", "Amulet", "Treasure"):  # PROCU: rooms 1-70, not 16-20
        room = next(r for r, objs in gs.objects.items() if name in objs)
        assert 1 <= room <= 70 and not 16 <= room <= 20, name
    assert "Vodka" in cave.objects(32) and "Ruby" in cave.objects(37)


async def test_the_dead_bat_is_seen(cave):
    bob = cave.join("BOB", room=20)
    await bob.do("look")
    assert "A Bat is here." in bob.room_lines()


async def test_regen(cave):
    merlin = cave.join("MERLIN", room=5, rank="Wizard")
    await merlin.do("get stick")
    await cave.put("Troll", 2, stamina=3)
    cave.gs.a02 = 11
    await merlin.do("regen")
    assert not merlin.player.inventory and "Stick" in cave.objects(5)
    assert cave.creature("Troll").room_id == 23 and cave.gs.a02 == 0


async def test_teleport(cave, monkeypatch):
    bob = cave.join("BOB", room=2)
    for target, answer in (("Wombat", "Known OBJECTS & CCMS only!"), ("Staff", "A magical force prevents this."),
                           ("Treasure", "Not allowed !!")):
        await bob.do(f"teleport {target}")
        assert bob.lines()[-1] == answer, target
    rigged(monkeypatch, "max")                                       # RND(50)=50: it fails
    await bob.do("teleport troll")
    assert bob.lines()[-1] == "Nothing happens" and bob.player.room_id == 2
    rigged(monkeypatch, "min")
    await bob.do("teleport troll")
    assert bob.player.room_id == 23


async def test_teleport_to_a_carried_object(cave):
    merlin = cave.join("MERLIN", room=2, rank="Wizard")
    cave.join("ANN", room=40, items=("Dagger",))
    cave.gs.objects[30].remove("Dagger")
    await merlin.do("teleport dagger")
    assert merlin.lines()[-1] == "That object is being carried by a CAVER"


async def test_deploy(cave):
    merlin = cave.join("MERLIN", room=2, rank="Wizard")
    await merlin.do("deploy")
    assert merlin.lines()[-1] == "DEPLOY What?"
    await merlin.do("deploy troll")
    assert merlin.lines()[-1] == "CCM must be in mortuary"
    troll = await cave.put("Troll", 19, stamina=0)
    await merlin.do("deploy troll")
    assert merlin.lines()[-1] == "Deployed."
    assert troll.room_id == 2 and not troll.is_dead and troll.max_stamina <= troll.stamina <= troll.max_stamina * 1.5


async def test_pacify(cave):
    merlin = cave.join("MERLIN", room=2, rank="Wizard")
    cave.join("ANN", room=2)
    troll = cave.creature("Troll")
    troll.make_aggressive()
    await merlin.do("pacify troll")                                  # anywhere, silently
    assert not troll.is_aggressive and not merlin.lines()
    await merlin.do("pacify ann")
    assert merlin.lines()[-2:] == ["SORRY- You'll have to talk/TELL Ann", "out of it"]


async def test_annoying_a_creature(cave):
    bob = cave.join("BOB", room=23)
    troll = cave.creature("Troll")
    await bob.do("annoy troll")
    assert troll.is_aggressive and not bob.lines()


async def test_view(cave):
    bob = cave.join("BOB", room=2)
    cave.join("ANN", room=30)
    await bob.do("view ann")
    assert bob.lines()[-1] == "You stare into your hands."
    bob.player.inventory.append("Crystal")
    await bob.do("view zed")
    assert bob.lines()[-1] == "You concentrate, and the crystal ball   glows, then fades."
    await bob.do("view ann")
    text = bob.text()
    assert "and you see the following :-" in text and "The Portcullis is DOWN" in text and "A Dagger is here." in text
    assert not bob.got("view_room") or all(not m.get("has_graphic") for m in bob.got("view_room"))


async def test_invent_another_caver(cave):
    bob = cave.join("BOB", room=2)
    cave.join("ANN", room=2, items=("Stick", "Dagger"))
    await bob.do("invent ann")
    assert bob.lines()[-2:] == ["Stick", "Dagger"]
    cave.gs.players["ANN"].room_id = 3
    await bob.do("invent ann")
    assert bob.lines()[-1] == "But Ann is not here."
    master = cave.join("VET", room=2, score=600)
    await master.do("invent ann")                                    # 500 points can see from afar
    assert master.lines()[-2:] == ["Stick", "Dagger"]


async def test_deposit(cave):
    bob = cave.join("BOB", room=56, items=("Treasure",))
    await bob.do("deposit")
    assert bob.lines()[-1] == "You can't."
    await bob.do("deposit treasure")
    assert bob.lines()[-1].startswith("You deposit the treasure")
    assert 21 <= bob.player.score <= 40 and not bob.player.has("Treasure")
    room = next(r for r, objs in cave.gs.objects.items() if "Treasure" in objs)
    assert 1 <= room <= 70 and not 16 <= room <= 20


async def test_names_from_data(cave):
    assert cave_data.NAMES[11:13] == ["Crystal", "Staff"]
    assert cave_data.DONT_UNDERSTAND == ["I don't understand", "Eh?", "Could you re-phrase that?"]
    assert cave_data.DIRECTIONS == ["North", "South", "West", "East", "Up", "Down"]


async def test_rooms_are_cave_s_own_text(cave):
    """R.<n>'s string, laid out for 40 columns, with its teletext codes"""
    text = cave.gs.get_room(1)["description"]
    assert text.startswith("This is the Main Entrance. The cave     extends")
    assert "\x86MERLIN\x87" in text
    assert cave.gs.get_room(30)["description"][:40] == "This is the demon's room. The only exits"
