"""Motor de aplicação: backup -> aplicação -> verificação, com rollback em falha."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Iterable

from .actions import Action, ProgressFn, restore_record
from .backup_manager import Backup, BackupManager
from .context import Env


@dataclass
class Plan:
    """Conjunto ordenado de ações de uma operação."""

    operation: str
    template: str | None = None
    actions: list[Action] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    settings: dict = field(default_factory=dict)  # configurações efetivas (para o estado/exportação)

    def add(self, *actions: Action | Iterable[Action]) -> "Plan":
        for item in actions:
            if isinstance(item, Action):
                self.actions.append(item)
            else:
                self.actions.extend(item)
        return self

    def deduped(self) -> list[Action]:
        """Remove alvos repetidos: vale a última ação, na posição da primeira."""
        result: dict[str, Action] = {}
        for action in self.actions:
            if action.key in result:
                del result[action.key]
            result[action.key] = action
        return list(result.values())

    def components(self) -> list[str]:
        return list(dict.fromkeys(a.component for a in self.deduped() if a.tracked))

    @property
    def needs_sudo(self) -> bool:
        return any(a.sudo for a in self.actions)


@dataclass
class ActionResult:
    action: Action
    ok: bool
    message: str = ""


@dataclass
class ApplyReport:
    backup: Backup | None
    results: list[ActionResult] = field(default_factory=list)
    error: str | None = None
    rolled_back: bool = False
    rollback_errors: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and all(r.ok for r in self.results)


# ------------------------------------------------------------ sessão XFCE
def stop_panel(env: Env) -> bool:
    if not env.runner.which("xfce4-panel"):
        return False
    env.runner.run(["xfce4-panel", "-q"], timeout=15)
    time.sleep(1.5)
    return True


def reload_session(env: Env, reloads: set[str], panel_stopped: bool) -> None:
    if panel_stopped:
        env.runner.spawn(["xfce4-panel"])
    elif "panel" in reloads and env.runner.which("xfce4-panel"):
        env.runner.run(["xfce4-panel", "-r"], timeout=20)


class Engine:
    def __init__(self, env: Env, backups: BackupManager, keep_backups: int = 0) -> None:
        self.env = env
        self.backups = backups
        self.keep_backups = keep_backups

    def preview(self, plan: Plan) -> list[tuple[Action, str, str]]:
        rows = []
        for action in plan.deduped():
            try:
                current = action.current(self.env)
            except Exception as exc:  # noqa: BLE001
                current = f"? ({exc})"
            rows.append((action, current, action.new()))
        return rows

    def apply(self, plan: Plan, progress: ProgressFn | None = None) -> ApplyReport:
        actions = plan.deduped()
        if self.env.dry_run:
            return ApplyReport(None, [ActionResult(a, True, "simulado") for a in actions], dry_run=True)
        if not actions:
            return ApplyReport(None)

        backup = self.backups.create(plan.operation, plan.template, actions, self.env)
        reloads = {r for a in actions for r in a.reload}
        panel_stopped = False
        step = "preparação"
        try:
            if any(a.panel_stop for a in actions):
                panel_stopped = stop_panel(self.env)
            for action in actions:
                step = action.label
                if progress:
                    progress(action)
                action.apply(self.env)
        except Exception as exc:  # noqa: BLE001 - qualquer falha dispara rollback
            errors = self.rollback(backup)
            reload_session(self.env, reloads, panel_stopped)
            self.backups.finalize(backup, "failed", {"error": str(exc), "rollback_errors": errors})
            self.backups.log({"event": "apply_failed", "backup": backup.id, "operation": plan.operation,
                              "error": str(exc)})
            return ApplyReport(backup, error=f"{step}: {exc}", rolled_back=True, rollback_errors=errors)

        reload_session(self.env, reloads, panel_stopped)
        results = []
        for action in actions:
            try:
                ok = action.verify(self.env)
            except Exception:  # noqa: BLE001
                ok = False
            results.append(ActionResult(action, ok, "" if ok else "valor final diferente do esperado"))
        status = "ok" if all(r.ok for r in results) else "partial"
        self.backups.finalize(backup, status, {"verified": sum(r.ok for r in results), "total": len(results)})
        self.backups.log({"event": "apply", "backup": backup.id, "operation": plan.operation,
                          "template": plan.template, "status": status, "components": plan.components()})
        if self.keep_backups:
            self.backups.prune(self.keep_backups)
        return ApplyReport(backup, results)

    def rollback(self, backup: Backup) -> list[str]:
        errors = []
        for record in reversed(backup.records):
            try:
                restore_record(record, self.env, backup.store)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{record.get('label', record['key'])}: {exc}")
        return errors
