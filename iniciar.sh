#!/usr/bin/env bash
# Abre o Assistente de Sessão (Linux). Feche este terminal para encerrar.
cd "$(dirname "$0")" || exit 1
if [ ! -d .venv ]; then
  echo "Rode primeiro:  bash instalar.sh"
  exit 1
fi
# shellcheck disable=SC1091
. .venv/bin/activate

# Bibliotecas CUDA instaladas via pip (requirements-gpu.txt), se existirem.
NV="$(python - <<'EOF' 2>/dev/null
import os
try:
    import nvidia.cublas.lib as a, nvidia.cudnn.lib as b
    print(os.path.dirname(a.__file__) + ":" + os.path.dirname(b.__file__))
except Exception:
    pass
EOF
)"
[ -n "$NV" ] && export LD_LIBRARY_PATH="$NV:${LD_LIBRARY_PATH:-}"

if command -v ollama >/dev/null 2>&1 && ! curl -fs -m 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "Ollama parece fechado. Se o app reclamar do modelo, rode em outro terminal:  ollama serve"
fi

echo "Abrindo o Assistente de Sessão em http://localhost:8501 ..."
exec streamlit run app.py
