"""Monta AssistenteDeSessao-App.zip: só o código do app (sem Python nem bibliotecas).
Os apps já instalados baixam este arquivo e passam a rodar a versão nova, sem reinstalar.
Uso: python tools/montar_atualizacao.py <pasta_de_saida>"""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTAS = ["core", "modelos", "static", ".streamlit"]
ARQUIVOS = ["app.py", "VERSION", "requirements.txt"]


def main(saida: Path) -> Path:
    versao = (RAIZ / "VERSION").read_text().strip()
    info = {
        "versao": versao,
        "requisitos_sha256": hashlib.sha256((RAIZ / "requirements.txt").read_bytes()).hexdigest(),
        "base_minima": (RAIZ / "BASE_MINIMA").read_text().strip(),
    }
    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / "AssistenteDeSessao-App.zip"
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for a in ARQUIVOS:
            z.write(RAIZ / a, a)
        for p in PASTAS:
            for f in sorted((RAIZ / p).rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    z.write(f, f.relative_to(RAIZ).as_posix())
        z.writestr("atualizacao.json", json.dumps(info))
    print("gerado", destino, destino.stat().st_size, "bytes", info)
    return destino


if __name__ == "__main__":
    main(Path(sys.argv[1]))
