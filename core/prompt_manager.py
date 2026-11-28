"""Prompt do shell (zsh e bash).

O prompt é definido num bloco gerenciado no fim de ``~/.zshrc``/``~/.bashrc``
(sobrescreve o ``PROMPT`` do Kali sem tocar no resto do arquivo).

O texto exibido aceita os marcadores ``{user}`` e ``{host}`` e só permite
caracteres seguros, impedindo injeção de código no arquivo do shell.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .actions import Action, SetBlock
from .context import Env
from .utils import hex_to_rgb, normalize_hex

C_PROMPT = "Prompt"
STYLES = ("two_line", "one_line", "minimal")
STYLE_LABELS = {"two_line": "Duas linhas (estilo Kali)", "one_line": "Uma linha", "minimal": "Minimalista"}
LABEL_RE = re.compile(r"^(?:\{user\}|\{host\}|[\w .@:㉿·•+-]){1,48}$")
BLOCK_NAME = "PROMPT"


@dataclass
class PromptConfig:
    label: str = "{user}㉿{host}"
    style: str = "two_line"
    frame_color: str = "#367BF0"
    label_color: str = "#FFFFFF"
    path_color: str = "#FFFFFF"
    symbol_color: str = "#367BF0"

    def __post_init__(self) -> None:
        if not LABEL_RE.match(self.label or ""):
            raise ValueError("texto do prompt inválido: use letras, números, espaço, . @ : - + ㉿ e {user}/{host}")
        if self.style not in STYLES:
            raise ValueError(f"estilo inválido: {self.style}")
        for attr in ("frame_color", "label_color", "path_color", "symbol_color"):
            setattr(self, attr, normalize_hex(getattr(self, attr)))

    @classmethod
    def from_dict(cls, data: dict) -> "PromptConfig":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def to_dict(self) -> dict:
        return dict(self.__dict__)


def render_zsh(cfg: PromptConfig) -> str:
    label = cfg.label.replace("{user}", "%n").replace("{host}", "%m")
    frame, lab, path, sym = (f"%F{{{c}}}" for c in (cfg.frame_color, cfg.label_color, cfg.path_color,
                                                     cfg.symbol_color))
    if cfg.style == "two_line":
        prompt = (f"{frame}┌──${{debian_chroot:+($debian_chroot)─}}${{VIRTUAL_ENV:+($(basename $VIRTUAL_ENV))─}}"
                  f"(%B{lab}{label}%b{frame})-[%B{path}%(6~.%-1~/…/%4~.%5~)%b{frame}]\\n"
                  f"{frame}└─%B{sym}%(#.#.$)%b%f ")
    elif cfg.style == "one_line":
        prompt = f"%B{lab}{label}%b{frame}:%B{path}%~%b{sym}%(#.#.$)%b%f "
    else:
        prompt = f"{path}%~ %B{sym}%(#.#.❯)%b%f "
    return "\n".join([
        "# Prompt gerado pelo Kali Linux Theme Customizer (remova pelo menu Restaurar)",
        "setopt prompt_subst",
        f"PROMPT=$'{prompt}'",
    ])


def _bash_color(value: str, bold: bool = False) -> str:
    r, g, b = hex_to_rgb(value)
    return f"\\[\\e[{'1;' if bold else '0;'}38;2;{r};{g};{b}m\\]"


def render_bash(cfg: PromptConfig) -> str:
    label = cfg.label.replace("{user}", "\\u").replace("{host}", "\\h")
    frame = _bash_color(cfg.frame_color)
    lab = _bash_color(cfg.label_color, True)
    path = _bash_color(cfg.path_color, True)
    sym = _bash_color(cfg.symbol_color, True)
    reset = "\\[\\e[0m\\]"
    if cfg.style == "two_line":
        ps1 = (f"{frame}┌──${{debian_chroot:+($debian_chroot)──}}({lab}{label}{frame})-[{path}\\w{frame}]\\n"
               f"{frame}└─{sym}\\${reset} ")
    elif cfg.style == "one_line":
        ps1 = f"{lab}{label}{frame}:{path}\\w{sym}\\${reset} "
    else:
        ps1 = f"{path}\\w {sym}❯{reset} "
    return "\n".join([
        "# Prompt gerado pelo Kali Linux Theme Customizer (remova pelo menu Restaurar)",
        f"PS1='{ps1}'",
    ])


class PromptManager:
    def __init__(self, env: Env) -> None:
        self.env = env

    def shells(self) -> list[tuple[str, object]]:
        found = []
        zshrc = self.env.home / ".zshrc"
        bashrc = self.env.home / ".bashrc"
        if self.env.runner.which("zsh") or zshrc.is_file():
            found.append(("zsh", zshrc))
        if bashrc.is_file():
            found.append(("bash", bashrc))
        return found

    def apply(self, cfg: PromptConfig) -> list[Action]:
        actions: list[Action] = []
        for shell, rc in self.shells():
            content = render_zsh(cfg) if shell == "zsh" else render_bash(cfg)
            actions.append(SetBlock(C_PROMPT, f"Prompt do {shell}", rc, BLOCK_NAME, "hash", content))
        return actions

    def remove(self) -> list[Action]:
        return [SetBlock(C_PROMPT, f"Prompt do {shell}", rc, BLOCK_NAME, "hash", None) for shell, rc in self.shells()]
