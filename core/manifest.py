"""Formato e validação do ``manifest.json`` dos templates (schema 1).

A validação é feita por tabelas de regras, sem dependências externas.
Retorna listas de erros (impedem a aplicação) e avisos (informativos).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from .prompt_manager import LABEL_RE, STYLES as PROMPT_STYLES
from .system import PACKAGE_RE
from .utils import SLUG_RE, VERSION_RE, UnsafePathError, is_font, is_hex, safe_relative
from .wallpaper_manager import IMAGE_EXTENSIONS, STYLES as WALLPAPER_STYLES

SCHEMA_VERSION = 1
SUPPORTED_DESKTOPS = ("xfce",)
KNOWN_DESKTOPS = ("xfce", "kde", "gnome")
THEME_NAME_RE = re.compile(r"^[A-Za-z0-9 _.+-]{1,80}$")
ICON_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
SCHEME_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
COMMAND_RE = re.compile(r"^[A-Za-z0-9_.+-]{1,64}$")

Validator = Callable[[Any, Path | None], str | None]


# ----------------------------------------------------------- validadores
def v_theme(value, _base):
    options = [value] if isinstance(value, str) else value
    if not isinstance(options, list) or not options:
        return "deve ser um nome de tema ou lista de nomes (alternativas)"
    bad = [o for o in options if not isinstance(o, str) or not THEME_NAME_RE.match(o)]
    return f"nome de tema inválido: {bad}" if bad else None


def v_hex(value, _base):
    return None if is_hex(value) else "cor HEX inválida (use #RRGGBB)"


def v_bool(value, _base):
    return None if isinstance(value, bool) else "deve ser true ou false"


def v_font(value, _base):
    return None if is_font(value) else "fonte inválida (formato: 'Família Tamanho', ex.: 'Cantarell 11')"


def v_int(low: int, high: int) -> Validator:
    def check(value, _base):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            return f"deve ser um inteiro entre {low} e {high}"
        return None
    return check


def v_enum(*options: str) -> Validator:
    def check(value, _base):
        return None if value in options else f"deve ser um de: {', '.join(options)}"
    return check


def v_regex(pattern: re.Pattern, message: str) -> Validator:
    def check(value, _base):
        return None if isinstance(value, str) and pattern.match(value) else message
    return check


def v_text(max_len: int) -> Validator:
    def check(value, _base):
        if not isinstance(value, str) or len(value) > max_len or "\n" in value:
            return f"deve ser texto de até {max_len} caracteres, sem quebras de linha"
        return None
    return check


def v_file(extensions: set[str] | None = None) -> Validator:
    def check(value, base):
        if not isinstance(value, str):
            return "deve ser um caminho relativo ao template"
        if extensions and Path(value).suffix.lower() not in extensions:
            return f"extensão não suportada (aceitas: {', '.join(sorted(extensions))})"
        if base is None:
            return None
        try:
            path = safe_relative(base, value)
        except UnsafePathError as exc:
            return str(exc)
        return None if path.is_file() else f"arquivo não encontrado: {value}"
    return check


def v_palette(value, _base):
    if not isinstance(value, list) or len(value) != 16:
        return "a paleta deve ser uma lista com 16 cores HEX"
    bad = [c for c in value if not is_hex(c)]
    return f"cores inválidas na paleta: {bad}" if bad else None


IMAGE = v_file(IMAGE_EXTENSIONS)
SECTIONS: dict[str, dict[str, Validator]] = {
    "appearance": {"gtk_theme": v_theme, "extra_css": v_file({".css"})},
    "icons": {"icon_theme": v_theme},
    "cursor": {"theme": v_theme, "size": v_int(8, 128)},
    "windows": {"theme": v_theme,
                "button_layout": v_regex(re.compile(r"^[OTHMCS|]{1,12}$"), "layout inválido (ex.: O|HMC)"),
                "title_alignment": v_enum("left", "center", "right")},
    "fonts": {"interface": v_font, "monospace": v_font, "window_title": v_font},
    "wallpaper": {"image": IMAGE, "style": v_enum(*WALLPAPER_STYLES)},
    "panel": {"background": v_hex, "opacity": v_int(0, 100), "size": v_int(16, 128),
              "position": v_enum("top", "bottom")},
    "menu": {"icon": IMAGE, "icon_name": v_regex(ICON_NAME_RE, "nome de ícone inválido"),
             "show_title": v_bool, "title": v_text(40), "accent": v_hex, "accent_background": v_hex,
             "avatar": IMAGE, "display_name": v_regex(re.compile(r"^[^:,\n\r]{1,64}$"), "nome exibido inválido")},
    "terminal": {"scheme_name": v_regex(SCHEME_NAME_RE, "nome do esquema inválido"), "background": v_hex,
                 "foreground": v_hex, "cursor": v_hex, "palette": v_palette, "font": v_font,
                 "opacity": v_int(0, 100)},
    "prompt": {"label": v_regex(LABEL_RE, "texto do prompt inválido"), "style": v_enum(*PROMPT_STYLES),
               "frame_color": v_hex, "label_color": v_hex, "path_color": v_hex, "symbol_color": v_hex},
}
FILE_FIELDS = {("appearance", "extra_css"), ("wallpaper", "image"), ("menu", "icon"), ("menu", "avatar")}
THEME_FIELDS = {("appearance", "gtk_theme"): "gtk_theme", ("icons", "icon_theme"): "icon_theme",
                ("cursor", "theme"): "cursor_theme", ("windows", "theme"): "wm_theme"}
SECTION_LABELS = {"appearance": "Aparência (GTK)", "icons": "Ícones", "cursor": "Cursor", "windows": "Janelas",
                  "fonts": "Fontes", "wallpaper": "Papel de parede", "panel": "Painel XFCE", "menu": "Menu principal",
                  "terminal": "Terminal", "prompt": "Prompt do shell"}
TOP_LEVEL = {"schema", "id", "name", "version", "description", "author", "license", "desktop", "preview",
             "requires", "setup", "settings", "tags"}
SETUP_FIELDS = {"id", "description", "type", "repo", "run", "provides", "sudo", "optional", "packages",
                "revert_hint"}


def validate(manifest: Any, base: Path | None = None) -> tuple[list[str], list[str]]:
    """Valida o manifesto. ``base`` = pasta do template (para checar arquivos)."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest.json deve conter um objeto JSON"], warnings

    def req(key: str, check: Callable[[Any], bool], message: str) -> None:
        if key not in manifest:
            errors.append(f"campo obrigatório ausente: '{key}'")
        elif not check(manifest[key]):
            errors.append(f"'{key}': {message}")

    req("schema", lambda v: v == SCHEMA_VERSION, f"versão de schema suportada: {SCHEMA_VERSION}")
    req("id", lambda v: isinstance(v, str) and bool(SLUG_RE.match(v)), "use minúsculas, números, '-' ou '_'")
    req("name", lambda v: isinstance(v, str) and 0 < len(v) <= 60, "texto de 1 a 60 caracteres")
    req("version", lambda v: isinstance(v, str) and bool(VERSION_RE.match(v)), "use o formato X.Y.Z")
    req("description", lambda v: isinstance(v, str) and len(v) <= 500, "texto de até 500 caracteres")
    req("desktop", lambda v: isinstance(v, list) and bool(v) and all(d in KNOWN_DESKTOPS for d in v),
        f"lista com valores entre {KNOWN_DESKTOPS}")
    req("settings", lambda v: isinstance(v, dict), "deve ser um objeto")

    for key in manifest:
        if key not in TOP_LEVEL:
            warnings.append(f"campo desconhecido ignorado: '{key}'")
    if "preview" in manifest:
        if problem := IMAGE(manifest["preview"], base):
            errors.append(f"'preview': {problem}")

    requires = manifest.get("requires", {})
    if not isinstance(requires, dict):
        errors.append("'requires' deve ser um objeto")
    else:
        for cmd in requires.get("commands", []):
            if not isinstance(cmd, str) or not COMMAND_RE.match(cmd):
                errors.append(f"'requires.commands': comando inválido {cmd!r}")
        for pkg in requires.get("packages", []):
            if not isinstance(pkg, str) or not PACKAGE_RE.match(pkg):
                errors.append(f"'requires.packages': pacote inválido {pkg!r}")

    settings = manifest.get("settings")
    if isinstance(settings, dict):
        if not settings:
            warnings.append("o template não define nenhuma configuração")
        for section, values in settings.items():
            spec = SECTIONS.get(section)
            if spec is None:
                warnings.append(f"seção desconhecida ignorada: 'settings.{section}'")
                continue
            if not isinstance(values, dict):
                errors.append(f"'settings.{section}' deve ser um objeto")
                continue
            for key, value in values.items():
                check = spec.get(key)
                if check is None:
                    warnings.append(f"campo desconhecido ignorado: 'settings.{section}.{key}'")
                elif problem := check(value, base):
                    errors.append(f"'settings.{section}.{key}': {problem}")

    setup = manifest.get("setup", [])
    if not isinstance(setup, list):
        errors.append("'setup' deve ser uma lista")
    else:
        for index, step in enumerate(setup):
            errors.extend(f"'setup[{index}]': {p}" for p in validate_setup_step(step))
    return errors, warnings


def validate_setup_step(step: Any) -> list[str]:
    if not isinstance(step, dict):
        return ["deve ser um objeto"]
    problems = []
    if not isinstance(step.get("id"), str) or not SLUG_RE.match(step["id"]):
        problems.append("'id' inválido")
    if not isinstance(step.get("description"), str):
        problems.append("'description' obrigatório")
    if step.get("type") != "git":
        problems.append("'type' suportado: git")
    repo = step.get("repo")
    if not isinstance(repo, str) or not re.match(r"^https://[\w.-]+/[\w./-]+$", repo):
        problems.append("'repo' deve ser uma URL https")
    run = step.get("run")
    if not isinstance(run, list) or not run or not all(isinstance(a, str) for a in run):
        problems.append("'run' deve ser uma lista de argumentos")
    elif Path(run[0]).is_absolute() or ".." in Path(run[0]).parts:
        problems.append("'run[0]' deve ser um script relativo ao repositório")
    provides = step.get("provides", {})
    if not isinstance(provides, dict) or any(k not in THEME_FIELDS.values() for k in provides):
        problems.append(f"'provides' aceita: {', '.join(THEME_FIELDS.values())}")
    for pkg in step.get("packages", []):
        if not isinstance(pkg, str) or not PACKAGE_RE.match(pkg):
            problems.append(f"pacote inválido {pkg!r}")
    for key in ("sudo", "optional"):
        if key in step and not isinstance(step[key], bool):
            problems.append(f"'{key}' deve ser true ou false")
    unknown = set(step) - SETUP_FIELDS
    if unknown:
        problems.append(f"campos desconhecidos: {', '.join(sorted(unknown))}")
    return problems
