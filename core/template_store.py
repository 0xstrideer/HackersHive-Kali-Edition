"""Gerenciamento de templates do usuário: importar, exportar, atualizar e remover.

Templates do usuário ficam em ``<dados>/templates/<id>``. Templates embutidos
(pasta ``templates/`` do repositório) nunca são alterados nem removidos.
"""

from __future__ import annotations

import copy
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from .manifest import FILE_FIELDS, SCHEMA_VERSION, validate
from .theme_manager import Template, TemplateError
from .utils import SLUG_RE, ensure_within, now_iso, read_json, slugify, version_tuple, write_json

if TYPE_CHECKING:
    from .app import App

MAX_ARCHIVE_BYTES = 300 * 1024 * 1024
ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.xz")


def _check_member(name: str) -> None:
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or name.startswith(("/", "\\")) or ":" in path.parts[0]:
        raise TemplateError(f"arquivo com caminho inseguro no pacote: {name}")


def safe_extract(archive: Path, dest: Path) -> None:
    """Extrai zip/tar recusando caminhos absolutos, '..', links e arquivos especiais."""
    total = 0
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                _check_member(info.filename)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise TemplateError(f"links simbólicos não são permitidos: {info.filename}")
                total += info.file_size
                if total > MAX_ARCHIVE_BYTES:
                    raise TemplateError("pacote grande demais")
            zf.extractall(dest)
        return
    if tarfile.is_tarfile(archive):
        with tarfile.open(archive) as tf:
            members = tf.getmembers()
            for member in members:
                _check_member(member.name)
                if not (member.isfile() or member.isdir()):
                    raise TemplateError(f"tipo de arquivo não permitido no pacote: {member.name}")
                total += member.size
                if total > MAX_ARCHIVE_BYTES:
                    raise TemplateError("pacote grande demais")
            extra = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            for member in members:
                tf.extract(member, dest, set_attrs=False, **extra)
        return
    raise TemplateError("formato não suportado (use pasta, .zip ou .tar.gz)")


def find_manifest_root(folder: Path) -> Path:
    if (folder / "manifest.json").is_file():
        return folder
    children = [c for c in folder.iterdir() if c.is_dir()]
    if len(children) == 1 and (children[0] / "manifest.json").is_file():
        return children[0]
    raise TemplateError("manifest.json não encontrado no pacote")


def reject_symlinks(folder: Path) -> None:
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise TemplateError(f"links simbólicos não são permitidos em templates: {path.name}")


class TemplateStore:
    def __init__(self, app: "App") -> None:
        self.app = app
        self.env = app.env

    @property
    def root(self) -> Path:
        return self.app.themes.user_dir

    # -------------------------------------------------------------- importar
    def import_from(self, source: Path, overwrite: bool = False) -> Template:
        source = Path(source).expanduser().resolve()
        if not source.exists():
            raise TemplateError(f"origem não encontrada: {source}")
        with tempfile.TemporaryDirectory(prefix="ktc-import-") as tmp:
            if source.is_dir():
                folder = find_manifest_root(source)
            else:
                safe_extract(source, Path(tmp))
                folder = find_manifest_root(Path(tmp))
            reject_symlinks(folder)
            manifest = read_json(folder / "manifest.json")
            errors, _warnings = validate(manifest, folder)
            if errors:
                raise TemplateError("template inválido:\n  - " + "\n  - ".join(errors))
            template_id = manifest["id"]
            target = self.root / template_id
            if target.exists():
                if not overwrite:
                    current = Template.load(target, False)
                    raise FileExistsError(f"template '{template_id}' já existe (versão {current.version})")
                shutil.rmtree(ensure_within(target, self.root))
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.copytree(folder, target, ignore=shutil.ignore_patterns(".source.json", ".git"))
        write_json(target / ".source.json", {"source": str(source), "imported_at": now_iso()})
        self.app.backups.log({"event": "import_template", "template": template_id, "source": str(source)})
        return Template.load(target, False)

    def source_of(self, template: Template) -> str | None:
        data = read_json(template.path / ".source.json") or {}
        return data.get("source")

    def update(self, template_id: str, force: bool = False) -> tuple[Template, bool]:
        """Reimporta da origem registrada se a versão for mais nova. Retorna (template, atualizado?)."""
        template = self.app.themes.get(template_id)
        if template.builtin:
            raise TemplateError("templates embutidos são atualizados junto com o programa (git pull)")
        source = self.source_of(template)
        if not source or not Path(source).exists():
            raise TemplateError("origem do template não está mais disponível; importe novamente")
        with tempfile.TemporaryDirectory(prefix="ktc-update-") as tmp:
            src = Path(source)
            if not src.is_dir():
                safe_extract(src, Path(tmp))
                src = Path(tmp)
            folder = find_manifest_root(src)
            new_version = (read_json(folder / "manifest.json") or {}).get("version", "0.0.0")
        if not force and version_tuple(new_version) <= version_tuple(template.version):
            return template, False
        return self.import_from(Path(source), overwrite=True), True

    # -------------------------------------------------------------- remover
    def remove(self, template_id: str) -> None:
        template = self.app.themes.get(template_id)
        if template.builtin:
            raise TemplateError("templates embutidos não podem ser removidos")
        shutil.rmtree(ensure_within(template.path, self.root))
        self.app.backups.log({"event": "remove_template", "template": template_id})

    # -------------------------------------------------------------- exportar
    def collect_current(self) -> dict:
        """Configuração atual: o que o programa aplicou + leituras ao vivo do XFCE."""
        app = self.app
        settings = copy.deepcopy(app.config.state().get("settings", {}))
        live = app.desktop.current()

        def put(section: str, key: str, value) -> None:
            if value:
                settings.setdefault(section, {})[key] = value

        put("appearance", "gtk_theme", live["gtk_theme"])
        put("icons", "icon_theme", live["icon_theme"])
        put("cursor", "theme", live["cursor_theme"])
        if live["cursor_size"] and live["cursor_size"].isdigit() and int(live["cursor_size"]) >= 8:
            put("cursor", "size", int(live["cursor_size"]))
        put("windows", "theme", live["wm_theme"])
        put("windows", "button_layout", live["button_layout"])
        put("fonts", "interface", live["font"])
        put("fonts", "monospace", live["monospace_font"])
        put("fonts", "window_title", live["title_font"])
        wallpaper = app.wallpaper.current()
        if wallpaper and Path(wallpaper).is_file():
            put("wallpaper", "image", wallpaper)
        panel = app.desktop.panel_current(app.config.get("panel_id") or app.desktop.default_panel())
        put("panel", "background", panel["background"])
        if panel["opacity"] is not None:
            settings.setdefault("panel", {})["opacity"] = panel["opacity"]
        if panel["size"] and panel["size"].isdigit():
            put("panel", "size", int(panel["size"]))
        if panel["position"] in ("top", "bottom"):
            put("panel", "position", panel["position"])
        menu = settings.get("menu", {})
        if menu.get("icon") and not Path(menu["icon"]).is_absolute():
            menu["icon_name"] = menu.pop("icon")
        return settings

    def export_current(self, name: str, description: str, author: str = "", template_id: str | None = None,
                       overwrite: bool = False) -> tuple[Template, list[str]]:
        template_id = template_id or slugify(name)
        if not SLUG_RE.match(template_id):
            raise TemplateError("id inválido")
        target = self.root / template_id
        if target.exists() and not overwrite:
            raise FileExistsError(f"já existe um template com id '{template_id}'")
        settings = self.collect_current()
        notes: list[str] = []
        with tempfile.TemporaryDirectory(prefix="ktc-export-") as tmp:
            staging = Path(tmp) / template_id
            (staging / "assets").mkdir(parents=True)
            for section, key in sorted(FILE_FIELDS):
                value = settings.get(section, {}).get(key)
                if not value:
                    continue
                src = Path(value)
                if not src.is_absolute() or not src.is_file():
                    settings[section].pop(key)
                    notes.append(f"{section}.{key}: arquivo não encontrado, campo omitido")
                    continue
                folder = "wallpaper" if section == "wallpaper" else "assets"
                (staging / folder).mkdir(exist_ok=True)
                shutil.copyfile(src, staging / folder / src.name)
                settings[section][key] = f"{folder}/{src.name}"
            settings.get("menu", {}).pop("display_name", None)
            manifest = {
                "schema": SCHEMA_VERSION,
                "id": template_id,
                "name": name,
                "version": "1.0.0",
                "description": description,
                "author": author or self.env.user,
                "desktop": ["xfce"],
                "requires": {"commands": ["xfconf-query"]},
                "settings": {k: v for k, v in settings.items() if v},
            }
            if "image" in settings.get("wallpaper", {}):
                manifest["preview"] = settings["wallpaper"]["image"]
            write_json(staging / "manifest.json", manifest)
            errors, _ = validate(manifest, staging)
            for error in errors:  # remove campos que não passam na validação em vez de falhar
                notes.append(f"campo omitido: {error}")
            if errors:
                manifest["settings"] = self._drop_invalid(manifest["settings"], errors)
                write_json(staging / "manifest.json", manifest)
            if target.exists():
                shutil.rmtree(ensure_within(target, self.root))
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.copytree(staging, target)
        self.app.backups.log({"event": "export_template", "template": template_id})
        return Template.load(target, False), notes

    @staticmethod
    def _drop_invalid(settings: dict, errors: list[str]) -> dict:
        for error in errors:
            if error.startswith("'settings."):
                path = error.split("'")[1].split(".")
                if len(path) == 3:
                    settings.get(path[1], {}).pop(path[2], None)
        return {k: v for k, v in settings.items() if v}

    def export_archive(self, template: Template, dest_dir: Path) -> Path:
        dest_dir = Path(dest_dir).expanduser()
        dest_dir.mkdir(parents=True, exist_ok=True)
        archive = dest_dir / f"{template.id}-{template.version}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(template.path.rglob("*")):
                if path.is_file() and not path.is_symlink() and path.name != ".source.json":
                    zf.write(path, f"{template.id}/{path.relative_to(template.path).as_posix()}")
        return archive
