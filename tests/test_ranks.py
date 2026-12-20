"""Ranks as CAVE works them out at login (840-890), the saved Wizard flag, and no saving on death"""

import json
import os

import player_data
from player import Player
from conftest import rigged


def caver(score, wizard=False):
    return Player("X", None, {"room_id": 1, "score": score, "wizard": wizard})


def test_ranks_and_what_they_carry():
    for score, rank, carry, limit, lines in (
            (0, "Novice", 2, 50, []),
            (150, "Novice", 2, 80, []),
            (151, "Warrior", 3, 50 + 151 / 5 + 25, ["Warrior"]),
            (499, "Warrior", 3, 50 + 499 / 5 + 25, ["Warrior"]),
            (500, "Master Caver", 4, 50 + 100 + 50, ["Master Caver"]),
            (999, "Master Caver", 4, 50 + 999 / 5 + 50, ["Master Caver"])):
        p = caver(score)
        assert (p.rank, p.max_inventory, p.max_stamina, p.entry_messages) == (rank, carry, limit, lines), score
        assert limit / 2 <= p.stamina <= limit                         # D=J/2+RND(J/2)


def test_promotion_comes_once():
    p = caver(1000)
    assert p.entry_messages == ["You have been given the rank of WIZARD"]
    assert p.wizard and p.rank == "Wizard" and p.max_inventory == 5 and p.max_stamina == 50 + 200 + 250
    again = caver(1000, wizard=True)
    assert again.entry_messages == [] and again.rank == "Wizard"


def test_once_a_wizard_always_a_wizard():
    p = caver(300, wizard=True)                                         # 880 applies to a Wizard too
    assert p.rank == "Wizard" and p.entry_messages == ["Warrior"] and p.max_inventory == 3


async def test_points_wait_for_the_next_login(cave):
    bob = cave.join("BOB", score=990)
    bob.player.add_score(20)
    assert bob.player.score == 1010 and bob.player.rank != "Wizard"


def test_the_flag_is_saved_and_guarded(tmp_path, monkeypatch):
    monkeypatch.setattr(player_data, "PLAYER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(player_data, "DISK_SEEK_TIME", 0)
    monkeypatch.setattr(player_data, "DISK_WRITE_TIME", 0)
    monkeypatch.setattr(player_data, "DISK_READ_TIME", 0)
    p = caver(1200)
    data = p.to_save_dict()
    data["name"] = "MERLIN"
    data["password_hash"] = player_data.hash_password("secret")
    player_data.save_player(data)
    loaded, _ = player_data.load_player("MERLIN", "secret")
    assert loaded["wizard"] is True
    path = os.path.join(str(tmp_path), "MERLIN.json")
    forged = json.load(open(path))
    forged["wizard"] = False                                            # editing the flag breaks the checksum
    json.dump(forged, open(path, "w"))
    assert player_data.load_player("MERLIN", "secret") is None


async def test_dying_doesnt_save(cave, monkeypatch, tmp_path):
    saved = []
    monkeypatch.setattr(player_data, "save_player", lambda d: saved.append(d) or (True, 0.0))
    bob, ann = cave.join("BOB", room=2), cave.join("ANN", room=2, score=100)
    ann.player.stamina = 1
    rigged(monkeypatch, "max")
    await bob.do("hit ann")
    assert ann.got("disconnect") and "ANN" not in cave.gs.players
    assert not saved


async def test_quitting_saves(cave, monkeypatch):
    saved = []
    monkeypatch.setattr(player_data, "save_player", lambda d: saved.append(d) or (True, 0.0))
    bob = cave.join("BOB", room=2, score=1200)
    await bob.do("quit")
    assert saved and saved[0]["wizard"] is True and saved[0]["room_id"] == 2


async def test_exorcised_ghosts_arent_saved(cave, monkeypatch):
    saved = []
    monkeypatch.setattr(player_data, "save_player", lambda d: saved.append(d) or (True, 0.0))
    merlin = cave.join("MERLIN", room=16, rank="Wizard")
    ghost = cave.join("GHOST", room=5)
    ghost.player.is_disconnected = True
    await merlin.do("exorcise")
    assert "GHOST" not in cave.gs.players and not saved
