"""Transcrição local com faster-whisper (nenhum áudio sai do computador)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

_modelo_cache: dict[tuple[str, str], object] = {}


@dataclass
class Trecho:
    inicio: float
    fim: float
    texto: str


def formatar_tempo(segundos: float) -> str:
    s = int(segundos)
    h, resto = divmod(s, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def trechos_para_texto(trechos: Iterable[Trecho], com_tempo: bool = True) -> str:
    linhas = []
    for t in trechos:
        texto = t.texto.strip()
        if not texto:
            continue
        linhas.append(f"[{formatar_tempo(t.inicio)}] {texto}" if com_tempo else texto)
    return "\n".join(linhas)


def _adicionar_dlls_nvidia() -> None:
    """No Windows, as bibliotecas CUDA instaladas via pip ficam em site-packages/nvidia/*/bin."""
    if sys.platform != "win32":
        return
    try:
        import nvidia  # type: ignore
    except ImportError:
        return
    for base in getattr(nvidia, "__path__", []):
        for sub in Path(base).glob("*/bin"):
            try:
                os.add_dll_directory(str(sub))
            except (OSError, AttributeError):
                pass
            os.environ["PATH"] = str(sub) + os.pathsep + os.environ.get("PATH", "")


def tem_gpu() -> bool:
    _adicionar_dlls_nvidia()
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _carregar_modelo(tamanho: str, dispositivo: str):
    from faster_whisper import WhisperModel

    chave = (tamanho, dispositivo)
    if chave in _modelo_cache:
        return _modelo_cache[chave]

    _adicionar_dlls_nvidia()
    usar_gpu = dispositivo == "cuda" or (dispositivo == "auto" and tem_gpu())
    if usar_gpu:
        try:
            modelo = WhisperModel(tamanho, device="cuda", compute_type="float16")
            _modelo_cache[chave] = modelo
            return modelo
        except Exception as e:  # DLL/cuDNN ausente, VRAM insuficiente etc.
            print(f"[aviso] GPU indisponível ({e}); usando CPU.", file=sys.stderr)
    modelo = WhisperModel(tamanho, device="cpu", compute_type="int8")
    _modelo_cache[chave] = modelo
    return modelo


def transcrever(
    caminho_audio: str,
    tamanho_modelo: str = "large-v3",
    dispositivo: str = "auto",
    idioma: str = "pt",
    vocabulario: str = "",
    progresso: Callable[[float], None] | None = None,
) -> list[Trecho]:
    """Transcreve um arquivo de áudio. `progresso` recebe valores de 0.0 a 1.0."""
    modelo = _carregar_modelo(tamanho_modelo, dispositivo)
    segmentos, info = modelo.transcribe(
        caminho_audio,
        language=idioma,
        vad_filter=True,
        beam_size=5,
        initial_prompt=vocabulario.strip() or None,
        condition_on_previous_text=False,  # reduz alucinações em silêncios longos
    )
    duracao = max(float(getattr(info, "duration", 0) or 0), 1.0)
    trechos: list[Trecho] = []
    for seg in segmentos:
        trechos.append(Trecho(seg.start, seg.end, seg.text))
        if progresso:
            progresso(min(seg.end / duracao, 1.0))
    if progresso:
        progresso(1.0)
    return trechos
