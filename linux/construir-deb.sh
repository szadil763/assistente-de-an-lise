#!/usr/bin/env bash
# Monta o pacote .deb do Assistente de Sessão.
# Uso: bash linux/construir-deb.sh [versao]
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSAO="${1:-0.0.0}"
VERSAO="${VERSAO#v}"
PKG="assistente-de-sessao"
# Nome de pacote sem acento, como o Debian exige.
PKG_ID="assistente-de-sessao"
RAIZ_PKG="$RAIZ/build/deb/${PKG_ID}_${VERSAO}"
SAIDA="$RAIZ/build/saida"

rm -rf "$RAIZ/build/deb"
mkdir -p "$RAIZ_PKG/DEBIAN" "$RAIZ_PKG/opt/$PKG_ID/app" "$RAIZ_PKG/usr/bin" \
         "$RAIZ_PKG/usr/share/applications" "$RAIZ_PKG/usr/share/icons/hicolor/256x256/apps" "$SAIDA"

# App
cp "$RAIZ/app.py" "$RAIZ/requirements.txt" "$RAIZ/requirements-gpu.txt" "$RAIZ_PKG/opt/$PKG_ID/app/"
cp -r "$RAIZ/core" "$RAIZ/modelos" "$RAIZ/.streamlit" "$RAIZ_PKG/opt/$PKG_ID/app/"
find "$RAIZ_PKG" -name __pycache__ -prune -exec rm -rf {} +

# Lançador e atalho
install -m 0755 "$RAIZ/linux/assistente-de-sessao" "$RAIZ_PKG/usr/bin/$PKG_ID"
install -m 0644 "$RAIZ/linux/assistente-de-sessao.desktop" "$RAIZ_PKG/usr/share/applications/$PKG_ID.desktop"

# Ícone (precisa do Pillow; o pip do sistema ou do venv serve)
python3 "$RAIZ/windows/gerar_icone.py" "$RAIZ_PKG/usr/share/icons/hicolor/256x256/apps/$PKG_ID.png"

# Controle e scripts de instalação
TAMANHO=$(du -sk "$RAIZ_PKG" | cut -f1)
sed -e "s/@VERSAO@/$VERSAO/" -e "s/@TAMANHO@/$TAMANHO/" "$RAIZ/linux/control" > "$RAIZ_PKG/DEBIAN/control"
install -m 0755 "$RAIZ/linux/postinst" "$RAIZ_PKG/DEBIAN/postinst"
install -m 0755 "$RAIZ/linux/postrm" "$RAIZ_PKG/DEBIAN/postrm"

dpkg-deb --root-owner-group --build "$RAIZ_PKG" "$SAIDA/${PKG_ID}_${VERSAO}_all.deb"
echo "Pacote: $SAIDA/${PKG_ID}_${VERSAO}_all.deb"
