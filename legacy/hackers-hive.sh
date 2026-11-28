#!/usr/bin/env bash
set -e

YELLOW="#FFC107"
WP="$HOME/Pictures/hackers-hive.png"
ICON="$HOME/Pictures/icon-hacker-hive.png"
SCHEME_NAME="HackersHive"
WORK="$(mktemp -d)"

if [ "$(id -u)" -eq 0 ]; then
  echo "Rode como usuário normal, não como root."
  exit 1
fi

echo "[1/9] Dependências"
PKGS="git sassc libglib2.0-dev-bin papirus-icon-theme xfce4-whiskermenu-plugin imagemagick"
MISSING=""
for p in $PKGS; do
  dpkg -s "$p" >/dev/null 2>&1 || MISSING="$MISSING $p"
done
if [ -n "$MISSING" ]; then
  sudo apt update
  sudo apt install -y $MISSING
else
  echo "  Já instaladas."
fi

echo "[2/9] Tema GTK Colloid amarelo"
if [ -d "$HOME/.themes/Colloid-Yellow-Dark" ] || [ -d "$HOME/.local/share/themes/Colloid-Yellow-Dark" ]; then
  echo "  Já instalado."
else
  git clone --depth 1 https://github.com/vinceliuice/Colloid-gtk-theme.git "$WORK/colloid"
  ( cd "$WORK/colloid" && ./install.sh -t yellow -c dark --tweaks black )
fi

echo "[3/9] Pastas amarelas Papirus"
git clone --depth 1 https://github.com/PapirusDevelopmentTeam/papirus-folders.git "$WORK/pf"
( cd "$WORK/pf" && sudo ./papirus-folders -C yellow --theme Papirus-Dark ) || echo "  Não foi possível colorir as pastas."

echo "[4/9] Tema, ícones e janelas"
xfconf-query -c xsettings -p /Net/ThemeName -n -t string -s "Colloid-Yellow-Dark"
xfconf-query -c xsettings -p /Net/IconThemeName -n -t string -s "Papirus-Dark"
xfconf-query -c xfwm4 -p /general/theme -n -t string -s "Colloid-Yellow-Dark"

echo "[5/9] Painel e menu"
xfconf-query -c xfce4-panel -p /panels/panel-1/background-style -n -t int -s 1
xfconf-query -c xfce4-panel -p /panels/panel-1/background-rgba --create -a \
  -t double -s 0.02 -t double -s 0.02 -t double -s 0.02 -t double -s 1.0

mkdir -p "$HOME/.config/gtk-3.0"
GTKCSS="$HOME/.config/gtk-3.0/gtk.css"
touch "$GTKCSS"
sed -i '/HACKERS-HIVE-BEGIN/,/HACKERS-HIVE-END/d' "$GTKCSS"
cat >> "$GTKCSS" <<EOF
/* HACKERS-HIVE-BEGIN */
#whiskermenu-window {
  background-color: #050505;
  border: 2px solid $YELLOW;
  border-radius: 12px;
}
#whiskermenu-window entry {
  background-color: #050505;
  color: #ffffff;
  border: 2px solid $YELLOW;
  border-radius: 14px;
}
#whiskermenu-window treeview:selected,
#whiskermenu-window row:selected,
#whiskermenu-window button:checked {
  background-color: rgba(255,193,7,0.25);
  color: $YELLOW;
}
#whiskermenu-window button:hover {
  background-color: rgba(255,193,7,0.15);
}
.xfce4-panel button:checked,
.xfce4-panel .toggle:checked {
  color: $YELLOW;
  border-bottom: 2px solid $YELLOW;
}
.xfce4-panel label {
  color: $YELLOW;
}
/* HACKERS-HIVE-END */
EOF

echo "[6/9] Wallpaper"
if [ -f "$WP" ]; then
  for p in $(xfconf-query -c xfce4-desktop -l | grep 'last-image$'); do
    xfconf-query -c xfce4-desktop -p "$p" -s "$WP"
  done
  echo "  Aplicado: $WP"
else
  echo "  Não encontrado: $WP"
fi

echo "[7/9] Prompt do terminal (usuário e root)"
PBLOCK="$(mktemp)"
cat > "$PBLOCK" <<'EOF'
# HACKERS-HIVE-PROMPT-BEGIN
setopt prompt_subst
PROMPT=$'%F{178}┌──${debian_chroot:+($debian_chroot)─}${VIRTUAL_ENV:+($VIRTUAL_ENV)─}(%B%F{220}hackers㉿hive%b%F{178})-[%B%F{reset}%(6~.%-1~/…/%4~.%5~)%b%F{178}]\n└─%B%F{220}%(#.#.$)%b%F{reset} '
# HACKERS-HIVE-PROMPT-END
EOF

ZRC="$HOME/.zshrc"
touch "$ZRC"
[ -f "$ZRC.bak-hive" ] || cp "$ZRC" "$ZRC.bak-hive"
sed -i '/HACKERS-HIVE-PROMPT-BEGIN/,/HACKERS-HIVE-PROMPT-END/d' "$ZRC"
cat "$PBLOCK" >> "$ZRC"

sudo touch /root/.zshrc
sudo sh -c '[ -f /root/.zshrc.bak-hive ] || cp /root/.zshrc /root/.zshrc.bak-hive'
sudo sed -i '/HACKERS-HIVE-PROMPT-BEGIN/,/HACKERS-HIVE-PROMPT-END/d' /root/.zshrc
sudo sh -c "cat '$PBLOCK' >> /root/.zshrc"
rm -f "$PBLOCK"

echo "[8/9] Esquema de cores do qterminal"
SCHEME_CONTENT='[Background]
Color=5,5,5
[BackgroundIntense]
Color=10,10,10
[Foreground]
Color=235,235,235
[ForegroundIntense]
Color=255,255,255
[Color0]
Color=20,20,20
[Color0Intense]
Color=90,90,90
[Color1]
Color=220,60,40
[Color1Intense]
Color=255,95,70
[Color2]
Color=120,190,60
[Color2Intense]
Color=160,230,90
[Color3]
Color=255,193,7
[Color3Intense]
Color=255,214,70
[Color4]
Color=255,160,0
[Color4Intense]
Color=255,190,50
[Color5]
Color=200,150,60
[Color5Intense]
Color=230,180,90
[Color6]
Color=90,190,190
[Color6Intense]
Color=130,225,225
[Color7]
Color=220,220,220
[Color7Intense]
Color=255,255,255
'
for d in qtermwidget5 qtermwidget6; do
  mkdir -p "$HOME/.local/share/$d/color-schemes"
  printf '%s' "$SCHEME_CONTENT" > "$HOME/.local/share/$d/color-schemes/$SCHEME_NAME.colorscheme"
done

QINI="$HOME/.config/qterminal.org/qterminal.ini"
mkdir -p "$(dirname "$QINI")"
touch "$QINI"
grep -q '^\[General\]' "$QINI" || printf '[General]\n' >> "$QINI"
if grep -q '^colorScheme=' "$QINI"; then
  sed -i "s|^colorScheme=.*|colorScheme=$SCHEME_NAME|" "$QINI"
else
  sed -i "/^\[General\]/a colorScheme=$SCHEME_NAME" "$QINI"
fi

echo "[9/9] Avatar, nome e ícone do menu"
if [ -f "$ICON" ]; then
  if command -v convert >/dev/null 2>&1; then
    convert "$ICON" -background none -gravity center -resize 256x256 -extent 256x256 PNG32:"$HOME/.face" 2>/dev/null || cp -f "$ICON" "$HOME/.face"
  else
    cp -f "$ICON" "$HOME/.face"
  fi
  chmod 644 "$HOME/.face"
  echo "  Avatar aplicado."
else
  echo "  Não encontrado: $ICON"
fi

sudo usermod -c "Hackers Hive" "$USER"
echo "  Nome exibido: Hackers Hive"

PANEL_STOPPED=0
if [ -f "$ICON" ]; then
  WID=""
  for p in $(xfconf-query -c xfce4-panel -l | grep -E '^/plugins/plugin-[0-9]+$'); do
    if [ "$(xfconf-query -c xfce4-panel -p "$p")" = "whiskermenu" ]; then
      WID="${p##*-}"
      break
    fi
  done
  if [ -n "$WID" ]; then
    RC="$HOME/.config/xfce4/panel/whiskermenu-$WID.rc"
    xfce4-panel -q >/dev/null 2>&1 || true
    PANEL_STOPPED=1
    sleep 2
    mkdir -p "$(dirname "$RC")"
    touch "$RC"
    if grep -q '^button-icon=' "$RC"; then
      sed -i "s|^button-icon=.*|button-icon=$ICON|" "$RC"
    else
      echo "button-icon=$ICON" >> "$RC"
    fi
    if grep -q '^show-button-title=' "$RC"; then
      sed -i 's|^show-button-title=.*|show-button-title=false|' "$RC"
    else
      echo "show-button-title=false" >> "$RC"
    fi
    echo "  Ícone do menu aplicado."
  else
    echo "  Plugin do menu Whisker não encontrado no painel."
  fi
fi

rm -rf "$WORK"

if [ "$PANEL_STOPPED" -eq 1 ]; then
  (nohup xfce4-panel >/dev/null 2>&1 &)
else
  xfce4-panel -r >/dev/null 2>&1 || true
fi
(xfwm4 --replace >/dev/null 2>&1 &)

echo "Pronto. Feche todos os terminais e abra de novo. Se algo não atualizar, faça logout e login."
