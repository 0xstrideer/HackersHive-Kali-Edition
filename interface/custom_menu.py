"""[02] Customização personalizada: cada componente individualmente."""

from __future__ import annotations

from pathlib import Path

from core.app import App
from core.desktop_manager import PANEL_POSITIONS, TITLE_ALIGNMENTS
from core.engine import Plan
from core.prompt_manager import STYLE_LABELS as PROMPT_STYLES, PromptConfig, render_zsh
from core.terminal_manager import DEFAULT_PALETTE, TerminalScheme
from core.utils import is_font
from core.wallpaper_manager import IMAGE_EXTENSIONS, STYLE_LABELS as WALLPAPER_STYLES
from rich.panel import Panel
from rich.text import Text

from . import flows, ui
from .colors import swatch

ITEMS = [
    ("01", "Personalizar cores do sistema (tema GTK e cor de destaque)"),
    ("02", "Personalizar terminal (cores, fonte, transparência)"),
    ("03", "Alterar tema de ícones"),
    ("04", "Alterar ícone do menu principal"),
    ("05", "Personalizar painel XFCE"),
    ("06", "Alterar nome do terminal (prompt)"),
    ("07", "Alterar papel de parede"),
    ("08", "Personalizar janelas"),
    ("09", "Personalizar fontes"),
    ("10", "Alterar cursor"),
    ("11", "Visualizar configurações atuais"),
]


def run(app: App) -> None:
    handlers = {"01": system_colors, "02": terminal, "03": icons, "04": menu_icon, "05": panel, "06": prompt,
                "07": wallpaper, "08": windows, "09": fonts, "10": cursor, "11": show_current}
    while True:
        key = ui.menu("Customization Center", ITEMS)
        if key == "00":
            return
        try:
            handlers[key](app)
        except ui.Back:
            ui.info("Cancelado.")
        except (ValueError, LookupError, OSError) as exc:
            ui.error(str(exc))
        ui.pause()


def _plan(name: str) -> Plan:
    return Plan(f"Customização: {name}")


def _pick_theme(app: App, kind: str, label: str, current: str | None) -> str:
    themes = app.desktop.installed(kind)
    if not themes:
        raise LookupError(f"nenhum {label} instalado foi encontrado")
    choices = [(t, f"{t}  [atual]" if t == current else t) for t in themes]
    return ui.select(f"Escolha o {label}:", choices, default=current)


def _state(app: App, section: str) -> dict:
    return app.config.state().get("settings", {}).get(section, {})


# ------------------------------------------------------------------ 01
def system_colors(app: App) -> None:
    current = app.desktop.current()
    ui.kv("Cores do sistema", [("Tema GTK", current["gtk_theme"]),
                               ("Cor de destaque", swatch(_state(app, "menu").get("accent")))])
    choice = ui.select("O que deseja alterar?", [
        ("gtk", "Tema GTK (cores e bordas dos aplicativos)"),
        ("accent", "Cor de destaque do menu e painel (HEX)"),
        ("remove", "Remover cor de destaque personalizada"),
    ])
    plan = _plan("cores do sistema")
    if choice == "gtk":
        name = _pick_theme(app, "gtk_theme", "tema GTK", current["gtk_theme"])
        plan.add(app.desktop.gtk_theme(name))
        plan.settings["appearance"] = {"gtk_theme": name}
    elif choice == "accent":
        accent = ui.hex_color("Cor de destaque", _state(app, "menu").get("accent", "#FFD000"))
        background = ui.hex_color("Cor de fundo do menu", "#050505")
        plan.add(app.desktop.accent_css(accent, background))
        plan.settings["menu"] = {"accent": accent, "accent_background": background}
    else:
        plan.add(app.desktop.remove_accent_css())
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 02
def terminal(app: App) -> None:
    installed = app.terminal.installed()
    ui.kv("Terminal", [("Terminais detectados", ", ".join(installed) or "nenhum"),
                       *[(name, ", ".join(f"{k}={v}" for k, v in values.items() if v))
                         for name, values in app.terminal.current().items()]])
    choice = ui.select("O que deseja alterar?", [
        ("colors", "Cores (fundo, texto, destaque e paleta)"),
        ("font", "Fonte"),
        ("opacity", "Transparência"),
    ])
    terminals = app.config.get("terminals") or None
    saved = _state(app, "terminal")
    plan = _plan("terminal")
    if choice == "colors":
        background = ui.hex_color("Cor de fundo", saved.get("background", "#101010"))
        foreground = ui.hex_color("Cor do texto", saved.get("foreground", "#FFFFFF"))
        accent = ui.hex_color("Cor de destaque (cursor e amarelo da paleta)", saved.get("cursor", "#FFD000"))
        palette = list(saved.get("palette") or DEFAULT_PALETTE)
        palette[3] = accent
        if ui.confirm("Editar as 16 cores da paleta individualmente?", default=False):
            palette = [ui.hex_color(f"Cor {i:02d}", c) for i, c in enumerate(palette)]
        name = ui.text("Nome do esquema de cores", saved.get("scheme_name")
                       or app.config.get("default_terminal_scheme", "KTC-Custom"),
                       lambda v: None if v.replace("-", "").replace("_", "").isalnum() else "Use letras, números, - e _")
        scheme = TerminalScheme(name, background, foreground, palette, accent)
        plan.add(app.terminal.scheme(scheme, terminals))
        plan.settings["terminal"] = {"scheme_name": name, "background": background, "foreground": foreground,
                                     "cursor": accent, "palette": scheme.palette}
    elif choice == "font":
        font = ui.text("Fonte (família e tamanho)", saved.get("font", "Monospace 11"),
                       lambda v: None if is_font(v) else "Formato: 'Família Tamanho', ex.: 'Fira Code 11'")
        plan.add(app.terminal.font(font, terminals))
        plan.settings["terminal"] = {"font": font}
    else:
        opacity = ui.integer("Opacidade do fundo (100 = opaco)", 0, 100, saved.get("opacity", 100))
        plan.add(app.terminal.opacity(opacity, terminals))
        plan.settings["terminal"] = {"opacity": opacity}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 03
def icons(app: App) -> None:
    name = _pick_theme(app, "icon_theme", "tema de ícones", app.desktop.current()["icon_theme"])
    plan = _plan("ícones").add(app.desktop.icon_theme(name))
    plan.settings["icons"] = {"icon_theme": name}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 04
def menu_icon(app: App) -> None:
    plugins = app.desktop.menu_plugins()
    if not plugins:
        raise LookupError("nenhum menu (Whisker Menu ou Applications Menu) encontrado no painel")
    ui.info("Menus encontrados: " + ", ".join(f"{kind} (plugin-{pid})" for pid, kind in plugins))
    choice = ui.select("O que deseja alterar?", [
        ("image", "Ícone a partir de uma imagem (PNG, JPG, SVG...)"),
        ("name", "Ícone pelo nome no tema (ex.: kali-menu)"),
        ("title", "Texto/título do botão do menu"),
        ("avatar", "Avatar do usuário exibido no menu (~/.face)"),
    ])
    plan = _plan("menu principal")
    if choice == "image":
        src = _image_path("Caminho da imagem do ícone")
        dest, copy = app.desktop.menu_icon_from_file(src, "custom")
        plan.add(copy, app.desktop.menu(icon=dest))
        plan.settings["menu"] = {"icon": dest}
    elif choice == "name":
        name = ui.text("Nome do ícone", "kali-menu",
                       lambda v: None if all(c.isalnum() or c in "-_." for c in v) else "Nome inválido")
        plan.add(app.desktop.menu(icon=name))
        plan.settings["menu"] = {"icon": name}
    elif choice == "title":
        show = ui.confirm("Exibir texto ao lado do ícone?", default=False)
        title = ui.text("Texto do botão", "Menu", lambda v: None if len(v) <= 40 else "Até 40 caracteres") \
            if show else None
        plan.add(app.desktop.menu(show_title=show, title=title))
        plan.settings["menu"] = {"show_title": show, **({"title": title} if title else {})}
    else:
        src = _image_path("Caminho da imagem do avatar")
        dest, copy = app.desktop.menu_icon_from_file(src, "custom")
        plan.add(copy, app.desktop.avatar(src))
        plan.settings["menu"] = {"avatar": str(dest)}
    flows.run_plan(app, plan)


def _image_path(message: str) -> Path:
    src = ui.path(message, must_exist=True, directory=False)
    if src.suffix.lower() not in IMAGE_EXTENSIONS:
        raise ValueError(f"formato não suportado: {src.suffix} (use {', '.join(sorted(IMAGE_EXTENSIONS))})")
    return src


# ------------------------------------------------------------------ 05
def panel(app: App) -> None:
    panels = app.desktop.panels() or ["panel-1"]
    panel_id = panels[0] if len(panels) == 1 else ui.select("Qual painel?", [(p, p) for p in panels])
    current = app.desktop.panel_current(panel_id)
    ui.kv(f"Painel {panel_id}", [("Cor", swatch(current["background"])), ("Opacidade", current["opacity"]),
                                 ("Tamanho", current["size"]), ("Posição", current["position"])])
    choice = ui.select("O que deseja alterar?", [
        ("color", "Cor e transparência"), ("size", "Tamanho (altura)"), ("position", "Posição (topo/base)"),
    ])
    plan = _plan(f"painel {panel_id}")
    if choice == "color":
        color = ui.hex_color("Cor do painel", current["background"] or "#101010")
        opacity = ui.integer("Opacidade (100 = opaco)", 0, 100, current["opacity"] or 100)
        plan.add(app.desktop.panel(panel_id, background=color, opacity=opacity))
        plan.settings["panel"] = {"background": color, "opacity": opacity}
    elif choice == "size":
        size = ui.integer("Tamanho em pixels", 16, 128, int(current["size"] or 30))
        plan.add(app.desktop.panel(panel_id, size=size))
        plan.settings["panel"] = {"size": size}
    else:
        position = ui.select("Posição:", [(p, {"top": "Topo", "bottom": "Base"}[p]) for p in PANEL_POSITIONS])
        plan.add(app.desktop.panel(panel_id, position=position))
        plan.settings["panel"] = {"position": position}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 06
def prompt(app: App) -> None:
    shells = app.prompt.shells()
    if not shells:
        raise LookupError("nenhum shell compatível encontrado (~/.zshrc ou ~/.bashrc)")
    choice = ui.select("Prompt do terminal:", [("edit", "Personalizar prompt"),
                                               ("remove", "Remover prompt personalizado (voltar ao padrão do Kali)")])
    if choice == "remove":
        flows.run_plan(app, _plan("remover prompt").add(app.prompt.remove()))
        app.config.forget_sections(["prompt"])
        return
    saved = PromptConfig.from_dict(_state(app, "prompt")) if _state(app, "prompt") else PromptConfig()
    ui.info("Use {user} e {host} para o usuário e a máquina. Ex.: hackers㉿hive ou {user}㉿{host}")

    def check_label(value: str) -> str | None:
        try:
            PromptConfig(label=value)
            return None
        except ValueError as exc:
            return str(exc)

    label = ui.text("Nome exibido no prompt", saved.label, check_label)
    style = ui.select("Estilo:", list(PROMPT_STYLES.items()), default=saved.style)
    cfg = PromptConfig(
        label=label, style=style,
        frame_color=ui.hex_color("Cor das linhas/moldura", saved.frame_color),
        label_color=ui.hex_color("Cor do nome", saved.label_color),
        path_color=ui.hex_color("Cor do diretório", saved.path_color),
        symbol_color=ui.hex_color("Cor do símbolo $/#", saved.symbol_color),
    )
    ui.console.print(Panel(Text(render_zsh(cfg)), title="[title]Bloco gerado para ~/.zshrc[/]",
                           border_style="accent.dim", expand=False))
    plan = _plan("prompt").add(app.prompt.apply(cfg))
    plan.settings["prompt"] = cfg.to_dict()
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 07
def wallpaper(app: App) -> None:
    ui.kv("Papel de parede", [("Atual", app.wallpaper.current())])
    src = _image_path("Caminho da imagem")
    style = ui.select("Modo de exibição:", list(WALLPAPER_STYLES.items()), default="zoomed")
    actions = app.wallpaper.wallpaper(src, style, "custom")
    plan = _plan("papel de parede").add(actions)
    plan.settings["wallpaper"] = {"image": actions[0].target["dest"], "style": style}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 08
def windows(app: App) -> None:
    current = app.desktop.current()
    ui.kv("Janelas", [("Tema (xfwm4)", current["wm_theme"]), ("Botões", current["button_layout"]),
                      ("Alinhamento do título", current["title_alignment"])])
    choice = ui.select("O que deseja alterar?", [
        ("theme", "Tema das bordas e decoração"),
        ("buttons", "Posição dos botões"),
        ("align", "Alinhamento do título"),
    ])
    plan = _plan("janelas")
    if choice == "theme":
        name = _pick_theme(app, "wm_theme", "tema de janelas", current["wm_theme"])
        plan.add(app.desktop.windows(theme=name))
        plan.settings["windows"] = {"theme": name}
    elif choice == "buttons":
        layout = ui.select("Layout dos botões:", [
            ("O|HMC", "Direita: minimizar, maximizar, fechar (padrão)"),
            ("CMH|O", "Esquerda: fechar, maximizar, minimizar (estilo macOS)"),
            ("O|C", "Apenas fechar, à direita"),
        ], default=current["button_layout"])
        plan.add(app.desktop.windows(button_layout=layout))
        plan.settings["windows"] = {"button_layout": layout}
    else:
        labels = {"left": "Esquerda", "center": "Centro", "right": "Direita"}
        align = ui.select("Alinhamento:", [(a, labels[a]) for a in TITLE_ALIGNMENTS],
                          default=current["title_alignment"])
        plan.add(app.desktop.windows(title_alignment=align))
        plan.settings["windows"] = {"title_alignment": align}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 09
def fonts(app: App) -> None:
    current = app.desktop.current()
    ui.kv("Fontes", [("Interface", current["font"]), ("Monoespaçada", current["monospace_font"]),
                     ("Título das janelas", current["title_font"])])
    target = ui.select("Qual fonte?", [("interface", "Interface"), ("monospace", "Monoespaçada"),
                                       ("window_title", "Título das janelas")])
    defaults = {"interface": current["font"], "monospace": current["monospace_font"],
                "window_title": current["title_font"]}
    font = ui.text("Fonte (família e tamanho, ex.: 'Cantarell 11')", defaults[target] or "",
                   lambda v: None if is_font(v) else "Formato: 'Família Tamanho'")
    plan = _plan("fontes").add(app.desktop.fonts(**{target: font}))
    plan.settings["fonts"] = {target: font}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 10
def cursor(app: App) -> None:
    current = app.desktop.current()
    name = _pick_theme(app, "cursor_theme", "tema de cursor", current["cursor_theme"])
    size = ui.integer("Tamanho do cursor", 8, 128, int(current["cursor_size"] or 24)
                      if (current["cursor_size"] or "").isdigit() else 24)
    plan = _plan("cursor").add(app.desktop.cursor(name, size))
    plan.settings["cursor"] = {"theme": name, "size": size}
    flows.run_plan(app, plan)


# ------------------------------------------------------------------ 11
def show_current(app: App) -> None:
    current = app.desktop.current()
    state = app.config.state()
    ui.kv("Aparência", [("Tema GTK", current["gtk_theme"]), ("Ícones", current["icon_theme"]),
                        ("Cursor", f"{current['cursor_theme'] or '—'} ({current['cursor_size'] or '—'})"),
                        ("Janelas", current["wm_theme"]), ("Botões", current["button_layout"]),
                        ("Fonte", current["font"]), ("Fonte mono", current["monospace_font"])])
    panel_id = app.config.get("panel_id") or app.desktop.default_panel()
    p = app.desktop.panel_current(panel_id)
    ui.kv(f"Painel ({panel_id})", [("Cor", swatch(p["background"])), ("Opacidade", p["opacity"]),
                                   ("Tamanho", p["size"]), ("Posição", p["position"])])
    ui.kv("Papel de parede", [("Imagem", app.wallpaper.current())])
    for name, values in app.terminal.current().items():
        ui.kv(f"Terminal: {name}", list(values.items()))
    saved = state.get("settings", {})
    if saved.get("prompt"):
        prompt = saved["prompt"]
        ui.kv("Prompt", [("Texto", prompt.get("label")), ("Estilo", prompt.get("style")),
                         ("Cor da moldura", swatch(prompt.get("frame_color"))),
                         ("Cor do nome", swatch(prompt.get("label_color")))])
    ui.kv("Programa", [("Último template aplicado", state.get("template")),
                       ("Atualizado em", state.get("updated"))])
