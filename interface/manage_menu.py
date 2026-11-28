"""[04] Gerenciar templates: listar, importar, remover, atualizar, exportar."""

from __future__ import annotations

from pathlib import Path

from core.app import App
from core.manifest import validate
from core.theme_manager import Template, TemplateError
from core.utils import SLUG_RE, slugify

from . import templates_menu, ui


def run(app: App) -> None:
    while True:
        key = ui.menu("Gerenciar templates", [
            ("01", "Listar templates"),
            ("02", "Adicionar / importar template (pasta, .zip ou .tar.gz)"),
            ("03", "Remover template"),
            ("04", "Atualizar template importado"),
            ("05", "Exportar personalização atual como novo template"),
            ("06", "Exportar template para arquivo .zip (compartilhar)"),
            ("07", "Validar um template"),
        ])
        try:
            if key == "00":
                return
            {"01": list_templates, "02": import_template, "03": remove_template, "04": update_template,
             "05": export_current, "06": export_archive, "07": validate_template}[key](app)
        except ui.Back:
            ui.info("Cancelado.")
        except (TemplateError, FileExistsError, OSError, ValueError) as exc:
            ui.error(str(exc))
        ui.pause()


def list_templates(app: App) -> None:
    templates_menu.templates_table(app, app.themes.templates(), None)
    ui.info(f"Templates do usuário ficam em: {app.themes.user_dir}")


def _choose(app: App, user_only: bool = False) -> Template:
    templates = [t for t in app.themes.templates() if not (user_only and t.builtin)]
    if not templates:
        raise TemplateError("nenhum template importado pelo usuário" if user_only else "nenhum template")
    return ui.select("Escolha o template:", [(t, f"{t.name} ({t.id} v{t.version}, {t.source})") for t in templates])


def import_template(app: App) -> None:
    ui.info("Informe uma pasta com manifest.json ou um pacote .zip/.tar.gz.")
    ui.warn("Templates de terceiros podem conter etapas de instalação que executam scripts externos; "
            "elas só rodam após sua confirmação.")
    source = ui.path("Caminho do template", must_exist=True)
    try:
        template = app.store.import_from(source)
    except FileExistsError as exc:
        ui.warn(str(exc))
        if not ui.confirm("Substituir o template existente?", default=False):
            return
        template = app.store.import_from(source, overwrite=True)
    ui.ok(f"Template '{template.name}' v{template.version} importado em {template.path}")


def remove_template(app: App) -> None:
    template = _choose(app, user_only=True)
    ui.warn(f"A pasta {template.path} será apagada. Backups e configurações aplicadas não são afetados.")
    if ui.confirm(f"Remover o template '{template.name}'?", default=False):
        app.store.remove(template.id)
        ui.ok("Template removido.")


def update_template(app: App) -> None:
    template = _choose(app, user_only=True)
    ui.info(f"Origem registrada: {app.store.source_of(template) or 'desconhecida'}")
    updated_template, updated = app.store.update(template.id)
    if updated:
        ui.ok(f"Atualizado para a versão {updated_template.version}.")
    else:
        ui.info(f"Já está na versão mais recente ({template.version}).")
        if ui.confirm("Reimportar mesmo assim?", default=False):
            app.store.update(template.id, force=True)
            ui.ok("Template reimportado.")


def export_current(app: App) -> None:
    ui.info("Gera um template com o tema, ícones, cursor, janelas, fontes, painel, papel de parede "
            "e (se aplicados por este programa) terminal, prompt e menu.")
    name = ui.text("Nome do novo template", "Meu Tema", lambda v: None if len(v) <= 60 else "Até 60 caracteres")
    template_id = ui.text("ID (pasta)", slugify(name),
                          lambda v: None if SLUG_RE.match(v) else "Use minúsculas, números, - ou _")
    description = ui.text("Descrição", "Tema exportado pelo Kali Linux Theme Customizer")
    try:
        template, notes = app.store.export_current(name, description, template_id=template_id)
    except FileExistsError as exc:
        ui.warn(str(exc))
        if not ui.confirm("Sobrescrever?", default=False):
            return
        template, notes = app.store.export_current(name, description, template_id=template_id, overwrite=True)
    for note in notes:
        ui.warn(note)
    ui.ok(f"Template '{template.name}' criado em {template.path}")


def export_archive(app: App) -> None:
    template = _choose(app)
    dest = ui.path("Pasta de destino do .zip", must_exist=True, directory=True, default=str(Path.home()))
    archive = app.store.export_archive(template, dest)
    ui.ok(f"Pacote criado: {archive}")


def validate_template(app: App) -> None:
    template = _choose(app)
    errors, warnings = validate(template.manifest, template.path)
    for warning in warnings:
        ui.warn(warning)
    for problem in errors:
        ui.error(problem)
    if not errors:
        ui.ok(f"Manifesto de '{template.name}' é válido.")
