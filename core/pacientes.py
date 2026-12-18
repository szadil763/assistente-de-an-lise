"""Memória longitudinal por paciente (etapa 3).

Guarda, na pasta de dados do analista, só um RESUMO curto por sessão, escrito a partir
do texto já anonimizado e revisado pelo analista. Nunca guarda áudio nem transcrição.
Tudo fica no computador; o analista pode apagar uma sessão ou o paciente inteiro.
"""

from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field

from . import llm
from .biblioteca import pasta_dados

MAX_PALAVRAS_RESUMO = 220
# Quantas sessões anteriores entram no contexto (as mais recentes).
SESSOES_NO_CONTEXTO = 8


class ErroPaciente(Exception):
    pass


@dataclass
class SessaoSalva:
    sessao: str
    data: str  # AAAA-MM-DD
    resumo: str
    id: str = ""
    salvo_em: float = field(default_factory=time.time)


def _slug(codigo: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", codigo.strip(), flags=re.UNICODE).strip("_").lower()
    if not s:
        raise ErroPaciente("Informe o código do paciente.")
    return s


def _pasta(codigo: str):
    return pasta_dados() / "pacientes" / _slug(codigo)


def _arquivo(codigo: str):
    return _pasta(codigo) / "sessoes.json"


def listar_pacientes() -> list[str]:
    base = pasta_dados() / "pacientes"
    return sorted(p.name for p in base.iterdir() if p.is_dir()) if base.exists() else []


def carregar(codigo: str) -> list[SessaoSalva]:
    try:
        arq = _arquivo(codigo)
    except ErroPaciente:
        return []
    if not arq.exists():
        return []
    itens = json.loads(arq.read_text(encoding="utf-8"))
    sessoes = [SessaoSalva(**i) for i in itens]
    return sorted(sessoes, key=lambda s: (s.data, s.salvo_em))


def _gravar(codigo: str, sessoes: list[SessaoSalva]) -> None:
    pasta = _pasta(codigo)
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / "sessoes.json.tmp"
    tmp.write_text(json.dumps([asdict(s) for s in sessoes], ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_arquivo(codigo))


def salvar_sessao(codigo: str, sessao: str, data: str, resumo: str) -> SessaoSalva:
    """Grava (ou substitui, se já houver a mesma sessão nº e data) o resumo de uma sessão."""
    resumo = resumo.strip()
    if not resumo:
        raise ErroPaciente("O resumo está vazio.")
    if len(resumo.split()) > MAX_PALAVRAS_RESUMO * 2:
        raise ErroPaciente("O resumo está longo demais; deixe em poucas linhas.")
    existentes = carregar(codigo)
    chave = (sessao.strip(), data)
    novo = SessaoSalva(sessao=sessao.strip(), data=data, resumo=resumo, id=uuid.uuid4().hex[:12])
    restantes = [s for s in existentes if (s.sessao, s.data) != chave]
    _gravar(codigo, restantes + [novo])
    return novo


def apagar_sessao(codigo: str, id_sessao: str) -> None:
    _gravar(codigo, [s for s in carregar(codigo) if s.id != id_sessao])


def apagar_paciente(codigo: str) -> None:
    pasta = _pasta(codigo)
    if pasta.exists():
        shutil.rmtree(pasta)


def _data_br(iso: str) -> str:
    try:
        a, m, d = iso.split("-")
        return f"{d}/{m}/{a}"
    except ValueError:
        return iso


def anteriores(codigo: str, antes_de: str) -> list[SessaoSalva]:
    """Sessões salvas com data anterior à sessão atual (AAAA-MM-DD), as mais recentes por último."""
    return [s for s in carregar(codigo) if s.data < antes_de][-SESSOES_NO_CONTEXTO:]


def formatar_historico(sessoes: list[SessaoSalva]) -> str:
    return "\n".join(
        f"- Sessão {s.sessao or 's/n'} ({_data_br(s.data)}): {s.resumo.strip()}" for s in sessoes
    )


def gerar_resumo(
    transcricao: str, notas: str, modelo: str, url: str = llm.URL_PADRAO, num_ctx: int = 16384, termo: str = "paciente"
) -> str:
    """Propõe um resumo curto para a memória. O analista revisa antes de salvar."""
    sistema = (
        f"Você ajuda um analista a manter a memória de acompanhamento de um {termo}. "
        "Escreva em português do Brasil, tom sóbrio, SOMENTE com o que está na transcrição e nas notas. "
        f"Faça um resumo factual de até {MAX_PALAVRAS_RESUMO} palavras: temas centrais, "
        "acontecimentos relatados, combinados e o que ficou em aberto para a próxima sessão. "
        "Não interprete, não diagnostique, não invente. Preserve marcadores como [PACIENTE] ou [NOME A]. "
        "Responda só com o texto do resumo, sem título."
    )
    usuario = f"NOTAS DO ANALISTA:\n{notas.strip() or '[sem notas]'}\n\nTRANSCRIÇÃO:\n{transcricao.strip()}"
    return llm.conversar(modelo, sistema, usuario, url=url, num_ctx=num_ctx).strip()
