"""Restauração de configurações originais ou de um backup específico.

Antes de restaurar, um backup de segurança dos mesmos alvos é criado, de modo
que a própria restauração também pode ser desfeita.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .actions import describe_record, restore_record
from .backup_manager import Backup, BackupError, BackupManager
from .context import Env
from .engine import reload_session, stop_panel


@dataclass
class RestoreItem:
    record: dict
    ok: bool
    message: str = ""


@dataclass
class RestoreReport:
    source: Backup
    safety_backup: Backup | None = None
    items: list[RestoreItem] = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return all(i.ok for i in self.items)


class RestoreManager:
    def __init__(self, env: Env, backups: BackupManager) -> None:
        self.env = env
        self.backups = backups

    def source(self, which: str) -> Backup:
        """``which``: ``original``, ``last`` ou um ID de backup."""
        if which == "original":
            backup = self.backups.originals()
            if backup is None:
                raise BackupError("nenhuma configuração original registrada (nenhuma personalização foi feita)")
            return backup
        if which == "last":
            backup = self.backups.latest()
            if backup is None:
                raise BackupError("nenhum backup disponível")
            return backup
        return self.backups.get(which)

    def preview(self, source: Backup) -> list[tuple[dict, str]]:
        return [(rec, describe_record(rec)) for rec in source.records]

    def restore(self, source: Backup) -> RestoreReport:
        records = source.records
        if self.env.dry_run:
            return RestoreReport(source, items=[RestoreItem(r, True, "simulado") for r in records], dry_run=True)

        label = "configurações originais" if source.id == "originals" else source.id
        safety = self.backups.create_from_records(f"Antes de restaurar {label}", records, self.env)
        reloads = {r for rec in records for r in rec.get("reload", [])}
        panel_stopped = stop_panel(self.env) if any(rec.get("panel_stop") for rec in records) else False
        items = []
        for record in records:
            try:
                restore_record(record, self.env, source.store)
                items.append(RestoreItem(record, True))
            except Exception as exc:  # noqa: BLE001 - continua restaurando os demais alvos
                items.append(RestoreItem(record, False, str(exc)))
        reload_session(self.env, reloads, panel_stopped)
        report = RestoreReport(source, safety, items)
        self.backups.finalize(safety, "ok", {"restored_from": source.id})
        self.backups.log({"event": "restore", "source": source.id, "safety_backup": safety.id,
                          "restored": sum(i.ok for i in items), "failed": sum(not i.ok for i in items)})
        return report
