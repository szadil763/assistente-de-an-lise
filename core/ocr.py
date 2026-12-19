"""OCR local para PDFs digitalizados (só imagem). Usa o Tesseract em português.

Nada sai do computador. Procura o Tesseract na ordem: variável ASSISTENTE_TESSERACT, pasta
`tesseract` ao lado do app (instalador do Windows) e o PATH (Linux: pacote tesseract-ocr).
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

IDIOMA = "por"
ESCALA = 3  # ~216 dpi: bom equilíbrio entre qualidade e tempo
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErroOCR(Exception):
    pass


def localizar_tesseract() -> str | None:
    custom = os.environ.get("ASSISTENTE_TESSERACT")
    if custom and Path(custom).exists():
        return custom
    exe = "tesseract.exe" if sys.platform == "win32" else "tesseract"
    ao_lado = Path(__file__).resolve().parent.parent.parent / "tesseract" / exe
    if ao_lado.exists():
        return str(ao_lado)
    return shutil.which("tesseract")


def _env(exe: str) -> dict:
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    dados = Path(exe).resolve().parent / "tessdata"
    if dados.is_dir():
        env["TESSDATA_PREFIX"] = str(dados)
    return env


def disponivel() -> bool:
    """True se há Tesseract com o idioma português instalado."""
    exe = localizar_tesseract()
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20,
                           env=_env(exe), creationflags=_SEM_JANELA)
    except (OSError, subprocess.SubprocessError):
        return False
    return IDIOMA in r.stdout.split()


def _rodar(exe: str, args: list[str]) -> str:
    r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=180, env=_env(exe), creationflags=_SEM_JANELA)
    if r.returncode != 0:
        raise ErroOCR((r.stderr or "falha no Tesseract").strip()[:200])
    return r.stdout


def _pagina(exe: str, img) -> str:
    """OCR de uma página (imagem PIL em tons de cinza), corrigindo página girada."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "p.png"
        img.save(arq)
        try:
            m = re.search(r"Rotate: (\d+)", _rodar(exe, [str(arq), "-", "--psm", "0", "-l", "osd"]))
            ang = int(m.group(1)) if m else 0
        except (ErroOCR, subprocess.SubprocessError):
            ang = 0  # sem orientação confiável (ou sem o pacote osd): segue sem girar
        if ang:
            img.rotate(-ang, expand=True).save(arq)
        return _rodar(exe, [str(arq), "-", "-l", IDIOMA, "--psm", "3"])


def ocr_pdf(dados: bytes, progresso: Callable[[float, str], None] | None = None) -> list[tuple[str, str]]:
    """Devolve [(número da página, texto bruto)] de um PDF digitalizado."""
    exe = localizar_tesseract()
    if not exe or not disponivel():
        raise ErroOCR("O reconhecimento de texto (OCR) em português não está instalado neste computador.")
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(io.BytesIO(dados))
    except Exception as e:  # noqa: BLE001
        raise ErroOCR(f"Não consegui abrir o PDF ({e.__class__.__name__}).") from e
    n = len(pdf)
    paginas = []
    for i in range(n):
        if progresso:
            progresso(i / n, f"Lendo a página {i + 1} de {n} (OCR)…")
        img = pdf[i].render(scale=ESCALA).to_pil().convert("L")
        paginas.append((str(i + 1), _pagina(exe, img)))
    if progresso:
        progresso(1.0, "Leitura concluída")
    return paginas
