#!/usr/bin/env bash
# Instalador do Kali Linux Theme Customizer.
#
#   ./install.sh            cria um ambiente virtual (.venv) e instala as dependências Python (sem sudo)
#   ./install.sh --system   usa os pacotes do Kali (python3-rich, python3-questionary) via apt (pede sudo)
#
# Em ambos os casos cria o atalho ~/.local/bin/kali-theme-customizer.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAUNCHER="$HOME/.local/bin/kali-theme-customizer"
MODE="${1:-venv}"

say()  { printf '\033[1;33m[*]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[OK]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[ERRO]\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || fail "Execute como usuário normal (não como root). O sudo será pedido só se necessário."
command -v python3 >/dev/null || fail "python3 não encontrado: sudo apt install python3"

if [ "$MODE" = "--system" ]; then
  say "Instalando dependências pelos pacotes do sistema (requer sudo)..."
  sudo apt-get install -y python3-rich python3-questionary
  PYTHON="$(command -v python3)"
else
  python3 -c 'import venv, ensurepip' 2>/dev/null \
    || fail "módulo venv ausente: sudo apt install python3-venv   (ou use ./install.sh --system)"
  say "Criando ambiente virtual em $DIR/.venv ..."
  python3 -m venv "$DIR/.venv"
  "$DIR/.venv/bin/python" -m pip install --quiet --upgrade pip
  "$DIR/.venv/bin/python" -m pip install --quiet -r "$DIR/requirements.txt"
  PYTHON="$DIR/.venv/bin/python"
fi

mkdir -p "$(dirname "$LAUNCHER")"
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
exec "$PYTHON" "$DIR/main.py" "\$@"
EOF
chmod +x "$LAUNCHER" "$DIR/main.py"
ok "Instalado. Execute: kali-theme-customizer"

case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) say "Adicione ~/.local/bin ao PATH (ou abra um novo terminal): export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac
