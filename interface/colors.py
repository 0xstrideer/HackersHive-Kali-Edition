"""Paleta e estilos da interface."""

from __future__ import annotations

from rich.theme import Theme

ACCENT = "#FFD000"
ACCENT_DIM = "#B39200"

THEME = Theme({
    "accent": f"bold {ACCENT}",
    "accent.dim": ACCENT_DIM,
    "title": f"bold {ACCENT}",
    "key": f"bold {ACCENT}",
    "ok": "bold green3",
    "warn": "bold yellow3",
    "err": "bold red3",
    "info": "bold deep_sky_blue1",
    "muted": "grey58",
    "value": "white",
})

QUESTIONARY_STYLE = [
    ("qmark", f"fg:{ACCENT} bold"),
    ("question", "bold"),
    ("answer", f"fg:{ACCENT} bold"),
    ("pointer", f"fg:{ACCENT} bold"),
    ("highlighted", f"fg:{ACCENT} bold"),
    ("selected", f"fg:{ACCENT}"),
    ("instruction", "fg:#888888"),
]


def swatch(hex_color: str | None) -> str:
    """Amostra de cor em markup Rich (ex.: '██ #FFD000')."""
    if not hex_color:
        return "[muted]—[/]"
    return f"[{hex_color}]██[/] {hex_color}"
