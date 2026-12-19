"""Aviso de versão nova. A única coisa enviada é uma consulta pública à página de releases
do GitHub (sem nenhum dado do analista ou dos pacientes). Falhas de rede são silenciosas."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import requests

from .biblioteca import pasta_dados

REPO = "szadil763/assistente-de-an-lise"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
BAIXAR_WINDOWS = f"https://github.com/{REPO}/releases/latest/download/AssistenteDeSessao-Setup.exe"
BAIXAR_LINUX = f"https://github.com/{REPO}/releases/latest/download/AssistenteDeSessao-Linux.deb"
PAGINA = f"https://github.com/{REPO}/releases/latest"


def versao_instalada() -> str:
    try:
        return (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _tupla(v: str) -> tuple[int, ...]:
    partes = re.findall(r"\d+", v.split("-")[0])
    return tuple(int(p) for p in partes[:3]) if partes else ()


def e_mais_nova(candidata: str, atual: str) -> bool:
    a, b = _tupla(candidata), _tupla(atual)
    return bool(a) and bool(b) and a > b


def versao_publicada(url: str = API, timeout: float = 4.0) -> str:
    """Número da última versão publicada ('' se não deu para consultar)."""
    try:
        r = requests.get(url, timeout=timeout, headers={"User-Agent": "assistente-de-sessao", "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        return str(r.json().get("tag_name", "")).lstrip("v")
    except (requests.RequestException, ValueError):
        return ""


def link_instalador() -> str:
    return BAIXAR_WINDOWS if sys.platform == "win32" else BAIXAR_LINUX


# ───────── preferência de avisar ─────────
def _arq() -> Path:
    return pasta_dados() / "preferencias.json"


def avisar_ligado() -> bool:
    try:
        return bool(json.loads(_arq().read_text(encoding="utf-8")).get("avisar_versao", True))
    except (OSError, ValueError):
        return True


def definir_avisar(ligado: bool) -> None:
    try:
        dados = json.loads(_arq().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    dados["avisar_versao"] = bool(ligado)
    _arq().write_text(json.dumps(dados), encoding="utf-8")
