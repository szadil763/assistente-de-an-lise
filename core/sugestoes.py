"""Sugestões de leitura a partir das obras do analista.

Princípio central: a CITAÇÃO (autor, obra, local, trecho) é sempre copiada do
índice, nunca escrita pelo modelo de linguagem. O modelo só escreve uma nota
curta e uma pergunta, e pode responder "sem relação", o que descarta a sugestão.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import llm
from .biblioteca import Indice

PALAVRAS_JANELA = 110
MAX_POR_OBRA = 3
TAMANHO_CITACAO = 700  # caracteres mostrados do trecho da obra

_LINHA_TEMPO = re.compile(r"^\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*(.*)$")


@dataclass
class Janela:
    tempo: str  # "12:34" ou "" se não houver marcação
    texto: str


@dataclass
class Sugestao:
    tempo: str
    trecho_sessao: str
    autor: str
    titulo: str
    lente: str
    local: str
    trecho_obra: str  # cópia literal da obra
    similaridade: float
    nota: str = ""
    pergunta: str = ""

    def citacao(self) -> str:
        """Referência curta, montada só com dados do índice."""
        autor = f"{self.autor}, " if self.autor else ""
        return f"{autor}{self.titulo}, {self.local}"


def janelas(transcricao: str, palavras: int = PALAVRAS_JANELA) -> list[Janela]:
    """Agrupa as linhas da transcrição em janelas de ~110 palavras, guardando o tempo inicial."""
    saida: list[Janela] = []
    atual: list[str] = []
    tempo_atual, n = "", 0
    for linha in transcricao.splitlines():
        if not linha.strip():
            continue
        m = _LINHA_TEMPO.match(linha.strip())
        tempo, texto = (m.group(1), m.group(2)) if m else ("", linha.strip())
        if not atual:
            tempo_atual = tempo
        atual.append(texto)
        n += len(texto.split())
        if n >= palavras:
            saida.append(Janela(tempo_atual, " ".join(atual)))
            atual, n = [], 0
    if atual and n >= 15:
        saida.append(Janela(tempo_atual, " ".join(atual)))
    return saida


def _prompt_relacao() -> str:
    return (
        "Você ajuda um analista a relacionar um trecho de uma sessão com um trecho de uma obra "
        "que ele estuda. Responda em português do Brasil, em EXATAMENTE este formato:\n"
        "RELAÇÃO: SIM ou NÃO\n"
        "NOTA: (1 a 2 frases dizendo, como hipótese e sem afirmar nada sobre o paciente, em que "
        "ponto o trecho da sessão pode dialogar com o trecho da obra. Use apenas o que está nos dois trechos.)\n"
        "PERGUNTA: (uma pergunta aberta que o analista poderia se fazer.)\n\n"
        "Se a relação for fraca, genérica ou forçada, responda somente 'RELAÇÃO: NÃO'. "
        "Não cite obras, autores, páginas ou conceitos que não estejam nos trechos fornecidos. "
        "Não diagnostique e não interprete o inconsciente do paciente."
    )


def _interpretar(resposta: str) -> tuple[bool, str, str]:
    m = re.search(r"RELA[ÇC][ÃA]O:\s*(SIM|N[ÃA]O)", resposta, re.IGNORECASE)
    if not m or m.group(1).upper().startswith("N"):
        return False, "", ""
    nota = re.search(r"NOTA:\s*(.+?)(?=\n\s*PERGUNTA:|\Z)", resposta, re.IGNORECASE | re.DOTALL)
    perg = re.search(r"PERGUNTA:\s*(.+)", resposta, re.IGNORECASE | re.DOTALL)
    nota_t = nota.group(1).strip() if nota else ""
    if not nota_t:
        return False, "", ""
    return True, nota_t, (perg.group(1).strip() if perg else "")


def _recorte(texto: str, limite: int = TAMANHO_CITACAO) -> str:
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(" ", 1)[0]
    return corte + "…"


def sugerir(
    transcricao: str,
    indice: Indice,
    modelo_emb: str,
    modelo_llm: str,
    url: str = llm.URL_PADRAO,
    max_sugestoes: int = 8,
    minimo: float = 0.40,
    num_ctx: int = 8192,
    avisar: Callable[[float, str], None] | None = None,
) -> list[Sugestao]:
    """Busca nas obras os trechos mais próximos da sessão e valida cada um com o modelo."""
    jans = janelas(transcricao)
    if not jans:
        return []
    if avisar:
        avisar(0.05, "Calculando a busca pela sessão…")
    consultas = np.array(llm.embeddar(modelo_emb, [j.texto for j in jans], url), dtype=np.float32)
    consultas /= np.maximum(np.linalg.norm(consultas, axis=1, keepdims=True), 1e-9)
    if consultas.shape[1] != indice.matriz.shape[1]:
        raise llm.ErroModelo(
            "As obras foram indexadas com outro modelo de busca. Reindexe a biblioteca."
        )

    sims = consultas @ indice.matriz.T  # (janelas, trechos)
    candidatos: dict[int, tuple[float, int]] = {}  # trecho -> (melhor score, janela)
    for i in range(sims.shape[0]):
        for j in np.argsort(-sims[i])[:3]:
            s = float(sims[i, j])
            if s >= minimo and (j not in candidatos or s > candidatos[j][0]):
                candidatos[int(j)] = (s, i)

    ordenados = sorted(candidatos.items(), key=lambda kv: -kv[1][0])
    por_obra: dict[str, int] = {}
    escolhidos = []
    for j, (s, i) in ordenados:
        obra = indice.meta[j]["obra_id"]
        if por_obra.get(obra, 0) >= MAX_POR_OBRA:
            continue
        por_obra[obra] = por_obra.get(obra, 0) + 1
        escolhidos.append((j, s, i))
        if len(escolhidos) >= max_sugestoes * 2:
            break

    resultado: list[Sugestao] = []
    for n, (j, s, i) in enumerate(escolhidos):
        if len(resultado) >= max_sugestoes:
            break
        if avisar:
            avisar(0.15 + 0.85 * n / max(len(escolhidos), 1), f"Avaliando sugestão {n + 1} de {len(escolhidos)}…")
        m, jan = indice.meta[j], jans[i]
        usuario = (
            f"TRECHO DA SESSÃO{' [' + jan.tempo + ']' if jan.tempo else ''}:\n{jan.texto}\n\n"
            f"TRECHO DA OBRA ({m['autor'] or 'autor não informado'}, {m['titulo']}, {m['local']}):\n"
            f"{_recorte(m['texto'], 1200)}"
        )
        resposta = llm.conversar(
            modelo_llm, _prompt_relacao(), usuario, url=url, num_ctx=num_ctx, temperatura=0.1
        )
        ok, nota, pergunta = _interpretar(resposta)
        if not ok:
            continue
        resultado.append(
            Sugestao(
                tempo=jan.tempo,
                trecho_sessao=jan.texto,
                autor=m["autor"],
                titulo=m["titulo"],
                lente=m["lente"],
                local=m["local"],
                trecho_obra=_recorte(m["texto"]),
                similaridade=s,
                nota=nota,
                pergunta=pergunta,
            )
        )
    if avisar:
        avisar(1.0, f"{len(resultado)} sugestões prontas.")
    return resultado


def formatar_referencias(aceitas: list[Sugestao]) -> str:
    """Texto entregue ao modelo que redige o relato: só o que o analista aceitou."""
    blocos = []
    for k, s in enumerate(aceitas, 1):
        quando = f" (sessão, [{s.tempo}])" if s.tempo else ""
        blocos.append(
            f"{k}. CITAÇÃO: {s.citacao()}{quando}\n"
            f"   Trecho da sessão: {s.trecho_sessao}\n"
            f"   Trecho da obra (literal): \"{s.trecho_obra}\"\n"
            f"   Nota: {s.nota}"
            + (f"\n   Pergunta: {s.pergunta}" if s.pergunta else "")
        )
    return "\n\n".join(blocos)
