"""Fluxos compartilhados: pré-visualizar, confirmar e aplicar um plano;
exibir relatórios de backup e de restauração.
"""

from __future__ import annotations

from core.app import App
from core.engine import ApplyReport, Plan
from core.restore_manager import RestoreReport

from . import ui


def show_preview(app: App, plan: Plan) -> None:
    rows = []
    for action, current, new in app.engine.preview(plan):
        if not action.tracked:
            continue
        marker = "[muted]=[/]" if current == new else "[accent]→[/]"
        rows.append((action.component, action.label, _short(current), marker, _short(new)))
    ui.console.print(ui.table("Alterações planejadas", ["Componente", "Item", "Atual", "", "Novo"], rows))
    for warning in plan.warnings:
        ui.warn(warning)


def _short(value: str, limit: int = 48) -> str:
    value = str(value)
    return value if len(value) <= limit else "…" + value[-(limit - 1):]


def run_plan(app: App, plan: Plan, ask: bool = True, record_template: bool = False) -> ApplyReport | None:
    """Mostra o plano, pede confirmação, aplica com backup e exibe o resultado."""
    if not plan.deduped():
        ui.warn("Nada a alterar.")
        for warning in plan.warnings:
            ui.warn(warning)
        return None
    show_preview(app, plan)
    if app.dry_run:
        ui.info("Modo simulação: nenhuma alteração foi feita.")
        return None
    if plan.needs_sudo:
        ui.warn("Algumas alterações exigem privilégios de administrador (sudo); a senha poderá ser solicitada.")
    if ask and not ui.confirm("Aplicar estas alterações? (um backup será criado antes)", default=True):
        ui.info("Operação cancelada.")
        return None

    if plan.needs_sudo:  # sudo precisa do terminal livre (sem spinner) para pedir a senha
        report = app.engine.apply(plan)
    else:
        with ui.console.status("[accent]Criando backup e aplicando alterações...[/]", spinner="dots"):
            report = app.engine.apply(plan)
    show_apply_report(report)
    if report.backup and not report.error:
        app.config.record_applied(plan.template if record_template else None, plan.settings)
        _post_notes(app, plan)
    return report


def show_apply_report(report: ApplyReport) -> None:
    ui.header("Backup Manager")
    if report.backup:
        ui.ok("Backup criado com sucesso!")
        ui.console.print(f"\n  ID: [accent]{report.backup.id}[/]\n")
        ui.console.print("  Configurações salvas:")
        for component in report.backup.components:
            ui.console.print(f"   [ok]\\[OK][/] {component}")
    if report.error:
        ui.error(f"Falha ao aplicar: {report.error}")
        if report.rolled_back and not report.rollback_errors:
            ui.ok("Alterações desfeitas automaticamente (rollback concluído).")
        for problem in report.rollback_errors:
            ui.error(f"Rollback: {problem}")
        return
    failed = [r for r in report.results if not r.ok]
    ui.console.print()
    if failed:
        ui.warn(f"{len(report.results) - len(failed)}/{len(report.results)} alterações verificadas. Divergências:")
        for result in failed:
            ui.console.print(f"   [warn]\\[!][/] {result.action.component}: {result.action.label} — {result.message}")
    else:
        ui.ok(f"Todas as {len(report.results)} alterações foram aplicadas e verificadas.")


def _post_notes(app: App, plan: Plan) -> None:
    components = plan.components()
    if "Terminal" in components and app.terminal.qterminal_running():
        ui.warn("O QTerminal regrava suas preferências ao ser fechado. Feche TODAS as janelas do QTerminal "
                "e, se o esquema de cores não aparecer, aplique o terminal novamente a partir de outro terminal.")
    if "Prompt" in components:
        ui.info("Abra um novo terminal (ou execute 'exec zsh') para ver o novo prompt.")
    if "Menu" in components:
        ui.info("Se o ícone/nome do menu não atualizar, faça logout e login.")


def show_restore_report(report: RestoreReport) -> None:
    ui.header("Restauração")
    if report.dry_run:
        ui.info("Modo simulação: nada foi restaurado.")
        return
    if report.safety_backup:
        ui.info(f"Backup de segurança do estado anterior: [accent]{report.safety_backup.id}[/]")
    for item in report.items:
        label = f"{item.record.get('component', '?')}: {item.record.get('label', item.record['key'])}"
        if item.ok:
            ui.console.print(f"   [ok]\\[OK][/] {label}")
        else:
            ui.console.print(f"   [err]\\[X][/] {label} — {item.message}")
    if report.ok:
        ui.ok(f"{len(report.items)} itens restaurados.")
    else:
        ui.warn("Alguns itens não puderam ser restaurados (veja acima).")
