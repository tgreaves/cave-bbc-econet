"""
Test fixtures: a fresh cave for each test, cavers with fake sockets that
record what their station was sent, and no waiting (the server's pauses
are for show).

    cave.join("BOB", room=2)      -> a Caver, logged in as login does
    await bob.do("say")           -> the command, through main.handle_command
    bob.lines()  bob.status()     -> what bob's screen got, main area / status
"""

import asyncio
import random

import pytest

import main
import player_data
from commands import CommandParser
from game_state import GameState
from player import Player

ADMIN = "ADMIN"


class FakeSocket:
    def __init__(self):
        self.sent = []
        self.closed = False

    async def send_json(self, message):
        self.sent.append(message)

    async def close(self):
        self.closed = True


STATUS_STYLES = ("combat", "action", "death")


class Caver:
    """A caver logged in, and everything their station was sent"""

    def __init__(self, cave, player):
        self.cave = cave
        self.player = player

    @property
    def name(self):
        return self.player.name

    @property
    def sent(self):
        return self.player.websocket.sent

    def messages(self):
        return [m for m in self.sent if m.get("type") == "message"]

    def lines(self):
        """Text that went to the main area, line by line"""
        return [line for m in self.messages() if m.get("style") not in STATUS_STYLES for line in m["text"].split("\n")]

    def status(self):
        """Text that went to the status area (CAVE's PROCB window)"""
        return [m["text"] for m in self.messages() if m.get("style") in STATUS_STYLES]

    def text(self):
        return "\n".join(m["text"] for m in self.messages())

    def beeps(self):
        return sum(m.get("beeps", 0) for m in self.messages())

    def rooms(self):
        return [m["room"] for m in self.sent if m.get("type") == "room"]

    def room_lines(self):
        """The last room PROCK showed, line by line"""
        return self.rooms()[-1]["text"].split("\n")

    def got(self, kind):
        return [m for m in self.sent if m.get("type") == kind]

    def clear(self):
        self.sent.clear()

    async def do(self, command):
        await main.handle_command(self.player, {"command": command})
        return self


class Cave:
    def __init__(self, gs):
        self.gs = gs

    def join(self, name, room=1, rank=None, score=0, items=()):
        player = Player(name, FakeSocket(), {"room_id": room, "score": score})
        if rank == "Wizard":
            player.wizard = True
            player.enter_cave()
        elif rank:
            player.rank = rank
        player.password_hash = player_data.hash_password("secret")
        used = {getattr(p, "station", 0) for p in self.gs.players.values()}
        player.station = next(n for n in range(1, 255) if n not in used)
        for item in items:
            player.inventory.append(item)
        player.f = player.loaded_room = room             # already looked round (PROCK)
        self.gs.add_player(player)
        main.active_connections[name] = player.websocket
        return Caver(self, player)

    def creature(self, name):
        return next(c for c in self.gs.creatures.values() if c.name == name)

    async def put(self, name, room, stamina=None):
        """A creature moved (alive, unless stamina 0) to a room"""
        c = self.creature(name)
        await self.gs.move_creature(c, room)
        if stamina is not None:
            c.stamina = stamina
            c.is_dead = stamina <= 0
        return c

    def objects(self, room):
        return list(self.gs.objects.get(room, []))

    def place(self, name, room):
        """An object moved to a room (out of wherever it was)"""
        for objs in self.gs.objects.values():
            if name in objs:
                objs.remove(name)
        self.gs.objects.setdefault(room, []).append(name)


@pytest.fixture
async def cave(monkeypatch, tmp_path):
    real_sleep = asyncio.sleep

    async def no_wait(_seconds=0, *args, **kwargs):
        await real_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    monkeypatch.setattr(player_data, "PLAYER_DATA_DIR", str(tmp_path))
    for pause in ("DISK_SEEK_TIME", "DISK_READ_TIME", "DISK_WRITE_TIME"):
        monkeypatch.setattr(player_data, pause, 0)
    monkeypatch.setattr(main, "config", {"admins": [ADMIN], "map_available": True, "version": "test"})
    gs = GameState()
    await gs.initialize()
    monkeypatch.setattr(main, "game_state", gs)
    monkeypatch.setattr(main, "command_parser", CommandParser(gs, main.config))
    main.active_connections.clear()
    random.seed(1)
    yield Cave(gs)
    main.active_connections.clear()


def rigged(monkeypatch, value):
    """Every random.randint gives its highest (value='max') or lowest ('min')"""
    pick = (lambda a, b: b) if value == "max" else (lambda a, b: a)
    monkeypatch.setattr(random, "randint", pick)
