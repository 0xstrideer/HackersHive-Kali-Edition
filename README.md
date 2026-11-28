# Kali Linux Theme Customizer

Gerenciador de temas e personalização visual do **Kali Linux (XFCE)**, executado pelo terminal.
Aplique templates prontos, personalize cada componente individualmente, exporte seu visual como
template e **restaure tudo com segurança**: toda alteração cria um backup antes e é verificada depois.

```
[01] Templates prontos          [04] Gerenciar templates
[02] Customização personalizada [05] Informações do sistema
[03] Restaurar configurações    [00] Sair
```

## Recursos

- **Templates prontos**: Clean, Yellow Theme e HackersHive, com detalhes, pré-visualização,
  lista de componentes alterados, verificação de dependências e simulação (dry-run).
- **Customização individual**: tema GTK e cor de destaque, terminal (cores HEX, paleta, fonte,
  transparência), ícones, ícone do menu, painel (cor, transparência, tamanho, posição), prompt,
  papel de parede, janelas, fontes, cursor.
- **Backup e restauração**: configurações originais, último backup, backup específico, histórico.
  Restaura **somente** o que o programa alterou; nunca apaga `~/.config`.
- **Gerenciar templates**: importar (pasta, `.zip`, `.tar.gz`), atualizar, remover, exportar a
  personalização atual como template e empacotar em `.zip` para compartilhar.
- **Informações do sistema**: distribuição, ambiente gráfico, versão do XFCE, dependências e
  compatibilidade de cada template.
- **Modo linha de comando** para automação.

## Instalação

Requisitos: Kali Linux com XFCE, Python 3.10+.

```bash
git clone https://github.com/<seu-usuario>/Kali-Linux-Theme-Customizer.git
cd Kali-Linux-Theme-Customizer
./install.sh            # cria .venv e instala rich + questionary (sem sudo)
# ou
./install.sh --system   # usa python3-rich e python3-questionary do apt (pede sudo)
```

O instalador cria o comando `kali-theme-customizer` em `~/.local/bin`.

Sem instalador:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

## Uso

```bash
kali-theme-customizer                 # interface interativa
kali-theme-customizer --dry-run       # interface em modo simulação (não altera nada)
kali-theme-customizer --list          # lista templates
kali-theme-customizer --apply clean   # aplica um template (pede confirmação; -y para não pedir)
kali-theme-customizer --backups       # lista backups
kali-theme-customizer --restore last  # desfaz a última operação
kali-theme-customizer --restore original          # volta ao estado anterior à 1ª personalização
kali-theme-customizer --restore backup_20261128_001
kali-theme-customizer --info          # informações do sistema
```

Nos menus, digite o número da opção. Em perguntas, **Ctrl+C** volta ao menu anterior.
Cores são informadas em HEX (`#FFD000`).

> **QTerminal** (terminal padrão do Kali) regrava suas preferências ao ser fechado. Depois de
> alterar o terminal, feche todas as janelas do QTerminal; se o esquema não aparecer, aplique o
> terminal novamente a partir de outro terminal (ex.: xfce4-terminal).

## Segurança e privilégios

- Roda como usuário comum; **recusa rodar como root**.
- `sudo` só é pedido, com explicação e confirmação, para: instalar pacotes via apt, alterar o nome
  exibido do usuário (`usermod`, template HackersHive) e etapas opcionais marcadas como de sistema.
- Arquivos só são alterados dentro de `$HOME` e da pasta de dados do programa (caminhos validados).
- Arquivos como `~/.zshrc` e `gtk.css` nunca são reescritos: o programa mantém **blocos
  gerenciados** (`# >>> KTC:PROMPT BEGIN ...`) e chaves INI individuais, preservando o resto.
- Pacotes de templates importados são extraídos com proteção contra `..`, caminhos absolutos e links.
- Instaladores externos de templates (ex.: tema Colloid via `git clone`) só rodam após confirmação,
  mostrando o repositório e o comando.

## Backup e restauração

Antes de cada operação o programa:

1. identifica exatamente as propriedades xfconf e arquivos que serão alterados;
2. registra os valores atuais (e copia arquivos substituídos por inteiro);
3. registra data, operação e template;
4. aplica as alterações (se algo falhar, **desfaz automaticamente**);
5. verifica se cada valor final é o esperado e mostra o relatório.

| Tipo | Significado |
|------|-------------|
| **Configurações originais** | Para cada item, o estado registrado na **primeira** vez em que o programa o alterou. Nunca é sobrescrito. |
| **Backup específico** | Estado dos itens imediatamente **antes** de uma operação. Restaurar = desfazer aquela operação. |
| **Backup de segurança** | Criado automaticamente antes de cada restauração, para que ela também possa ser desfeita. |

Os dados ficam em `~/.local/share/kali-theme-customizer/` (`backups/`, `templates/`, `assets/`,
`state.json`, `config.json`; histórico em `backups/history.jsonl`).

## Templates

Cada template é uma pasta com `manifest.json`. Novas pastas em `templates/` (ou importadas pelo
menu) são reconhecidas automaticamente, sem alterar o código.

```
templates/meu-tema/
├── manifest.json
├── wallpaper/fundo.png
└── assets/icone.svg
```

```json
{
  "schema": 1,
  "id": "meu-tema",
  "name": "Meu Tema",
  "version": "1.0.0",
  "description": "Tema escuro com detalhes verdes",
  "author": "Você",
  "desktop": ["xfce"],
  "preview": "wallpaper/fundo.png",
  "requires": { "commands": ["xfconf-query"], "packages": ["papirus-icon-theme"] },
  "setup": [],
  "settings": {
    "appearance": { "gtk_theme": ["Meu-GTK", "Kali-Dark"], "extra_css": "assets/extra.css" },
    "icons":      { "icon_theme": ["Papirus-Dark", "Flat-Remix-Blue-Dark"] },
    "cursor":     { "theme": "Adwaita", "size": 24 },
    "windows":    { "theme": ["Kali-Dark"], "button_layout": "O|HMC", "title_alignment": "center" },
    "fonts":      { "interface": "Cantarell 11", "monospace": "Fira Code 11", "window_title": "Cantarell Bold 10" },
    "wallpaper":  { "image": "wallpaper/fundo.png", "style": "zoomed" },
    "panel":      { "background": "#0A0F0A", "opacity": 95, "size": 30, "position": "top" },
    "menu":       { "icon": "assets/icone.svg", "show_title": false, "accent": "#00E676",
                    "accent_background": "#0A0F0A", "avatar": "assets/icone.svg" },
    "terminal":   { "scheme_name": "MeuTema", "background": "#0A0F0A", "foreground": "#E0E0E0",
                    "cursor": "#00E676", "palette": ["#000000", "... 16 cores ..."],
                    "font": "Fira Code 11", "opacity": 95 },
    "prompt":     { "label": "{user}㉿{host}", "style": "two_line", "frame_color": "#00E676",
                    "label_color": "#FFFFFF", "path_color": "#00E676", "symbol_color": "#00E676" }
  }
}
```

Regras principais (validadas antes de aplicar, ver `core/manifest.py`):

- Todas as seções e campos são opcionais; só o que estiver no manifesto é alterado.
- Temas (`gtk_theme`, `icon_theme`, `cursor.theme`, `windows.theme`) aceitam **lista de
  alternativas**: o primeiro instalado é usado; se nenhum estiver, o item é ignorado com aviso
  ou instalado por uma etapa de `setup` que o forneça (`provides`).
- Arquivos são relativos à pasta do template (sem `..`) e precisam existir.
- Cores em HEX; `palette` com exatamente 16 cores; fontes no formato `"Família Tamanho"`.
- `prompt.label` aceita `{user}`, `{host}` e caracteres seguros (sem `$`, aspas, `%`, crase).
- `wallpaper.style`: `none`, `centered`, `tiled`, `stretched`, `scaled`, `zoomed`, `spanning`.
- `panel.position`: `top` ou `bottom`.
- `menu.display_name` altera o nome do usuário exibido no menu (exige sudo e confirmação).
- `setup[]`: instaladores externos via git (`repo` https, `run` relativo ao repositório,
  `packages` apt necessários, `sudo`, `optional`, `revert_hint`). Etapas com `sudo` alteram o
  sistema e **não** são desfeitas pelo menu Restaurar.

### Templates incluídos

| Template | Descrição | Recursos externos |
|----------|-----------|-------------------|
| **Clean** | Escuro, minimalista, ícones padrão do Kali, terminal limpo | nenhum |
| **Yellow Theme** | Amarelo e preto, Papirus, detalhes amarelos no menu e painel | Colloid (opcional, via git), `papirus-icon-theme` |
| **HackersHive** | Identidade HackersHive: hexágonos, prompt `hackers㉿hive`, avatar e nome no menu | Colloid, `papirus-icon-theme`, pastas amarelas Papirus (opcional, sudo) |

Sem o Colloid instalado, Yellow e HackersHive usam `Kali-Dark` como alternativa.

## Arquitetura

```
main.py                    Ponto de entrada (interface interativa e linha de comando)
core/                      Lógica (não depende de Rich/Questionary; testável)
  app.py                   Monta e conecta os gerenciadores
  context.py               Env: runner, xfconf, HOME, pasta de dados, dry-run, validação de caminhos
  runner.py                Execução de comandos sem shell; sudo só quando pedido
  xfconf.py                Cliente tipado do xfconf-query (get/set/reset/list)
  textedit.py              Blocos gerenciados e edição de chaves INI preservando o arquivo
  actions.py               Ações atômicas + handlers de captura/restauração por tipo de alvo
  engine.py                Plan + Engine: backup → aplicar → verificar, rollback automático
  backup_manager.py        Backups, configurações originais, histórico, retenção
  restore_manager.py       Restauração (original, último, específico) com backup de segurança
  system.py                Distribuição, ambiente gráfico, XFCE, dependências, apt assistido
  desktop_manager.py       GTK, ícones, cursor, xfwm4, fontes, painel, menu, avatar, gtk.css
  terminal_manager.py      QTerminal e xfce4-terminal: cores, fonte, transparência
  prompt_manager.py        Prompt zsh/bash com validação contra injeção
  wallpaper_manager.py     Papel de parede em todos os monitores/áreas de trabalho
  manifest.py              Schema e validação dos manifestos
  theme_manager.py         Descoberta, verificação, instalação (setup) e plano dos templates
  template_store.py        Importar, exportar, atualizar e remover templates do usuário
  config_manager.py        Preferências (config/defaults.json + usuário) e estado aplicado
interface/                 Interface de terminal
  ui.py, colors.py         Banner, menus numerados, perguntas, mensagens, tabelas, paleta
  flows.py                 Pré-visualizar/confirmar/aplicar e relatórios
  menu.py                  Menu principal e ajuda
  templates_menu.py        [01] Templates prontos
  custom_menu.py           [02] Customization Center
  restore_menu.py          [03] Restaurar configurações
  manage_menu.py           [04] Gerenciar templates
  system_menu.py           [05] Informações do sistema
templates/                 Templates embutidos (clean, yellow, hackershive)
assets/banners/            Banner do terminal
config/defaults.json       Preferências padrão
tests/                     Testes (unittest)
legacy/hackers-hive.sh     Script original que deu origem ao projeto (referência)
```

Para adicionar um novo componente: crie métodos que retornem `Action`s num gerenciador do
`core/`, uma regra no `SECTIONS` de `core/manifest.py` e o mapeamento em
`ThemeManager.add_settings`. Backup, verificação, rollback e restauração já funcionam para
qualquer ação baseada em xfconf, arquivo, bloco gerenciado ou chave INI.

## Testes

```bash
python3 -m unittest discover -s tests -t .
```

Os testes usam um xfconf em memória e um `HOME` temporário: não alteram o seu sistema. Cobrem
backup, restauração (original/último/segurança), rollback em falha, preservação de edições do
usuário, validação de manifestos, injeção no prompt, importação segura de pacotes e exportação.

## Configuração

`~/.local/share/kali-theme-customizer/config.json` (opcional) sobrescreve `config/defaults.json`:

| Chave | Padrão | Descrição |
|-------|--------|-----------|
| `panel_id` | `null` (primeiro painel) | Painel alterado pelos templates, ex.: `"panel-2"` |
| `backup_keep` | `50` | Quantos backups manter (originais nunca são apagados) |
| `terminals` | `null` (detectar) | Ex.: `["qterminal"]` para alterar só o QTerminal |

## Roadmap

- Pré-visualização renderizada dos templates no terminal
- Suporte a KDE Plasma e GNOME (o campo `desktop` do manifesto já prevê isso)
- Prompt do root (`/root/.zshrc`) com confirmação de sudo
- Verificação de integridade (hash) dos arquivos dos templates
- Compatibilidade entre versões de schema

## Script legado

`legacy/hackers-hive.sh` é o script original do visual HackersHive. Se você já o executou, ele
deixou blocos `HACKERS-HIVE-BEGIN/END` em `~/.config/gtk-3.0/gtk.css` e
`HACKERS-HIVE-PROMPT-BEGIN/END` em `~/.zshrc`, que este programa **não** remove automaticamente
(estão fora do seu escopo). Apague-os manualmente se quiser evitar conflitos.

## Licença

[MIT](LICENSE)
