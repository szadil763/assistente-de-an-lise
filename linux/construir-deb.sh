#!/usr/bin/env bash
# Monta o pacote .deb AUTÔNOMO do Assistente de Sessão: leva Python e bibliotecas dentro,
# então a instalação não depende do Python do sistema nem de internet.
# Uso: bash linux/construir-deb.sh [versao]
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSAO="${1:-0.0.0}"
VERSAO="${VERSAO#v}"
PKG_ID="assistente-de-sessao"
PY_TAG="20241206"
PY_VER="3.12.8"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PY_TAG}/cpython-${PY_VER}%2B${PY_TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz"

RAIZ_PKG="$RAIZ/build/deb/${PKG_ID}_${VERSAO}"
SAIDA="$RAIZ/build/saida"
CACHE="$RAIZ/build/cache"
OPT="$RAIZ_PKG/opt/$PKG_ID"

rm -rf "$RAIZ/build/deb"
mkdir -p "$RAIZ_PKG/DEBIAN" "$OPT/app" "$RAIZ_PKG/usr/bin" \
         "$RAIZ_PKG/usr/share/applications" "$RAIZ_PKG/usr/share/icons/hicolor/256x256/apps" \
         "$SAIDA" "$CACHE"

echo "==> Python $PY_VER portátil"
if [ ! -f "$CACHE/python.tar.gz" ]; then curl -fsSL "$PY_URL" -o "$CACHE/python.tar.gz"; fi
tar xzf "$CACHE/python.tar.gz" -C "$OPT"        # cria $OPT/python
PY="$OPT/python/bin/python3"

echo "==> Bibliotecas"
"$PY" -m pip install --no-warn-script-location --disable-pip-version-check -q -r "$RAIZ/requirements.txt"
rm -rf "$OPT/python/lib/python3.12/test" "$OPT/python/lib/python3.12/idlelib"
"$PY" -m compileall -q "$OPT/python/lib" >/dev/null 2>&1 || true   # abre mais rápido (a pasta é só de leitura)

echo "==> App"
cp "$RAIZ/app.py" "$RAIZ/VERSION" "$RAIZ/requirements.txt" "$RAIZ/requirements-gpu.txt" "$OPT/app/"
cp -r "$RAIZ/static" "$RAIZ/core" "$RAIZ/modelos" "$RAIZ/.streamlit" "$OPT/app/"
find "$OPT/app" -name __pycache__ -prune -exec rm -rf {} +

install -m 0755 "$RAIZ/linux/assistente-de-sessao" "$RAIZ_PKG/usr/bin/$PKG_ID"
install -m 0644 "$RAIZ/linux/assistente-de-sessao.desktop" "$RAIZ_PKG/usr/share/applications/$PKG_ID.desktop"
"$PY" "$RAIZ/windows/gerar_icone.py" "$RAIZ_PKG/usr/share/icons/hicolor/256x256/apps/$PKG_ID.png"

TAMANHO=$(du -sk "$RAIZ_PKG" | cut -f1)
sed -e "s/@VERSAO@/$VERSAO/" -e "s/@TAMANHO@/$TAMANHO/" "$RAIZ/linux/control" > "$RAIZ_PKG/DEBIAN/control"
install -m 0755 "$RAIZ/linux/postinst" "$RAIZ_PKG/DEBIAN/postinst"
install -m 0755 "$RAIZ/linux/postrm" "$RAIZ_PKG/DEBIAN/postrm"

echo "==> Empacotando (xz, compatível com Ubuntu antigos)"
dpkg-deb -Zxz -z6 --root-owner-group --build "$RAIZ_PKG" "$SAIDA/${PKG_ID}_${VERSAO}_amd64.deb"
ls -la "$SAIDA"
