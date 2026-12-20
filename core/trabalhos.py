"""Fila de transcrições em segundo plano (modo servidor).

A analista envia o áudio e pode fechar a página: o servidor transcreve e guarda o texto.
Quando ela volta, o texto está pronto. O áudio é apagado assim que a transcrição termina
(ou falha de forma definitiva); o texto fica só por alguns dias e some sozinho.

Cada trabalho é um arquivo JSON em <dados>/trabalhos/, então sobrevive a reinício do servidor.
O código do paciente nunca entra aqui: o rótulo é só data e hora.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from .biblioteca import pasta_dados

NA_FILA, TRANSCREVENDO, PRONTO, ERRO = "na_fila", "transcrevendo", "pronto", "erro"
MAX_TENTATIVAS = 2

_trava = threading.Lock()
_acordar = threading.Event()
_thread: threading.Thread | None = None


def pasta() -> Path:
    p = pasta_dados() / "trabalhos"
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def retencao_dias() -> float:
    try:
        return float(os.environ.get("ASSISTENTE_RETENCAO_DIAS", "7"))
    except ValueError:
        return 7.0


@dataclass
class Trabalho:
    id: str
    criado_em: float
    sufixo: str = ".wav"
    estado: str = NA_FILA
    progresso: float = 0.0
    modelo: str = "small"
    dispositivo: str = "auto"
    vocabulario: str = ""
    duracao: str = ""
    erro: str = ""
    tentativas: int = 0
    terminou_em: float = 0.0
    extra: dict = field(default_factory=dict)

    @property
    def rotulo(self) -> str:
        return time.strftime("%d/%m/%Y %H:%M", time.localtime(self.criado_em))

    @property
    def caminho_audio(self) -> Path:
        return pasta() / f"{self.id}{self.sufixo}"

    @property
    def caminho_texto(self) -> Path:
        return pasta() / f"{self.id}.txt"

    @property
    def caminho_json(self) -> Path:
        return pasta() / f"{self.id}.json"

    def salvar(self) -> None:
        tmp = self.caminho_json.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.caminho_json)


def _ler(caminho: Path) -> Trabalho | None:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return Trabalho(**dados)
    except (OSError, ValueError, TypeError):
        return None


def criar(audio: bytes, sufixo: str = ".wav", modelo: str = "small", dispositivo: str = "auto", vocabulario: str = "") -> Trabalho:
    if not audio:
        raise ValueError("O áudio está vazio.")
    sufixo = "." + "".join(c for c in sufixo.lower().lstrip(".") if c.isalnum())[:6] if sufixo else ".audio"
    t = Trabalho(id=uuid.uuid4().hex[:12], criado_em=time.time(), sufixo=sufixo, modelo=modelo,
                 dispositivo=dispositivo, vocabulario=vocabulario)
    t.caminho_audio.write_bytes(audio)
    try:
        os.chmod(t.caminho_audio, 0o600)
    except OSError:
        pass
    t.salvar()
    _acordar.set()
    return t


def listar() -> list[Trabalho]:
    achados = [t for t in (_ler(c) for c in pasta().glob("*.json")) if t]
    return sorted(achados, key=lambda t: t.criado_em, reverse=True)


def obter(id_: str) -> Trabalho | None:
    return _ler(pasta() / f"{id_}.json")


def texto(t: Trabalho) -> str:
    try:
        return t.caminho_texto.read_text(encoding="utf-8")
    except OSError:
        return ""


def apagar(t: Trabalho) -> None:
    for c in (t.caminho_audio, t.caminho_texto, t.caminho_json):
        try:
            c.unlink()
        except OSError:
            pass


def limpar_antigos(agora: float | None = None) -> int:
    """Apaga trabalhos terminados há mais de `retencao_dias`. Devolve quantos foram apagados."""
    agora = agora or time.time()
    limite = retencao_dias() * 86400
    n = 0
    for t in listar():
        if t.estado in (PRONTO, ERRO) and t.terminou_em and agora - t.terminou_em > limite:
            apagar(t)
            n += 1
    return n


def _proximo() -> Trabalho | None:
    fila = [t for t in listar() if t.estado == NA_FILA]
    return min(fila, key=lambda t: t.criado_em) if fila else None


def _processar(t: Trabalho, transcritor: Callable) -> None:
    from .transcribe import formatar_tempo, trechos_para_texto

    t.estado, t.progresso, t.erro = TRANSCREVENDO, 0.0, ""
    t.tentativas += 1
    t.salvar()
    ultimo = [0.0]

    def prog(p: float) -> None:
        if p - ultimo[0] >= 0.02 or p >= 1.0:  # evita regravar o arquivo a cada trecho
            ultimo[0] = p
            t.progresso = p
            t.salvar()

    try:
        trechos = transcritor(
            str(t.caminho_audio), tamanho_modelo=t.modelo, dispositivo=t.dispositivo,
            vocabulario=t.vocabulario, progresso=prog,
        )
        t.caminho_texto.write_text(trechos_para_texto(trechos), encoding="utf-8")
        try:
            os.chmod(t.caminho_texto, 0o600)
        except OSError:
            pass
        t.duracao = formatar_tempo(trechos[-1].fim) if trechos else ""
        t.estado, t.progresso, t.terminou_em = PRONTO, 1.0, time.time()
        t.caminho_audio.unlink(missing_ok=True)  # o áudio não fica no servidor
    except Exception as e:  # noqa: BLE001 - qualquer falha vira mensagem para a analista
        t.erro = f"{e.__class__.__name__}: {e}"[:300]
        if t.tentativas >= MAX_TENTATIVAS:
            t.estado, t.terminou_em = ERRO, time.time()
            t.caminho_audio.unlink(missing_ok=True)
        else:
            t.estado = NA_FILA
    t.salvar()


def processar_pendentes(transcritor: Callable | None = None) -> int:
    """Processa tudo o que está na fila, um por vez. Devolve quantos rodou."""
    if transcritor is None:
        from .transcribe import transcrever as transcritor
    n = 0
    while True:
        with _trava:
            t = _proximo()
            if t is None:
                return n
            _processar(t, transcritor)
        n += 1


def _recolocar_interrompidos() -> None:
    for t in listar():
        if t.estado == TRANSCREVENDO:
            t.estado, t.progresso = NA_FILA, 0.0
            t.salvar()


def _laco(transcritor: Callable | None) -> None:
    while True:
        try:
            processar_pendentes(transcritor)
            limpar_antigos()
        except Exception:  # noqa: BLE001 - o laço nunca pode morrer
            pass
        _acordar.wait(timeout=30)
        _acordar.clear()


def iniciar_worker(transcritor: Callable | None = None) -> threading.Thread:
    """Liga (uma vez) o trabalhador em segundo plano. Seguro chamar de novo."""
    global _thread
    with _trava:
        if _thread and _thread.is_alive():
            return _thread
        _recolocar_interrompidos()
        _thread = threading.Thread(target=_laco, args=(transcritor,), daemon=True, name="transcricao")
        _thread.start()
        _acordar.set()
        return _thread
