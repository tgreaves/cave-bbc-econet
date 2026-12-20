"""Fighting: cavers against creatures and each other, and creatures' attacks"""

import cave_data
import main
from conftest import rigged


async def test_hit_a_creature(cave, monkeypatch):
    bob = cave.join("BOB", room=23)
    troll = cave.creature("Troll")
    before = troll.stamina
    rigged(monkeypatch, "max")
    await bob.do("hit troll")
    assert troll.stamina == before - 3 and troll.is_aggressive
    assert bob.status() == [f"The Troll is HIT! stamina now {troll.stamina}"]
    await bob.do("hit")                                 # the last name used
    assert "Hitting Troll" in bob.lines()


async def test_the_stick_adds_three(cave, monkeypatch):
    bob = cave.join("BOB", room=23, items=("Stick",))
    troll = cave.creature("Troll")
    before = troll.stamina
    rigged(monkeypatch, "max")
    await bob.do("hit troll")
    assert troll.stamina == before - 6


async def test_weapons(cave, monkeypatch):
    rigged(monkeypatch, "max")
    for command, items, damage, report in (
            ("stab", ("Dagger",), 10, "The Troll's Stamina={}"),
            ("burn", ("Flamethrower",), 60, "The Troll's Stamina={}"),
            ("shoot", ("Bow", "Arrow"), 40, "The Troll is SHOT stamina now {}")):
        troll = await cave.put("Troll", 23, stamina=500)
        bob = cave.join(f"B{command.upper()}", room=23, items=items)
        await bob.do(f"{command} troll")
        assert troll.stamina == 500 - damage, command
        assert bob.status()[-1] == report.format(troll.stamina), command


async def test_without_the_weapon(cave):
    bob = cave.join("BOB", room=23)
    for command, answer in (("stab troll", "But you do not have the dagger"), ("burn troll", "With what?"),
                            ("shoot troll", "You have nothing to SHOOT with."), ("poison ann", "You do not have the poison")):
        await bob.do(command)
        assert bob.lines()[-1] == answer, command
    bob.player.inventory.append("Bow")
    await bob.do("shoot troll")
    assert bob.lines()[-1] == "You have no Arrow"


async def test_the_arrow_lands_in_the_room(cave):
    bob = cave.join("BOB", room=23, items=("Bow", "Arrow"))
    await bob.do("shoot troll")
    assert not bob.player.has("Arrow") and "Arrow" in cave.objects(23)


async def test_not_here(cave):
    bob = cave.join("BOB", room=2)
    cave.join("ANN", room=3)
    await bob.do("hit troll")
    assert bob.lines()[-1] == "But the Troll isn't here"
    await bob.do("hit ann")
    assert bob.lines()[-1] == "But Ann isn't here"
    await bob.do("hit zed")                           # FNA still runs on the Stick: both lines
    assert bob.lines()[-2:] == ["I don't know who that is", "But Zed isn't here"]
    await bob.do("hit bob")
    assert "Myself???" in bob.lines()


async def test_killing_a_creature(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=23), cave.join("ANN", room=23)
    troll = await cave.put("Troll", 23, stamina=1)
    await bob.do("hit troll")
    assert troll.is_dead and troll.room_id == 19
    assert "The Troll is dead." in bob.status() and "The Troll has passed away" in ann.status()
    credited = [t for t in bob.status() if t.startswith("You are credited with ")]
    points = int(credited[0].split()[4])
    q = troll.max_stamina / 30
    assert 1 + 1 + q <= points + 1 and points <= 1 + int(q) + q   # 1+RND(Q)+Q
    assert bob.player.score == points
    corpses = cave.gs.get_creatures_in_room(19)
    assert troll in corpses


async def test_the_dragon_slain_is_news_to_everyone(cave, monkeypatch):
    merlin, ann = cave.join("MERLIN", room=38, rank="Wizard"), cave.join("ANN", room=90)
    await cave.put("Dragon", 38, stamina=1)
    await merlin.do("hit dragon")
    for caver in (merlin, ann):
        assert "The Dragon is Slain!!" in caver.status()


async def test_hitting_a_caver(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2, items=("Stick",)), cave.join("ANN", room=2)
    before = ann.player.stamina
    rigged(monkeypatch, "max")
    await bob.do("hit ann")
    assert ann.player.stamina == before - 6
    assert ann.status() in [[f"{h} by BOB using the Stick"] for h in cave_data.I_AM_HIT] and ann.beeps() == 2
    assert bob.status() == [f"ANN IS HIT! stamina down to {int(ann.player.stamina)}"]


async def test_a_wizard_takes_double(cave, monkeypatch):
    bob, merlin = cave.join("BOB", room=2), cave.join("MERLIN", room=2, rank="Wizard")
    merlin.player.stamina = 100
    rigged(monkeypatch, "max")
    await bob.do("hit merlin")
    assert merlin.player.stamina == 100 - 3 * 2         # D=D-(?&7702*(G*-1+1)), G=-1


async def test_messages_for_each_blow(cave, monkeypatch):
    rigged(monkeypatch, "min")
    for command, items, seen, told in (
            ("stab", ("Dagger",), "You are STABbed by BOB", "ANN is STABbed. Stamina="),
            ("burn", ("Flamethrower",), "You are BURNed by BOB", "ANN is Frazzled"),
            ("shoot", ("Bow", "Arrow"), "You are SHOT by BOB", "ANN is SHOT. Stamina now=")):
        cave.gs.players.clear()
        bob, ann = cave.join("BOB", room=2, items=items), cave.join("ANN", room=2)
        ann.player.stamina = 500
        await bob.do(f"{command} ann")
        assert ann.status() == [seen], command
        assert bob.status()[-1].startswith(told), command


async def test_shooting_a_caver_hands_them_the_arrow(cave):
    bob, ann = cave.join("BOB", room=2, items=("Bow", "Arrow")), cave.join("ANN", room=2)
    ann.player.stamina = 500
    await bob.do("shoot ann")
    assert ann.player.has("Arrow") and not bob.player.has("Arrow")


async def test_bite(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    rigged(monkeypatch, "max")                          # RND(3)=3: dodged
    await bob.do("bite ann")
    assert bob.lines()[-1] == "Ann dodges away" and ann.status() == ["BOB tries to BITE you!"]
    rigged(monkeypatch, "min")                          # RND(3)=1: bitten
    await bob.do("bite ann")
    assert "BOB is BITEn" in bob.status() and "You are BITEn by BOB" in ann.status()


async def test_a_poisoned_bite_passes_it_on(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    bob.player.poisoned = True
    rigged(monkeypatch, "min")
    await bob.do("bite ann")
    assert ann.player.poisoned


async def test_poison(cave):
    bob, ann = cave.join("BOB", room=23, items=("Poison",)), cave.join("ANN", room=23)
    await bob.do("poison troll")
    assert bob.lines()[-1] == "The cave Troll thrives on POISON!!"
    await bob.do("poison ann")
    assert ann.player.poisoned and not ann.messages()


async def test_zap(cave, monkeypatch):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    await merlin.do("zap ann")
    assert merlin.lines()[-1] == "You do not have the Staff of Merlin."
    merlin.player.inventory.append("Staff")
    await merlin.do("zap ann")
    assert merlin.lines()[-1] == "Nothing happens."
    cave.gs.a02 = 10                                    # five charges
    ann.player.stamina = 500
    rigged(monkeypatch, "max")
    await merlin.do("zap ann")
    assert cave.gs.staff_charges == 4 and ann.player.stamina == 500 - 140   # no doubling for a ZAP
    assert ann.status() == ["\x8dYou are\x88ZAPped\x89by MERLIN"] and ann.beeps() == 3


async def test_the_shield_turns_a_zap_back(cave, monkeypatch):
    merlin = cave.join("MERLIN", room=2, rank="Wizard", items=("Staff",))
    ann = cave.join("ANN", room=2, items=("Shield",))
    cave.gs.a02 = 10
    merlin.player.max_stamina = 600                     # line 2050 caps stamina at the limit first
    merlin.player.stamina = ann.player.stamina = 500
    rigged(monkeypatch, "max")
    await merlin.do("zap ann")
    assert ann.player.stamina == 500 and int(merlin.player.stamina) == 500 - 140 - 1   # and 0.2 for the command (2050)
    assert ann.status()[-1].startswith("Your shield protects you from a ZAP fromMERLIN. His stamina is")


async def test_dying(cave, monkeypatch):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2, items=("Stick",), score=400), cave.join("CY", room=90)
    ann.player.stamina = 1
    rigged(monkeypatch, "max")
    await bob.do("hit ann")
    assert any("Life is slipping away...You are going" in line for line in ann.lines())
    for caver in (bob, cy):
        assert "ANN has departed." in caver.status()
    assert "Stick" in cave.objects(2)                   # dropped where she fell
    assert f"You are credited with {10 + 400 // 20} points" in bob.status()   # 10+RND(H/20)
    assert "ANN" not in cave.gs.players and ann.got("disconnect")


async def test_creature_attacks_are_for_the_victim_alone(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=23), cave.join("ANN", room=23)
    troll = cave.creature("Troll")
    attack = await cave.gs.creature_attack(troll)
    victim = bob if attack["target"] == "BOB" else ann
    other = ann if victim is bob else bob
    before = victim.player.stamina
    await main.receive_attack(victim.player, attack["kind"], attack["damage"], "The Troll")
    assert victim.status()[0] in [f"{h} by The Troll" for h in cave_data.I_AM_HIT]
    assert victim.player.stamina == before - attack["damage"]
    assert not other.messages()
    d = troll.base_damage                               # PROCQ: d+RND(d)/2
    assert int(d + 1 / 2) <= attack["damage"] <= int(d + d / 2)


async def test_creature_zaps_and_the_shield(cave):
    bob = cave.join("BOB", room=20, items=("Shield",))
    bob.player.stamina = 500
    await main.receive_attack(bob.player, "zap", 120, "The Author")
    assert bob.player.stamina == 500 and not bob.messages()


async def test_beating_a_corpse_kills_it_again(cave):
    """CAVE's PROCCA takes stamina from what's left (0) and calls PROCE again: points and all"""
    bob = cave.join("BOB", room=20)
    bat = cave.creature("Bat")                          # OBJINIT leaves it dead in the Armoury
    await bob.do("hit bat")
    assert bat.room_id == 19 and any(t.startswith("You are credited with ") for t in bob.status())
