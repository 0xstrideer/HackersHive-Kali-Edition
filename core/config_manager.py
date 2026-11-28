"""Preferências do programa e estado da personalização atual.

* ``config/defaults.json`` (repositório): valores padrão.
* ``<dados>/config.json``: preferências do usuário (sobrescrevem os padrões).
* ``<dados>/state.json``: última configuração aplicada por seção (usada para
  exportar a personalização atual como template).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from .utils import now_iso, read_json, write_json


class ConfigManager:
    def __init__(self, defaults_file: Path, data_dir: Path) -> None:
        self.defaults = read_json(defaults_file, {}) or {}
        self.user_file = Path(data_dir) / "config.json"
        self.state_file = Path(data_dir) / "state.json"
        self.user = read_json(self.user_file, {}) or {}

    def get(self, key: str, default: Any = None) -> Any:
        if key in self.user:
            return self.user[key]
        return self.defaults.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.user[key] = value
        write_json(self.user_file, self.user)

    # ------------------------------------------------------------- estado
    def state(self) -> dict:
        return read_json(self.state_file, {}) or {"template": None, "settings": {}}

    def record_applied(self, template_id: str | None, settings: dict) -> None:
        state = self.state()
        merged = copy.deepcopy(state.get("settings", {}))
        for section, values in settings.items():
            merged.setdefault(section, {}).update(values)
        state.update({"template": template_id or state.get("template"), "updated": now_iso(), "settings": merged})
        if template_id:
            state["template_applied_at"] = now_iso()
        write_json(self.state_file, state)

    def forget_sections(self, sections: list[str]) -> None:
        state = self.state()
        for section in sections:
            state.get("settings", {}).pop(section, None)
        write_json(self.state_file, state)
