#!/usr/bin/env bash
set -e

echo "=== Configurando Tech English Interview Trainer para Fedora Linux (GNOME/Wayland) ==="

# Diretório atual do projeto
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="python3"

# 1. Verificar dependências de sistema (ffmpeg/ffplay ou mpv)
echo "[1/4] Verificando ferramentas de áudio..."
if ! command -v ffplay &> /dev/null && ! command -v mpv &> /dev/null; then
    echo "Instalando ffplay/ffmpeg para suporte a áudio..."
    if command -v dnf &> /dev/null; then
        sudo -A dnf install -y ffmpeg-free mpv || true
    fi
else
    echo "✓ Ferramenta de áudio encontrada."
fi

# 2. Instalar dependências Python
echo "[2/4] Instalando dependências Python (PySide6 e edge-tts)..."
$PYTHON_BIN -m pip install --user --upgrade pip
$PYTHON_BIN -m pip install --user -r "$PROJECT_DIR/requirements.txt"

# 3. Criar arquivo .desktop para autostart do GNOME
echo "[3/4] Configurando autostart no GNOME..."
AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"

DESKTOP_FILE="$AUTOSTART_DIR/tech-english-trainer.desktop"
cat << EOF > "$DESKTOP_FILE"
[Desktop Entry]
Type=Application
Name=Tech English Interview Trainer
Comment=Treinamento de inglês técnico para entrevistas de arquitetura (MuleSoft/SAP)
Exec=$PYTHON_BIN "$PROJECT_DIR/app.py"
Terminal=false
Categories=Utility;Education;
X-GNOME-Autostart-enabled=true
EOF

chmod +x "$DESKTOP_FILE"
chmod +x "$PROJECT_DIR/app.py"

echo "[4/4] Instalação concluída com sucesso!"
echo ""
echo "Para iniciar agora mesmo, execute:"
echo "  python3 $PROJECT_DIR/app.py &"
echo ""
echo "O aplicativo já está configurado para iniciar automaticamente com sua sessão do GNOME."
