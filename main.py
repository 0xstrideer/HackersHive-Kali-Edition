#!/usr/bin/env python3
"""Kali Linux Theme Customizer — ponto de entrada.

Sem argumentos abre a interface interativa. Também oferece um modo de linha
de comando para automação (veja ``python3 main.py --help``).
"""

from __future__ import annotations

import argparse
import sys

from core import APP_NAME, __version__
from core.runner import is_root


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kali-theme-customizer", description=APP_NAME)
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--dry-run", action="store_true", help="simula: mostra o que mudaria sem alterar nada")
    parser.add_argument("-y", "--yes", action="store_true", help="não pede confirmação (modo linha de comando)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--list", action="store_true", help="lista os templates disponíveis")
    group.add_argument("--apply", metavar="ID", help="aplica um template pelo ID")
    group.add_argument("--restore", metavar="ALVO", help="restaura: original, last ou um ID de backup")
    group.add_argument("--backups", action="store_true", help="lista os backups")
    group.add_argument("--info", action="store_true", help="mostra informações do sistema")
    return parser


def cli(args: argparse.Namespace, app) -> int:
    from interface import flows, restore_menu, system_menu, templates_menu, ui

    if args.list:
        templates_menu.templates_table(app, app.themes.templates(), None)
        return 0
    if args.backups:
        restore_menu.list_backups(app)
        return 0
    if args.info:
        system_menu.run(app)
        return 0
    if args.apply:
        from core import system

        template = app.themes.get(args.apply)
        report = app.themes.check(template, system.detect(app.env))
        templates_menu.show_check(report)
        if not report.ok:
            return 2
        if report.pending_setup:
            ui.warn("Temas ausentes podem ser instalados pelo modo interativo (Templates prontos > Aplicar).")
        plan = app.themes.build_plan(template, report, allow_sudo=False)
        result = flows.run_plan(app, plan, ask=not args.yes, record_template=True)
        return 0 if result is None or result.ok else 1
    if args.restore:
        backup = app.restore.source(args.restore)
        restore_menu.show_backup(app, backup)
        if app.dry_run:
            return 0
        if not args.yes and not ui.confirm(f"Restaurar {len(backup.records)} itens?", default=False):
            return 1
        report = app.restore.restore(backup)
        flows.show_restore_report(report)
        return 0 if report.ok else 1
    return -1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import rich  # noqa: F401
    except ImportError:
        print("Dependência ausente: rich. Execute ./install.sh ou: pip install -r requirements.txt", file=sys.stderr)
        return 1
    if is_root():
        print("Não execute como root: as personalizações pertencem ao seu usuário.\n"
              "O programa pede sudo sozinho quando realmente precisa.", file=sys.stderr)
        return 1

    from core.app import App
    from core.backup_manager import BackupError
    from core.theme_manager import TemplateError
    from interface import menu, ui

    app = App(dry_run=args.dry_run)
    try:
        code = cli(args, app)
        if code != -1:
            return code
        if not ui.interactive():
            ui.error("Terminal não interativo. Use as opções de linha de comando (--help).")
            return 1
        menu.run(app)
        return 0
    except (TemplateError, BackupError) as exc:
        ui.error(str(exc))
        return 2
    except ui.Back:
        return 1
    except KeyboardInterrupt:
        ui.console.print("\n[muted]Interrompido.[/]")
        return 130


if __name__ == "__main__":
    sys.exit(main())
