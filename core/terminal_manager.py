"""Terminal: esquema de cores, fonte e transparência.

Suporta:

* **QTerminal** (padrão do Kali): esquema ``.colorscheme`` em
  ``~/.local/share/qtermwidget{5,6}/color-schemes`` + chaves no
  ``~/.config/qterminal.org/qterminal.ini``.
* **xfce4-terminal**: canal xfconf ``xfce4-terminal`` (versão >= 1.1) ou
  ``~/.config/xfce4/terminal/terminalrc`` (versões antigas).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .actions import Action, SetIni, WriteFile, XfconfSet
from .context import Env
from .system import is_process_running
from .textedit import ini_get
from .utils import hex_to_rgb, normalize_hex, read_text, split_font
from .xfconf import XfValue

C_TERMINAL = "Terminal"
SCHEME_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
TERMINALS = ("qterminal", "xfce4-terminal")

DEFAULT_PALETTE = [
    "#000000", "#CD3131", "#0DBC79", "#E5E510", "#2472C8", "#BC3FBC", "#11A8CD", "#E5E5E5",
    "#666666", "#F14C4C", "#23D18B", "#F5F543", "#3B8EEA", "#D670D6", "#29B8DB", "#FFFFFF",
]


@dataclass
class TerminalScheme:
    name: str
    background: str
    foreground: str
    palette: list[str] = field(default_factory=lambda: list(DEFAULT_PALETTE))
    cursor: str | None = None

    def __post_init__(self) -> None:
        if not SCHEME_NAME_RE.match(self.name):
            raise ValueError("nome do esquema inválido (letras, números, '_' e '-')")
        self.background = normalize_hex(self.background)
        self.foreground = normalize_hex(self.foreground)
        if len(self.palette) != 16:
            raise ValueError("a paleta precisa ter exatamente 16 cores")
        self.palette = [normalize_hex(c) for c in self.palette]
        self.cursor = normalize_hex(self.cursor) if self.cursor else None


def qt_colorscheme(scheme: TerminalScheme) -> str:
    def rgb(value: str) -> str:
        return ",".join(str(c) for c in hex_to_rgb(value))

    lines = [f"[Background]\nColor={rgb(scheme.background)}\n",
             f"[BackgroundIntense]\nColor={rgb(scheme.background)}\n",
             f"[Foreground]\nColor={rgb(scheme.foreground)}\n",
             f"[ForegroundIntense]\nColor={rgb(scheme.foreground)}\nBold=true\n"]
    for i in range(8):
        lines.append(f"[Color{i}]\nColor={rgb(scheme.palette[i])}\n")
        lines.append(f"[Color{i}Intense]\nColor={rgb(scheme.palette[i + 8])}\n")
    lines.append(f"[General]\nDescription={scheme.name}\nOpacity=1\n")
    return "\n".join(lines)


class TerminalManager:
    def __init__(self, env: Env) -> None:
        self.env = env

    # --------------------------------------------------------------- caminhos
    @property
    def qterminal_ini(self) -> Path:
        return self.env.home / ".config" / "qterminal.org" / "qterminal.ini"

    def qt_scheme_dirs(self) -> list[Path]:
        return [self.env.home / ".local" / "share" / d / "color-schemes" for d in ("qtermwidget5", "qtermwidget6")]

    @property
    def xfce_terminalrc(self) -> Path:
        return self.env.home / ".config" / "xfce4" / "terminal" / "terminalrc"

    def installed(self) -> list[str]:
        return [t for t in TERMINALS if self.env.runner.which(t)]

    def qterminal_running(self) -> bool:
        return is_process_running(self.env, "qterminal")

    def _xfce_uses_xfconf(self) -> bool:
        if "xfce4-terminal" in self.env.xfconf.channels():
            return True
        return not self.xfce_terminalrc.is_file()

    def current(self) -> dict:
        info: dict = {}
        if self.qterminal_ini.is_file():
            text = read_text(self.qterminal_ini)
            info["qterminal"] = {k: ini_get(text, "General", k)
                                 for k in ("colorScheme", "fontFamily", "fontSize", "TerminalTransparency")}
        if "xfce4-terminal" in self.installed():
            if self._xfce_uses_xfconf():
                info["xfce4-terminal"] = {p: (self.env.xfconf.get("xfce4-terminal", f"/{p}") or [None])[0]
                                          for p in ("color-background", "color-foreground", "font-name")}
            elif self.xfce_terminalrc.is_file():
                text = read_text(self.xfce_terminalrc)
                info["xfce4-terminal"] = {k: ini_get(text, "Configuration", k)
                                          for k in ("ColorBackground", "ColorForeground", "FontName")}
        return info

    # ------------------------------------------------------------------ cores
    def scheme(self, scheme: TerminalScheme, terminals: list[str] | None = None) -> list[Action]:
        terminals = terminals or self.installed() or ["qterminal"]
        actions: list[Action] = []
        if "qterminal" in terminals:
            content = qt_colorscheme(scheme)
            for folder in self.qt_scheme_dirs():
                actions.append(WriteFile(C_TERMINAL, f"Esquema QTerminal ({folder.parent.name})",
                                         folder / f"{scheme.name}.colorscheme", content))
            actions.append(SetIni(C_TERMINAL, "Esquema de cores do QTerminal", self.qterminal_ini, "General",
                                  "colorScheme", scheme.name))
        if "xfce4-terminal" in terminals:
            palette = ";".join(scheme.palette)
            cursor = scheme.cursor or scheme.foreground
            if self._xfce_uses_xfconf():
                ch = "xfce4-terminal"
                items = [("/color-use-theme", "bool", False), ("/color-background", "string", scheme.background),
                         ("/color-foreground", "string", scheme.foreground), ("/color-palette", "string", palette),
                         ("/color-cursor-use-default", "bool", False), ("/color-cursor", "string", cursor)]
                for prop, xtype, value in items:
                    actions.append(XfconfSet(C_TERMINAL, f"xfce4-terminal {prop[1:]}", ch, prop,
                                             XfValue.of(xtype, value)))
            else:
                rc = self.xfce_terminalrc
                for key, value in (("ColorBackground", scheme.background), ("ColorForeground", scheme.foreground),
                                   ("ColorPalette", palette), ("ColorCursor", cursor)):
                    actions.append(SetIni(C_TERMINAL, f"xfce4-terminal {key}", rc, "Configuration", key, value))
        return actions

    def font(self, font: str, terminals: list[str] | None = None) -> list[Action]:
        family, size = split_font(font)
        terminals = terminals or self.installed() or ["qterminal"]
        actions: list[Action] = []
        if "qterminal" in terminals:
            actions.append(SetIni(C_TERMINAL, "Fonte do QTerminal", self.qterminal_ini, "General", "fontFamily",
                                  family))
            actions.append(SetIni(C_TERMINAL, "Tamanho da fonte do QTerminal", self.qterminal_ini, "General",
                                  "fontSize", str(int(size))))
        if "xfce4-terminal" in terminals:
            if self._xfce_uses_xfconf():
                actions.append(XfconfSet(C_TERMINAL, "xfce4-terminal font-use-system", "xfce4-terminal",
                                         "/font-use-system", XfValue.of("bool", False)))
                actions.append(XfconfSet(C_TERMINAL, "Fonte do xfce4-terminal", "xfce4-terminal", "/font-name",
                                         XfValue.of("string", font)))
            else:
                actions.append(SetIni(C_TERMINAL, "Fonte do xfce4-terminal", self.xfce_terminalrc,
                                      "Configuration", "FontName", font))
        return actions

    def opacity(self, opacity: int, terminals: list[str] | None = None) -> list[Action]:
        """``opacity`` de 0 (transparente) a 100 (opaco)."""
        opacity = max(0, min(100, int(opacity)))
        terminals = terminals or self.installed() or ["qterminal"]
        actions: list[Action] = []
        if "qterminal" in terminals:
            actions.append(SetIni(C_TERMINAL, "Transparência do QTerminal", self.qterminal_ini, "General",
                                  "TerminalTransparency", str(100 - opacity)))
        if "xfce4-terminal" in terminals:
            mode = "TERMINAL_BACKGROUND_SOLID" if opacity >= 100 else "TERMINAL_BACKGROUND_TRANSPARENT"
            if self._xfce_uses_xfconf():
                actions.append(XfconfSet(C_TERMINAL, "xfce4-terminal background-mode", "xfce4-terminal",
                                         "/background-mode", XfValue.of("string", mode)))
                actions.append(XfconfSet(C_TERMINAL, "xfce4-terminal background-darkness", "xfce4-terminal",
                                         "/background-darkness", XfValue.of("double", opacity / 100)))
            else:
                actions.append(SetIni(C_TERMINAL, "xfce4-terminal BackgroundMode", self.xfce_terminalrc,
                                      "Configuration", "BackgroundMode", mode))
                actions.append(SetIni(C_TERMINAL, "xfce4-terminal BackgroundDarkness", self.xfce_terminalrc,
                                      "Configuration", "BackgroundDarkness", f"{opacity / 100:.2f}"))
        return actions
