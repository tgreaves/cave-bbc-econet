"""Logging in through the real WebSocket endpoint, several cavers at once"""

import asyncio
import random

import pytest
from starlette.testclient import TestClient

import main
import player_data
from commands import CommandParser
from game_state import GameState


@pytest.fixture
def client(monkeypatch, tmp_path):
    real_sleep = asyncio.sleep

    async def no_wait(_seconds=0, *args, **kwargs):
        await real_sleep(0)

    async def no_game_loop():
        return

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    monkeypatch.setattr(main, "game_loop", no_game_loop)        # no creatures moving about mid-test
    monkeypatch.setattr(player_data, "PLAYER_DATA_DIR", str(tmp_path))
    for pause in ("DISK_SEEK_TIME", "DISK_READ_TIME", "DISK_WRITE_TIME"):
        monkeypatch.setattr(player_data, pause, 0)
    monkeypatch.setattr(main, "config", {"admins": ["ADMIN"], "map_available": True, "version": "test"})
    gs = GameState()
    monkeypatch.setattr(main, "game_state", gs)
    monkeypatch.setattr(main, "command_parser", CommandParser(gs, main.config))
    main.active_connections.clear()
    with TestClient(main.app) as c:
        yield c
    main.active_connections.clear()


class Station:
    """A browser's socket: logs in, sends commands, reads what comes back"""

    def __init__(self, client, name, password="secret"):
        self.context = client.websocket_connect(f"/ws/{name}")
        self.ws = self.context.__enter__()
        self.ws.send_json({"password": password})
        self.seen = []
        self.answer = self.until(lambda m: m.get("type") in ("welcome", "error"))

    def until(self, test):
        while True:
            m = self.ws.receive_json()
            self.seen.append(m)
            if test(m):
                return m

    def do(self, command, ending):
        """Send a command and read up to a message containing `ending`"""
        self.ws.send_json({"command": command})
        return self.until(lambda m: m.get("type") == "message" and ending in m.get("text", ""))

    def texts(self):
        return [m.get("text", "") for m in self.seen if m.get("type") == "message"]

    def close(self):
        self.context.__exit__(None, None, None)


def test_a_new_caver(client):
    bob = Station(client, "Bob")
    assert bob.answer["type"] == "welcome" and bob.answer["new_player"]
    assert bob.answer["message"] == "Welcome new caver\nYou are the only caver here."
    assert bob.answer["player_list"] == "These people are in CAVE\nBOB\n"      # 5670 PRINT: a blank line
    bob.close()


def test_new_cavers_start_in_the_first_three_rooms(client):
    for name in ("BOB", "ANN", "CY", "DI", "ED"):
        Station(client, name).close()
    assert {p.room_id for p in main.game_state.players.values()} <= {1, 2, 3}   # 270 B=RND(3)


def test_the_second_caver_is_seen_arriving(client, monkeypatch):
    monkeypatch.setattr(random, "randint", lambda a, b: a)             # both start in room 1
    bob = Station(client, "BOB")
    ann = Station(client, "ANN")
    assert ann.answer["player_list"] == "These people are in CAVE\nBOB\nANN\n"
    bob.do("score", "Score is")
    assert "ANN has arrived." in bob.texts()
    ann.do("say", "Enter Message")
    ann.ws.send_json({"command": "Hi Bob"})
    bob.until(lambda m: m.get("text") == "ANN: Hi Bob")
    ann.close()
    bob.close()


def test_coming_back(client):
    bob = Station(client, "BOB")
    bob.do("quit", "Saved.")
    bob.close()
    again = Station(client, "BOB")
    assert again.answer["message"].startswith("Welcome again to CAVE")
    again.close()


def test_a_wrong_password(client):
    bob = Station(client, "BOB")
    bob.do("quit", "Saved.")
    bob.close()
    wrong = Station(client, "BOB", password="guessed")
    assert wrong.answer == {"type": "error", "code": "wrong_password",
                            "message": "Sorry, I know someone called BOB and that is not the password."}


def test_names_cave_refuses(client):
    for name, code in (("Dragon", "try_again"), ("ALL", "try_again"), ("Longnamex", "too_long")):
        station = Station(client, name)
        assert station.answer["type"] == "error" and station.answer["code"] == code, name


def test_long_names_saved_before_still_log_in(client):
    data = player_data.create_player("LONGNAMEX", "secret")
    data["password_hash"] = player_data.hash_password("secret")
    player_data.save_player(data)
    station = Station(client, "Longnamex")
    assert station.answer["type"] == "welcome"
    assert client.get("/api/name-check/longnamex").json() == {"exists": True}
    assert client.get("/api/name-check/nobody").json() == {"exists": False}
    station.close()


def test_one_name_once(client):
    bob = Station(client, "BOB")
    twin = Station(client, "BOB")
    assert twin.answer["code"] == "already_in"
    bob.close()


def test_rank_at_login(client):
    data = player_data.create_player("VET", "secret")
    data["password_hash"] = player_data.hash_password("secret")
    data["score"] = 600
    data["checksum"] = player_data.calculate_checksum(data)
    player_data.save_player(data)
    vet = Station(client, "VET")
    assert "Master Caver" in vet.answer["message"].split("\n")
    vet.close()


def test_made_a_wizard_then_welcomed_as_one(client):
    data = player_data.create_player("MERLIN", "secret")
    data["score"] = 1000
    player_data.save_player(data)
    first = Station(client, "MERLIN")
    assert first.answer["message"].split("\n") == ["Welcome again to CAVE", "You are the only caver here.",
                                                   "You have been given the rank of WIZARD"]
    first.do("quit", "Saved.")                                          # G goes into the file at QUIT
    first.close()
    again = Station(client, "MERLIN")
    assert again.answer["message"].split("\n")[0] == "Welcome Powerful Wizard"
    assert "rank of WIZARD" not in again.answer["message"]
    again.close()


def test_already_in_after_the_password(client):
    bob = Station(client, "BOB")
    wrong = Station(client, "BOB", password="guessed")
    assert wrong.answer["code"] == "wrong_password"           # 600 comes first
    twin = Station(client, "BOB")
    assert twin.answer["code"] == "already_in" and twin.answer["welcome"] == "again"
    bob.close()


def test_cave_full(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_CAVERS", 2)
    a, b = Station(client, "ANN"), Station(client, "BOB")
    full = Station(client, "CY")
    assert full.answer == {"type": "error", "code": "cave_full", "message": "CAVE FULL", "welcome": "new"}
    assert not player_data.player_exists("CY")
    a.close(); b.close()
