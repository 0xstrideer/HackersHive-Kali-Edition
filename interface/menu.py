"""Menu principal e navegação."""

from __future__ import annotations

from core import APP_NAME, __version__, system
from core.app import App

from . import custom_menu, manage_menu, restore_menu, system_menu, templates_menu, ui

MAIN_OPTIONS = [
    ("01", "Templates prontos"),
    ("02", "Customização personalizada"),
    ("03", "Restaurar configurações"),
    ("04", "Gerenciar templates"),
    ("05", "Informações do sistema"),
    ("99", "Ajuda"),
]


def startup_checks(app: App) -> None:
    info = system.detect(app.env)
    if not info.is_kali:
        ui.warn(f"Distribuição detectada: {info.pretty_name}. O programa foi feito para o Kali Linux.")
    if not info.is_xfce:
        ui.warn(f"Ambiente gráfico detectado: {info.desktop or 'nenhum'}. A versão 1.0 suporta apenas XFCE.")
    if not info.xfconf_ok:
        ui.error("xfconf-query indisponível: as alterações não funcionarão fora de uma sessão XFCE.")


def help_screen() -> None:
    ui.header("Ajuda")
    ui.console.print(f"""[accent]{APP_NAME}[/] v{__version__}

  [key]Templates prontos[/]           aplica um tema completo (verifica dependências antes).
  [key]Customização personalizada[/]  altera um componente por vez (cores em HEX, ex.: #FFD000).
  [key]Restaurar configurações[/]     volta ao estado original ou a qualquer backup.
  [key]Gerenciar templates[/]         importa, exporta, atualiza e remove templates.

  • Toda alteração cria um backup antes e é verificada depois.
  • Se algo falhar no meio, as mudanças são desfeitas automaticamente.
  • Apenas arquivos e propriedades alterados pelo programa são restaurados.
  • sudo só é pedido quando necessário (instalar pacotes, nome exibido do usuário).
  • Use [accent]--dry-run[/] para simular sem alterar nada. Veja [accent]--help[/] para o modo de linha de comando.
  • Ctrl+C em uma pergunta volta ao menu anterior.""")


def run(app: App) -> None:
    ui.banner(app.dry_run)
    startup_checks(app)
    handlers = {"01": templates_menu.run, "02": custom_menu.run, "03": restore_menu.run,
                "04": manage_menu.run, "05": system_menu.run}
    while True:
        try:
            key = ui.menu("Kali Linux Theme Customizer", MAIN_OPTIONS, back_label="Sair")
            if key == "00":
                ui.console.print("\n[accent]Até logo![/]\n")
                return
            if key == "99":
                help_screen()
                ui.pause()
            else:
                handlers[key](app)
            ui.banner(app.dry_run)
        except KeyboardInterrupt:
            ui.console.print()
            ui.info("Voltando ao menu principal (use [00] para sair).")
        except ui.Back:
            continue
