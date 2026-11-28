"""Caminhos usados pelo programa.

- Arquivos do projeto (templates embutidos, defaults) ficam no repositório.
- Dados do usuário (backups, templates importados, assets copiados, estado)
  ficam em ``$XDG_DATA_HOME/kali-theme-customizer`` (padrão
  ``~/.local/share/kali-theme-customizer``). A variável ``KTC_HOME`` permite
  sobrescrever esse local (usada nos testes).
"""

from __future__ import annotations

import os
from pathlib import Path

from . import APP_ID

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUILTIN_TEMPLATES_DIR = PROJECT_ROOT / "templates"
DEFAULTS_FILE = PROJECT_ROOT / "config" / "defaults.json"
BANNER_FILE = PROJECT_ROOT / "assets" / "banners" / "banner.txt"


def data_dir() -> Path:
    override = os.environ.get("KTC_HOME")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base).expanduser() / APP_ID


def user_templates_dir(root: Path) -> Path:
    return root / "templates"


def backups_dir(root: Path) -> Path:
    return root / "backups"


def assets_dir(root: Path) -> Path:
    return root / "assets"
