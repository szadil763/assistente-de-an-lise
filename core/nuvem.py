"""IA na nuvem (API do Claude) — só no modo servidor e só com texto anonimizado.

Regras de privacidade, todas verificadas em código:
1. Só funciona com ASSISTENTE_SERVIDOR=1 e uma chave em ANTHROPIC_API_KEY. No computador da analista
   (modo local) o app continua aceitando apenas o Ollama local.
2. Falha fechada: toda chamada precisa estar dentro de `com_anonimizacao(...)`, que informa os nomes
   da sessão. Antes de enviar, o texto é conferido: se ainda houver qualquer nome informado (ou CPF,
   telefone, e-mail etc.), nada sai e a analista vê o que corrigir.
3. A chave só existe no servidor (variável de ambiente), nunca em arquivo do repositório nem em mensagem.
"""

from __future__ import annotations

import contextvars
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

import requests

from . import anonymize
from .llm import ErroModelo, ErroPrivacidade

NUVEM = "nuvem://claude"  # "endereço" especial que o app usa no lugar do Ollama
URL_API = "https://api.anthropic.com/v1/messages"
VERSAO_API = "2023-06-01"
MODELO_PADRAO = "claude-sonnet-5-5"
MAX_TOKENS = 8000


@dataclass(frozen=True)
class Nomes:
    paciente: tuple[str, ...] = ()
    outros: tuple[str, ...] = ()
    termo: str = "paciente"


_nomes: contextvars.ContextVar[Nomes | None] = contextvars.ContextVar("nomes_anonimizacao", default=None)


def modo_servidor() -> bool:
    return os.environ.get("ASSISTENTE_SERVIDOR") == "1"


def _chave() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def configurada() -> bool:
    """Há chave e estamos no servidor?"""
    return modo_servidor() and bool(_chave())


def modelo() -> str:
    return os.environ.get("ASSISTENTE_MODELO_NUVEM", "").strip() or MODELO_PADRAO


@contextmanager
def com_anonimizacao(nomes_paciente: list[str], outros_nomes: list[str], termo: str = "paciente"):
    """Declara os nomes da sessão. Sem isso, nenhuma chamada à nuvem é aceita."""
    token = _nomes.set(Nomes(tuple(nomes_paciente), tuple(outros_nomes), termo))
    try:
        yield
    finally:
        _nomes.reset(token)


def anonimizar_para_envio(texto: str) -> str:
    """Anonimiza um texto livre (notas, finalidade) com os nomes da sessão atual."""
    n = _nomes.get()
    if n is None:
        raise ErroPrivacidade("Anonimização não confirmada: nada foi enviado para a nuvem.")
    return anonymize.anonimizar(texto, list(n.paciente), list(n.outros), n.termo).texto


def exigir_anonimizado(texto: str) -> None:
    """Levanta ErroPrivacidade se o texto ainda tiver nomes ou dados pessoais."""
    n = _nomes.get()
    if n is None:
        raise ErroPrivacidade("Anonimização não confirmada: nada foi enviado para a nuvem.")
    sobra = anonymize.anonimizar(texto, list(n.paciente), list(n.outros), n.termo)
    if sobra.total:
        raise ErroPrivacidade(
            "Ainda há nomes ou dados pessoais no texto (por exemplo, nas suas notas ou na transcrição). "
            "Por segurança, nada foi enviado para a nuvem. Aplique a anonimização na aba 3 e confira o texto."
        )


def checar_uso() -> None:
    if not modo_servidor():
        raise ErroPrivacidade("A IA na nuvem só é usada no modo servidor. No computador, o app usa apenas o modelo local.")
    if not _chave():
        raise ErroModelo("A chave da IA na nuvem não foi configurada no servidor (ANTHROPIC_API_KEY).")


def _mensagem_http(status: int, corpo: str) -> str:
    try:
        detalhe = json.loads(corpo).get("error", {}).get("message", "")
    except ValueError:
        detalhe = ""
    base = {
        401: "A chave da IA na nuvem foi recusada. Confira ANTHROPIC_API_KEY no servidor.",
        403: "A conta da IA na nuvem não tem permissão para este modelo.",
        404: "O modelo da IA na nuvem não foi encontrado. Confira ASSISTENTE_MODELO_NUVEM.",
        429: "A IA na nuvem está com muitos pedidos ou o limite da conta acabou. Tente de novo em instantes.",
        529: "A IA na nuvem está sobrecarregada agora. Tente de novo em instantes.",
    }.get(status, f"A IA na nuvem respondeu com erro {status}.")
    return base + (f" ({detalhe[:200]})" if detalhe and status not in (401,) else "")


def conversar_stream(sistema: str, usuario: str, modelo_: str | None = None, timeout: int = 600) -> Iterator[str]:
    checar_uso()
    exigir_anonimizado(sistema + "\n" + usuario)
    corpo = {
        "model": modelo_ or modelo(),
        "max_tokens": MAX_TOKENS,
        "stream": True,
        "system": sistema,
        "messages": [{"role": "user", "content": usuario}],
    }
    cab = {"x-api-key": _chave(), "anthropic-version": VERSAO_API, "content-type": "application/json"}
    try:
        with requests.post(URL_API, headers=cab, json=corpo, stream=True, timeout=timeout) as r:
            if r.status_code != 200:
                raise ErroModelo(_mensagem_http(r.status_code, r.text))
            r.encoding = "utf-8"
            for linha in r.iter_lines(decode_unicode=True):
                if not linha or not linha.startswith("data:"):
                    continue
                dados = json.loads(linha[5:].strip())
                tipo = dados.get("type")
                if tipo == "content_block_delta" and dados.get("delta", {}).get("type") == "text_delta":
                    yield dados["delta"].get("text", "")
                elif tipo == "error":
                    raise ErroModelo(_mensagem_http(0, json.dumps(dados)).replace("respondeu com erro 0", "falhou"))
                elif tipo == "message_stop":
                    break
    except requests.RequestException as e:
        raise ErroModelo(f"Não consegui falar com a IA na nuvem ({e.__class__.__name__}). Veja a internet do servidor.") from e
