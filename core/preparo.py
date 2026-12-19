"""Primeira abertura: confere o computador e prepara tudo com um clique.

Instala o Ollama (no Windows), baixa o modelo de escrita, o de transcrição e o de busca, escolhendo
tamanhos que o computador aguenta. Nada aqui envia dados do analista: só baixa programas e modelos.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from . import llm

Progresso = Callable[[float, str], None]
URL_OLLAMA_WINDOWS = "https://ollama.com/download/OllamaSetup.exe"
GB = 1024**3

# (nome no Ollama, tamanho aproximado em GB, memória mínima recomendada em GB)
LLMS = [("qwen2.5:7b", 4.7, 14), ("qwen2.5:3b", 1.9, 8), ("qwen2.5:1.5b", 1.0, 0)]
WHISPER_GB = {"large-v3": 3.1, "medium": 1.5, "small": 0.5, "base": 0.15}


class ErroPreparo(Exception):
    pass


def memoria_gb() -> float:
    """Memória total do computador em GB (0 se não der para saber)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [("tam", ctypes.c_ulong), ("uso", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("livre", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("lp", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("lv", ctypes.c_ulonglong), ("le", ctypes.c_ulonglong)]

            m = _Mem(); m.tam = ctypes.sizeof(_Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / GB
        for linha in Path("/proc/meminfo").read_text().splitlines():
            if linha.startswith("MemTotal:"):
                return int(linha.split()[1]) * 1024 / GB
    except Exception:  # noqa: BLE001 - diagnóstico nunca pode derrubar o app
        pass
    return 0.0


@dataclass
class Plano:
    llm: str
    busca: str
    whisper: str
    ram_gb: float
    gpu: bool
    aviso: str = ""

    def resumo(self) -> str:
        ram = f"{self.ram_gb:.0f} GB de memória" if self.ram_gb else "memória não identificada"
        placa = "com placa NVIDIA" if self.gpu else "sem placa NVIDIA"
        return f"Seu computador: {ram}, {placa}."


def planejar(gpu: bool, ram_gb: float | None = None) -> Plano:
    ram = memoria_gb() if ram_gb is None else ram_gb
    escolhido = next((n for n, _, minimo in LLMS if ram == 0 or ram >= minimo), LLMS[-1][0])
    if ram == 0:
        escolhido = LLMS[1][0]  # sem informação: o do meio, que serve na maioria
    whisper = "large-v3" if gpu else ("medium" if ram >= 14 else "small" if ram >= 6 or ram == 0 else "base")
    aviso = ""
    if 0 < ram < 8:
        aviso = ("Este computador tem pouca memória: o app vai funcionar, mas devagar e com rascunhos mais simples. "
                 "Revise com mais atenção.")
    return Plano(llm=escolhido, busca=llm.MODELO_BUSCA, whisper=whisper, ram_gb=ram, gpu=gpu, aviso=aviso)


# ───────────────────────── etapas ─────────────────────────
@dataclass
class Etapa:
    nome: str
    detalhe: str
    pronta: Callable[[], bool]
    executar: Callable[[Progresso], None]
    manual: str = ""  # se não dá para fazer sozinho (ex.: Ollama no Linux), o que o analista deve fazer


def ollama_no_ar(url: str = llm.URL_PADRAO) -> bool:
    try:
        llm.listar_modelos(url)
        return True
    except (llm.ErroModelo, llm.ErroPrivacidade):
        return False


def _exe_ollama_windows() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"


def instalar_ollama(progresso: Progresso, url: str = llm.URL_PADRAO) -> None:
    if sys.platform != "win32":
        raise ErroPreparo("No Linux o Ollama é instalado por um comando no Terminal (o app mostra qual).")
    destino = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    try:
        with requests.get(URL_OLLAMA_WINDOWS, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            feito = 0
            with open(destino, "wb") as f:
                for bloco in r.iter_content(1 << 20):
                    f.write(bloco)
                    feito += len(bloco)
                    if total:
                        progresso(feito / total, f"Baixando o Ollama… {feito / GB:.1f} de {total / GB:.1f} GB")
    except requests.RequestException as e:
        raise ErroPreparo(f"Não consegui baixar o Ollama (internet?): {e}") from e
    progresso(1.0, "Instalando o Ollama…")
    try:
        subprocess.run([str(destino), "/SILENT", "/NORESTART"], check=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as e:
        raise ErroPreparo(f"A instalação do Ollama não terminou: {e}") from e
    finally:
        try:
            destino.unlink()
        except OSError:
            pass
    esperar_ollama(url, 120)


def esperar_ollama(url: str, segundos: int) -> None:
    exe = _exe_ollama_windows()
    iniciado = False
    for i in range(segundos):
        if ollama_no_ar(url):
            return
        if i == 10 and not iniciado and sys.platform == "win32" and exe.exists():
            subprocess.Popen([str(exe)], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            iniciado = True
        time.sleep(1)
    raise ErroPreparo("O Ollama foi instalado, mas não respondeu. Abra o Ollama pelo menu Iniciar e tente de novo.")


def baixar_modelo_ollama(modelo: str, url: str, progresso: Progresso) -> None:
    try:
        for status, feito, total in llm.baixar_modelo_stream(modelo, url):
            progresso(min(feito / total, 1.0) if total else 0.0, f"{modelo}: {status}" + (f" ({feito / GB:.1f} de {total / GB:.1f} GB)" if total else ""))
    except llm.ErroModelo as e:
        raise ErroPreparo(str(e)) from e


_PADROES_WHISPER = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]


def whisper_pronto(modelo: str) -> bool:
    try:
        from faster_whisper.utils import download_model

        download_model(modelo, local_files_only=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def baixar_whisper(modelo: str, progresso: Progresso) -> None:
    """Baixa o modelo de transcrição para o mesmo cache que o faster-whisper usa."""
    from faster_whisper.utils import _MODELS
    from huggingface_hub import snapshot_download
    from tqdm.auto import tqdm

    estado = {"feito": 0, "total": 0}

    class _Barra(tqdm):
        def __init__(self, *a, **k):
            k["disable"] = True  # sem barra no terminal
            super().__init__(*a, **k)
            self._bytes = k.get("unit") == "B"
            if self._bytes and self.total:
                estado["total"] += int(self.total)

        def update(self, n=1):
            if self._bytes:
                estado["feito"] += int(n or 0)
                if estado["total"]:
                    progresso(min(estado["feito"] / estado["total"], 1.0),
                              f"Modelo de transcrição ({modelo}): {estado['feito'] / GB:.1f} de {estado['total'] / GB:.1f} GB")
            return super().update(n)

    repo = _MODELS.get(modelo, modelo)
    try:
        snapshot_download(repo, allow_patterns=_PADROES_WHISPER, tqdm_class=_Barra)
    except Exception as e:  # noqa: BLE001
        raise ErroPreparo(f"Não consegui baixar o modelo de transcrição (internet?): {e}") from e


def _modelos_agora(url: str) -> list[str]:
    try:
        return llm.listar_modelos(url)
    except (llm.ErroModelo, llm.ErroPrivacidade):
        return []


def etapas(plano: Plano, url: str) -> list[Etapa]:
    """As etapas conferem o estado real a cada chamada (o que foi baixado agora conta na hora)."""
    tem_chat = lambda: any(not llm.eh_modelo_de_busca(m) for m in _modelos_agora(url))  # noqa: E731
    lista = []
    if sys.platform == "win32":
        lista.append(Etapa("Ollama (quem escreve os rascunhos)", "cerca de 1 GB", lambda: ollama_no_ar(url),
                           lambda p: instalar_ollama(p, url)))
    else:
        lista.append(Etapa("Ollama (quem escreve os rascunhos)", "instalado por um comando no Terminal",
                           lambda: ollama_no_ar(url), lambda p: None,
                           manual="Abra o Terminal, cole o comando abaixo e digite a senha do computador:"))
    gb = next(g for n, g, _ in LLMS if n == plano.llm)
    lista.append(Etapa(f"Modelo de escrita ({plano.llm})", f"cerca de {gb:.1f} GB", tem_chat,
                       lambda p: baixar_modelo_ollama(plano.llm, url, p)))
    lista.append(Etapa(f"Modelo de transcrição ({plano.whisper})", f"cerca de {WHISPER_GB.get(plano.whisper, 1):.1f} GB",
                       lambda: whisper_pronto(plano.whisper), lambda p: baixar_whisper(plano.whisper, p)))
    lista.append(Etapa(f"Modelo de busca nas obras ({plano.busca})", "cerca de 1,2 GB",
                       lambda: llm.tem_modelo(plano.busca, _modelos_agora(url)),
                       lambda p: baixar_modelo_ollama(plano.busca, url, p)))
    return lista


def executar_todas(lista: list[Etapa], progresso: Progresso, url: str = llm.URL_PADRAO) -> None:
    """Roda as etapas que faltam, em ordem, com uma barra geral. Levanta ErroPreparo se algo falhar."""
    pendentes = [e for e in lista if not e.pronta()]
    n = len(pendentes)
    for i, e in enumerate(pendentes):
        if e.manual:
            raise ErroPreparo(f"{e.nome}: {e.manual}")
        base = i / n
        e.executar(lambda p, t, b=base: progresso(b + min(p, 1.0) / n, f"Passo {i + 1} de {n} · {t}"))
        if not e.pronta():
            # o Ollama pode demorar a listar o modelo recém-baixado; confere de novo antes de desistir
            time.sleep(2)
            if not e.pronta():
                raise ErroPreparo(f"{e.nome}: terminou, mas não aparece como pronto. Tente de novo.")
    progresso(1.0, "Tudo pronto")
