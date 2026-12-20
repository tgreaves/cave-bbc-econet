"""Several cavers at once: what each one's station sees of the others"""

import cave_data

from conftest import rigged


async def test_say_reaches_the_room_only(cave):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=3)
    await bob.do("say")
    assert bob.lines()[-1] == "Enter Message to everyone in this room"
    assert bob.got("message")[-1]["input"] == "text"
    await bob.do("Hello there, Ann!")
    assert "BOB: Hello there, Ann!" in ann.status() and ann.beeps() == 1
    assert not cy.messages()
    assert not any("Hello there" in t for t in bob.status())


async def test_say_nothing(cave):
    bob = cave.join("BOB", room=2)
    await bob.do("say")
    await bob.do("")
    assert bob.lines()[-1] == "Not Sent"


async def test_speak_and_ask_are_say(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    for word in ("speak", "ask"):
        await bob.do(word)
        await bob.do(f"by {word}")
        assert f"BOB: by {word}" in ann.status()


async def test_tell(cave):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=40), cave.join("CY", room=2)
    await bob.do("tell ann")
    assert bob.lines()[-1] == "Enter Message"
    await bob.do("psst")
    assert ann.status() == ["BOB:psst"]
    assert not cy.messages() and not bob.status()


async def test_tell_remembers_the_name(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    await bob.do("tell ann")
    await bob.do("one")
    await bob.do("tell")
    assert "Sending message to Ann" in bob.lines()
    await bob.do("two")
    assert ann.status() == ["BOB:one", "BOB:two"]


async def test_tell_yourself_or_nobody(cave):
    bob = cave.join("BOB", room=2)
    await bob.do("tell")                              # R$ starts as your own name
    assert bob.lines()[-2:] == ["Sending message to BOB", "Myself???"]
    await bob.do("tell zed")
    assert bob.lines()[-1] == "I don't know who that is"


async def test_tell_a_creature(cave):
    bob = cave.join("BOB", room=23)
    await bob.do("tell troll")
    await bob.do("hi")
    assert bob.lines()[-1] == "The Troll takes no notice"


async def test_tell_all_is_for_wizards(cave):
    bob, ann = cave.join("BOB"), cave.join("ANN", room=50)
    merlin = cave.join("MERLIN", room=60, rank="Wizard")
    await bob.do("tell all")
    assert bob.lines()[-1] == "Only Wizards can do that!!"
    await merlin.do("tell all")
    assert merlin.got("message")[-1]["max"] == 40     # 4350: 30 more letters, 9 more for All
    await merlin.do("Gather at the altar")
    assert merlin.lines()[-1] == "Done."
    for caver in (bob, ann, merlin):                  # the message alone, to everyone
        assert "Gather at the altar" in caver.status()


async def test_hello_and_help(cave):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=90)
    await bob.do("hello")
    assert bob.lines()[-1] == "HELLO!!" and "BOB says HELLO!" in ann.status() and not cy.messages()
    await bob.do("help")
    for caver in (bob, ann, cy):                      # everyone, the caller too
        assert "BOB is calling for help!" in caver.status()


async def test_annoy(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    await bob.do("annoy ann")
    assert ann.status() == ["BOB is ANNOYing you!"]
    ann.player.room_id = 3
    await bob.do("annoy ann")
    assert bob.lines()[-1] == "But Ann isn't here!!"


async def test_users_lists_everyone(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=99)
    await bob.do("cavers")
    assert bob.lines()[:3] == ["These people are in CAVE", "BOB", "ANN"]


async def test_comings_and_goings(cave):
    bob, ann, cy = cave.join("BOB", room=1), cave.join("ANN", room=1), cave.join("CY", room=2)
    await bob.do("south")
    assert "BOB has just left." in ann.status()
    assert "BOB has arrived." in cy.status()
    assert any("BOB is here" in r["text"] for r in cy.rooms()) is False   # cy didn't look
    await cy.do("look")
    assert "BOB is here" in cy.room_lines()


async def test_wiz_vanishes(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    await merlin.do("wiz")
    assert merlin.player.room_id == 16
    assert merlin.lines()[1].startswith("You vanish")
    left = ann.status()[-1]
    assert left.startswith("MERLIN ") and any(v + "s" in left for v in ("vanishe", "dematerialise", "disappear"))


async def test_summon_a_caver(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=40)
    await merlin.do("summon ann")
    assert ann.player.room_id == 2
    assert any(line.startswith("You vanish") for line in ann.lines())
    assert ann.rooms() and "from thin air" in merlin.status()[-1]


async def test_the_amulet_blocks_summoning(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=40, items=("Amulet",))
    await merlin.do("summon ann")
    assert ann.player.room_id == 40 and merlin.lines()[-1] == "Your magical powers are blocked !!!"


async def test_summon_a_creature(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    await merlin.do("summon troll")
    assert cave.creature("Troll").room_id == 2
    assert "The Troll is here." in merlin.status()
    assert ann.status()[-1] in [f"The Troll {f}s!" for f in cave_data.APPEARS]


async def test_force_by_magic(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    await merlin.do("force ann")
    assert "Enter command to FORCE" in merlin.lines()
    await merlin.do("east")                          # room 2: east to 3
    assert ann.player.room_id == 3
    assert any("You are being FORCEd by Magic!" in line for line in ann.lines())
    assert any("You regain control..." in line for line in ann.lines())


async def test_force_by_strength(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2, score=0), cave.join("ANN", room=2)
    ann.player.stamina = ann.player.published_stamina = 1   # what her slot shows (4220 !(T+12))
    await bob.do("force ann")
    await bob.do("east")
    assert bob.lines()[-1] == "Use Magic or Strength (M/S)?"
    rigged(monkeypatch, "max")                         # RND(3)=3: no chance failure
    await bob.do("X")                                  # anything but M is Strength
    assert ann.player.room_id == 3
    assert any("You are being FORCEd by BOB" in line for line in ann.lines())


async def test_portcullis(cave):
    bob, ann, cy = cave.join("BOB", room=29), cave.join("ANN", room=30), cave.join("CY", room=29)
    await bob.do("pull rope")
    assert cave.gs.portcullis_up and "The portcullis goes UP" in ann.status() and "The portcullis goes UP" in cy.status()
    assert not bob.status()
    await bob.do("look")                               # anything but RETURN: still holding on
    assert cave.gs.portcullis_up
    await bob.do("RELEASE")
    assert not cave.gs.portcullis_up and "The portcullis FALLS" in ann.status()
    assert bob.lines()[-1] == "The portcullis falls as you let go of   the rope"


async def test_quit(cave):
    bob, ann = cave.join("BOB", room=5), cave.join("ANN", room=90)
    await bob.do("get stick")
    await bob.do("quit")
    assert "BOB has departed." in ann.status()
    assert "Stick" in cave.objects(5)                  # PROCF leaves what you carried
    assert bob.got("clear_screen") and "Saved." in bob.lines() and bob.got("disconnect")
    assert "BOB" not in cave.gs.players


async def test_quit_drunk_or_poisoned(cave):
    bob = cave.join("BOB")
    bob.player.vodka_level = 3
    await bob.do("quit")
    assert bob.lines()[-1] == "Unable to QUIT while under the influence"
    bob.player.vodka_level = 0
    bob.player.poisoned = True
    await bob.do("quit")
    assert bob.lines()[-1] == "I need some medical help for the POISON"
    assert "BOB" in cave.gs.players


async def test_quitting_weak_credits_your_attacker(cave):
    bob, ann = cave.join("BOB", room=2, score=200), cave.join("ANN", room=2)
    await ann.do("hit bob")
    bob.player.stamina = 4
    await bob.do("quit")
    assert any(t.startswith("You are credited with ") for t in ann.status())


async def test_collapse(cave):
    merlin = cave.join("MERLIN", room=16, rank="Wizard")
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=90)
    await merlin.do("collapse")
    for caver in (bob, ann):
        assert "Cave collapses" in caver.lines() and caver.got("disconnect")
    assert "Cave collapses" not in merlin.lines() and "These people are in CAVE" in merlin.lines()
    assert list(cave.gs.players) == ["MERLIN"]


async def test_exorcise(cave):
    merlin, ann = cave.join("MERLIN", room=16, rank="Wizard"), cave.join("ANN", room=2)
    ghost = cave.join("GHOST", room=5, items=("Stick",))
    ghost.player.is_disconnected = True
    await merlin.do("exorcise")
    lines = merlin.lines()
    assert lines[0] == "These people are in CAVE" and "Beware of the one called ECONET" in lines
    assert "The ground trembles!!" in ann.status()
    assert "GHOST" not in cave.gs.players and "Stick" in cave.objects(20)


async def test_alias(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    await merlin.do("alias ann")
    assert merlin.lines()[-1] == "Already known"
    await merlin.do("alias troll")
    assert merlin.lines()[-1] == "Already known"
    await merlin.do("alias gandalfs")
    assert merlin.lines()[-1] == "Incorrect length"
    await merlin.do("alias zed")
    assert merlin.lines()[-1] == "Hello ZED"
    await merlin.do("hello")
    assert "ZED says HELLO!" in ann.status()
