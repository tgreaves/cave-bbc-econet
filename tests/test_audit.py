"""The second command audit: CAVE's behaviour where the port had it wrong"""

import random

import cave_data
import main
from conftest import rigged


async def angry(cave, name, room):
    c = await cave.put(name, room)
    c.behavior = 'A'
    return c


async def test_an_angry_creature_follows_you(cave, monkeypatch):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=3)
    troll = await angry(cave, "Troll", 2)
    monkeypatch.setattr(random, "random", lambda: 0.0)       # 6410 RND(1)<follow/1000
    await bob.do("east")
    assert troll.room_id == 3 and bob.player.room_id == 3
    assert "The Troll follows you!" in bob.lines()
    assert "The Troll has left" in bob.status()             # PROCB at bob's end: no bell
    assert "The Troll has left" in ann.status() and "The Troll has just wandered in" in cy.status()


async def test_a_calm_creature_stays(cave, monkeypatch):
    bob = cave.join("BOB", room=2)
    troll = await cave.put("Troll", 2)
    monkeypatch.setattr(random, "random", lambda: 0.0)
    await bob.do("east")
    assert troll.room_id == 2 and "The Troll follows you!" not in bob.lines()


async def test_arrival_and_departure_come_from_the_look(cave):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=3)
    await bob.do("east")
    assert "BOB has just left." in ann.status() and "BOB has arrived." in cy.status()
    assert bob.rooms()[-1]["id"] == 3


async def test_in_the_dark(cave):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=3)
    cave.gs.lights_on = False
    await bob.do("east")
    assert bob.rooms()[-1]["text"] == "It is too dark to see"
    assert not ann.status() and not cy.status()              # 1060 ENDPROC: PROCL never runs
    looks = len(bob.rooms())
    await bob.do("score")                                    # 980 IFf<>B: PROCK again
    assert len(bob.rooms()) == looks + 1 and bob.rooms()[-1]["text"] == "It is too dark to see"
    assert sum(1 for m in bob.got("disk_activity")) >= 2     # R.3 off the disc every time


async def test_the_lights_redraw_nobody(cave):
    bob, ann = cave.join("BOB", room=12), cave.join("ANN", room=40)
    await bob.do("lights off")
    assert "The Lights go OFF" in " ".join(ann.status()) or ann.status()
    assert not ann.rooms() and not bob.rooms()


async def test_death_is_noticed_after_any_command(cave):
    bob = cave.join("BOB", room=2)
    bob.player.stamina = 0.1
    await bob.do("score")                                    # 2050 takes 0.2 first
    assert "BOB" not in cave.gs.players
    assert any("Life is slipping away" in line for line in bob.lines())


async def test_a_ghost_takes_no_blows(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    ann.player.mark_disconnected()
    before = ann.player.stamina
    await main.receive_attack(ann.player, "hit", 5, "BOB", attacker=bob.player)
    assert ann.player.stamina == before


async def test_a_creatures_blow_leaves_no_one_to_credit(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    await main.receive_attack(ann.player, "hit", 1, "BOB", attacker=bob.player)
    assert ann.player.last_attacker == "BOB"
    await main.receive_attack(ann.player, "hit", 1, "The Troll")
    assert ann.player.last_attacker is None                  # g=0


async def test_a_ghost_cant_be_summoned(cave):
    merlin, ann = cave.join("MERLIN", room=16, rank="Wizard"), cave.join("ANN", room=2)
    ann.player.mark_disconnected()
    await merlin.do("summon ann")
    assert ann.player.room_id == 2
    assert "Sorry...wasted effort...Ann is not" in merlin.lines()


async def test_an_aliased_wizard_is_still_found_by_login_name(cave):
    merlin = cave.join("MERLIN", room=16, rank="Wizard")
    await merlin.do("alias zed")
    assert merlin.player.display_name == "ZED"
    assert cave.gs.get_player("MERLIN") is merlin.player and cave.gs.get_player("ZED") is merlin.player
    bob = cave.join("BOB", room=16)
    await bob.do("tell merlin")                              # FND: $T, the name in use
    assert "I don't know who that is" in bob.lines()


async def test_the_alias_is_saved(cave):
    merlin = cave.join("MERLIN", room=16, rank="Wizard")
    await merlin.do("alias zed")
    await merlin.do("quit")
    from player_data import load_player
    data, _ = load_player("MERLIN", "secret")
    assert data["alias"] == "ZED"
    from player import Player
    assert Player("MERLIN", None, data).display_name == "ZED"


async def test_holding_the_rope_nothing_else_happens(cave):
    bob = cave.join("BOB", room=29)
    await bob.do("pull rope")
    bob.clear()
    await bob.do("score")
    assert not bob.sent
    await bob.do("RELEASE")
    assert not cave.gs.portcullis_up


async def test_force_strength_on_return(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    ann.player.published_stamina = 1
    await bob.do("force ann")
    await bob.do("east")
    rigged(monkeypatch, "max")
    await bob.do("")                                         # FNJ: RETURN isn't M
    assert ann.player.room_id == 3


async def test_not_that_one_has_no_bell(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    await bob.do("force ann")
    bob.clear()
    await bob.do("quit")
    assert bob.lines()[-1] == "NOT THAT ONE!" and bob.beeps() == 0


async def test_a_wizard_can_force_anything(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=40)
    await merlin.do("force ann")
    await merlin.do("say")                                   # 4170 GOTO4250: no list for G
    assert ann.got("message")[-1].get("input") == "text"
    await ann.do("Help me")
    assert ann.lines()[-1] == "" and "You regain control..." in ann.lines()


async def test_a_forced_command_does_everything(cave, monkeypatch):
    bob, ann, cy = cave.join("BOB", room=2), cave.join("ANN", room=2), cave.join("CY", room=3)
    ann.player.published_stamina = 1
    await bob.do("force ann")
    await bob.do("east")
    rigged(monkeypatch, "max")
    await bob.do("S")
    assert "ANN has arrived." in cy.status() and ann.rooms()[-1]["id"] == 3
    assert "You are being FORCEd by BOB" in ann.lines() and "*EAST" in ann.lines()   # PROCk: C$ alone when D$=C$
    assert "You regain control..." in ann.lines()


async def test_strength_failure_republishes(cave, monkeypatch):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2)
    ann.player.published_stamina = 999
    ann.player.stamina = 30
    await bob.do("force ann")
    await bob.do("east")
    await bob.do("S")
    assert bob.lines()[-1] == "Failure" and ann.player.published_stamina == 30   # PROCC(7): 1660


async def test_users_shows_the_published_stamina(cave):
    merlin, ann = cave.join("MERLIN", room=2, rank="Wizard"), cave.join("ANN", room=2)
    ann.player.published_stamina = 42
    ann.player.stamina = 7
    await merlin.do("users")
    assert any(line.startswith("ANN") and "stamina 42" in line for line in merlin.lines())


async def test_deposit(cave):
    bob = cave.join("BOB", room=56, items=("Treasure",))
    await bob.do("deposit treasure")
    assert bob.lines()[-1].startswith("You deposit the treasure, which vanishesand you get credited with ")
    assert not bob.player.has("Treasure")
    bob2 = cave.join("ANN", room=56, items=("Treasure",))
    await bob2.do("deposit treas")                           # 3341 D$<>"Treasure"
    assert bob2.lines()[-1] == "You can't."


async def test_a_bite_that_kills_still_reports(cave, monkeypatch):
    bob = cave.join("BOB", room=2)
    await cave.put("Troll", 2, stamina=2)
    rigged(monkeypatch, "min")                               # RND(3)=1: it lands
    await bob.do("bite troll")
    assert any(line.startswith("The Troll's Stamina=") for line in bob.status())


async def test_summoning_a_creature_already_here(cave, monkeypatch):
    merlin = cave.join("MERLIN", room=2, rank="Wizard")
    await cave.put("Troll", 2)
    await merlin.do("summon troll")
    assert not any("Troll" in t and "s " in t for t in merlin.status() if "is here" not in t)


async def test_you_dont_hear_your_own_departure(cave):
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=40)
    await bob.do("quit")
    assert "BOB has departed." in ann.status() and "BOB has departed." not in bob.status()


async def test_invent_on_a_creature(cave):
    bob = cave.join("BOB", room=2)
    await bob.do("invent troll")
    assert bob.got("message")[-1]["text"] == " "             # 6310 PRINT


async def test_an_empty_return(cave):
    bob = cave.join("BOB", room=2)
    bob.player.stamina = 10
    await bob.do("")
    assert bob.player.stamina < 10 and not bob.messages()     # 2050's 0.2, nothing printed


async def test_vodka_past_the_limit_until_the_next_command(cave):
    bob = cave.join("BOB", items=("Vodka",))
    bob.player.stamina = bob.player.max_stamina
    await bob.do("drink vodka")
    assert bob.player.stamina > bob.player.max_stamina
    await bob.do("score")
    assert bob.player.stamina <= bob.player.max_stamina


async def test_an_arrow_with_full_hands(cave):
    bob, ann = cave.join("BOB", room=2, items=("Bow", "Arrow")), cave.join("ANN", room=2, items=("Stick", "Rope"))
    await bob.do("shoot ann")
    assert ann.player.inventory.count("Arrow") == 1


def test_rnd_truncates():
    random.seed(3)
    assert all(0 <= cave_data.rnd(1.5) < 1 for _ in range(50))
    assert {int(cave_data.rnd(2.9)) for _ in range(200)} == {1, 2}


async def test_a_dead_creature_cant_be_taken(cave):
    bob = cave.join("BOB", room=20)
    await bob.do("get bat")
    assert bob.lines()[-1] == "The Bat is getting annoyed" and "Bat" not in bob.player.inventory


async def test_the_prompt_comes_after_the_room(cave):
    bob = cave.join("BOB", room=2)
    await bob.do("east")
    kinds = [m["type"] for m in bob.sent]
    assert kinds[-1] == "prompt" and kinds.index("room") < kinds.index("prompt")   # 970 PROCK, then 980 PROCS


# How often creatures strike: FNG's passes as CAVE ran them (timed in jsbeeb)

async def test_a_pass_is_slower_with_creatures_about(cave):
    cave.join("BOB", room=90)
    assert main.pass_seconds(90) == main.PASS_SECONDS                  # 11.4 passes a second
    await cave.put("Troll", 90)
    assert round(1 / main.pass_seconds(90), 1) == 7.5                  # jsbeeb: 1489 passes in 200 s


async def test_one_blow_a_pass(cave, monkeypatch):
    bob = cave.join("BOB", room=90)
    for name in ("Viper", "Cobra", "Python", "Adder"):
        await cave.put(name, 90)
    rigged(monkeypatch, "min")                                         # every roll strikes
    events = await cave.gs.station_procea(bob.player)
    assert events["attack"]["creature"] == "Adder"                     # ?&7700 holds the last PROCQ


async def test_rnd_1_never_strikes(cave):
    assert not cave.gs.roll(1, 9) and not cave.gs.roll(0, 9)


async def test_no_passes_while_busy(cave, monkeypatch):
    bob = cave.join("BOB", room=90)
    troll = await cave.put("Troll", 90)
    troll.teleport_chance = 0                                          # stays put for the count
    rigged(monkeypatch, "min")
    bob.player.busy = True                                             # in PROCK's wait, say
    await main.run_passes(1.0)
    assert not [m for m in bob.status() if "The Troll" in m]
    bob.player.busy = False
    before = bob.player.stamina
    await main.run_passes(1.0)
    blows = [m for m in bob.status() if m.endswith("by The Troll")]
    assert len(blows) == 7 and bob.player.stamina < before             # 1 s at 7.5 passes a second
