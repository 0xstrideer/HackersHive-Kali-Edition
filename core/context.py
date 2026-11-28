"""Contexto de execução compartilhado pelos gerenciadores."""

from __future__ import annotations

import getpass
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .runner import Runner
from .utils import ensure_within
from .xfconf import XfconfClient


@dataclass
class Env:
    runner: Runner
    xfconf: XfconfClient
    home: Path
    data_dir: Path
    dry_run: bool = False
    user: str = field(default_factory=getpass.getuser)

    @classmethod
    def create(cls, dry_run: bool = False) -> "Env":
        runner = Runner()
        return cls(runner, XfconfClient(runner), Path.home(), paths.data_dir(), dry_run)

    def check_path(self, path: str | Path) -> Path:
        """Valida que um arquivo a ser alterado pertence ao usuário (HOME ou dados do app)."""
        return ensure_within(path, self.home, self.data_dir)
