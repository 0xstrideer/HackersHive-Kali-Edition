"""Dublês de teste: xfconf em memória e runner que não executa nada."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.context import Env
from core.runner import CommandResult, Runner
from core.xfconf import XfconfError, XfValue


class FakeRunner(Runner):
    def __init__(self, commands: tuple[str, ...] = ()) -> None:
        self.commands = set(commands)
        self.calls: list[list[str]] = []

    def which(self, command):
        return f"/usr/bin/{command}" if command in self.commands else None

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        return CommandResult(0, "", "")

    def spawn(self, argv):
        self.calls.append(list(argv))
        return True


class MemoryXfconf:
    """Implementa a mesma interface de ``XfconfClient`` em memória."""

    def __init__(self, initial: dict | None = None) -> None:
        self.store: dict[tuple[str, str], XfValue] = dict(initial or {})
        self.fail_on: set[str] = set()

    def available(self):
        return True

    def channels(self):
        return sorted({c for c, _ in self.store})

    def list_properties(self, channel):
        return sorted(p for c, p in self.store if c == channel)

    def get(self, channel, prop):
        value = self.store.get((channel, prop))
        return list(value.values) if value else None

    def set(self, channel, prop, value):
        if prop in self.fail_on:
            raise XfconfError(f"falha simulada em {prop}")
        self.store[(channel, prop)] = value

    def reset(self, channel, prop):
        self.store.pop((channel, prop), None)


class EnvTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.xfconf = MemoryXfconf({
            ("xsettings", "/Net/ThemeName"): XfValue.of("string", "Kali-Dark"),
            ("xsettings", "/Net/IconThemeName"): XfValue.of("string", "Flat-Remix-Blue-Dark"),
            ("xfce4-panel", "/panels"): XfValue.array_of("int", [1]),
            ("xfce4-panel", "/plugins/plugin-1"): XfValue.of("string", "whiskermenu"),
            ("xfce4-desktop", "/backdrop/screen0/monitorVirtual1/workspace0/last-image"):
                XfValue.of("string", "/usr/share/backgrounds/kali/kali.png"),
        })
        self.runner = FakeRunner(("zsh", "qterminal", "xfce4-panel"))
        self.env = Env(self.runner, self.xfconf, self.home, root / "data", user="kali")

    def tearDown(self) -> None:
        self._tmp.cleanup()
