"""Componentes reutilizáveis da interface: banner, menus numerados, perguntas,
mensagens e tabelas. Usa Questionary quando disponível e Rich como fallback.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable, Sequence

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from core import APP_NAME, __version__, paths
from core.utils import normalize_hex

from .colors import QUESTIONARY_STYLE, THEME

try:
    import questionary
    from questionary import Style as _QStyle

    QSTYLE = _QStyle(QUESTIONARY_STYLE)
except ImportError:  # pragma: no cover - fallback sem questionary
    questionary = None
    QSTYLE = None

console = Console(theme=THEME, highlight=False)


class Back(Exception):
    """Usuário cancelou a pergunta (Ctrl+C / vazio) — volta ao menu anterior."""


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask(question) -> Any:
    answer = question.ask()
    if answer is None:
        raise Back()
    return answer


# ------------------------------------------------------------------ layout
def banner(dry_run: bool = False) -> None:
    console.clear()
    try:
        art = paths.BANNER_FILE.read_text(encoding="utf-8").rstrip("\n")
    except OSError:
        art = APP_NAME.upper()
    subtitle = f"[title]LINUX THEME CUSTOMIZER[/]  [muted]v{__version__}[/]"
    if max(len(line) for line in art.splitlines()) + 4 > console.width:  # terminal estreito
        art = "⬢  KALI LINUX THEME CUSTOMIZER"
        subtitle = f"[muted]v{__version__}[/]"
    text = Text(art, style="accent", no_wrap=True)
    if dry_run:
        subtitle += "  [warn][ MODO SIMULAÇÃO ][/]"
    console.print(Panel(text, border_style="accent.dim", subtitle=subtitle, padding=(0, 1), expand=False))


def header(title: str) -> None:
    console.print()
    console.rule(f"[title][ {title.upper()} ][/]", style="accent.dim")


def ok(msg: str) -> None:
    console.print(f"[ok]\\[OK][/] {msg}")


def warn(msg: str) -> None:
    console.print(f"[warn]\\[!][/] {msg}")


def error(msg: str) -> None:
    console.print(f"[err]\\[ERRO][/] {msg}")


def info(msg: str) -> None:
    console.print(f"[info]\\[i][/] {msg}")


def pause() -> None:
    if interactive():
        console.input("\n[muted]Pressione Enter para continuar...[/]")


def table(title: str | None, columns: Sequence[str], rows: Sequence[Sequence[Any]], **kw: Any) -> Table:
    tbl = Table(title=title, title_style="title", border_style="accent.dim", header_style="accent", **kw)
    for column in columns:
        tbl.add_column(column)
    for row in rows:
        tbl.add_row(*(str(c) if c is not None else "—" for c in row))
    return tbl


def kv(title: str, items: Sequence[tuple[str, Any]]) -> None:
    tbl = Table.grid(padding=(0, 2))
    tbl.add_column(style="accent")
    tbl.add_column()
    for key, value in items:
        tbl.add_row(key, str(value) if value not in (None, "") else "[muted]—[/]")
    console.print(Panel(tbl, title=f"[title]{title}[/]", border_style="accent.dim", expand=False))


# ------------------------------------------------------------------- menus
def menu(title: str, options: Sequence[tuple[str, str]], back_label: str = "Voltar") -> str:
    """Menu numerado ``[01] ...``. Retorna a chave escolhida ("00" = voltar)."""
    header(title)
    body = Table.grid(padding=(0, 1))
    body.add_column(style="key", no_wrap=True)
    body.add_column()
    for key, label in options:
        body.add_row(f"[{key}]", label)
    body.add_row("", "")
    body.add_row("[00]", f"[muted]{back_label}[/]")
    console.print(body)
    valid = {k for k, _ in options} | {"00"}
    while True:
        try:
            raw = console.input("\n[accent]❯[/] Escolha uma opção: ").strip()
        except EOFError:
            return "00"
        key = f"{int(raw):02d}" if raw.isdigit() else raw
        if key in valid:
            return key
        error(f"Opção inválida: '{raw}'. Digite um dos números do menu.")


# -------------------------------------------------------------- perguntas
def confirm(message: str, default: bool = False) -> bool:
    if questionary:
        return bool(_ask(questionary.confirm(message, default=default, style=QSTYLE)))
    return Confirm.ask(message, default=default, console=console)


def text(message: str, default: str = "", validate: Callable[[str], str | None] | None = None,
         allow_empty: bool = False) -> str:
    """Pergunta texto. ``validate`` retorna mensagem de erro ou ``None``. Vazio = voltar."""
    def check(value: str) -> bool | str:
        if not value.strip():
            return True if allow_empty or default else "Digite um valor (Ctrl+C para voltar)"
        problem = validate(value.strip()) if validate else None
        return problem or True

    if questionary:
        answer = _ask(questionary.text(message, default=default, validate=check, style=QSTYLE)).strip()
        return answer or default
    while True:
        answer = Prompt.ask(message, default=default or None, console=console) or ""
        result = check(answer)
        if result is True:
            return answer.strip() or default
        error(str(result))


def hex_color(message: str, default: str | None = None) -> str:
    def check(value: str) -> str | None:
        try:
            normalize_hex(value)
            return None
        except ValueError as exc:
            return str(exc)

    return normalize_hex(text(f"{message} (HEX, ex.: #FFD000)", default or "", check))


def integer(message: str, low: int, high: int, default: int | None = None) -> int:
    def check(value: str) -> str | None:
        return None if value.isdigit() and low <= int(value) <= high else f"Digite um número de {low} a {high}"

    return int(text(f"{message} ({low}-{high})", str(default) if default is not None else "", check))


def select(message: str, choices: Sequence[tuple[Any, str]], default: Any = None) -> Any:
    """Lista de escolha. ``choices`` = [(valor, rótulo)]. Inclui opção Voltar."""
    if not choices:
        raise Back()
    if questionary:
        items = [questionary.Choice(label, value=(value,)) for value, label in choices]
        items.append(questionary.Choice("↩  Voltar", value="__back__"))
        default_choice = next((c for c in items if c.value == (default,)), None)
        answer = _ask(questionary.select(message, choices=items, default=default_choice, style=QSTYLE,
                                         use_shortcuts=len(items) <= 36))
        if answer == "__back__":
            raise Back()
        return answer[0]
    options = [(f"{i:02d}", label) for i, (_, label) in enumerate(choices, 1)]
    key = menu(message, options)
    if key == "00":
        raise Back()
    return choices[int(key) - 1][0]


def path(message: str, must_exist: bool = True, directory: bool | None = None, default: str = "") -> Path:
    def check(value: str) -> str | None:
        candidate = Path(value).expanduser()
        if must_exist and not candidate.exists():
            return "Caminho não encontrado"
        if directory is True and must_exist and not candidate.is_dir():
            return "Informe uma pasta"
        if directory is False and must_exist and not candidate.is_file():
            return "Informe um arquivo"
        return None

    if questionary:
        answer = _ask(questionary.path(message, default=default, only_directories=bool(directory),
                                       validate=lambda v: (check(v) or True) if v.strip() else "Informe um caminho",
                                       style=QSTYLE)).strip()
        return Path(answer).expanduser()
    return Path(text(message, default, check)).expanduser()
