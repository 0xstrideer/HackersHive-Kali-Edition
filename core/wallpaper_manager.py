"""Papel de parede do xfdesktop (todos os monitores e áreas de trabalho)."""

from __future__ import annotations

import re
from pathlib import Path

from .actions import Action, XfconfSet, asset_copy
from .context import Env
from .xfconf import XfValue

DESKTOP = "xfce4-desktop"
C_WALLPAPER = "Papel de parede"
STYLES = {"none": 0, "centered": 1, "tiled": 2, "stretched": 3, "scaled": 4, "zoomed": 5, "spanning": 6}
STYLE_LABELS = {"none": "Nenhum", "centered": "Centralizado", "tiled": "Lado a lado", "stretched": "Esticado",
                "scaled": "Ajustado", "zoomed": "Ampliado (preencher)", "spanning": "Estender entre telas"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".webp", ".bmp", ".gif"}


class WallpaperManager:
    def __init__(self, env: Env) -> None:
        self.env = env

    def monitors(self) -> list[str]:
        if not self.env.runner.which("xrandr"):
            return []
        result = self.env.runner.run(["xrandr", "--listmonitors"])
        names = []
        for line in result.stdout.splitlines()[1:]:
            parts = line.split()
            if parts:
                names.append(parts[-1])
        return names

    def workspace_count(self) -> int:
        raw = self.env.xfconf.get("xfwm4", "/general/workspace_count")
        try:
            return max(1, int(raw[0])) if raw else 1
        except ValueError:
            return 1

    def image_properties(self) -> list[str]:
        """Propriedades ``last-image`` existentes; se não houver, deduz pelos monitores."""
        props = [p for p in self.env.xfconf.list_properties(DESKTOP) if p.endswith("/last-image")]
        if props:
            return props
        monitors = self.monitors() or ["0"]
        return [f"/backdrop/screen0/monitor{m}/workspace{w}/last-image"
                for m in monitors for w in range(self.workspace_count())]

    def current(self) -> str | None:
        for prop in self.image_properties():
            raw = self.env.xfconf.get(DESKTOP, prop)
            if raw and raw[0]:
                return raw[0]
        return None

    def wallpaper(self, image: Path, style: str = "zoomed", namespace: str = "custom") -> list[Action]:
        image = Path(image).expanduser()
        if not image.is_file():
            raise FileNotFoundError(f"imagem não encontrada: {image}")
        if image.suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(f"formato de imagem não suportado: {image.suffix}")
        if style not in STYLES:
            raise ValueError(f"modo de exibição inválido: {style}")
        dest, copy = asset_copy(self.env, C_WALLPAPER, image, namespace)
        actions: list[Action] = [copy]
        for prop in self.image_properties():
            if not re.match(r"^/backdrop/[\w/-]+/last-image$", prop):
                continue
            actions.append(XfconfSet(C_WALLPAPER, f"Imagem ({prop.split('/')[3]})", DESKTOP, prop,
                                     XfValue.of("string", str(dest))))
            actions.append(XfconfSet(C_WALLPAPER, "Modo de exibição", DESKTOP,
                                     prop.rsplit("/", 1)[0] + "/image-style", XfValue.of("int", STYLES[style])))
        return actions
