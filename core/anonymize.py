"""Anonimização local de transcrições.

Duas camadas:
1. Nomes informados pelo analista (pessoas, lugares, instituições) -> rótulos.
2. Padrões de dados pessoais (CPF, CNPJ, e-mail, telefone, CEP) -> rótulos.

A anonimização automática NÃO é perfeita (apelidos, diminutivos e referências
indiretas podem escapar). O texto anonimizado deve ser sempre revisado.
"""

from __future__ import annotations

import re
import string
import unicodedata
from dataclasses import dataclass, field

# Palavras de ligação que não devem ser tratadas como "nome" isolado.
_CONECTORES = {"da", "de", "do", "das", "dos", "e", "di", "du", "van", "von", "la", "le"}

_PADROES = [
    ("CPF", re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")),
    ("CNPJ", re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("CEP", re.compile(r"(?<!\d)\d{5}-\d{3}(?!\d)")),
    (
        "TELEFONE",
        re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\s?\d{4}[-\s]?\d{4}(?!\d)"),
    ),
]


@dataclass
class Resultado:
    texto: str
    contagem: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.contagem.values())


def _dobrar(texto: str) -> str:
    """Minúsculas e sem acento, preservando o comprimento (1 caractere -> 1 caractere)."""
    saida = []
    for ch in texto:
        base = unicodedata.normalize("NFD", ch)[0]
        saida.append((base.lower() or base)[0])
    return "".join(saida)


def _rotulo(texto: str) -> str:
    limpo = re.sub(r"\s+", " ", texto.strip()).upper()
    return f"[{limpo}]"


def _letra(indice: int) -> str:
    letras = string.ascii_uppercase
    s = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        s = letras[resto] + s
    return s


def _entradas(linhas: list[str], rotulo_padrao: str | None) -> list[tuple[str, str]]:
    """Converte linhas 'Nome' ou 'Nome = rótulo' em pares (nome, rótulo)."""
    pares: list[tuple[str, str]] = []
    contador = 0
    for linha in linhas:
        linha = linha.strip()
        if not linha:
            continue
        if "=" in linha:
            nome, _, rot = linha.partition("=")
            nome, rot = nome.strip(), rot.strip()
            if nome and rot:
                pares.append((nome, _rotulo(rot)))
                continue
            linha = nome or linha.replace("=", "").strip()
        if rotulo_padrao is not None:
            pares.append((linha, _rotulo(rotulo_padrao)))
        else:
            pares.append((linha, _rotulo(f"Nome {_letra(contador)}")))
            contador += 1
    return pares


def _termos_de(nome: str) -> list[str]:
    """Nome completo + cada parte relevante (>=3 letras, fora conectores)."""
    termos = [nome]
    for parte in re.split(r"\s+", nome.strip()):
        if len(parte) >= 3 and _dobrar(parte) not in _CONECTORES:
            termos.append(parte)
    # sem duplicatas, mantendo ordem
    vistos, unicos = set(), []
    for t in termos:
        k = _dobrar(t)
        if k not in vistos:
            vistos.add(k)
            unicos.append(t)
    return unicos


def anonimizar(
    texto: str,
    nomes_paciente: list[str] | None = None,
    outros_nomes: list[str] | None = None,
    termo_paciente: str = "paciente",
    padroes: bool = True,
) -> Resultado:
    """Substitui nomes e dados pessoais por rótulos.

    nomes_paciente: nomes/apelidos do paciente -> [PACIENTE] (ou [ANALISANDO]).
    outros_nomes: uma entrada por item; use 'Nome = rótulo' para rótulo fixo
        (ex.: 'Carlos = marido'); sem rótulo vira [NOME A], [NOME B]...
    """
    pares: list[tuple[str, str]] = []
    pares += _entradas(nomes_paciente or [], termo_paciente)
    pares += _entradas(outros_nomes or [], None)

    dobrado = _dobrar(texto)
    achados: list[tuple[int, int, str, str]] = []  # inicio, fim, rotulo, categoria

    for nome, rotulo in pares:
        for termo in _termos_de(nome):
            chave = _dobrar(termo)
            if not chave:
                continue
            padrao = re.compile(r"(?<!\w)" + re.escape(chave) + r"(?!\w)")
            for m in padrao.finditer(dobrado):
                achados.append((m.start(), m.end(), rotulo, "NOMES"))

    if padroes:
        for categoria, padrao in _PADROES:
            for m in padrao.finditer(texto):
                achados.append((m.start(), m.end(), _rotulo(categoria), categoria))

    # Resolve sobreposições: começa mais cedo, depois o trecho mais longo.
    achados.sort(key=lambda a: (a[0], -(a[1] - a[0])))
    escolhidos: list[tuple[int, int, str, str]] = []
    fim_atual = -1
    for a in achados:
        if a[0] >= fim_atual:
            escolhidos.append(a)
            fim_atual = a[1]

    contagem: dict[str, int] = {}
    partes: list[str] = []
    cursor = 0
    for inicio, fim, rotulo, categoria in escolhidos:
        partes.append(texto[cursor:inicio])
        partes.append(rotulo)
        cursor = fim
        chave_rel = rotulo if categoria == "NOMES" else categoria
        contagem[chave_rel] = contagem.get(chave_rel, 0) + 1
    partes.append(texto[cursor:])
    return Resultado("".join(partes), contagem)


def linhas(texto: str) -> list[str]:
    return [l for l in (texto or "").splitlines() if l.strip()]
