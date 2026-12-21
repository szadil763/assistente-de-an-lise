"""Gera js/dados.js (modelos, instruções e paciente piloto) a partir dos arquivos do app em Python.
Uso:  python artefato/gerar_dados.py   (rode de novo se mudar modelos/*.md ou core/piloto.py)"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from core import piloto  # noqa: E402

ordem = ["prontuario", "supervisao", "evolucao", "laudo", "analise"]
dados = {
    "INSTRUCOES": (RAIZ / "modelos/_instrucoes_gerais.md").read_text(encoding="utf-8"),
    "MODELOS": {t: (RAIZ / f"modelos/{t}.md").read_text(encoding="utf-8") for t in ordem},
    "PILOTO": {
        "codigo": piloto.CODIGO, "sessao": piloto.SESSAO_ATUAL, "duracao": "07:40",
        "transcricao": piloto.TRANSCRICAO, "nomesPaciente": piloto.NOME_PACIENTE, "outrosNomes": piloto.OUTROS_NOMES,
        "notas": piloto.NOTAS, "finalidade": piloto.FINALIDADE_LAUDO, "tituloObra": piloto.TITULO_OBRA,
        "textoObra": piloto.OBRA_EXEMPLO,
        "anteriores": [{"dias": d, "sessao": n, "resumo": r} for d, n, r in piloto.ANTERIORES],
    },
}
saida = RAIZ / "artefato/js/dados.js"
saida.write_text(
    "/* Gerado por artefato/gerar_dados.py a partir de modelos/*.md e core/piloto.py. Não edite à mão. */\n"
    "window.DADOS = " + json.dumps(dados, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
print("ok", saida, saida.stat().st_size, "bytes")
