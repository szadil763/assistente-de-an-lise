"""Montagem dos prompts e geração dos rascunhos (prontuário, supervisão)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from . import llm

PASTA_MODELOS = Path(__file__).resolve().parent.parent / "modelos"

DOCUMENTOS = {
    "prontuario": "Prontuário",
    "supervisao": "Relato para supervisão",
    "evolucao": "Evolução do acompanhamento",
    "laudo": "Laudo",
}

# Documentos que só fazem sentido com histórico salvo e que não vêm marcados por padrão.
SO_COM_HISTORICO = {"evolucao", "laudo"}
PADRAO = ["prontuario", "supervisao"]

# Acima disso, a transcrição é resumida em partes antes do rascunho final.
LIMITE_PALAVRAS = 5500
PALAVRAS_POR_PARTE = 3500


@dataclass
class Meta:
    codigo: str = ""
    sessao: str = ""
    data: str = ""
    duracao: str = ""
    termo: str = "paciente"
    finalidade: str = ""


def ler_modelo(tipo: str) -> str:
    return (PASTA_MODELOS / f"{tipo}.md").read_text(encoding="utf-8")


def instrucoes_gerais(termo: str = "paciente") -> str:
    texto = (PASTA_MODELOS / "_instrucoes_gerais.md").read_text(encoding="utf-8")
    if termo != "paciente":
        texto = texto.replace("[PACIENTE]", f"[{termo.upper()}]").replace(
            "paciente", termo
        )
    return texto


def preencher_cabecalho(modelo: str, meta: Meta) -> str:
    return (
        modelo.replace("{codigo}", meta.codigo or "[não informado]")
        .replace("{sessao}", meta.sessao or "[não informado]")
        .replace("{data}", meta.data or "[não informado]")
        .replace("{duracao}", meta.duracao or "[não informado]")
        .replace("{finalidade}", meta.finalidade or "[não informado]")
    )


def montar_prompt(
    tipo: str, transcricao: str, notas: str, meta: Meta, referencias: str = "", historico: str = ""
) -> tuple[str, str]:
    modelo = preencher_cabecalho(ler_modelo(tipo), meta)
    sistema = instrucoes_gerais(meta.termo)
    bloco_ref = ""
    if tipo in ("supervisao", "laudo"):
        bloco_ref = (
            "REFERÊNCIAS ACEITAS PELO ANALISTA (use SOMENTE estas na seção de referências, "
            "copiando a CITAÇÃO exatamente como está; não acrescente nenhuma outra obra, autor ou página):\n"
            f"{referencias.strip() or '[nenhuma selecionada]'}\n\n"
        )
    bloco_hist = ""
    if historico.strip():
        bloco_hist = (
            "HISTÓRICO DE SESSÕES ANTERIORES (resumos aprovados pelo analista; use só para dar continuidade e "
            "notar mudanças. NÃO trate como dito nesta sessão, NÃO tire citações daqui e NÃO complete lacunas "
            "da sessão atual com isto):\n"
            f"{historico.strip()}\n\n"
        )
    elif tipo in SO_COM_HISTORICO:
        bloco_hist = "HISTÓRICO DE SESSÕES ANTERIORES: [nenhum salvo]\n\n"
    usuario = (
        "ESTRUTURA A SEGUIR (preencha cada seção; o texto entre colchetes é instrução, "
        "não deve aparecer na resposta):\n\n"
        f"{modelo}\n\n"
        "NOTAS DO ANALISTA (prioridade):\n"
        f"{notas.strip() or '[sem notas]'}\n\n"
        f"{bloco_hist}{bloco_ref}"
        "TRANSCRIÇÃO (com tempos entre colchetes; sem identificação de quem fala):\n"
        f"{transcricao.strip()}\n"
    )
    return sistema, usuario


def dividir_em_partes(transcricao: str, palavras_por_parte: int = PALAVRAS_POR_PARTE) -> list[str]:
    partes, atual, contagem = [], [], 0
    for linha in transcricao.splitlines():
        n = len(linha.split())
        if atual and contagem + n > palavras_por_parte:
            partes.append("\n".join(atual))
            atual, contagem = [], 0
        atual.append(linha)
        contagem += n
    if atual:
        partes.append("\n".join(atual))
    return partes


def precisa_dividir(transcricao: str) -> bool:
    return len(transcricao.split()) > LIMITE_PALAVRAS


def resumir_partes(
    transcricao: str,
    modelo: str,
    url: str,
    num_ctx: int,
    termo: str = "paciente",
    avisar: Callable[[str], None] | None = None,
) -> str:
    """Condensa uma sessão longa em resumos fiéis por parte, preservando falas e tempos."""
    partes = dividir_em_partes(transcricao)
    sistema = (
        instrucoes_gerais(termo)
        + "\nTAREFA ATUAL: resuma fielmente o trecho abaixo, que é a parte {i} de {n} de uma sessão. "
        "Não interprete. Preserve, em aspas e com o tempo [mm:ss], as falas literais mais "
        "significativas. Responda em tópicos curtos, em ordem cronológica."
    )
    resumos = []
    for i, parte in enumerate(partes, 1):
        if avisar:
            avisar(f"Resumindo parte {i} de {len(partes)} da transcrição…")
        resumos.append(
            f"### Parte {i} de {len(partes)}\n"
            + llm.conversar(
                modelo,
                sistema.replace("{i}", str(i)).replace("{n}", str(len(partes))),
                parte,
                url=url,
                num_ctx=num_ctx,
            )
        )
    return "\n\n".join(resumos)


def gerar_stream(
    tipo: str,
    transcricao: str,
    notas: str,
    meta: Meta,
    modelo: str,
    url: str = llm.URL_PADRAO,
    num_ctx: int = 16384,
    avisar: Callable[[str], None] | None = None,
    referencias: str = "",
    historico: str = "",
) -> Iterator[str]:
    """Gera o rascunho aos poucos. Sessões muito longas passam por resumo em partes."""
    material = transcricao
    if precisa_dividir(transcricao):
        material = (
            "(Sessão longa: o material abaixo é um resumo fiel por partes da transcrição, "
            "com falas literais e tempos preservados.)\n\n"
            + resumir_partes(transcricao, modelo, url, num_ctx, meta.termo, avisar)
        )
    sistema, usuario = montar_prompt(tipo, material, notas, meta, referencias, historico)
    if avisar:
        avisar(f"Escrevendo {DOCUMENTOS.get(tipo, tipo).lower()}…")
    yield from llm.conversar_stream(modelo, sistema, usuario, url=url, num_ctx=num_ctx)
