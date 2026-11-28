"""[01] Templates prontos: listar, ver detalhes, verificar e aplicar."""

from __future__ import annotations

from core import system
from core.app import App
from core.system import SystemInfo
from core.theme_manager import Template, TemplateCheck, TemplateError

from . import flows, ui


def templates_table(app: App, templates: list[Template], info: SystemInfo | None) -> None:
    rows = []
    for index, tpl in enumerate(templates, 1):
        compatible = "[muted]?[/]" if info is None else (
            "[ok]sim[/]" if info.desktop_id in tpl.desktops else "[warn]não[/]")
        rows.append((f"{index:02d}", tpl.name, tpl.version, tpl.source, compatible, tpl.description[:70]))
    ui.console.print(ui.table("Templates disponíveis", ["#", "Nome", "Versão", "Origem", "Compatível", "Descrição"],
                              rows))
    for problem in getattr(app.themes, "load_errors", []):
        ui.warn(problem)


def run(app: App) -> None:
    info = system.detect(app.env)
    while True:
        templates = app.themes.templates()
        if not templates:
            ui.warn("Nenhum template encontrado.")
            ui.pause()
            return
        templates_table(app, templates, info)
        key = ui.menu("Templates prontos", [(f"{i:02d}", t.name) for i, t in enumerate(templates, 1)])
        if key == "00":
            return
        detail(app, templates[int(key) - 1], info)


def show_template(tpl: Template) -> None:
    ui.kv(tpl.name, [
        ("ID", tpl.id), ("Versão", tpl.version), ("Autor", tpl.author), ("Origem", tpl.source),
        ("Ambiente", ", ".join(tpl.desktops)), ("Descrição", tpl.description), ("Pasta", tpl.path),
        ("Pré-visualização", tpl.preview or "—"),
    ])
    rows = [(label, ", ".join(keys)) for label, keys in tpl.components()]
    ui.console.print(ui.table("Componentes que serão modificados", ["Componente", "Itens"], rows))
    if tpl.setup:
        rows = [(s["id"], s["description"], "sim" if s.get("sudo") else "não",
                 "opcional" if s.get("optional") else "se necessário") for s in tpl.setup]
        ui.console.print(ui.table("Instalações externas", ["ID", "Descrição", "sudo", "Quando"], rows))


def show_check(report: TemplateCheck) -> None:
    ui.header("Verificação de dependências e recursos")
    for kind, name in report.resolved.items():
        ui.ok(f"{kind}: {name}")
    for kind, candidates in report.unresolved.items():
        ui.warn(f"{kind}: nenhum instalado entre {', '.join(candidates)}")
    for step in report.pending_setup:
        ui.info(f"Pode ser instalado pela etapa '{step['id']}': {step['description']}")
    if report.missing_packages:
        ui.warn(f"Pacotes recomendados ausentes: {', '.join(report.missing_packages)}")
    for item in report.needs_sudo:
        ui.warn(f"Requer sudo: {item}")
    for warning in report.warnings:
        ui.warn(warning)
    for problem in report.errors:
        ui.error(problem)
    if report.ok:
        ui.ok("Template válido e pronto para aplicar.")


def detail(app: App, tpl: Template, info: SystemInfo) -> None:
    while True:
        show_template(tpl)
        key = ui.menu(tpl.name, [
            ("01", "Aplicar template"),
            ("02", "Simular aplicação (dry-run, sem alterar nada)"),
            ("03", "Verificar dependências e recursos"),
            ("04", "Abrir imagem de pré-visualização"),
        ])
        try:
            if key == "00":
                return
            if key == "01":
                apply_template(app, tpl, info)
            elif key == "02":
                apply_template(app, tpl, info, simulate=True)
            elif key == "03":
                show_check(app.themes.check(tpl, info))
            elif key == "04":
                open_preview(app, tpl)
        except ui.Back:
            ui.info("Cancelado.")
        except (TemplateError, ValueError, OSError) as exc:
            ui.error(str(exc))
        ui.pause()


def open_preview(app: App, tpl: Template) -> None:
    if not tpl.preview:
        ui.warn("Este template não possui imagem de pré-visualização.")
        return
    if app.env.runner.which("xdg-open") and app.env.runner.spawn(["xdg-open", str(tpl.preview)]):
        ui.ok(f"Abrindo {tpl.preview.name}...")
    else:
        ui.info(f"Abra manualmente: {tpl.preview}")


def _offer_packages(app: App, packages: list[str], reason: str) -> None:
    missing = system.missing_packages(app.env, packages)
    if not missing:
        return
    ui.warn(f"Pacotes ausentes ({reason}): {', '.join(missing)}")
    if ui.confirm("Instalar agora com 'sudo apt-get install'? (instalar pacotes do sistema exige sudo)"):
        if system.install_packages(app.env, missing):
            ui.ok("Pacotes instalados.")
        else:
            ui.error("A instalação falhou; continue sem eles ou instale manualmente.")


def _run_setup_steps(app: App, steps: list[dict], optional: bool) -> bool:
    ran = False
    for step in steps:
        ui.console.print()
        ui.info(f"Etapa '{step['id']}': {step['description']}")
        ui.console.print(f"   Repositório: [accent]{step['repo']}[/]\n   Comando: {' '.join(step['run'])}")
        if step.get("sudo"):
            ui.warn("Esta etapa altera arquivos do sistema e exige sudo. Ela NÃO é desfeita pelo menu Restaurar.")
            if step.get("revert_hint"):
                ui.info(step["revert_hint"])
        question = "Executar esta etapa opcional?" if optional else \
            "Baixar e executar este instalador de terceiros?"
        if not ui.confirm(question, default=not optional and not step.get("sudo")):
            continue
        _offer_packages(app, step.get("packages", []), f"necessários para '{step['id']}'")
        try:
            if app.themes.run_setup(step, log=ui.info):
                ui.ok(f"Etapa '{step['id']}' concluída.")
                ran = True
            else:
                ui.error(f"Etapa '{step['id']}' falhou.")
        except TemplateError as exc:
            ui.error(str(exc))
    return ran


def apply_template(app: App, tpl: Template, info: SystemInfo, simulate: bool = False) -> None:
    report = app.themes.check(tpl, info)
    show_check(report)
    if not report.ok:
        ui.error("O template não pode ser aplicado até que os erros acima sejam corrigidos.")
        return
    if not report.compatible and not ui.confirm("Ambiente diferente do esperado. Continuar mesmo assim?"):
        return

    if not simulate and not app.dry_run:
        if report.missing_packages:
            _offer_packages(app, report.missing_packages, "recomendados pelo template")
        ran = _run_setup_steps(app, report.pending_setup, optional=False)
        ran = _run_setup_steps(app, report.optional_setup, optional=True) or ran
        if ran or report.missing_packages:
            report = app.themes.check(tpl, info)

    allow_sudo = False
    if report.needs_sudo and not simulate and not app.dry_run:
        allow_sudo = ui.confirm(f"Permitir uso de sudo para: {'; '.join(report.needs_sudo)}?", default=False)

    plan = app.themes.build_plan(tpl, report, allow_sudo=allow_sudo)
    if simulate:
        ui.header(f"Simulação: {tpl.name}")
        flows.show_preview(app, plan)
        ui.info("Simulação concluída: nada foi alterado.")
        return
    ui.header(f"Aplicar: {tpl.name}")
    flows.run_plan(app, plan, record_template=True)
