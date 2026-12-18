"""Exporta o rascunho (Markdown simples) para um arquivo Word (.docx)."""

from __future__ import annotations

import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

AVISO_RASCUNHO = (
    "RASCUNHO gerado com apoio de IA, a partir de transcrição automática. "
    "Revise, corrija e valide antes de assinar ou arquivar. "
    "(Apague este aviso ao finalizar.)"
)

_NEGRITO = re.compile(r"(\*\*[^*]+\*\*)")
_ITALICO = re.compile(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])")


def _runs(paragrafo, texto: str) -> None:
    for pedaco in _NEGRITO.split(texto):
        if pedaco.startswith("**") and pedaco.endswith("**") and len(pedaco) > 4:
            paragrafo.add_run(pedaco[2:-2]).bold = True
            continue
        ultimo = 0
        for m in _ITALICO.finditer(pedaco):
            if m.start() > ultimo:
                paragrafo.add_run(pedaco[ultimo : m.start()])
            paragrafo.add_run(m.group(1)).italic = True
            ultimo = m.end()
        if ultimo < len(pedaco):
            paragrafo.add_run(pedaco[ultimo:])


def markdown_para_docx(markdown: str, incluir_aviso: bool = True) -> bytes:
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)

    if incluir_aviso:
        p = doc.add_paragraph()
        r = p.add_run(AVISO_RASCUNHO)
        r.italic = True
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0xB0, 0x2A, 0x2A)

    for bruto in markdown.splitlines():
        linha = bruto.rstrip()
        if not linha.strip():
            continue
        if linha.startswith("### "):
            doc.add_heading(linha[4:].strip(), level=3)
        elif linha.startswith("## "):
            doc.add_heading(linha[3:].strip(), level=2)
        elif linha.startswith("# "):
            titulo = doc.add_heading(linha[2:].strip(), level=1)
            titulo.alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif re.match(r"^\s*[-*•]\s+", linha):
            _runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*•]\s+", "", linha))
        elif re.match(r"^\s*\d+[.)]\s+", linha):
            _runs(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+[.)]\s+", "", linha))
        elif linha.lstrip().startswith(">"):
            _runs(doc.add_paragraph(style="Quote"), linha.lstrip()[1:].strip())
        else:
            _runs(doc.add_paragraph(), linha.strip())

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
