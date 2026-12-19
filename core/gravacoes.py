"""Caixa de entrada de gravações feitas pelo celular.

A página de gravação salva o áudio aqui, no computador do analista; depois ele escolhe a
gravação na etapa de transcrição. O nome do arquivo é só data e hora (nada de paciente).
"""

from __future__ import annotations

import io
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from .biblioteca import pasta_dados


def pasta() -> Path:
    p = pasta_dados() / "gravacoes"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Gravacao:
    caminho: Path
    tamanho: int
    criada_em: float
    segundos: float  # 0 se não deu para saber

    @property
    def rotulo(self) -> str:
        quando = time.strftime("%d/%m/%Y %H:%M", time.localtime(self.criada_em))
        dur = f"{int(self.segundos // 60)} min {int(self.segundos % 60):02d} s" if self.segundos else f"{self.tamanho / 1e6:.1f} MB"
        return f"{quando} · {dur}"


def _duracao_wav(dados: bytes | Path) -> float:
    try:
        f = io.BytesIO(dados) if isinstance(dados, bytes) else str(dados)
        with wave.open(f, "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (wave.Error, EOFError, OSError):
        return 0.0


def salvar(dados: bytes, extensao: str = "wav") -> Gravacao:
    if not dados:
        raise ValueError("A gravação está vazia.")
    ext = "".join(c for c in extensao.lower() if c.isalnum())[:5] or "wav"
    nome = time.strftime("sessao_%Y%m%d_%H%M%S")
    destino = pasta() / f"{nome}.{ext}"
    n = 1
    while destino.exists():
        destino = pasta() / f"{nome}_{n}.{ext}"
        n += 1
    destino.write_bytes(dados)
    return Gravacao(destino, len(dados), destino.stat().st_mtime, _duracao_wav(dados) if ext == "wav" else 0.0)


def listar() -> list[Gravacao]:
    itens = []
    for p in sorted(pasta().iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file() and p.name.startswith("sessao_"):
            st_ = p.stat()
            itens.append(Gravacao(p, st_.st_size, st_.st_mtime, _duracao_wav(p) if p.suffix == ".wav" else 0.0))
    return itens


def apagar(caminho: Path) -> None:
    """Só apaga arquivos que estão dentro da caixa de entrada."""
    caminho = Path(caminho).resolve()
    if caminho.parent == pasta().resolve() and caminho.is_file():
        caminho.unlink()
