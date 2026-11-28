"""Funções utilitárias puras: cores, caminhos seguros, JSON e escrita atômica."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
FONT_RE = re.compile(r"^[A-Za-z0-9 _.,+-]{1,64} \d{1,2}(\.\d)?$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


class UnsafePathError(ValueError):
    """Caminho fora das áreas que o programa pode modificar."""


# --------------------------------------------------------------------- cores
def normalize_hex(value: Any) -> str:
    """Converte ``ffd000``/``#FFD000``/``#fd0`` em ``#FFD000``."""
    if not isinstance(value, str):
        raise ValueError(f"Cor HEX inválida: {value!r}")
    match = HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"Cor HEX inválida: {value!r} (use o formato #RRGGBB, ex.: #FFD000)")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return "#" + digits.upper()


def is_hex(value: Any) -> bool:
    try:
        normalize_hex(value)
        return True
    except ValueError:
        return False


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    digits = normalize_hex(value)[1:]
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def rgb_to_hex(r: float, g: float, b: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(round(c)))) for c in (r, g, b)))


def hex_to_rgba(value: str, alpha: float = 1.0) -> list[float]:
    r, g, b = hex_to_rgb(value)
    return [round(r / 255, 6), round(g / 255, 6), round(b / 255, 6), round(float(alpha), 6)]


def rgba_to_hex(values: Iterable[Any]) -> tuple[str, float]:
    """Converte uma lista RGBA (0..1) em ``(#RRGGBB, alpha)``."""
    vals = [float(v) for v in values]
    if len(vals) < 3:
        raise ValueError("RGBA precisa de ao menos 3 componentes")
    alpha = vals[3] if len(vals) > 3 else 1.0
    return rgb_to_hex(vals[0] * 255, vals[1] * 255, vals[2] * 255), alpha


# ------------------------------------------------------------------- textos
def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:64] or "template"


def is_font(value: Any) -> bool:
    return isinstance(value, str) and bool(FONT_RE.match(value.strip()))


def split_font(value: str) -> tuple[str, float]:
    """``"Fira Code 11"`` -> ``("Fira Code", 11.0)``."""
    family, _, size = value.strip().rpartition(" ")
    return family, float(size)


def version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", value or "")
    return tuple(int(p) for p in parts[:3]) or (0,)


# ------------------------------------------------------------------ caminhos
def ensure_within(path: os.PathLike | str, *bases: os.PathLike | str) -> Path:
    """Garante que ``path`` está dentro de uma das ``bases``.

    O caminho é resolvido (``..`` e links simbólicos), evitando que entradas do
    usuário ou de templates escapem das pastas permitidas.
    """
    resolved = Path(path).expanduser().resolve()
    for base in bases:
        base_resolved = Path(base).expanduser().resolve()
        if resolved == base_resolved or resolved.is_relative_to(base_resolved):
            return resolved
    raise UnsafePathError(f"Caminho fora da área permitida: {path}")


def safe_relative(base: Path, relative: str) -> Path:
    """Resolve ``relative`` dentro de ``base`` recusando absolutos e ``..``."""
    if not isinstance(relative, str) or not relative.strip():
        raise UnsafePathError("Caminho vazio")
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts or relative.startswith("~"):
        raise UnsafePathError(f"Caminho relativo inválido: {relative}")
    return ensure_within(base / rel, base)


# ------------------------------------------------------------------ arquivos
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, data: bytes | str) -> None:
    """Escreve um arquivo de forma atômica, preservando permissões.

    Se ``path`` for um link simbólico, o destino do link é atualizado (o link
    é mantido, importante para quem versiona dotfiles).
    """
    path = Path(path)
    if path.is_symlink():
        path = path.resolve()
    if isinstance(data, str):
        data = data.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o7777 if path.exists() else None
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".ktc", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_text(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8", errors="surrogateescape")


def write_text(path: Path, text: str) -> None:
    atomic_write(path, text.encode("utf-8", errors="surrogateescape"))


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default


def write_json(path: Path, data: Any) -> None:
    atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
