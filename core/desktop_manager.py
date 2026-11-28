"""Aparência do XFCE: temas GTK/ícones/cursor, janelas (xfwm4), fontes,
painel, menu principal (Whisker Menu / Applications Menu), avatar e CSS.

Os métodos públicos não alteram nada: retornam ``Action``s que o ``Engine``
aplica com backup e verificação.
"""

from __future__ import annotations

import re
from pathlib import Path

from .actions import Action, SetBlock, SetDisplayName, SetIni, WriteFile, XfconfSet, asset_copy
from .context import Env
from .system import package_version
from .utils import hex_to_rgba, normalize_hex, rgba_to_hex, version_tuple
from .xfconf import XfValue

XSETTINGS = "xsettings"
XFWM = "xfwm4"
PANEL = "xfce4-panel"

PANEL_POSITIONS = {"top": "p=6;x=0;y=0", "bottom": "p=8;x=0;y=0"}
TITLE_ALIGNMENTS = ("left", "center", "right")
BUTTON_LAYOUT_RE = re.compile(r"^[OTHMCS|]{1,12}$")
MENU_PLUGINS = ("whiskermenu", "applicationsmenu")
ICON_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

C_APPEARANCE = "Aparência"
C_ICONS = "Ícones"
C_CURSOR = "Cursor"
C_WINDOWS = "Janelas"
C_FONTS = "Fontes"
C_PANEL = "Painel"
C_MENU = "Menu"


class DesktopManager:
    def __init__(self, env: Env) -> None:
        self.env = env

    # ---------------------------------------------------------- descoberta
    def _theme_roots(self, kind: str) -> list[Path]:
        home = self.env.home
        if kind in ("gtk", "wm"):
            return [home / ".themes", home / ".local/share/themes", Path("/usr/share/themes")]
        return [home / ".icons", home / ".local/share/icons", Path("/usr/share/icons")]

    def _scan(self, kind: str) -> list[str]:
        names: set[str] = set()
        for root in self._theme_roots(kind):
            if not root.is_dir():
                continue
            for theme in root.iterdir():
                try:
                    if kind == "gtk" and (theme / "gtk-3.0").is_dir():
                        names.add(theme.name)
                    elif kind == "wm" and (theme / "xfwm4").is_dir():
                        names.add(theme.name)
                    elif kind == "cursor" and (theme / "cursors").is_dir():
                        names.add(theme.name)
                    elif kind == "icons" and (theme / "index.theme").is_file() and any(
                        child.is_dir() and child.name != "cursors" for child in theme.iterdir()
                    ):
                        names.add(theme.name)
                except OSError:
                    continue
        return sorted(names, key=str.lower)

    def gtk_themes(self) -> list[str]:
        return self._scan("gtk")

    def wm_themes(self) -> list[str]:
        return self._scan("wm")

    def icon_themes(self) -> list[str]:
        return self._scan("icons")

    def cursor_themes(self) -> list[str]:
        return self._scan("cursor")

    def installed(self, kind: str) -> list[str]:
        return {"gtk_theme": self.gtk_themes, "wm_theme": self.wm_themes, "icon_theme": self.icon_themes,
                "cursor_theme": self.cursor_themes}[kind]()

    def resolve(self, kind: str, candidates: str | list[str]) -> str | None:
        """Primeiro tema instalado entre os candidatos (ou ``None``)."""
        options = [candidates] if isinstance(candidates, str) else list(candidates)
        available = set(self.installed(kind))
        return next((name for name in options if name in available), None)

    # -------------------------------------------------------------- leitura
    def _get(self, channel: str, prop: str) -> str | None:
        raw = self.env.xfconf.get(channel, prop)
        return raw[0] if raw else None

    def current(self) -> dict:
        return {
            "gtk_theme": self._get(XSETTINGS, "/Net/ThemeName"),
            "icon_theme": self._get(XSETTINGS, "/Net/IconThemeName"),
            "cursor_theme": self._get(XSETTINGS, "/Gtk/CursorThemeName"),
            "cursor_size": self._get(XSETTINGS, "/Gtk/CursorThemeSize"),
            "font": self._get(XSETTINGS, "/Gtk/FontName"),
            "monospace_font": self._get(XSETTINGS, "/Gtk/MonospaceFontName"),
            "wm_theme": self._get(XFWM, "/general/theme"),
            "title_font": self._get(XFWM, "/general/title_font"),
            "button_layout": self._get(XFWM, "/general/button_layout"),
            "title_alignment": self._get(XFWM, "/general/title_alignment"),
        }

    # ---------------------------------------------------------- aparência
    def gtk_theme(self, name: str) -> list[Action]:
        return [XfconfSet(C_APPEARANCE, "Tema GTK", XSETTINGS, "/Net/ThemeName", XfValue.of("string", name))]

    def icon_theme(self, name: str) -> list[Action]:
        return [XfconfSet(C_ICONS, "Tema de ícones", XSETTINGS, "/Net/IconThemeName", XfValue.of("string", name))]

    def cursor(self, theme: str | None = None, size: int | None = None) -> list[Action]:
        actions: list[Action] = []
        if theme:
            actions.append(XfconfSet(C_CURSOR, "Tema do cursor", XSETTINGS, "/Gtk/CursorThemeName",
                                     XfValue.of("string", theme)))
        if size:
            actions.append(XfconfSet(C_CURSOR, "Tamanho do cursor", XSETTINGS, "/Gtk/CursorThemeSize",
                                     XfValue.of("int", size)))
        return actions

    def windows(self, theme: str | None = None, button_layout: str | None = None,
                title_alignment: str | None = None) -> list[Action]:
        actions: list[Action] = []
        if theme:
            actions.append(XfconfSet(C_WINDOWS, "Tema das janelas", XFWM, "/general/theme",
                                     XfValue.of("string", theme)))
        if button_layout:
            if not BUTTON_LAYOUT_RE.match(button_layout):
                raise ValueError("layout de botões inválido (use letras O,T,H,M,C,S e '|', ex.: O|HMC)")
            actions.append(XfconfSet(C_WINDOWS, "Botões da janela", XFWM, "/general/button_layout",
                                     XfValue.of("string", button_layout)))
        if title_alignment:
            if title_alignment not in TITLE_ALIGNMENTS:
                raise ValueError("alinhamento inválido")
            actions.append(XfconfSet(C_WINDOWS, "Alinhamento do título", XFWM, "/general/title_alignment",
                                     XfValue.of("string", title_alignment)))
        return actions

    def fonts(self, interface: str | None = None, monospace: str | None = None,
              window_title: str | None = None) -> list[Action]:
        actions: list[Action] = []
        if interface:
            actions.append(XfconfSet(C_FONTS, "Fonte da interface", XSETTINGS, "/Gtk/FontName",
                                     XfValue.of("string", interface)))
        if monospace:
            actions.append(XfconfSet(C_FONTS, "Fonte monoespaçada", XSETTINGS, "/Gtk/MonospaceFontName",
                                     XfValue.of("string", monospace)))
        if window_title:
            actions.append(XfconfSet(C_FONTS, "Fonte do título das janelas", XFWM, "/general/title_font",
                                     XfValue.of("string", window_title)))
        return actions

    # ----------------------------------------------------------------- CSS
    @property
    def gtk_css_path(self) -> Path:
        return self.env.home / ".config" / "gtk-3.0" / "gtk.css"

    def accent_css(self, accent: str, background: str = "#050505") -> list[Action]:
        """Detalhes na cor de destaque para o Whisker Menu e o painel (via gtk.css)."""
        accent = normalize_hex(accent)
        background = normalize_hex(background)
        r, g, b = (int(accent[i:i + 2], 16) for i in (1, 3, 5))
        css = f"""#whiskermenu-window {{
  background-color: {background};
  border: 2px solid {accent};
  border-radius: 12px;
}}
#whiskermenu-window entry {{
  background-color: {background};
  border: 2px solid {accent};
  border-radius: 14px;
}}
#whiskermenu-window treeview:selected,
#whiskermenu-window row:selected,
#whiskermenu-window button:checked {{
  background-color: rgba({r},{g},{b},0.25);
  color: {accent};
}}
#whiskermenu-window button:hover {{
  background-color: rgba({r},{g},{b},0.15);
}}
.xfce4-panel button:checked,
.xfce4-panel .toggle:checked {{
  color: {accent};
  border-bottom: 2px solid {accent};
}}"""
        return [SetBlock(C_APPEARANCE, "Cor de destaque (gtk.css)", self.gtk_css_path, "ACCENT", "css", css,
                         reload=("panel",))]

    def remove_accent_css(self) -> list[Action]:
        return [SetBlock(C_APPEARANCE, "Cor de destaque (gtk.css)", self.gtk_css_path, "ACCENT", "css", None,
                         reload=("panel",))]

    def extra_css(self, css: str) -> list[Action]:
        if "*/" in css and "KTC:" in css:
            raise ValueError("CSS extra não pode conter marcadores KTC")
        return [SetBlock(C_APPEARANCE, "CSS extra do template", self.gtk_css_path, "EXTRA", "css", css,
                         reload=("panel",))]

    # --------------------------------------------------------------- painel
    def panels(self) -> list[str]:
        raw = self.env.xfconf.get(PANEL, "/panels")
        if raw:
            return [f"panel-{v.strip()}" for v in raw if v.strip().isdigit()]
        props = self.env.xfconf.list_properties(PANEL)
        ids = sorted({m.group(1) for p in props if (m := re.match(r"^/panels/(panel-\d+)/", p))},
                     key=lambda s: int(s.split("-")[1]))
        return ids

    def default_panel(self) -> str:
        panels = self.panels()
        return panels[0] if panels else "panel-1"

    def panel_current(self, panel_id: str) -> dict:
        base = f"/panels/{panel_id}"
        rgba = self.env.xfconf.get(PANEL, f"{base}/background-rgba")
        color, alpha = (None, None)
        if rgba and len(rgba) >= 3:
            try:
                color, alpha = rgba_to_hex(rgba)
            except ValueError:
                pass
        position = self._get(PANEL, f"{base}/position") or ""
        pos_name = next((k for k, v in PANEL_POSITIONS.items() if position.startswith(v.split(";")[0] + ";")), None)
        return {
            "background": color,
            "opacity": round(alpha * 100) if alpha is not None else None,
            "size": self._get(PANEL, f"{base}/size"),
            "position": pos_name or position or None,
            "background_style": self._get(PANEL, f"{base}/background-style"),
        }

    def panel(self, panel_id: str, background: str | None = None, opacity: int | None = None,
              size: int | None = None, position: str | None = None) -> list[Action]:
        if not re.match(r"^panel-\d+$", panel_id):
            raise ValueError(f"painel inválido: {panel_id}")
        base = f"/panels/{panel_id}"
        actions: list[Action] = []
        if background or opacity is not None:
            if background is None:
                background = self.panel_current(panel_id)["background"] or "#000000"
            alpha = 1.0 if opacity is None else max(0, min(100, int(opacity))) / 100
            actions.append(XfconfSet(C_PANEL, "Estilo do fundo (cor sólida)", PANEL, f"{base}/background-style",
                                     XfValue.of("uint", 1)))
            actions.append(XfconfSet(C_PANEL, "Cor/transparência do painel", PANEL, f"{base}/background-rgba",
                                     XfValue.array_of("double", hex_to_rgba(background, alpha))))
        if size:
            actions.append(XfconfSet(C_PANEL, "Tamanho do painel", PANEL, f"{base}/size", XfValue.of("uint", size)))
        if position:
            if position not in PANEL_POSITIONS:
                raise ValueError("posição inválida (use top ou bottom)")
            actions.append(XfconfSet(C_PANEL, "Posição do painel", PANEL, f"{base}/position",
                                     XfValue.of("string", PANEL_POSITIONS[position])))
        return actions

    # ----------------------------------------------------------------- menu
    def menu_plugins(self) -> list[tuple[int, str]]:
        found = []
        for prop in self.env.xfconf.list_properties(PANEL):
            match = re.match(r"^/plugins/plugin-(\d+)$", prop)
            if match:
                value = self._get(PANEL, prop)
                if value in MENU_PLUGINS:
                    found.append((int(match.group(1)), value))
        return sorted(found)

    def _whisker_rc(self, plugin_id: int) -> Path:
        return self.env.home / ".config" / "xfce4" / "panel" / f"whiskermenu-{plugin_id}.rc"

    def _whisker_uses_rc(self, plugin_id: int) -> bool:
        """Whisker Menu < 2.8 guarda opções em arquivo .rc; a partir do 2.8, no xfconf."""
        version = package_version(self.env, "xfce4-whiskermenu-plugin")
        if version:
            return version_tuple(version) < (2, 8, 0)
        return self._whisker_rc(plugin_id).is_file()

    def menu(self, icon: str | None = None, show_title: bool | None = None, title: str | None = None,
             plugin_id: int | None = None) -> list[Action]:
        """``icon`` pode ser caminho absoluto de imagem ou nome de ícone do tema."""
        plugins = self.menu_plugins()
        if plugin_id is not None:
            plugins = [p for p in plugins if p[0] == plugin_id]
        if not plugins:
            raise LookupError("nenhum plugin de menu (Whisker/Applications) encontrado no painel")
        actions: list[Action] = []
        for pid, kind in plugins:
            if kind == "whiskermenu" and self._whisker_uses_rc(pid):
                rc = self._whisker_rc(pid)
                if icon:
                    actions.append(SetIni(C_MENU, "Ícone do menu", rc, None, "button-icon", icon, panel_stop=True))
                if show_title is not None:
                    actions.append(SetIni(C_MENU, "Exibir título do menu", rc, None, "show-button-title",
                                          "true" if show_title else "false", panel_stop=True))
                if title is not None:
                    actions.append(SetIni(C_MENU, "Título do menu", rc, None, "button-title", title, panel_stop=True))
                continue
            base = f"/plugins/plugin-{pid}"
            if icon:
                actions.append(XfconfSet(C_MENU, "Ícone do menu", PANEL, f"{base}/button-icon",
                                         XfValue.of("string", icon), reload=("panel",)))
            if show_title is not None:
                actions.append(XfconfSet(C_MENU, "Exibir título do menu", PANEL, f"{base}/show-button-title",
                                         XfValue.of("bool", show_title), reload=("panel",)))
            if title is not None:
                actions.append(XfconfSet(C_MENU, "Título do menu", PANEL, f"{base}/button-title",
                                         XfValue.of("string", title), reload=("panel",)))
        return actions

    def menu_icon_from_file(self, src: Path, namespace: str) -> tuple[str, list[Action]]:
        dest, copy = asset_copy(self.env, C_MENU, src, namespace)
        return str(dest), [copy]

    def avatar(self, src: Path) -> list[Action]:
        return [WriteFile(C_MENU, "Avatar do usuário (~/.face)", self.env.home / ".face", Path(src).read_bytes())]

    def display_name(self, name: str) -> list[Action]:
        if not name or len(name) > 64 or any(c in name for c in ":,\n\r"):
            raise ValueError("nome exibido inválido (sem ':' ou ',', até 64 caracteres)")
        return [SetDisplayName(C_MENU, "Nome exibido do usuário (requer sudo)", self.env.user, name)]
