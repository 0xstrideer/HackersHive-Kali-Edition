"""Motor de templates: descoberta, verificação, instalação de dependências e
conversão das configurações do manifesto em um ``Plan`` de ações.

Um template é uma pasta com ``manifest.json`` (ver ``core/manifest.py``).
Novos templates são reconhecidos automaticamente, sem alterar este código.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from . import paths
from .engine import Plan
from .manifest import SECTION_LABELS, THEME_FIELDS, validate, validate_setup_step
from .prompt_manager import PromptConfig
from .system import SystemInfo, missing_packages
from .terminal_manager import DEFAULT_PALETTE, TerminalScheme
from .utils import read_json, safe_relative

if TYPE_CHECKING:
    from .app import App


class TemplateError(RuntimeError):
    pass


@dataclass
class Template:
    path: Path
    manifest: dict
    builtin: bool

    @classmethod
    def load(cls, path: Path, builtin: bool) -> "Template":
        manifest_file = Path(path) / "manifest.json"
        try:
            data = read_json(manifest_file)
        except ValueError as exc:
            raise TemplateError(f"{manifest_file}: JSON inválido ({exc})") from exc
        if not isinstance(data, dict):
            raise TemplateError(f"{manifest_file}: manifesto ausente ou inválido")
        return cls(Path(path), data, builtin)

    @property
    def id(self) -> str:
        return str(self.manifest.get("id") or self.path.name)

    @property
    def name(self) -> str:
        return str(self.manifest.get("name", self.id))

    @property
    def version(self) -> str:
        return str(self.manifest.get("version", "0.0.0"))

    @property
    def description(self) -> str:
        return str(self.manifest.get("description", ""))

    @property
    def author(self) -> str:
        return str(self.manifest.get("author", "—"))

    @property
    def desktops(self) -> list[str]:
        return list(self.manifest.get("desktop", []))

    @property
    def settings(self) -> dict:
        settings = self.manifest.get("settings", {})
        return settings if isinstance(settings, dict) else {}

    @property
    def setup(self) -> list[dict]:
        return list(self.manifest.get("setup", []))

    @property
    def requires(self) -> dict:
        return self.manifest.get("requires", {}) or {}

    @property
    def source(self) -> str:
        return "embutido" if self.builtin else "usuário"

    def file(self, relative: str) -> Path:
        return safe_relative(self.path, relative)

    @property
    def preview(self) -> Path | None:
        rel = self.manifest.get("preview") or self.settings.get("wallpaper", {}).get("image")
        try:
            return self.file(rel) if rel else None
        except ValueError:
            return None

    def components(self) -> list[tuple[str, list[str]]]:
        return [(SECTION_LABELS.get(section, section), list(values))
                for section, values in self.settings.items() if isinstance(values, dict)]


@dataclass
class TemplateCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolved: dict[str, str] = field(default_factory=dict)
    unresolved: dict[str, list[str]] = field(default_factory=dict)
    pending_setup: list[dict] = field(default_factory=list)
    optional_setup: list[dict] = field(default_factory=list)
    missing_commands: list[str] = field(default_factory=list)
    missing_packages: list[str] = field(default_factory=list)
    needs_sudo: list[str] = field(default_factory=list)
    compatible: bool = True

    @property
    def ok(self) -> bool:
        return not self.errors


class ThemeManager:
    def __init__(self, app: "App") -> None:
        self.app = app
        self.env = app.env

    # ------------------------------------------------------------ descoberta
    @property
    def user_dir(self) -> Path:
        return paths.user_templates_dir(self.env.data_dir)

    def templates(self) -> list[Template]:
        found: dict[str, Template] = {}
        self.load_errors: list[str] = []
        for root, builtin in ((paths.BUILTIN_TEMPLATES_DIR, True), (self.user_dir, False)):
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if not (folder / "manifest.json").is_file():
                    continue
                try:
                    template = Template.load(folder, builtin)
                except TemplateError as exc:
                    self.load_errors.append(str(exc))
                    continue
                found[template.id] = template  # templates do usuário substituem embutidos de mesmo id
        return sorted(found.values(), key=lambda t: (not t.builtin, t.name.lower()))

    def get(self, template_id: str) -> Template:
        for template in self.templates():
            if template.id == template_id:
                return template
        raise TemplateError(f"template não encontrado: {template_id}")

    # ------------------------------------------------------------ verificação
    def check(self, template: Template, info: SystemInfo | None = None) -> TemplateCheck:
        report = TemplateCheck()
        report.errors, report.warnings = validate(template.manifest, template.path)
        if report.errors:
            return report

        if info is not None:
            if info.desktop_id not in template.desktops:
                report.compatible = False
                report.warnings.append(f"template feito para {', '.join(template.desktops)}; ambiente detectado: "
                                       f"{info.desktop or 'desconhecido'}")
            if not info.xfconf_ok:
                report.errors.append("xfconf indisponível: execute dentro de uma sessão gráfica XFCE")

        for command in template.requires.get("commands", []):
            if not self.env.runner.which(command):
                report.missing_commands.append(command)
        if report.missing_commands:
            report.warnings.append(f"comandos ausentes: {', '.join(report.missing_commands)}")
        missing = missing_packages(self.env, template.requires.get("packages", []))
        report.missing_packages = missing or []

        desktop = self.app.desktop
        settings = template.settings
        for (section, key), kind in THEME_FIELDS.items():
            wanted = settings.get(section, {}).get(key)
            if not wanted:
                continue
            candidates = [wanted] if isinstance(wanted, str) else list(wanted)
            chosen = desktop.resolve(kind, candidates)
            if chosen:
                report.resolved[kind] = chosen
                continue
            report.unresolved[kind] = candidates
            step = next((s for s in template.setup if s.get("provides", {}).get(kind) in candidates), None)
            if step and step not in report.pending_setup:
                report.pending_setup.append(step)
            elif not step:
                report.warnings.append(f"{SECTION_LABELS[section]}: nenhum tema instalado entre "
                                       f"{', '.join(candidates)} — item será ignorado")
        report.optional_setup = [s for s in template.setup if s.get("optional") and s not in report.pending_setup]
        if settings.get("menu", {}).get("display_name"):
            report.needs_sudo.append("Alterar o nome exibido do usuário (usermod)")
        return report

    # ------------------------------------------------------------ instalação
    def run_setup(self, step: dict, log: Callable[[str], None] = print) -> bool:
        """Clona o repositório da etapa e executa o instalador (com confirmação prévia na interface)."""
        problems = validate_setup_step(step)
        if problems:
            raise TemplateError("etapa de instalação inválida: " + "; ".join(problems))
        runner = self.env.runner
        if not runner.which("git"):
            raise TemplateError("git não está instalado (sudo apt install git)")
        workdir = Path(tempfile.mkdtemp(prefix="ktc-setup-"))
        try:
            clone = workdir / "repo"
            log(f"Clonando {step['repo']} ...")
            result = runner.run(["git", "clone", "--depth", "1", step["repo"], str(clone)], timeout=600)
            if not result.ok:
                raise TemplateError(f"falha ao clonar: {result.stderr.strip()}")
            script = safe_relative(clone, step["run"][0])
            if not script.is_file():
                raise TemplateError(f"instalador não encontrado no repositório: {step['run'][0]}")
            argv = [str(script), *step["run"][1:]]
            if script.suffix == ".sh":
                argv = ["bash", *argv]
            log(f"Executando {' '.join(step['run'])} ...")
            return runner.run(argv, cwd=str(clone), sudo=bool(step.get("sudo")), interactive=True).ok
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    # -------------------------------------------------------------- plano
    def build_plan(self, template: Template, report: TemplateCheck, allow_sudo: bool = False) -> Plan:
        plan = Plan(f"Aplicar template {template.name}", template.id)
        self.add_settings(plan, template.settings, template.file, report.resolved, template.id, allow_sudo)
        return plan

    def add_settings(self, plan: Plan, settings: dict, resolve_file: Callable[[str], Path],
                     resolved: dict[str, str], namespace: str, allow_sudo: bool = False) -> Plan:
        """Converte seções de configuração (formato do manifesto) em ações.

        ``plan.settings`` recebe as configurações efetivas, com arquivos já
        copiados para a pasta de dados (caminhos absolutos).
        """
        app = self.app
        desktop, eff = app.desktop, plan.settings

        def file_of(section: str, key: str) -> Path | None:
            value = settings.get(section, {}).get(key)
            return resolve_file(value) if value else None

        def note(section: str, **values) -> None:
            eff.setdefault(section, {}).update({k: v for k, v in values.items() if v is not None})

        if settings.get("appearance") is not None:
            if gtk := resolved.get("gtk_theme"):
                plan.add(desktop.gtk_theme(gtk))
                note("appearance", gtk_theme=gtk)
            if css_file := file_of("appearance", "extra_css"):
                plan.add(desktop.extra_css(css_file.read_text(encoding="utf-8")))
                note("appearance", extra_css=str(css_file))
        if settings.get("icons") and (icons := resolved.get("icon_theme")):
            plan.add(desktop.icon_theme(icons))
            note("icons", icon_theme=icons)
        if (s := settings.get("cursor")) is not None:
            plan.add(desktop.cursor(resolved.get("cursor_theme"), s.get("size")))
            note("cursor", theme=resolved.get("cursor_theme"), size=s.get("size"))
        if (s := settings.get("windows")) is not None:
            plan.add(desktop.windows(resolved.get("wm_theme"), s.get("button_layout"), s.get("title_alignment")))
            note("windows", theme=resolved.get("wm_theme"), button_layout=s.get("button_layout"),
                 title_alignment=s.get("title_alignment"))
        if (s := settings.get("fonts")) is not None:
            plan.add(desktop.fonts(s.get("interface"), s.get("monospace"), s.get("window_title")))
            note("fonts", **s)
        if (s := settings.get("wallpaper")) is not None and (image := file_of("wallpaper", "image")):
            actions = app.wallpaper.wallpaper(image, s.get("style", "zoomed"), namespace)
            plan.add(actions)
            note("wallpaper", image=actions[0].target["dest"], style=s.get("style", "zoomed"))
        if (s := settings.get("panel")) is not None:
            panel_id = app.config.get("panel_id") or desktop.default_panel()
            plan.add(desktop.panel(panel_id, s.get("background"), s.get("opacity"), s.get("size"), s.get("position")))
            note("panel", **s)
        if (s := settings.get("menu")) is not None:
            self._add_menu(plan, s, file_of, namespace, allow_sudo)
        if (s := settings.get("terminal")) is not None:
            terminals = app.config.get("terminals")
            if any(k in s for k in ("background", "foreground", "palette")):
                scheme = TerminalScheme(
                    name=s.get("scheme_name") or f"KTC-{namespace}",
                    background=s.get("background", "#000000"),
                    foreground=s.get("foreground", "#FFFFFF"),
                    palette=s.get("palette") or list(DEFAULT_PALETTE),
                    cursor=s.get("cursor"),
                )
                plan.add(app.terminal.scheme(scheme, terminals))
                note("terminal", scheme_name=scheme.name, background=scheme.background,
                     foreground=scheme.foreground, palette=scheme.palette, cursor=scheme.cursor)
            if s.get("font"):
                plan.add(app.terminal.font(s["font"], terminals))
                note("terminal", font=s["font"])
            if s.get("opacity") is not None:
                plan.add(app.terminal.opacity(s["opacity"], terminals))
                note("terminal", opacity=s["opacity"])
        if (s := settings.get("prompt")) is not None:
            base = app.config.state().get("settings", {}).get("prompt", {})
            cfg = PromptConfig.from_dict({**base, **s})
            plan.add(app.prompt.apply(cfg))
            note("prompt", **cfg.to_dict())
        return plan

    def _add_menu(self, plan: Plan, s: dict, file_of, namespace: str, allow_sudo: bool) -> None:
        app, desktop = self.app, self.app.desktop
        icon = s.get("icon_name")
        if icon_file := file_of("menu", "icon"):
            icon, copy = desktop.menu_icon_from_file(icon_file, namespace)
            plan.add(copy)
        if icon or "show_title" in s or "title" in s:
            try:
                plan.add(desktop.menu(icon, s.get("show_title"), s.get("title")))
                plan.settings.setdefault("menu", {}).update(
                    {k: v for k, v in (("icon", icon), ("show_title", s.get("show_title")),
                                       ("title", s.get("title"))) if v is not None})
            except LookupError as exc:
                plan.warnings.append(f"Menu: {exc}")
        if s.get("accent"):
            plan.add(desktop.accent_css(s["accent"], s.get("accent_background", "#050505")))
            plan.settings.setdefault("menu", {}).update(accent=s["accent"])
        if avatar := file_of("menu", "avatar"):
            plan.add(desktop.avatar(avatar))
            dest, copy = desktop.menu_icon_from_file(avatar, namespace)
            plan.add(copy)
            plan.settings.setdefault("menu", {}).update(avatar=str(dest))
        if s.get("display_name"):
            if allow_sudo:
                plan.add(desktop.display_name(s["display_name"]))
                plan.settings.setdefault("menu", {}).update(display_name=s["display_name"])
            else:
                plan.warnings.append("Nome exibido não alterado (requer sudo e não foi autorizado)")
