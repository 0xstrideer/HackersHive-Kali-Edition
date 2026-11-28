"""Acesso tipado ao xfconf (configurações do XFCE) via ``xfconf-query``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .runner import Runner

VALID_TYPES = ("string", "int", "uint", "int64", "uint64", "double", "bool")


class XfconfError(RuntimeError):
    pass


def format_value(xtype: str, value: Any) -> str:
    if xtype == "bool":
        if isinstance(value, str):
            return "true" if value.strip().lower() in ("true", "1", "yes") else "false"
        return "true" if value else "false"
    if xtype == "double":
        return repr(float(value))
    if xtype in ("int", "uint", "int64", "uint64"):
        number = int(float(value))
        if xtype.startswith("u") and number < 0:
            raise ValueError(f"valor negativo para {xtype}: {value}")
        return str(number)
    return str(value)


def values_equal(xtype: str, left: str, right: str) -> bool:
    try:
        if xtype == "double":
            return abs(float(left) - float(right)) < 1e-3
        if xtype == "bool":
            return format_value("bool", left) == format_value("bool", right)
        if xtype in ("int", "uint", "int64", "uint64"):
            return int(float(left)) == int(float(right))
    except ValueError:
        return False
    return left == right


@dataclass(frozen=True)
class XfValue:
    """Valor de propriedade com tipo explícito (escalar ou array)."""

    xtype: str
    values: tuple[str, ...]
    array: bool = False

    def __post_init__(self) -> None:
        if self.xtype not in VALID_TYPES:
            raise ValueError(f"tipo xfconf inválido: {self.xtype}")
        if not self.array and len(self.values) != 1:
            raise ValueError("valor escalar precisa de exatamente um item")

    @classmethod
    def of(cls, xtype: str, value: Any) -> "XfValue":
        return cls(xtype, (format_value(xtype, value),))

    @classmethod
    def array_of(cls, xtype: str, values: Iterable[Any]) -> "XfValue":
        return cls(xtype, tuple(format_value(xtype, v) for v in values), True)

    def same_as(self, raw: list[str] | None) -> bool:
        if raw is None or len(raw) != len(self.values):
            return False
        return all(values_equal(self.xtype, a, b) for a, b in zip(self.values, raw))

    def display(self) -> str:
        return display_raw(list(self.values), self.array)


def display_raw(raw: list[str] | None, array: bool | None = None) -> str:
    if raw is None:
        return "(não definido)"
    if array or len(raw) != 1:
        return "[" + ", ".join(raw) + "]"
    return raw[0]


class XfconfClient:
    """Cliente de linha de comando para ``xfconf-query``."""

    BIN = "xfconf-query"

    def __init__(self, runner: Runner) -> None:
        self.runner = runner
        self._available: bool | None = None

    def available(self) -> bool:
        if self._available is None:
            self._available = bool(self.runner.which(self.BIN)) and self.runner.run([self.BIN, "-l"]).ok
        return self._available

    def channels(self) -> list[str]:
        result = self.runner.run([self.BIN, "-l"])
        if not result.ok:
            return []
        return [line.strip() for line in result.stdout.splitlines()[1:] if line.strip()]

    def list_properties(self, channel: str) -> list[str]:
        result = self.runner.run([self.BIN, "-c", channel, "-l"])
        if not result.ok:
            return []
        return [line.strip() for line in result.stdout.splitlines() if line.strip().startswith("/")]

    def get(self, channel: str, prop: str) -> list[str] | None:
        """Retorna os valores (strings) ou ``None`` se a propriedade não existe."""
        result = self.runner.run([self.BIN, "-c", channel, "-p", prop])
        if not result.ok:
            return None
        return parse_get_output(result.stdout)

    def set(self, channel: str, prop: str, value: XfValue) -> None:
        argv = [self.BIN, "-c", channel, "-p", prop, "-n"]
        if value.array:
            argv.append("-a")
        for item in value.values:
            argv += ["-t", value.xtype, "-s", item]
        result = self.runner.run(argv)
        if not result.ok:
            raise XfconfError(f"falha ao definir {channel}:{prop}: {result.stderr.strip() or result.returncode}")

    def reset(self, channel: str, prop: str) -> None:
        if self.get(channel, prop) is None:
            return
        result = self.runner.run([self.BIN, "-c", channel, "-p", prop, "-r"])
        if not result.ok:
            raise XfconfError(f"falha ao remover {channel}:{prop}: {result.stderr.strip()}")


def parse_get_output(stdout: str) -> list[str]:
    lines = stdout.splitlines()
    if lines and lines[0].startswith("Value is an array"):
        return [line for line in lines[1:] if line.strip() != ""]
    return [stdout[:-1] if stdout.endswith("\n") else stdout]
