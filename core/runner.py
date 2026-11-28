"""Execução de comandos externos.

Toda chamada a programas do sistema passa por ``Runner``. Isso centraliza o
tratamento de erros, o uso de ``sudo`` (somente quando pedido explicitamente)
e permite substituir a execução real por uma versão falsa nos testes.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import NamedTuple, Sequence


class CommandResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def is_root() -> bool:
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


class Runner:
    def which(self, command: str) -> str | None:
        return shutil.which(command)

    def run(
        self,
        argv: Sequence[str],
        *,
        sudo: bool = False,
        interactive: bool = False,
        cwd: str | None = None,
        timeout: float | None = 120,
    ) -> CommandResult:
        """Executa ``argv`` sem shell (sem risco de injeção via strings).

        ``interactive=True`` herda o terminal (necessário para a senha do sudo
        e para scripts de instalação que exibem progresso).
        """
        args = [str(a) for a in argv]
        if sudo and not is_root():
            args = ["sudo", *args]
        try:
            if interactive:
                proc = subprocess.run(args, cwd=cwd, timeout=None, check=False)
                return CommandResult(proc.returncode, "", "")
            proc = subprocess.run(
                args,
                cwd=cwd,
                timeout=timeout,
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
            )
            return CommandResult(proc.returncode, proc.stdout, proc.stderr)
        except FileNotFoundError:
            return CommandResult(127, "", f"comando não encontrado: {args[0]}")
        except subprocess.TimeoutExpired:
            return CommandResult(124, "", f"tempo esgotado: {' '.join(args)}")
        except OSError as exc:
            return CommandResult(126, "", str(exc))

    def spawn(self, argv: Sequence[str]) -> bool:
        """Inicia um processo desacoplado (ex.: reiniciar o painel)."""
        try:
            subprocess.Popen(  # noqa: S603 - argv controlado pelo programa
                [str(a) for a in argv],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            return False
