"""Ações atômicas de alteração e seus manipuladores de backup/restauração.

Cada alteração que o programa faz é representada por uma ``Action`` com um
**alvo** bem definido (uma propriedade xfconf, um arquivo, um bloco gerenciado,
uma chave INI...). Para cada tipo de alvo existe um ``Handler`` que sabe:

* ``capture``: registrar o estado atual do alvo (para backup);
* ``restore``: devolver o alvo a um estado registrado.

Assim, backup e restauração atuam **somente** sobre o que o programa alterou.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable

from .context import Env
from .textedit import SECTION_RE, block_get, block_set, ini_get, ini_set
from .utils import atomic_write, read_text, safe_relative, sha256_bytes, sha256_file, write_text
from .xfconf import XfValue, display_raw


# --------------------------------------------------------------- blob store
class BlobStore:
    """Guarda cópias de arquivos de um backup, deduplicadas por hash."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def put(self, data: bytes) -> str:
        name = f"blobs/{sha256_bytes(data)[:32]}.bin"
        target = self.root / name
        if not target.exists():
            atomic_write(target, data)
        return name

    def get(self, name: str) -> bytes:
        return safe_relative(self.root, name).read_bytes()


# ----------------------------------------------------------------- handlers
class Handler:
    kind = ""
    fields: tuple[str, ...] = ()

    @classmethod
    def key(cls, target: dict) -> str:
        return cls.kind + ":" + ":".join(str(target[f]) for f in cls.fields)

    @staticmethod
    def capture(target: dict, env: Env, store: BlobStore) -> dict:
        raise NotImplementedError

    @staticmethod
    def restore(record: dict, env: Env, store: BlobStore) -> None:
        raise NotImplementedError

    @staticmethod
    def describe(record: dict) -> str:
        return ""


class XfconfHandler(Handler):
    kind = "xfconf"
    fields = ("channel", "property")

    @staticmethod
    def capture(target, env, store):
        raw = env.xfconf.get(target["channel"], target["property"])
        return {"existed": raw is not None, "values": raw or []}

    @staticmethod
    def restore(record, env, store):
        state = record["state"]
        if state["existed"]:
            values = tuple(state["values"])
            array = bool(record.get("array")) or len(values) != 1
            env.xfconf.set(record["channel"], record["property"], XfValue(record["xtype"], values, array))
        else:
            env.xfconf.reset(record["channel"], record["property"])

    @staticmethod
    def describe(record):
        state = record["state"]
        return display_raw(state["values"], record.get("array")) if state["existed"] else "(não definido)"


class FileHandler(Handler):
    kind = "file"
    fields = ("path",)

    @staticmethod
    def capture(target, env, store):
        path = env.check_path(target["path"])
        if not path.is_file():
            return {"existed": False}
        data = path.read_bytes()
        return {"existed": True, "blob": store.put(data), "sha256": sha256_bytes(data)}

    @staticmethod
    def restore(record, env, store):
        path = env.check_path(record["path"])
        state = record["state"]
        if state["existed"]:
            atomic_write(path, store.get(state["blob"]))
        elif path.is_file():
            path.unlink()

    @staticmethod
    def describe(record):
        return "arquivo existente" if record["state"]["existed"] else "(arquivo não existia)"


class BlockHandler(Handler):
    kind = "block"
    fields = ("path", "name")

    @staticmethod
    def capture(target, env, store):
        path = env.check_path(target["path"])
        if not path.is_file():
            return {"file_existed": False, "content": None}
        return {"file_existed": True, "content": block_get(read_text(path), target["name"], target["style"])}

    @staticmethod
    def restore(record, env, store):
        path = env.check_path(record["path"])
        state = record["state"]
        if not path.is_file():
            if state["content"] is None:
                return
            text = ""
        else:
            text = read_text(path)
        new_text = block_set(text, record["name"], record["style"], state["content"])
        if not state["file_existed"] and not new_text.strip():
            if path.is_file():
                path.unlink()
            return
        if new_text != text:
            write_text(path, new_text)

    @staticmethod
    def describe(record):
        return "(sem bloco)" if record["state"]["content"] is None else "bloco anterior"


class IniHandler(Handler):
    kind = "ini"
    fields = ("path", "section", "option")

    @staticmethod
    def capture(target, env, store):
        path = env.check_path(target["path"])
        if not path.is_file():
            return {"file_existed": False, "value": None}
        return {"file_existed": True, "value": ini_get(read_text(path), target["section"], target["option"])}

    @staticmethod
    def restore(record, env, store):
        path = env.check_path(record["path"])
        state = record["state"]
        text = read_text(path) if path.is_file() else ""
        if not text and state["value"] is None:
            return
        new_text = ini_set(text, record["section"], record["option"], state["value"])
        only_headers = all(not line.strip() or SECTION_RE.match(line) for line in new_text.splitlines())
        if not state["file_existed"] and only_headers:
            if path.is_file():
                path.unlink()
            return
        if new_text != text:
            write_text(path, new_text)

    @staticmethod
    def describe(record):
        value = record["state"]["value"]
        return "(não definido)" if value is None else value


def read_gecos(user: str) -> str:
    import pwd  # disponível apenas em sistemas Unix

    return pwd.getpwnam(user).pw_gecos


def gecos_with_name(gecos: str, name: str) -> str:
    parts = gecos.split(",")
    parts[0] = name
    return ",".join(parts)


class DisplayNameHandler(Handler):
    """Nome completo do usuário (campo GECOS), exibido pelo Whisker Menu."""

    kind = "display_name"
    fields = ("user",)

    @staticmethod
    def capture(target, env, store):
        return {"gecos": read_gecos(target["user"])}

    @staticmethod
    def restore(record, env, store):
        result = env.runner.run(
            ["usermod", "-c", record["state"]["gecos"], record["user"]], sudo=True, interactive=True
        )
        if not result.ok:
            raise RuntimeError("usermod falhou ao restaurar o nome exibido")

    @staticmethod
    def describe(record):
        return record["state"]["gecos"].split(",")[0] or "(vazio)"


HANDLERS: dict[str, type[Handler]] = {
    h.kind: h for h in (XfconfHandler, FileHandler, BlockHandler, IniHandler, DisplayNameHandler)
}
META_FIELDS = ("kind", "key", "component", "label", "reload", "panel_stop", "sudo", "state")


def target_of(record: dict) -> dict:
    return {k: v for k, v in record.items() if k not in META_FIELDS}


def capture_record(kind: str, target: dict, env: Env, store: BlobStore, meta: dict | None = None) -> dict:
    handler = HANDLERS[kind]
    record = {"kind": kind, "key": handler.key(target), **target, **(meta or {})}
    record["state"] = handler.capture(target, env, store)
    return record


def restore_record(record: dict, env: Env, store: BlobStore) -> None:
    HANDLERS[record["kind"]].restore(record, env, store)


def describe_record(record: dict) -> str:
    return HANDLERS[record["kind"]].describe(record)


# ------------------------------------------------------------------ actions
class Action:
    kind = ""
    tracked = True  # ações não rastreadas não entram no backup (ex.: copiar assets)

    def __init__(self, component: str, label: str, target: dict, *, reload: tuple[str, ...] = (),
                 panel_stop: bool = False, sudo: bool = False) -> None:
        self.component = component
        self.label = label
        self.target = target
        self.reload = tuple(reload)
        self.panel_stop = panel_stop
        self.sudo = sudo

    @property
    def key(self) -> str:
        return HANDLERS[self.kind].key(self.target) if self.kind in HANDLERS else f"{self.kind}:{self.target}"

    def meta(self) -> dict:
        return {"component": self.component, "label": self.label, "reload": list(self.reload),
                "panel_stop": self.panel_stop, "sudo": self.sudo}

    def current(self, env: Env) -> str:
        return ""

    def new(self) -> str:
        return ""

    def apply(self, env: Env) -> None:
        raise NotImplementedError

    def verify(self, env: Env) -> bool:
        return True

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.key}>"


class XfconfSet(Action):
    kind = "xfconf"

    def __init__(self, component: str, label: str, channel: str, prop: str, value: XfValue, **kw: Any) -> None:
        super().__init__(component, label,
                         {"channel": channel, "property": prop, "xtype": value.xtype, "array": value.array}, **kw)
        self.value = value

    def current(self, env):
        return display_raw(env.xfconf.get(self.target["channel"], self.target["property"]), self.value.array)

    def new(self):
        return self.value.display()

    def apply(self, env):
        env.xfconf.set(self.target["channel"], self.target["property"], self.value)

    def verify(self, env):
        return self.value.same_as(env.xfconf.get(self.target["channel"], self.target["property"]))


class WriteFile(Action):
    kind = "file"

    def __init__(self, component: str, label: str, path: Path, data: bytes | str, **kw: Any) -> None:
        super().__init__(component, label, {"path": str(path)}, **kw)
        self.data = data.encode("utf-8") if isinstance(data, str) else data

    def current(self, env):
        return "existe" if Path(self.target["path"]).is_file() else "(não existe)"

    def new(self):
        return f"{Path(self.target['path']).name} ({len(self.data)} bytes)"

    def apply(self, env):
        atomic_write(env.check_path(self.target["path"]), self.data)

    def verify(self, env):
        path = Path(self.target["path"])
        return path.is_file() and sha256_file(path) == sha256_bytes(self.data)


class SetBlock(Action):
    kind = "block"

    def __init__(self, component: str, label: str, path: Path, name: str, style: str,
                 content: str | None, **kw: Any) -> None:
        super().__init__(component, label, {"path": str(path), "name": name, "style": style}, **kw)
        self.content = content

    def _read(self, env) -> str:
        path = env.check_path(self.target["path"])
        return read_text(path) if path.is_file() else ""

    def current(self, env):
        return "bloco presente" if block_get(self._read(env), self.target["name"], self.target["style"]) is not None \
            else "(sem bloco)"

    def new(self):
        return "(remover bloco)" if self.content is None else f"bloco KTC:{self.target['name']}"

    def apply(self, env):
        text = self._read(env)
        new_text = block_set(text, self.target["name"], self.target["style"], self.content)
        if new_text != text:
            write_text(env.check_path(self.target["path"]), new_text)

    def verify(self, env):
        got = block_get(self._read(env), self.target["name"], self.target["style"])
        if self.content is None:
            return got is None
        return got is not None and got.strip() == self.content.strip()


class SetIni(Action):
    kind = "ini"

    def __init__(self, component: str, label: str, path: Path, section: str | None, option: str,
                 value: str | None, **kw: Any) -> None:
        super().__init__(component, label, {"path": str(path), "section": section, "option": option}, **kw)
        self.value = value

    def _read(self, env) -> str:
        path = env.check_path(self.target["path"])
        return read_text(path) if path.is_file() else ""

    def current(self, env):
        value = ini_get(self._read(env), self.target["section"], self.target["option"])
        return "(não definido)" if value is None else value

    def new(self):
        return "(remover)" if self.value is None else self.value

    def apply(self, env):
        text = self._read(env)
        new_text = ini_set(text, self.target["section"], self.target["option"], self.value)
        if new_text != text:
            write_text(env.check_path(self.target["path"]), new_text)

    def verify(self, env):
        return ini_get(self._read(env), self.target["section"], self.target["option"]) == self.value


class SetDisplayName(Action):
    kind = "display_name"

    def __init__(self, component: str, label: str, user: str, name: str, **kw: Any) -> None:
        kw.setdefault("sudo", True)
        super().__init__(component, label, {"user": user}, **kw)
        self.name = name

    def current(self, env):
        try:
            return read_gecos(self.target["user"]).split(",")[0] or "(vazio)"
        except (ImportError, KeyError):
            return "?"

    def new(self):
        return self.name

    def apply(self, env):
        gecos = gecos_with_name(read_gecos(self.target["user"]), self.name)
        result = env.runner.run(["usermod", "-c", gecos, self.target["user"]], sudo=True, interactive=True)
        if not result.ok:
            raise RuntimeError("usermod falhou (permissão negada ou senha incorreta)")

    def verify(self, env):
        try:
            return read_gecos(self.target["user"]).split(",")[0] == self.name
        except (ImportError, KeyError):
            return False


class InstallAsset(Action):
    """Copia um recurso (imagem, ícone) para a pasta de dados do programa.

    Não é rastreada pelo backup: o arquivo pertence ao programa e mantê-lo
    não afeta o sistema. Garante que o wallpaper/ícone continue existindo
    mesmo que o template seja removido.
    """

    kind = "asset"
    tracked = False

    def __init__(self, component: str, src: Path, dest: Path) -> None:
        super().__init__(component, f"Copiar {Path(src).name}", {"src": str(src), "dest": str(dest)})

    @property
    def key(self):
        return "asset:" + self.target["dest"]

    def current(self, env):
        return "já copiado" if Path(self.target["dest"]).is_file() else "(não copiado)"

    def new(self):
        return self.target["dest"]

    def apply(self, env):
        dest = env.check_path(self.target["dest"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.target["src"], dest)

    def verify(self, env):
        return Path(self.target["dest"]).is_file()


def asset_copy(env: Env, component: str, src: Path, namespace: str) -> tuple[Path, InstallAsset]:
    """Prepara a cópia de ``src`` para ``<dados>/assets/<namespace>/`` e devolve o destino."""
    dest = env.data_dir / "assets" / namespace / Path(src).name
    return dest, InstallAsset(component, Path(src), dest)


ProgressFn = Callable[[Action], None]
