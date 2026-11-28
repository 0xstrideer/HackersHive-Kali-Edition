"""Backups, configurações originais e histórico de alterações.

Estrutura em ``<dados>/backups``::

    backup_20261128_001/
        backup.json      # metadados + registros de cada alvo alterado
        blobs/           # cópias de arquivos substituídos por inteiro
    originals/
        backup.json      # 1º estado registrado de cada alvo (antes da 1ª personalização)
        blobs/
    history.jsonl        # histórico de operações (uma linha JSON por evento)

* **Configurações originais**: para cada alvo, o estado capturado na primeira
  vez em que o programa o alterou. Nunca é sobrescrito.
* **Backup específico**: estado dos alvos imediatamente antes de uma operação.
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .actions import Action, BlobStore, capture_record, target_of
from .context import Env
from .utils import ensure_within, now_iso, read_json, write_json

BACKUP_ID_RE = re.compile(r"^backup_\d{8}_\d{3,}$")
ORIGINALS_ID = "originals"


@dataclass
class Backup:
    id: str
    path: Path
    data: dict

    @property
    def store(self) -> BlobStore:
        return BlobStore(self.path)

    @property
    def records(self) -> list[dict]:
        return self.data.get("records", [])

    @property
    def created(self) -> str:
        return self.data.get("created", "")

    @property
    def operation(self) -> str:
        return self.data.get("operation", "")

    @property
    def template(self) -> str | None:
        return self.data.get("template")

    @property
    def status(self) -> str:
        return self.data.get("status", "")

    @property
    def components(self) -> list[str]:
        seen: dict[str, None] = {}
        for rec in self.records:
            seen.setdefault(rec.get("component", "?"), None)
        return list(seen)


class BackupError(RuntimeError):
    pass


class BackupManager:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # -------------------------------------------------------------- criação
    def _new_id(self) -> str:
        day = datetime.now().strftime("%Y%m%d")
        existing = [p.name for p in self.root.glob(f"backup_{day}_*")] if self.root.exists() else []
        numbers = [int(n.rsplit("_", 1)[1]) for n in existing if BACKUP_ID_RE.match(n)]
        return f"backup_{day}_{(max(numbers) + 1 if numbers else 1):03d}"

    def create(self, operation: str, template: str | None, actions: Iterable[Action], env: Env) -> Backup:
        """Registra o estado atual de todos os alvos de ``actions``."""
        targets = [(a.kind, a.target, a.meta()) for a in actions if a.tracked]
        return self._create(operation, template, targets, env)

    def create_from_records(self, operation: str, records: Iterable[dict], env: Env) -> Backup:
        """Backup de segurança dos mesmos alvos de outro backup (antes de restaurar)."""
        meta_keys = ("component", "label", "reload", "panel_stop", "sudo")
        targets = [(r["kind"], target_of(r), {k: r[k] for k in meta_keys if k in r}) for r in records]
        return self._create(operation, None, targets, env)

    def _create(self, operation: str, template: str | None, targets: list, env: Env) -> Backup:
        backup_id = self._new_id()
        path = self.root / backup_id
        path.mkdir(parents=True, exist_ok=False)
        store = BlobStore(path)
        records, errors = [], []
        for kind, target, meta in targets:
            try:
                records.append(capture_record(kind, target, env, store, meta))
            except Exception as exc:  # noqa: BLE001 - falha de captura não pode passar despercebida
                errors.append(f"{meta.get('label', kind)}: {exc}")
        if errors:
            shutil.rmtree(path, ignore_errors=True)
            raise BackupError("não foi possível registrar o estado atual: " + "; ".join(errors))
        data = {
            "id": backup_id,
            "created": now_iso(),
            "operation": operation,
            "template": template,
            "status": "pending",
            "records": records,
        }
        write_json(path / "backup.json", data)
        self._merge_originals(records, store)
        self.log({"event": "backup", "backup": backup_id, "operation": operation, "template": template,
                  "targets": len(records)})
        return Backup(backup_id, path, data)

    def _merge_originals(self, records: list[dict], source: BlobStore) -> None:
        path = self.root / ORIGINALS_ID
        data = read_json(path / "backup.json") or {
            "id": ORIGINALS_ID, "created": now_iso(), "operation": "Configurações originais",
            "template": None, "status": "ok", "records": [],
        }
        known = {r["key"] for r in data["records"]}
        dest = BlobStore(path)
        added = False
        for rec in records:
            if rec["key"] in known:
                continue
            rec = json.loads(json.dumps(rec))
            blob = rec["state"].get("blob")
            if blob:
                rec["state"]["blob"] = dest.put(source.get(blob))
            data["records"].append(rec)
            known.add(rec["key"])
            added = True
        if added:
            data["updated"] = now_iso()
            write_json(path / "backup.json", data)

    def finalize(self, backup: Backup, status: str, details: dict | None = None) -> None:
        backup.data["status"] = status
        backup.data["finished"] = now_iso()
        if details:
            backup.data["details"] = details
        write_json(backup.path / "backup.json", backup.data)

    # ------------------------------------------------------------- consulta
    def list(self) -> list[Backup]:
        if not self.root.exists():
            return []
        items = []
        for child in self.root.iterdir():
            if child.is_dir() and BACKUP_ID_RE.match(child.name):
                data = read_json(child / "backup.json")
                if data:
                    items.append(Backup(child.name, child, data))
        return sorted(items, key=lambda b: (b.created, b.id), reverse=True)

    def get(self, backup_id: str) -> Backup:
        if backup_id == ORIGINALS_ID:
            original = self.originals()
            if original is None:
                raise BackupError("nenhuma configuração original registrada ainda")
            return original
        if not BACKUP_ID_RE.match(backup_id or ""):
            raise BackupError(f"ID de backup inválido: {backup_id}")
        path = self.root / backup_id
        data = read_json(path / "backup.json")
        if not data:
            raise BackupError(f"backup não encontrado: {backup_id}")
        return Backup(backup_id, path, data)

    def latest(self) -> Backup | None:
        items = [b for b in self.list() if b.records and b.status != "failed"]
        return items[0] if items else None

    def originals(self) -> Backup | None:
        path = self.root / ORIGINALS_ID
        data = read_json(path / "backup.json")
        return Backup(ORIGINALS_ID, path, data) if data and data.get("records") else None

    # ------------------------------------------------------------ manutenção
    def delete(self, backup_id: str) -> None:
        if backup_id == ORIGINALS_ID:
            raise BackupError("as configurações originais não podem ser excluídas por aqui")
        backup = self.get(backup_id)
        shutil.rmtree(ensure_within(backup.path, self.root))
        self.log({"event": "delete_backup", "backup": backup_id})

    def prune(self, keep: int) -> list[str]:
        """Remove os backups mais antigos além de ``keep`` (originais nunca são removidos)."""
        removed = []
        if keep <= 0:
            return removed
        for backup in self.list()[keep:]:
            shutil.rmtree(ensure_within(backup.path, self.root), ignore_errors=True)
            removed.append(backup.id)
        return removed

    # ------------------------------------------------------------- histórico
    def log(self, event: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        entry = {"time": now_iso(), **event}
        with open(self.root / "history.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def history(self, limit: int | None = None) -> list[dict]:
        path = self.root / "history.jsonl"
        if not path.exists():
            return []
        entries = []
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        entries.reverse()
        return entries[:limit] if limit else entries
