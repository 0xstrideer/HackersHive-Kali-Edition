"""Monta e conecta todos os gerenciadores (ponto único de construção)."""

from __future__ import annotations

from . import paths
from .backup_manager import BackupManager
from .config_manager import ConfigManager
from .context import Env
from .desktop_manager import DesktopManager
from .engine import Engine
from .prompt_manager import PromptManager
from .restore_manager import RestoreManager
from .template_store import TemplateStore
from .terminal_manager import TerminalManager
from .theme_manager import ThemeManager
from .wallpaper_manager import WallpaperManager


class App:
    def __init__(self, env: Env | None = None, dry_run: bool = False) -> None:
        self.env = env or Env.create(dry_run=dry_run)
        self.config = ConfigManager(paths.DEFAULTS_FILE, self.env.data_dir)
        self.backups = BackupManager(paths.backups_dir(self.env.data_dir))
        self.engine = Engine(self.env, self.backups, int(self.config.get("backup_keep", 0) or 0))
        self.restore = RestoreManager(self.env, self.backups)
        self.desktop = DesktopManager(self.env)
        self.terminal = TerminalManager(self.env)
        self.prompt = PromptManager(self.env)
        self.wallpaper = WallpaperManager(self.env)
        self.themes = ThemeManager(self)
        self.store = TemplateStore(self)

    @property
    def dry_run(self) -> bool:
        return self.env.dry_run
