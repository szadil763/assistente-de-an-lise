import hashlib
import io
import json
import re
import sys
import threading
import unicodedata
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import biblioteca, draft, llm, sugestoes


# ───────────── arquivos de teste ─────────────
def pdf_simples(paginas: list[str]) -> bytes:
    """PDF mínimo com texto selecionável (uma string por página)."""
    objs: list[bytes] = []
    n = len(paginas)
    fonte_id = 3 + 2 * n
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    for i, texto in enumerate(paginas):
        conteudo_id = 4 + 2 * i
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {conteudo_id} 0 R "
            f"/Resources << /Font << /F1 {fonte_id} 0 R >> >> >>".encode()
        )
        palavras = texto.split()
        linhas = [" ".join(palavras[k : k + 10]) for k in range(0, len(palavras), 10)]
        fluxo = "BT /F1 11 Tf 40 750 Td 14 TL\n"
        for l in linhas:
            esc = l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            fluxo += f"({esc}) '\n"
        fluxo += "ET"
        bruto = fluxo.encode("cp1252")
        objs.append(f"<< /Length {len(bruto)} >>\nstream\n".encode() + bruto + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    saida = bytearray(b"%PDF-1.4\n")
    offsets = []
    for k, o in enumerate(objs, 1):
        offsets.append(len(saida))
        saida += f"{k} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(saida)
    saida += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        saida += f"{off:010d} 00000 n \n".encode()
    saida += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(saida)


def epub_simples(capitulos: list[tuple[str, str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        itens = "".join(f'<item id="c{i}" href="c{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(capitulos)))
        refs = "".join(f'<itemref idref="c{i}"/>' for i in range(len(capitulos)))
        z.writestr(
            "OEBPS/content.opf",
            f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest>{itens}</manifest><spine>{refs}</spine></package>',
        )
        for i, (titulo, texto) in enumerate(capitulos):
            z.writestr(f"OEBPS/c{i}.xhtml", f"<html><body><h1>{titulo}</h1><p>{texto}</p><script>var x=1;</script></body></html>")
    return buf.getvalue()


LOREM_MAE = ("a mãe culpa culpa fantasia ausência abandono ódio amor " * 30).strip()
LOREM_TRABALHO = ("empresa chefe salário reunião projeto prazo escritório contrato " * 30).strip()


# ───────────── servidor Ollama falso ─────────────
def _fold(t: str) -> list[str]:
    t = unicodedata.normalize("NFD", t.lower())
    return re.findall(r"[a-z]+", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def _vetor(texto: str, dim: int = 256) -> list[float]:
    v = np.zeros(dim)
    for w in _fold(texto):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1
    return v.tolist()


class _Falso(BaseHTTPRequestHandler):
    chamadas_chat: list[str] = []

    def log_message(self, *a):
        pass

    def do_GET(self):  # /api/tags
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"models": [{"name": "bge-m3:latest"}, {"name": "falso-llm:latest"}]}).encode())

    def do_POST(self):
        dados = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()
        if self.path == "/api/embed":
            self.wfile.write(json.dumps({"embeddings": [_vetor(t) for t in dados["input"]]}).encode())
        else:  # /api/chat
            usuario = dados["messages"][1]["content"]
            _Falso.chamadas_chat.append(usuario)
            if "ESTRUTURA A SEGUIR" in usuario:  # pedido de rascunho
                resp = "# Documento\n## Seção\nrascunho de teste"
            elif "FORÇADO" in usuario:
                resp = "RELAÇÃO: NÃO"
            else:
                resp = "RELAÇÃO: SIM\nNOTA: Pode haver diálogo entre os dois trechos, como hipótese.\nPERGUNTA: O que a culpa sustenta aqui?"
            self.wfile.write((json.dumps({"message": {"content": resp}, "done": True}) + "\n").encode())


@pytest.fixture()
def ollama():
    _Falso.chamadas_chat.clear()
    srv = HTTPServer(("127.0.0.1", 0), _Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


# ───────────── extração ─────────────
def test_pdf_extrai_paginas():
    tipo, un = biblioteca.extrair("livro.pdf", pdf_simples(["primeira pagina sobre culpa " * 20, "segunda pagina " * 40]))
    assert tipo == "pdf" and [r for r, _ in un] == ["1", "2"]
    assert "culpa" in un[0][1] and "segunda" in un[1][1]


def test_pdf_acentos_e_parenteses():
    _, un = biblioteca.extrair("a.pdf", pdf_simples(["ação (mãe) e coração " * 30]))
    assert "mãe" in un[0][1] and "ação" in un[0][1]


def test_pdf_escaneado_sem_texto_da_erro_claro(monkeypatch):
    from core import ocr

    monkeypatch.setattr(ocr, "disponivel", lambda: False)
    with pytest.raises(biblioteca.ErroBiblioteca, match="digitalização"):
        biblioteca.extrair("scan.pdf", pdf_simples([""] * 12))


def test_epub_secoes_e_titulos():
    tipo, un = biblioteca.extrair("l.epub", epub_simples([("O Brincar", "texto " * 40), ("A Mãe", "outro " * 40)]))
    assert tipo == "epub"
    assert un[0][0] == "seção 1 (O Brincar)" and un[1][0] == "seção 2 (A Mãe)"
    assert "var x" not in un[0][1]  # scripts ignorados


def test_docx_txt_e_formato_invalido():
    from docx import Document

    d = Document()
    d.add_paragraph("palavra " * 500)
    b = io.BytesIO()
    d.save(b)
    tipo, un = biblioteca.extrair("a.docx", b.getvalue())
    assert tipo == "docx" and len(un) == 2 and un[0][0] == "parte 1"
    assert biblioteca.extrair("a.txt", ("oi " * 10).encode())[0] == "txt"
    with pytest.raises(biblioteca.ErroBiblioteca, match="não suportado"):
        biblioteca.extrair("a.exe", b"x")


@pytest.mark.parametrize("n,esperado", [(400, 2), (500, 3), (385, 2), (100, 1)])
def test_fatiar_tamanhos(n, esperado):
    trechos = biblioteca.fatiar([("1", " ".join(f"w{i}" for i in range(n)))])
    assert len(trechos) == esperado
    assert trechos[0].texto.split()[0] == "w0"
    if esperado > 1:  # sobreposição de 40 palavras
        assert trechos[1].texto.split()[0] == f"w{biblioteca.PASSO}"
    assert trechos[-1].texto.split()[-1] == f"w{n - 1}"  # nada fica de fora


def test_rotulo_local():
    assert biblioteca.rotulo_local("pdf", ["10", "11"], 0, 0) == "p. 10"
    assert biblioteca.rotulo_local("pdf", ["10", "11"], 0, 1) == "p. 10–11"
    assert biblioteca.rotulo_local("epub", ["seção 1", "seção 2"], 1, 1) == "seção 2"


# ───────────── biblioteca + busca ponta a ponta ─────────────
def _montar_biblioteca(url):
    biblioteca.indexar("mae.pdf", pdf_simples([LOREM_MAE, LOREM_MAE]), "O Luto da Mãe", "Autora A", "Klein", "falso-emb", url)
    biblioteca.indexar("trab.pdf", pdf_simples([LOREM_TRABALHO] * 2), "Psicologia do Trabalho", "Autor B", "Dejours", "falso-emb", url)


def test_indexar_listar_remover(ollama):
    _montar_biblioteca(ollama)
    obras = biblioteca.listar_obras()
    assert sorted(o.titulo for o in obras) == ["O Luto da Mãe", "Psicologia do Trabalho"]
    assert all(o.n_trechos >= 1 and o.modelo_emb == "falso-emb" for o in obras)
    assert biblioteca.obras_com_outro_modelo("outro") and not biblioteca.obras_com_outro_modelo("falso-emb")
    biblioteca.remover_obra(obras[0].id)
    assert len(biblioteca.listar_obras()) == 1
    biblioteca.remover_obra("../../etc")  # tentativa de sair da pasta não faz nada
    assert len(biblioteca.listar_obras()) == 1


def test_sugestoes_citacao_vem_do_livro(ollama):
    _montar_biblioteca(ollama)
    indice = biblioteca.carregar_indice("falso-emb")
    sessao = "[05:10] " + ("Eu sinto muita culpa pela minha mãe, ela me abandonou e eu sinto ódio e amor ao mesmo tempo " * 3)
    achadas = sugestoes.sugerir(sessao, indice, "falso-emb", "falso-llm", ollama, minimo=0.2)
    assert achadas, "deveria sugerir algo"
    topo = achadas[0]
    assert topo.titulo == "O Luto da Mãe" and topo.autor == "Autora A" and topo.lente == "Klein"
    assert topo.local.startswith("p. ") and topo.tempo == "05:10"
    assert topo.citacao().startswith("Autora A, O Luto da Mãe, p. ")
    # a citação é cópia literal do índice, nunca texto do modelo
    assert topo.trecho_obra.rstrip("…").strip() in LOREM_MAE
    assert topo.nota and topo.pergunta


def test_modelo_pode_descartar_sugestao(ollama):
    _montar_biblioteca(ollama)
    indice = biblioteca.carregar_indice("falso-emb")
    sessao = "[00:10] FORÇADO " + ("culpa mãe abandono ódio amor " * 12)
    assert sugestoes.sugerir(sessao, indice, "falso-emb", "x", ollama, minimo=0.2) == []
    assert _Falso.chamadas_chat  # o modelo foi consultado e disse NÃO


def test_filtro_por_lente_e_modelo_diferente(ollama):
    _montar_biblioteca(ollama)
    so_dejours = biblioteca.carregar_indice("falso-emb", {"Dejours"})
    assert {m["lente"] for m in so_dejours.meta} == {"Dejours"}
    assert biblioteca.carregar_indice("falso-emb", {"Inexistente"}) is None
    assert biblioteca.carregar_indice("outro-modelo") is None


def test_dimensao_diferente_pede_reindexar(ollama):
    _montar_biblioteca(ollama)
    indice = biblioteca.carregar_indice("falso-emb")
    indice.matriz = indice.matriz[:, :10]  # simula obra indexada com outro modelo
    with pytest.raises(llm.ErroModelo, match="Reindexe"):
        sugestoes.sugerir("[00:01] " + "culpa " * 40, indice, "falso-emb", "x", ollama)


# ───────────── janelas, parsing e integração com o rascunho ─────────────
def test_janelas_guardam_tempo_inicial():
    texto = "\n".join(f"[{i:02d}:00] " + "palavra " * 40 for i in range(6))
    jans = sugestoes.janelas(texto)
    assert jans[0].tempo == "00:00" and jans[1].tempo == "03:00"  # 3 linhas de 40 palavras >= 110
    assert sugestoes.janelas("sem marcação " * 60)[0].tempo == ""


@pytest.mark.parametrize(
    "resp,ok",
    [
        ("RELAÇÃO: SIM\nNOTA: texto\nPERGUNTA: p?", True),
        ("relacao: sim\nnota: texto livre\npergunta: p", True),
        ("RELAÇÃO: NÃO", False),
        ("RELAÇÃO: SIM", False),  # sem nota, descarta
        ("qualquer coisa", False),
    ],
)
def test_interpretar_resposta(resp, ok):
    assert sugestoes._interpretar(resp)[0] is ok


def test_referencias_so_no_relato_de_supervisao():
    s = sugestoes.Sugestao("05:10", "fala", "Autora A", "O Luto", "Klein", "p. 12", "trecho literal", 0.8, "nota", "pergunta")
    refs = sugestoes.formatar_referencias([s])
    assert "Autora A, O Luto, p. 12" in refs and "trecho literal" in refs
    meta = draft.Meta(codigo="P-1")
    _, sup = draft.montar_prompt("supervisao", "[00:01] oi", "", meta, refs)
    _, pro = draft.montar_prompt("prontuario", "[00:01] oi", "", meta, refs)
    assert "REFERÊNCIAS ACEITAS" in sup and "Autora A, O Luto, p. 12" in sup
    assert "REFERÊNCIAS ACEITAS" not in pro
    _, vazio = draft.montar_prompt("supervisao", "[00:01] oi", "", meta, "")
    assert "[nenhuma selecionada]" in vazio
    assert "Nunca cite autores" in draft.instrucoes_gerais()


def test_embeddar_recusa_endereco_remoto():
    with pytest.raises(llm.ErroPrivacidade):
        llm.embeddar("m", ["x"], "http://exemplo.com")


def test_tem_modelo():
    assert llm.tem_modelo("bge-m3", ["bge-m3:latest", "qwen2.5:7b"])
    assert not llm.tem_modelo("bge-m3", ["qwen2.5:7b"])
    assert llm.tem_modelo("qwen2.5:7b", ["qwen2.5:7b"]) and not llm.tem_modelo("qwen2.5:14b", ["qwen2.5:7b"])


@pytest.mark.parametrize("nome,busca", [
    ("bge-m3:latest", True), ("nomic-embed-text", True), ("mxbai-embed-large", True),
    ("all-minilm", True), ("qwen2.5:7b", False), ("llama3.1:8b", False), ("gemma3:12b", False),
])
def test_eh_modelo_de_busca(nome, busca):
    assert llm.eh_modelo_de_busca(nome) is busca
