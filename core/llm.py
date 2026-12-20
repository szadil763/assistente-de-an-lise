"""Cliente do Ollama (modelo de linguagem local).

Por privacidade, só aceita endereços locais (127.0.0.1 / localhost).
"""

from __future__ import annotations

import json
from typing import Iterator
from urllib.parse import urlparse

import requests

URL_PADRAO = "http://127.0.0.1:11434"
_HOSTS_LOCAIS = {"127.0.0.1", "localhost", "::1", "[::1]"}


class ErroPrivacidade(Exception):
    pass


class ErroModelo(Exception):
    pass


def _nuvem(url: str) -> bool:
    from . import nuvem

    return url == nuvem.NUVEM


def validar_local(url: str) -> str:
    if _nuvem(url):  # IA na nuvem: só no modo servidor, com chave e com texto anonimizado (core/nuvem.py)
        from . import nuvem

        nuvem.checar_uso()
        return url
    host = (urlparse(url).hostname or "").lower()
    if host not in _HOSTS_LOCAIS and f"[{host}]" not in _HOSTS_LOCAIS:
        raise ErroPrivacidade(
            f"O endereço '{url}' não é local. Para proteger o sigilo, o app só "
            "conversa com um modelo rodando neste computador."
        )
    return url.rstrip("/")


def listar_modelos(url: str = URL_PADRAO) -> list[str]:
    url = validar_local(url)
    if _nuvem(url):
        from . import nuvem

        return [nuvem.modelo()]
    try:
        r = requests.get(f"{url}/api/tags", timeout=5)
        r.raise_for_status()
    except requests.RequestException as e:
        raise ErroModelo(
            "Não consegui falar com o Ollama. Ele está instalado e aberto? "
            f"({e.__class__.__name__})"
        ) from e
    return sorted(m["name"] for m in r.json().get("models", []))


MODELO_RECOMENDADO = "qwen2.5:7b"
MODELO_BUSCA = "bge-m3"  # embeddings multilíngues (bom em português)


def embeddar(modelo: str, textos: list[str], url: str = URL_PADRAO, timeout: int = 600) -> list[list[float]]:
    """Vetores de significado dos textos, calculados pelo Ollama local."""
    url = validar_local(url)
    if _nuvem(url):
        raise ErroModelo("A busca nas obras ainda não está disponível no servidor.")
    try:
        r = requests.post(f"{url}/api/embed", json={"model": modelo, "input": textos}, timeout=timeout)
        if r.status_code == 404:
            raise ErroModelo(f"Modelo de busca '{modelo}' não encontrado. Baixe com: ollama pull {modelo}")
        r.raise_for_status()
        vetores = r.json().get("embeddings")
    except requests.RequestException as e:
        raise ErroModelo(f"Falha ao calcular a busca: {e}") from e
    if not vetores or len(vetores) != len(textos):
        raise ErroModelo("O Ollama não devolveu os vetores esperados.")
    return vetores


_MARCAS_BUSCA = ("bge-", "embed", "minilm", "e5-", "gte-", "arctic-embed")


def eh_modelo_de_busca(nome: str) -> bool:
    """Modelos de embeddings não escrevem texto: ficam fora da lista do redator."""
    n = nome.lower()
    return any(m in n for m in _MARCAS_BUSCA)


def tem_modelo(nome: str, instalados: list[str]) -> bool:
    """'bge-m3' casa com 'bge-m3:latest'."""
    base = nome.split(":")[0]
    return any(i == nome or (":" not in nome and i.split(":")[0] == base) for i in instalados)


def baixar_modelo_stream(
    modelo: str = MODELO_RECOMENDADO,
    url: str = URL_PADRAO,
    timeout: int = 7200,
) -> Iterator[tuple[str, int, int]]:
    """Baixa um modelo pelo Ollama. Gera (status, bytes_baixados, bytes_total)."""
    url = validar_local(url)
    if _nuvem(url):
        raise ErroModelo("Na nuvem não há modelo para baixar.")
    try:
        with requests.post(
            f"{url}/api/pull",
            json={"model": modelo, "name": modelo, "stream": True},
            stream=True,
            timeout=timeout,
        ) as r:
            r.raise_for_status()
            for linha in r.iter_lines():
                if not linha:
                    continue
                dados = json.loads(linha)
                if "error" in dados:
                    raise ErroModelo(dados["error"])
                yield (
                    dados.get("status", ""),
                    int(dados.get("completed") or 0),
                    int(dados.get("total") or 0),
                )
    except requests.RequestException as e:
        raise ErroModelo(f"Falha ao baixar o modelo: {e}") from e


def conversar_stream(
    modelo: str,
    sistema: str,
    usuario: str,
    url: str = URL_PADRAO,
    num_ctx: int = 16384,
    temperatura: float = 0.2,
    timeout: int = 3600,
) -> Iterator[str]:
    """Gera a resposta aos poucos (pedaços de texto)."""
    url = validar_local(url)
    if _nuvem(url):
        from . import nuvem

        yield from nuvem.conversar_stream(sistema, usuario, modelo)
        return
    corpo = {
        "model": modelo,
        "stream": True,
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ],
        "options": {"num_ctx": num_ctx, "temperature": temperatura},
    }
    try:
        with requests.post(f"{url}/api/chat", json=corpo, stream=True, timeout=timeout) as r:
            if r.status_code == 404:
                raise ErroModelo(
                    f"Modelo '{modelo}' não encontrado. Baixe com: ollama pull {modelo}"
                )
            r.raise_for_status()
            for linha in r.iter_lines():
                if not linha:
                    continue
                dados = json.loads(linha)
                if "error" in dados:
                    raise ErroModelo(dados["error"])
                pedaco = dados.get("message", {}).get("content", "")
                if pedaco:
                    yield pedaco
                if dados.get("done"):
                    break
    except requests.RequestException as e:
        raise ErroModelo(f"Falha ao conversar com o Ollama: {e}") from e


def conversar(modelo: str, sistema: str, usuario: str, **kw) -> str:
    return "".join(conversar_stream(modelo, sistema, usuario, **kw))
