#!/usr/bin/env bash
# Instala o M86 RGB para o usuário atual e cria o atalho no menu.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/m86rgb"
APPS="$HOME/.local/share/applications"
mkdir -p "$DEST" "$APPS"
install -m 755 "$DIR/m86rgb.py" "$DEST/"
install -m 644 "$DIR/70-m86rgb.rules" "$DEST/"
cat > "$APPS/m86rgb.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=M86 RGB
Comment=Cores do teclado Attack Shark M86
Exec="$DEST/m86rgb.py"
Icon=input-keyboard
Terminal=false
Categories=Utility;Settings;
EOF
echo "Pronto. Abra \"M86 RGB\" no menu de aplicativos."
