"""Detecção do sistema, do ambiente gráfico e das dependências."""

from __future__ import annotations

import importlib.util
import os
import platform
import re
from dataclasses import dataclass
from pathlib import Path

from .context import Env

PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]+$")


@dataclass
class SystemInfo:
    distro_id: str
    distro_name: str
    distro_version: str
    pretty_name: str
    desktop: str
    session_type: str
    xfce_version: str | None
    python_version: str
    xfconf_ok: bool

    @property
    def is_kali(self) -> bool:
        return self.distro_id == "kali"

    @property
    def is_xfce(self) -> bool:
        return "xfce" in self.desktop.lower()

    @property
    def desktop_id(self) -> str:
        lowered = self.desktop.lower()
        for name in ("xfce", "kde", "gnome"):
            if name in lowered:
                return name
        return lowered or "desconhecido"


@dataclass
class Dependency:
    command: str
    package: str
    purpose: str
    required: bool = False
    path: str | None = None

    @property
    def found(self) -> bool:
        return self.path is not None


DEPENDENCIES = (
    Dependency("xfconf-query", "xfconf", "Ler e alterar configurações do XFCE", required=True),
    Dependency("xfce4-panel", "xfce4-panel", "Painel e menu principal"),
    Dependency("xfdesktop", "xfdesktop4", "Papel de parede"),
    Dependency("xfwm4", "xfwm4", "Decoração das janelas"),
    Dependency("qterminal", "qterminal", "Terminal padrão do Kali"),
    Dependency("xfce4-terminal", "xfce4-terminal", "Terminal do XFCE (opcional)"),
    Dependency("zsh", "zsh", "Prompt personalizado (shell padrão do Kali)"),
    Dependency("git", "git", "Instalar temas externos exigidos por templates"),
    Dependency("xrandr", "x11-xserver-utils", "Detectar monitores para o papel de parede"),
    Dependency("xdg-open", "xdg-utils", "Abrir imagens de pré-visualização"),
)
PYTHON_MODULES = (("rich", "python3-rich"), ("questionary", "python3-questionary"))


def read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    data: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                key, _, value = line.partition("=")
                data[key.strip()] = value.strip().strip('"')
    except OSError:
        pass
    return data


def detect_desktop() -> str:
    for var in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "XDG_SESSION_DESKTOP"):
        value = os.environ.get(var)
        if value:
            return value
    return ""


def xfce_version(env: Env) -> str | None:
    for command in ("xfce4-session", "xfce4-panel", "xfconf-query"):
        if env.runner.which(command):
            result = env.runner.run([command, "--version"])
            match = re.search(r"\(Xfce (\d+\.\d+(?:\.\d+)?)\)", result.stdout) or \
                re.search(r"(\d+\.\d+\.\d+)", result.stdout)
            if match:
                return match.group(1)
    return None


def detect(env: Env) -> SystemInfo:
    release = read_os_release()
    return SystemInfo(
        distro_id=release.get("ID", platform.system().lower()),
        distro_name=release.get("NAME", platform.system()),
        distro_version=release.get("VERSION", release.get("VERSION_ID", platform.release())),
        pretty_name=release.get("PRETTY_NAME", platform.platform()),
        desktop=detect_desktop(),
        session_type=os.environ.get("XDG_SESSION_TYPE", "desconhecido"),
        xfce_version=xfce_version(env),
        python_version=platform.python_version(),
        xfconf_ok=env.xfconf.available(),
    )


def check_dependencies(env: Env) -> list[Dependency]:
    return [Dependency(d.command, d.package, d.purpose, d.required, env.runner.which(d.command))
            for d in DEPENDENCIES]


def python_modules() -> list[tuple[str, str, bool]]:
    return [(name, pkg, importlib.util.find_spec(name) is not None) for name, pkg in PYTHON_MODULES]


def package_version(env: Env, package: str) -> str | None:
    if not PACKAGE_RE.match(package) or not env.runner.which("dpkg-query"):
        return None
    result = env.runner.run(["dpkg-query", "-W", "-f=${Status}|${Version}", package])
    if not result.ok or "|" not in result.stdout:
        return None
    status, _, version = result.stdout.partition("|")
    return version.strip() if "install ok installed" in status else None


def missing_packages(env: Env, packages: list[str]) -> list[str] | None:
    """Pacotes ausentes. ``None`` quando não é possível verificar (sem dpkg)."""
    if not env.runner.which("dpkg-query"):
        return None
    return [p for p in packages if package_version(env, p) is None]


def install_packages(env: Env, packages: list[str]) -> bool:
    """Instalação assistida via apt (pede sudo; o usuário confirma antes na interface)."""
    invalid = [p for p in packages if not PACKAGE_RE.match(p)]
    if invalid:
        raise ValueError(f"nome de pacote inválido: {', '.join(invalid)}")
    if not packages:
        return True
    return env.runner.run(["apt-get", "install", "-y", *packages], sudo=True, interactive=True).ok


def is_process_running(env: Env, name: str) -> bool:
    if not env.runner.which("pgrep"):
        return False
    return env.runner.run(["pgrep", "-x", "-u", env.user, name]).ok
