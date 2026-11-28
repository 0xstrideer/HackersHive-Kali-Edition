"""[03] Restaurar configurações: originais, último backup, backup específico,
listar backups e histórico de alterações.
"""

from __future__ import annotations

from pathlib import Path

from core.app import App
from core.backup_manager import Backup, BackupError

from . import flows, ui


def run(app: App) -> None:
    while True:
        key = ui.menu("Restaurar configurações", [
            ("01", "Restaurar configurações originais (antes da 1ª personalização)"),
            ("02", "Restaurar último backup (desfazer a última operação)"),
            ("03", "Escolher backup específico"),
            ("04", "Visualizar backups disponíveis"),
            ("05", "Histórico de alterações"),
            ("06", "Excluir um backup"),
        ])
        try:
            if key == "00":
                return
            if key == "01":
                restore(app, app.restore.source("original"))
            elif key == "02":
                restore(app, app.restore.source("last"))
            elif key == "03":
                restore(app, choose_backup(app))
            elif key == "04":
                list_backups(app, details=True)
            elif key == "05":
                history(app)
            elif key == "06":
                delete_backup(app)
        except ui.Back:
            ui.info("Cancelado.")
        except BackupError as exc:
            ui.warn(str(exc))
        ui.pause()


def list_backups(app: App, details: bool = False) -> list[Backup]:
    backups = app.backups.list()
    original = app.backups.originals()
    if original:
        ui.info(f"Configurações originais registradas: {len(original.records)} itens "
                f"(desde {original.data.get('created', '?')})")
    if not backups:
        ui.warn("Nenhum backup encontrado.")
        return backups
    rows = [(b.id, b.created.replace("T", " "), b.operation, b.template or "—", _status(b.status),
             ", ".join(b.components)) for b in backups]
    ui.console.print(ui.table("Backups disponíveis (mais recentes primeiro)",
                              ["ID", "Data", "Operação", "Template", "Status", "Componentes"], rows))
    if details and ui.confirm("Ver os itens de um backup?", default=False):
        show_backup(app, choose_backup(app, backups))
    return backups


def _status(status: str) -> str:
    return {"ok": "[ok]ok[/]", "partial": "[warn]parcial[/]", "failed": "[err]falhou (revertido)[/]",
            "pending": "[warn]incompleto[/]"}.get(status, status)


def choose_backup(app: App, backups: list[Backup] | None = None) -> Backup:
    backups = backups if backups is not None else app.backups.list()
    if not backups:
        raise BackupError("nenhum backup disponível")
    return ui.select("Escolha o backup:", [(b, f"{b.id}  {b.created.replace('T', ' ')}  {b.operation}")
                                           for b in backups])


def show_backup(app: App, backup: Backup) -> None:
    rows = [(rec.get("component", "?"), rec.get("label", rec["key"]), _target(rec), value)
            for rec, value in app.restore.preview(backup)]
    ui.console.print(ui.table(f"{backup.id} — estado que será restaurado",
                              ["Componente", "Item", "Alvo", "Valor registrado"], rows))


def _target(rec: dict) -> str:
    if rec["kind"] == "xfconf":
        return f"{rec['channel']}:{rec['property']}"
    if rec["kind"] == "display_name":
        return f"usuário {rec['user']}"
    return rec.get("path", "").replace(str(Path.home()), "~")


def restore(app: App, backup: Backup) -> None:
    title = "Configurações originais" if backup.id == "originals" else f"Backup {backup.id}"
    ui.header(f"Restaurar: {title}")
    if backup.id != "originals":
        ui.info(f"Estado registrado antes de: {backup.operation} ({backup.created.replace('T', ' ')})")
    show_backup(app, backup)
    if app.dry_run:
        ui.info("Modo simulação: nada será restaurado.")
        return
    if any(rec.get("sudo") for rec in backup.records):
        ui.warn("Restaurar o nome exibido do usuário exige sudo.")
    ui.info("Um backup de segurança do estado atual será criado antes (a restauração pode ser desfeita).")
    if not ui.confirm(f"Restaurar {len(backup.records)} itens?", default=False):
        ui.info("Restauração cancelada.")
        return
    report = app.restore.restore(backup)
    flows.show_restore_report(report)
    if backup.id == "originals" and report.ok:
        sections = {"Aparência": "appearance", "Ícones": "icons", "Cursor": "cursor", "Janelas": "windows",
                    "Fontes": "fonts", "Painel": "panel", "Menu": "menu", "Terminal": "terminal",
                    "Prompt": "prompt", "Papel de parede": "wallpaper"}
        app.config.forget_sections([sections[c] for c in backup.components if c in sections])


def history(app: App) -> None:
    entries = app.backups.history(limit=40)
    if not entries:
        ui.warn("Nenhuma alteração registrada ainda.")
        return
    labels = {"backup": "Backup", "apply": "Aplicação", "apply_failed": "Falha (revertida)", "restore": "Restauração",
              "delete_backup": "Backup excluído", "import_template": "Template importado",
              "remove_template": "Template removido", "export_template": "Template exportado"}
    rows = []
    for entry in entries:
        details = entry.get("operation") or entry.get("template") or entry.get("source") or ""
        if entry.get("event") == "restore":
            details = f"de {entry.get('source')} ({entry.get('restored')} ok, {entry.get('failed')} falhas)"
        rows.append((entry.get("time", "").replace("T", " "), labels.get(entry.get("event"), entry.get("event")),
                     details, entry.get("backup") or entry.get("safety_backup") or ""))
    ui.console.print(ui.table("Histórico (mais recentes primeiro)", ["Data", "Evento", "Detalhes", "Backup"], rows))


def delete_backup(app: App) -> None:
    backup = choose_backup(app)
    ui.warn(f"O backup {backup.id} ({backup.operation}) será apagado permanentemente.")
    if ui.confirm("Confirmar exclusão?", default=False):
        app.backups.delete(backup.id)
        ui.ok("Backup excluído.")
