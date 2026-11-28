"""Edição cirúrgica de arquivos de texto do usuário.

O programa nunca reescreve arquivos como ``~/.zshrc`` inteiros. Ele altera
apenas:

* **blocos gerenciados** delimitados por marcadores ``KTC:<NOME>``;
* **chaves INI** individuais (ex.: ``colorScheme`` no ``qterminal.ini``),
  preservando todas as outras linhas, comentários e a ordem do arquivo.
"""

from __future__ import annotations

import re

COMMENT_STYLES = {"hash": ("# ", ""), "css": ("/* ", " */")}
SECTION_RE = re.compile(r"^\s*\[(.+?)\]\s*$")


class MarkerError(ValueError):
    pass


# ------------------------------------------------------------ blocos gerenciados
def markers(name: str, style: str) -> tuple[str, str]:
    prefix, suffix = COMMENT_STYLES[style]
    return (
        f"{prefix}>>> KTC:{name} BEGIN (kali-theme-customizer) >>>{suffix}",
        f"{prefix}<<< KTC:{name} END <<<{suffix}",
    )


def _find_block(lines: list[str], name: str, style: str) -> tuple[int, int] | None:
    begin, end = markers(name, style)
    start = next((i for i, line in enumerate(lines) if line.strip() == begin.strip()), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == end.strip()), None)
    if stop is None:
        raise MarkerError(f"bloco KTC:{name} sem marcador de fim; corrija o arquivo manualmente")
    return start, stop


def block_get(text: str, name: str, style: str) -> str | None:
    lines = text.splitlines()
    span = _find_block(lines, name, style)
    if span is None:
        return None
    return "\n".join(lines[span[0] + 1 : span[1]])


def block_set(text: str, name: str, style: str, content: str | None) -> str:
    """Insere, substitui ou (``content=None``) remove o bloco ``name``."""
    lines = text.splitlines()
    span = _find_block(lines, name, style)
    begin, end = markers(name, style)
    new_block = [] if content is None else [begin, *content.rstrip("\n").splitlines(), end]
    if span is None:
        if content is None:
            return text
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(new_block)
    else:
        start, stop = span
        was_at_end = stop == len(lines) - 1
        lines[start : stop + 1] = new_block
        if content is None and was_at_end:
            while lines and not lines[-1].strip():
                lines.pop()
    return "\n".join(lines) + ("\n" if lines else "")


# ------------------------------------------------------------------- INI
def _section_range(lines: list[str], section: str | None) -> tuple[int, int] | None:
    """Retorna (início do corpo, fim exclusivo) da seção. ``None`` = topo do arquivo."""
    headers = [(i, m.group(1)) for i, line in enumerate(lines) if (m := SECTION_RE.match(line))]
    if section is None:
        return 0, headers[0][0] if headers else len(lines)
    for idx, (line_no, name) in enumerate(headers):
        if name == section:
            stop = headers[idx + 1][0] if idx + 1 < len(headers) else len(lines)
            return line_no + 1, stop
    return None


def _option_index(lines: list[str], start: int, stop: int, option: str) -> int | None:
    pattern = re.compile(r"^\s*" + re.escape(option) + r"\s*=")
    for i in range(start, stop):
        if pattern.match(lines[i]):
            return i
    return None


def ini_get(text: str, section: str | None, option: str) -> str | None:
    lines = text.splitlines()
    rng = _section_range(lines, section)
    if rng is None:
        return None
    idx = _option_index(lines, rng[0], rng[1], option)
    if idx is None:
        return None
    return lines[idx].split("=", 1)[1].strip()


def ini_set(text: str, section: str | None, option: str, value: str | None) -> str:
    """Define (ou remove, com ``value=None``) uma única chave INI."""
    if value is not None and ("\n" in value or "\r" in value):
        raise ValueError("valor INI não pode conter quebra de linha")
    lines = text.splitlines()
    rng = _section_range(lines, section)
    entry = f"{option}={value}"
    if rng is None:
        if value is None:
            return text
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{section}]", entry]
    else:
        start, stop = rng
        idx = _option_index(lines, start, stop, option)
        if idx is not None:
            if value is None:
                del lines[idx]
            else:
                lines[idx] = entry
        elif value is not None:
            last = start - 1
            for i in range(start, stop):
                if lines[i].strip():
                    last = i
            lines.insert(last + 1, entry)
        else:
            return text
    return "\n".join(lines) + ("\n" if lines else "")
