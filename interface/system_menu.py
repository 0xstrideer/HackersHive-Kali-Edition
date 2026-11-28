"""[05] Informações do sistema: distribuição, ambiente gráfico, dependências
e compatibilidade dos templates.
"""

from __future__ import annotations

from core import APP_NAME, __version__, system
from core.app import App

from . import ui


def run(app: App) -> None:
    info = system.detect(app.env)
    ui.header("Informações do sistema")
    ui.kv("Sistema", [
        ("Distribuição", info.pretty_name),
        ("Kali Linux", "[ok]sim[/]" if info.is_kali else "[warn]não detectado[/]"),
        ("Ambiente gráfico", info.desktop or "[warn]não detectado[/]"),
        ("Sessão", info.session_type),
        ("Versão do XFCE", info.xfce_version or "—"),
        ("xfconf acessível", "[ok]sim[/]" if info.xfconf_ok else "[err]não (execute numa sessão XFCE)[/]"),
        ("Python", info.python_version),
        ("Programa", f"{APP_NAME} v{__version__}"),
        ("Dados do programa", app.env.data_dir),
    ])
    rows = [(d.command, "[ok]OK[/]" if d.found else ("[err]AUSENTE[/]" if d.required else "[warn]ausente[/]"),
             d.package, d.purpose) for d in system.check_dependencies(app.env)]
    rows += [(f"python: {name}", "[ok]OK[/]" if found else "[err]AUSENTE[/]", pkg, "Interface do programa")
             for name, pkg, found in system.python_modules()]
    ui.console.print(ui.table("Dependências", ["Comando", "Status", "Pacote", "Uso"], rows))
    missing = [d.package for d in system.check_dependencies(app.env) if d.required and not d.found]
    if missing:
        ui.warn(f"Instale com: sudo apt install {' '.join(missing)}")

    rows = []
    for template in app.themes.templates():
        report = app.themes.check(template, info)
        status = "[ok]compatível[/]" if report.ok and report.compatible else (
            "[err]erros[/]" if report.errors else "[warn]parcial[/]")
        notes = "; ".join(report.errors[:1] + [f"falta {k}" for k in report.unresolved][:2]) or "—"
        rows.append((template.name, ", ".join(template.desktops), status, notes))
    ui.console.print(ui.table("Compatibilidade dos templates", ["Template", "Ambiente", "Status", "Observações"],
                              rows))
    ui.pause()
