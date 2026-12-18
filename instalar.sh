#!/usr/bin/env bash
# Instalador do Assistente de Sessão para Linux.
# Uso:  bash instalar.sh
# Respostas automáticas (opcional): GPU=s|n  OLLAMA=s|n  MODELO=s|n  ATALHO=s|n
set -u
cd "$(dirname "$0")"
AQUI="$(pwd)"

echo
echo "=== Instalação do Assistente de Sessão (Linux) ==="
echo

pergunta() {  # pergunta VARIAVEL "texto"  -> devolve s ou n
  local var="$1" texto="$2" resp
  resp="${!var:-}"
  if [ -z "$resp" ]; then
    if [ -t 0 ]; then
      read -r -p "$texto (s/N): " resp
    else
      resp="n"
    fi
  fi
  case "${resp,,}" in s|sim|y|yes) return 0 ;; *) return 1 ;; esac
}

falhar() { echo; echo "ERRO: $*"; exit 1; }

# --- 1. Python ---
PY="$(command -v python3 || true)"
[ -n "$PY" ] || falhar "Python 3 não encontrado. Instale com:  sudo apt install python3 python3-venv python3-pip"
"$PY" - <<'EOF' || falhar "É preciso Python 3.10 ou mais novo."
import sys
sys.exit(0 if sys.version_info >= (3, 10) else 1)
EOF

# --- 2. Ambiente e dependências ---
if [ ! -d .venv ]; then
  "$PY" -m venv .venv 2>/dev/null || falhar "Não consegui criar o ambiente virtual. No Debian/Ubuntu instale:  sudo apt install python3-venv  (e rode de novo)"
fi
# shellcheck disable=SC1091
. .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
echo "Instalando dependências (pode demorar alguns minutos)..."
pip install -r requirements.txt || falhar "Falha ao instalar as dependências. Veja a mensagem acima."

if pergunta GPU "Este computador tem placa de vídeo NVIDIA?"; then
  pip install -r requirements-gpu.txt || echo "Aviso: não consegui instalar as bibliotecas da placa; o app usará o processador."
fi

# --- 3. Ollama (modelo de linguagem local) ---
if ! command -v ollama >/dev/null 2>&1; then
  echo
  echo "O Ollama (modelo de linguagem local) não está instalado."
  if pergunta OLLAMA "Instalar agora pelo script oficial (ollama.com, pede senha de administrador)?"; then
    curl -fsSL https://ollama.com/install.sh | sh || echo "Não consegui instalar. Veja ollama.com/download/linux"
  else
    echo "Tudo bem. Instale depois em ollama.com/download/linux"
  fi
fi

if command -v ollama >/dev/null 2>&1; then
  echo
  if pergunta MODELO "Baixar agora o modelo de linguagem qwen2.5:7b (cerca de 5 GB)?"; then
    ollama pull qwen2.5:7b || echo "Não deu para baixar agora. Com o Ollama aberto, rode:  ollama pull qwen2.5:7b"
  fi
fi

# --- 4. Atalho no menu de aplicativos ---
echo
if pergunta ATALHO "Criar atalho no menu de aplicativos?"; then
  DEST="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$DEST"
  cat > "$DEST/assistente-de-sessao.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Assistente de Sessão
Comment=Transcrição e rascunhos de relatório, tudo local
Exec=bash "$AQUI/iniciar.sh"
Path=$AQUI
Terminal=true
Categories=Office;
EOF
  chmod +x "$DEST/assistente-de-sessao.desktop"
  echo "Atalho criado: procure por \"Assistente de Sessão\" no menu."
fi

chmod +x iniciar.sh instalar.sh 2>/dev/null || true
echo
echo "Pronto. Para abrir o app:  bash iniciar.sh"
echo "Na primeira transcrição o app baixa o modelo de voz da internet (só uma vez)."
