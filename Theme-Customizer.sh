#!/usr/bin/env bash

set -uo pipefail

VERSION="1.0.0"
AUTHOR="0xstrideer"
GITHUB="https://github.com/0xstrideer"

SELF="$(readlink -f "${BASH_SOURCE[0]}")"
DIR="$(dirname "$SELF")"
ASSETS="$DIR/assets"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/hackers-hive-theme"
BACKUP="$DATA/backup"

GTK_THEME="Colloid-Yellow-Dark"
FALLBACK_THEME="Kali-Dark"
ICON_THEME="Papirus-Dark"
SCHEME="WhiteOnBlack"   # esquema que já vem com o QTerminal
DISPLAY_NAME="Hackers Hive"
WALLPAPER="$DATA/wallpaper-hackers-hive.png"
ICON="$DATA/icon-hackers-hive.jpg"
GTK_CSS="$HOME/.config/gtk-3.0/gtk.css"
QT_INI="$HOME/.config/qterminal.org/qterminal.ini"
PACKAGES=(git sassc libglib2.0-dev-bin papirus-icon-theme xfce4-whiskermenu-plugin)

Y=$'\e[38;2;255;193;7m'; W=$'\e[1;97m'; G=$'\e[1;32m'; E=$'\e[1;31m'; D=$'\e[2m'; R=$'\e[0m'

ok()      { printf '  %s[OK]%s %s\n' "$G" "$R" "$*"; }
warn()    { printf '  %s[!]%s %s\n' "$Y" "$R" "$*"; }
err()     { printf '  %s[ERRO]%s %s\n' "$E" "$R" "$*"; }
step()    { printf '\n%s[%s]%s %s\n' "$Y" "$1" "$R" "$2"; }
confirm() { local a; read -rp "  $1 [y/N] " a; [[ ${a,,} == y* || ${a,,} == s* ]]; }
keep_sudo_alive() {  # mantém a senha do sudo válida até o fim da instalação (não pede de novo)
  ( while kill -0 "$$" 2> /dev/null; do sudo -n true 2> /dev/null; sleep 50; done ) &
  disown
}
pause()   { read -rp $'\n  Pressione Enter para continuar...' _; }

# ------------------------------------------------------------------ xfconf
xf_get() {  # canal propriedade -> valores (um por linha); falha se não existir
  local out
  out=$(xfconf-query -c "$1" -p "$2" 2>/dev/null) || return 1
  if [[ $out == "Value is an array"* ]]; then tail -n +3 <<<"$out"; else printf '%s\n' "$out"; fi
}

xf_set() {  # canal propriedade tipo valor [valor...]  (mais de um valor = array)
  local ch=$1 prop=$2 type=$3; shift 3
  local args=(-c "$ch" -p "$prop" -n)
  (( $# > 1 )) && args+=(-a)
  local v; for v in "$@"; do args+=(-t "$type" -s "$v"); done
  xfconf-query "${args[@]}"
}

panel_id() {
  xfconf-query -c xfce4-panel -p /panels 2>/dev/null | awk '/^[0-9]+$/{print "panel-"$1; exit}' | grep . \
    || echo panel-1
}

menu_plugin() {  # /plugins/plugin-N do Whisker Menu (ou Applications Menu)
  local p
  for p in $(xfconf-query -c xfce4-panel -l 2>/dev/null | grep -E '^/plugins/plugin-[0-9]+$'); do
    case $(xfconf-query -c xfce4-panel -p "$p" 2>/dev/null) in
      whiskermenu|applicationsmenu) echo "$p"; return ;;
    esac
  done
}

wallpaper_properties() {
  # Propriedades "last-image" de cada monitor conectado e área de trabalho, mais as que já existem.
  # (Só alterar as existentes falhava quando o monitor ativo tinha outro nome, ex.: monitorVirtual-1.)
  local count monitor ws
  count=$(xf_get xfwm4 /general/workspace_count) || count=4
  {
    xfconf-query -c xfce4-desktop -l 2> /dev/null | grep '/last-image$'
    for monitor in $(xrandr --listmonitors 2> /dev/null | awk 'NR > 1 {print $NF}'); do
      for (( ws = 0; ws < count; ws++ )); do
        echo "/backdrop/screen0/monitor$monitor/workspace$ws/last-image"
      done
    done
  } | sort -u
}

tracked_properties() {  # "canal propriedade tipo" de tudo que o tema altera no xfconf
  local panel menu p
  panel=$(panel_id); menu=$(menu_plugin)
  echo "xsettings /Net/ThemeName string"
  echo "xsettings /Net/IconThemeName string"
  echo "xfwm4 /general/theme string"
  echo "xfce4-panel /panels/$panel/background-style uint"
  echo "xfce4-panel /panels/$panel/background-rgba double"
  for p in $(wallpaper_properties); do
    echo "xfce4-desktop $p string"
    echo "xfce4-desktop ${p%/last-image}/image-style int"
  done
  if [[ -n $menu ]]; then
    echo "xfce4-panel $menu/button-icon string"
    echo "xfce4-panel $menu/show-button-title bool"
  fi
}

# ---------------------------------------------------- arquivos de texto
strip_blocks() {  # arquivo [sudo] — remove o bloco HackersHive e blocos de versões antigas (KTC)
  local file=$1 s=${2:-} tmp
  $s test -f "$file" || return 0
  tmp=$(mktemp)
  $s cat "$file" | awk '
    /HACKERS-HIVE(-PROMPT)?-BEGIN/ || />>> KTC:.* BEGIN/ { skip = 1; next }
    skip && (/HACKERS-HIVE(-PROMPT)?-END/ || /<<< KTC:.* END/) { skip = 0; next }
    !skip' > "$tmp"
  $s tee "$file" < "$tmp" > /dev/null
  rm -f "$tmp"
}

add_block() {  # arquivo início fim conteúdo [sudo]
  local file=$1 begin=$2 end=$3 content=$4 s=${5:-}
  $s mkdir -p "$(dirname "$file")"
  $s touch "$file"
  [[ -n $($s tail -c1 "$file") ]] && echo | $s tee -a "$file" > /dev/null
  printf '%s\n%s\n%s\n' "$begin" "$content" "$end" | $s tee -a "$file" > /dev/null
}

# ------------------------------------------------------------- QTerminal
qt_get() { grep -s '^colorScheme=' "$QT_INI" | head -n1 | cut -d= -f2-; }

qt_set() {  # nome do esquema ("" = remover e usar o padrão do Kali)
  mkdir -p "$(dirname "$QT_INI")"; touch "$QT_INI"
  if grep -q '^colorScheme=' "$QT_INI"; then
    if [[ -n $1 ]]; then sed -i "s|^colorScheme=.*|colorScheme=$1|" "$QT_INI"
    else sed -i '/^colorScheme=/d' "$QT_INI"; fi
  elif [[ -n $1 ]]; then
    grep -q '^\[General\]' "$QT_INI" || printf '[General]\n' >> "$QT_INI"
    sed -i "/^\[General\]/a colorScheme=$1" "$QT_INI"
  fi
}

qt_apply() {
  # O QTerminal regrava o qterminal.ini ao ser fechado, desfazendo a troca de esquema
  # (era a causa do fundo branco). Por isso, aplica agora e de novo quando todas as
  # janelas do QTerminal abertas forem fechadas.
  qt_set "$1"
  if pgrep -x -u "$USER" qterminal > /dev/null; then
    pkill -u "$USER" -f 'qt-scheme-after-exit' 2> /dev/null
    nohup bash "$SELF" --qt-scheme-after-exit "$1" > /dev/null 2>&1 &
    disown
    warn "Feche TODAS as janelas do terminal e abra de novo para ver as cores."
  fi
}

# -------------------------------------------------------------- usuário
gecos()      { getent passwd "$USER" | cut -d: -f5; }
set_gecos()  { [[ $(gecos) == "$1" ]] || sudo usermod -c "$1" "$USER"; }

restart_panel() { xfce4-panel -r > /dev/null 2>&1 || true; }

# ----------------------------------------------------------- backup
looks_customized() {  # restos de uma instalação anterior (este script, script antigo ou versão Python)
  grep -qs -e 'HACKERS-HIVE' -e 'KTC:' "$GTK_CSS" "$HOME/.zshrc" && return 0
  [[ $(gecos | cut -d, -f1) == "$DISPLAY_NAME" ]] && return 0
  [[ $(xf_get xsettings /Net/ThemeName) == "$GTK_THEME" ]]
}

is_theme_value() {  # valor colocado por uma instalação anterior? (então salva o padrão do Kali)
  local dirty=$1 prop=$2 value=$3
  [[ $value == *hackers-hive* || $value == *Colloid-Yellow* || $value == *kali-theme-customizer* ]] && return 0
  (( dirty )) && [[ $prop == /Net/IconThemeName || $prop == */background-* || $prop == */*button* ]]
}

save_default() {
  if [[ -f $BACKUP/saved-at ]]; then
    ok "Padrão original já estava salvo ($(cat "$BACKUP/saved-at")); será mantido."
    return
  fi
  mkdir -p "$BACKUP"
  local dirty=0 ch prop type values name scheme
  if looks_customized; then
    dirty=1
    warn "Restos de uma personalização anterior encontrados: para eles será salvo o padrão do Kali."
  fi

  : > "$BACKUP/xfconf.tsv"
  while read -r ch prop type; do
    if values=$(xf_get "$ch" "$prop") && ! is_theme_value "$dirty" "$prop" "$values"; then
      printf '%s\t%s\t%s\tset\t%s\n' "$ch" "$prop" "$type" "$(paste -sd';' <<<"$values")"
    else
      printf '%s\t%s\t%s\tunset\t\n' "$ch" "$prop" "$type"   # sem valor = padrão do sistema (Kali)
    fi
  done < <(tracked_properties) >> "$BACKUP/xfconf.tsv"

  [[ -f $HOME/.face ]] && (( ! dirty )) && cp "$HOME/.face" "$BACKUP/face"
  [[ -e $GTK_CSS ]] || touch "$BACKUP/gtk-css-absent"

  name=$(gecos)
  if [[ ${name%%,*} == "$DISPLAY_NAME" ]]; then  # nome de instalação anterior: volta ao vazio (mostra o login)
    if [[ $name == *,* ]]; then name=",${name#*,}"; else name=""; fi
  fi
  printf '%s' "$name" > "$BACKUP/gecos"

  scheme=$(qt_get)
  [[ $scheme == HackersHive || $scheme == KTC-* ]] && scheme=""   # esquemas de versões antigas
  printf '%s' "$scheme" > "$BACKUP/qterminal-scheme"

  date '+%d/%m/%Y %H:%M' > "$BACKUP/saved-at"
  ok "Padrão atual salvo em $BACKUP"
}

# ================================================================ instalar
install_theme() {
  clear; banner
  printf '  %sInstalar o Hackers Hive%s\n\n' "$W" "$R"
  local row line="──────────────────────┬─────────────────────────────────────────────────"
  printf '  %s┌%s┐%s\n' "$Y" "$line" "$R"
  printf '  %s│%s %s%-20s%s %s│%s %s%-47s%s %s│%s\n' \
    "$Y" "$R" "$W" "Componente" "$R" "$Y" "$R" "$W" "O que muda" "$R" "$Y" "$R"
  printf '  %s├%s┤%s\n' "$Y" "${line//┬/┼}" "$R"
  for row in \
    "Tema e janelas|Colloid amarelo escuro" \
    "Ícones|Papirus-Dark com pastas amarelas" \
    "Papel de parede|Hackers Hive" \
    "Painel|Fundo preto, relógio e textos em amarelo" \
    "Menu|Bordas amarelas, ícone e nome Hackers Hive" \
    "Terminal|Esquema WhiteOnBlack (fundo preto)" \
    "Prompt|hackers㉿hive"; do
    # printf conta bytes: compensa acentos/símbolos para alinhar a tabela
    local a=${row%%|*} b=${row#*|}
    local pa=$(( 20 + $(printf '%s' "$a" | wc -c) - ${#a} )) pb=$(( 47 + $(printf '%s' "$b" | wc -c) - ${#b} ))
    [[ $b == *㉿* ]] && (( pb-- ))  # ㉿ ocupa 2 colunas no terminal
    printf "  %s│%s %-${pa}s %s│%s %-${pb}s %s│%s\n" "$Y" "$R" "$a" "$Y" "$R" "$b" "$Y" "$R"
  done
  printf '  %s└%s┘%s\n\n' "$Y" "${line//┬/┴}" "$R"
  printf '  %sUm backup do seu visual atual é salvo antes de qualquer mudança.%s\n\n' "$D" "$R"
  confirm "Instalar o tema?" || return
  echo
  echo "  Digite sua senha para continuar (usada para instalar pacotes e ajustar o menu):"
  if ! sudo -v; then
    err "Senha não confirmada; instalação cancelada."
    return
  fi
  keep_sudo_alive

  step "1/8" "Salvando o padrão atual"
  save_default

  step "2/8" "Dependências"
  local missing=() p
  for p in "${PACKAGES[@]}"; do dpkg -s "$p" > /dev/null 2>&1 || missing+=("$p"); done
  if (( ${#missing[@]} )); then
    sudo apt-get update && sudo apt-get install -y "${missing[@]}" || warn "Falha ao instalar: ${missing[*]}"
  else
    ok "Já instaladas."
  fi

  step "3/8" "Tema GTK Colloid amarelo"
  local theme=$GTK_THEME work
  if [[ -d $HOME/.themes/$GTK_THEME || -d $HOME/.local/share/themes/$GTK_THEME ]]; then
    ok "Já instalado."
  else
    work=$(mktemp -d)
    if git clone -q --depth 1 https://github.com/vinceliuice/Colloid-gtk-theme.git "$work/colloid" \
        && (cd "$work/colloid" && ./install.sh -t yellow -c dark --tweaks black > /dev/null); then
      ok "Instalado em ~/.themes."
    else
      theme=$FALLBACK_THEME
      warn "Não foi possível instalar o Colloid; usando $FALLBACK_THEME."
    fi
    rm -rf "$work"
  fi

  step "4/8" "Pastas amarelas (Papirus)"
  if [[ -f $BACKUP/papirus-folders ]]; then
    ok "Já aplicadas."
  elif { [[ -d $DATA/papirus-folders ]] || git clone -q --depth 1 \
          https://github.com/PapirusDevelopmentTeam/papirus-folders.git "$DATA/papirus-folders"; } \
       && sudo "$DATA/papirus-folders/papirus-folders" -C yellow --theme "$ICON_THEME" > /dev/null; then
    touch "$BACKUP/papirus-folders"
    ok "Pastas amarelas aplicadas."
  else
    warn "Não foi possível colorir as pastas."
  fi

  step "5/8" "Tema, ícones e janelas"
  xf_set xsettings /Net/ThemeName string "$theme"
  xf_set xsettings /Net/IconThemeName string "$ICON_THEME"
  xf_set xfwm4 /general/theme string "$theme"
  ok "$theme / $ICON_THEME"

  step "6/8" "Painel, menu e relógio"
  local panel menu
  panel=$(panel_id); menu=$(menu_plugin)
  xf_set xfce4-panel "/panels/$panel/background-style" uint 1
  xf_set xfce4-panel "/panels/$panel/background-rgba" double 0.02 0.02 0.02 1.0
  mkdir -p "$DATA"
  cp "$ASSETS/icon-hackers-hive.jpg" "$ICON"
  strip_blocks "$GTK_CSS"
  add_block "$GTK_CSS" "/* HACKERS-HIVE-BEGIN */" "/* HACKERS-HIVE-END */" "$(cat <<'EOF'
#whiskermenu-window { background-color: #050505; border: 2px solid #FFC107; border-radius: 12px; }
#whiskermenu-window entry { background-color: #050505; color: #ffffff; border: 2px solid #FFC107; border-radius: 14px; }
#whiskermenu-window treeview:selected, #whiskermenu-window row:selected, #whiskermenu-window button:checked {
  background-color: rgba(255,193,7,0.25); color: #FFC107; }
#whiskermenu-window button:hover { background-color: rgba(255,193,7,0.15); }
.xfce4-panel button:checked, .xfce4-panel .toggle:checked { color: #FFC107; border-bottom: 2px solid #FFC107; }
.xfce4-panel label { color: #FFC107; }
EOF
)"
  if [[ -n $menu ]]; then
    xf_set xfce4-panel "$menu/button-icon" string "$ICON"
    xf_set xfce4-panel "$menu/show-button-title" bool false
  else
    warn "Menu Whisker não encontrado no painel."
  fi
  cp "$ICON" "$HOME/.face" && chmod 644 "$HOME/.face"
  local current rest
  current=$(gecos); rest=${current#*,}; [[ $current == *,* ]] || rest=""
  set_gecos "$DISPLAY_NAME${rest:+,$rest}" && ok "Nome exibido: $DISPLAY_NAME" || warn "Nome exibido não alterado."

  step "7/8" "Papel de parede"
  cp "$ASSETS/wallpaper-hackers-hive.png" "$WALLPAPER"
  local prop found=0
  for prop in $(wallpaper_properties); do
    xf_set xfce4-desktop "$prop" string "$WALLPAPER"
    xf_set xfce4-desktop "${prop%/last-image}/image-style" int 5
    found=1
  done
  xfdesktop --reload > /dev/null 2>&1 &
  (( found )) && ok "Aplicado." || warn "Nenhum monitor encontrado (xrandr/xfdesktop)."

  step "8/8" "Terminal e prompt"
  qt_apply "$SCHEME"
  local prompt
  prompt=$(cat <<'EOF'
setopt prompt_subst
PROMPT=$'%F{178}┌──${debian_chroot:+($debian_chroot)─}${VIRTUAL_ENV:+($VIRTUAL_ENV)─}(%B%F{220}hackers㉿hive%b%F{178})-[%B%F{reset}%(6~.%-1~/…/%4~.%5~)%b%F{178}]\n└─%B%F{220}%(#.#.$)%b%F{reset} '
EOF
)
  strip_blocks "$HOME/.zshrc"
  strip_blocks "$HOME/.bashrc"
  add_block "$HOME/.zshrc" "# HACKERS-HIVE-PROMPT-BEGIN" "# HACKERS-HIVE-PROMPT-END" "$prompt"
  if confirm "Aplicar o prompt também no terminal root (requer sudo)?"; then
    strip_blocks /root/.zshrc sudo
    add_block /root/.zshrc "# HACKERS-HIVE-PROMPT-BEGIN" "# HACKERS-HIVE-PROMPT-END" "$prompt" sudo \
      && touch "$BACKUP/root-prompt"
  fi
  ok "Prompt hackers㉿hive configurado."

  restart_panel
  printf '\n  %sHackers Hive instalado!%s Abra um novo terminal; se algo não atualizar, faça logout e login.\n' "$G" "$R"
}

# ========================================================== novo backup
create_backup() {
  clear; banner
  printf '  %sCriar novo backup%s\n\n' "$W" "$R"
  echo "  Salva o visual atual do seu Kali como o backup usado em \"Restaurar Backup\"."
  if [[ -f $BACKUP/saved-at ]]; then
    warn "Já existe um backup de $(cat "$BACKUP/saved-at"); ele será substituído pelo novo."
  fi
  if looks_customized; then
    warn "O tema Hackers Hive está aplicado agora: para os itens do tema será salvo o padrão do Kali."
  fi
  confirm "Criar o novo backup?" || return
  # mantém os registros do que o tema mudou no sistema (pastas Papirus, prompt do root)
  local keep flag
  keep=$(mktemp -d)
  for flag in papirus-folders root-prompt; do
    [[ -f $BACKUP/$flag ]] && cp "$BACKUP/$flag" "$keep/"
  done
  rm -rf "$BACKUP"
  save_default
  cp "$keep"/* "$BACKUP/" 2> /dev/null
  rm -rf "$keep"
}

# ============================================================== restaurar
restore_default() {
  clear; banner
  printf '  %sRestaurar Backup%s\n\n' "$W" "$R"
  if [[ ! -f $BACKUP/saved-at ]]; then
    warn "Nenhum backup encontrado: instale o tema ou crie um backup primeiro."
    return
  fi
  echo "  Restaura o visual salvo no backup de $(cat "$BACKUP/saved-at")."
  confirm "Continuar?" || return

  local ch prop type state values arr
  while IFS=$'\t' read -r ch prop type state values; do
    if [[ $state == set ]]; then
      IFS=';' read -ra arr <<<"$values"
      (( ${#arr[@]} )) || arr=("")
      xf_set "$ch" "$prop" "$type" "${arr[@]}"
    else
      xfconf-query -c "$ch" -p "$prop" -r 2> /dev/null
    fi
  done < "$BACKUP/xfconf.tsv"
  # telas que não estavam no backup mas ficaram com o papel de parede do tema: volta ao padrão do Kali
  for prop in $(wallpaper_properties); do
    grep -qF "	$prop	" "$BACKUP/xfconf.tsv" && continue
    if [[ $(xf_get xfce4-desktop "$prop") == *hackers-hive* ]]; then
      xfconf-query -c xfce4-desktop -p "$prop" -r 2> /dev/null
      xfconf-query -c xfce4-desktop -p "${prop%/last-image}/image-style" -r 2> /dev/null
    fi
  done
  xfdesktop --reload > /dev/null 2>&1 &
  ok "Tema, ícones, janelas, painel, menu e papel de parede"

  strip_blocks "$GTK_CSS"
  [[ -f $BACKUP/gtk-css-absent && -z $(tr -d '[:space:]' < "$GTK_CSS" 2> /dev/null) ]] && rm -f "$GTK_CSS"
  ok "Bordas do menu e relógio"

  strip_blocks "$HOME/.zshrc"
  strip_blocks "$HOME/.bashrc"
  if [[ -f $BACKUP/root-prompt ]]; then
    strip_blocks /root/.zshrc sudo && rm -f "$BACKUP/root-prompt"
  fi
  ok "Prompt"

  qt_apply "$(cat "$BACKUP/qterminal-scheme")"
  ok "Terminal"

  if [[ -f $BACKUP/face ]]; then cp "$BACKUP/face" "$HOME/.face"; else rm -f "$HOME/.face"; fi
  set_gecos "$(cat "$BACKUP/gecos")" && ok "Avatar e nome exibido" || warn "Nome exibido não restaurado."

  if [[ -f $BACKUP/papirus-folders && -x $DATA/papirus-folders/papirus-folders ]]; then
    sudo "$DATA/papirus-folders/papirus-folders" -D --theme "$ICON_THEME" > /dev/null \
      && rm -f "$BACKUP/papirus-folders" && ok "Cor das pastas"
  fi

  restart_panel
  printf '\n  %sPadrão restaurado!%s Abra um novo terminal; se algo não atualizar, faça logout e login.\n' "$G" "$R"
}

# ================================================================== ajuda
show_help() {
  local choice
  while true; do
    clear; banner
    cat <<EOF
  Personalize seu Kali Linux (XFCE) com a identidade visual da Hackers Hive! 

  Este projeto transforma a aparência do seu sistema com tema preto e amarelo, papel de
  parede personalizado, menu, terminal e o prompt exclusivo ${Y}hackers㉿hive${R}.

  Com apenas alguns passos, você pode instalar o tema completo ou restaurar a
  aparência original do seu Kali. E pode ficar tranquilo! Antes de qualquer alteração, 
  o projeto cria automaticamente um backup das configurações atuais,
  garantindo que você possa voltar ao visual anterior quando quiser!

  ${W}Simples, seguro e reversível.${R}

  ${W}Criador${R}     $AUTHOR
  ${W}GitHub${R}      $GITHUB
  ${W}Versão${R}      $VERSION

EOF
    printf '  %s[1]%s Extra
' "$Y" "$R"
    printf '  %s[0]%s Voltar

' "$Y" "$R"
    read -rp "  Escolha uma opção: " choice
    case $choice in
      1) show_letter ;;
      0) return ;;
      *) err "Opção inválida: digite 1 ou 0."; sleep 1 ;;
    esac
  done
}

show_letter() {
  clear; banner
  printf '  %s── Carta ──────────────────────────────────────────────────────────%s

' "$Y" "$R"
  sed 's/^/  /' "$ASSETS/carta.txt"
  pause
}

# ================================================================== menu
BANNER_HACKERS=(
  '██╗  ██╗ █████╗  ██████╗██╗  ██╗███████╗██████╗ ███████╗'
  '██║  ██║██╔══██╗██╔════╝██║ ██╔╝██╔════╝██╔══██╗██╔════╝'
  '███████║███████║██║     █████╔╝ █████╗  ██████╔╝███████╗'
  '██╔══██║██╔══██║██║     ██╔═██╗ ██╔══╝  ██╔══██╗╚════██║'
  '██║  ██║██║  ██║╚██████╗██║  ██╗███████╗██║  ██║███████║'
  '╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝╚══════╝'
)
BANNER_HIVE=(
  '██╗  ██╗██╗██╗   ██╗███████╗'
  '██║  ██║██║██║   ██║██╔════╝'
  '███████║██║██║   ██║█████╗  '
  '██╔══██║██║╚██╗ ██╔╝██╔══╝  '
  '██║  ██║██║ ╚████╔╝ ███████╗'
  '╚═╝  ╚═╝╚═╝  ╚═══╝  ╚══════╝'
)

banner() {  # "HACKERS" em branco e "HIVE" em amarelo; empilha em terminais estreitos
  local cols i line subtitle="Hackers Hive  ·  Custom Kali Linux theme  ·  v$VERSION"
  cols=$(tput cols 2> /dev/null || echo 80)
  echo
  if (( cols >= 92 )); then
    for i in "${!BANNER_HACKERS[@]}"; do
      printf '  %s%s  %s%s%s
' "$W" "${BANNER_HACKERS[i]}" "$Y" "${BANNER_HIVE[i]}" "$R"
    done
    line=89
  else
    for i in "${!BANNER_HACKERS[@]}"; do printf '  %s%s%s
' "$W" "${BANNER_HACKERS[i]}" "$R"; done
    for i in "${!BANNER_HIVE[@]}"; do printf '  %s%s%s
' "$Y" "${BANNER_HIVE[i]}" "$R"; done
    line=56
  fi
  printf '  %s%s%s
' "$Y" "$(printf '━%.0s' $(seq "$line"))" "$R"
  printf '  %s%*s%s

' "$D" $(( (line + ${#subtitle}) / 2 )) "$subtitle" "$R"
}

preflight() {
  if [[ $EUID -eq 0 ]]; then
    err "Execute como usuário normal (sem sudo). A senha será pedida só quando necessário."
    exit 1
  fi
  if ! command -v xfconf-query > /dev/null || ! xfconf-query -l > /dev/null 2>&1; then
    err "XFCE não encontrado: execute dentro de uma sessão gráfica XFCE do Kali Linux."
    return 1
  fi
}

main_menu() {
  local choice status date time
  while true; do
    clear; banner
    if [[ -f $BACKUP/saved-at ]]; then
      read -r date time < "$BACKUP/saved-at"   # formato: dd/mm/aaaa hh:mm
      status="Último backup em ${Y}${date}${R} às ${Y}${time}${R}"
    else
      status="${D}Nenhum backup criado ainda${R}"
    fi
    printf '  %s\n\n' "$status"
    printf '  %s[1]%s Instalar o Hackers Hive\n' "$Y" "$R"
    printf '  %s[2]%s Restaurar Backup\n' "$Y" "$R"
    printf '  %s[3]%s Criar novo backup\n' "$Y" "$R"
    printf '  %s[4]%s Ajuda\n' "$Y" "$R"
    printf '  %s[0]%s Sair\n\n' "$Y" "$R"
    read -rp "  Escolha uma opção: " choice
    case $choice in
      1) preflight && install_theme; pause ;;
      2) preflight && restore_default; pause ;;
      3) preflight && create_backup; pause ;;
      4) show_help ;;
      0) printf '\n  Até logo!\n\n'; exit 0 ;;
      *) err "Opção inválida: digite 1, 2, 3, 4 ou 0."; sleep 1 ;;
    esac
  done
}

# Chamado em segundo plano por qt_apply: espera o QTerminal fechar e reaplica o esquema.
if [[ ${1:-} == --qt-scheme-after-exit ]]; then
  while pgrep -x -u "$USER" qterminal > /dev/null; do sleep 2; done
  qt_set "${2:-}"
  exit 0
fi

main_menu
