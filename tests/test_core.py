import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import anonymize, draft, llm
from core.docs import markdown_para_docx
from core.transcribe import Trecho, formatar_tempo, trechos_para_texto


# ───────────── anonimização ─────────────
def test_nome_completo_e_partes_acentos_e_caixa():
    r = anonymize.anonimizar(
        "A Maria da Silva disse que MARIA não vem. Joao e João vieram da casa da vizinha.",
        nomes_paciente=["Maria da Silva"],
        outros_nomes=["João"],
    )
    assert "Maria" not in r.texto and "MARIA" not in r.texto and "Silva" not in r.texto
    assert r.texto.count("[PACIENTE]") == 2
    assert r.texto.count("[NOME A]") == 2  # "Joao" e "João" caem no mesmo rótulo
    assert "da casa da vizinha" in r.texto  # conectores soltos não são removidos


def test_rotulo_personalizado_e_palavra_inteira():
    r = anonymize.anonimizar(
        "Carlos chegou. Carlosmagno não é ele.",
        outros_nomes=["Carlos = marido"],
    )
    assert r.texto.startswith("[MARIDO] chegou.")
    assert "Carlosmagno" in r.texto  # não troca pedaço de outra palavra


def test_padroes_pessoais():
    r = anonymize.anonimizar(
        "CPF 123.456.789-09, e-mail ana@ex.com.br, tel (11) 91234-5678, CEP 01310-100."
    )
    for dado in ["123.456.789-09", "ana@ex.com.br", "91234-5678", "01310-100"]:
        assert dado not in r.texto
    assert r.contagem.get("CPF") == 1 and r.contagem.get("EMAIL") == 1


def test_termo_analisando_e_texto_sem_alteracao():
    r = anonymize.anonimizar("Pedro falou.", nomes_paciente=["Pedro"], termo_paciente="analisando")
    assert r.texto == "[ANALISANDO] falou."
    limpo = anonymize.anonimizar("Nada a trocar aqui.")
    assert limpo.texto == "Nada a trocar aqui." and limpo.total == 0


def test_rotulos_a_z_aa():
    assert anonymize._letra(0) == "A" and anonymize._letra(25) == "Z" and anonymize._letra(26) == "AA"


# ───────────── transcrição (formatação) ─────────────
def test_formatar_tempo_e_texto():
    assert formatar_tempo(65) == "01:05" and formatar_tempo(3725) == "1:02:05"
    texto = trechos_para_texto([Trecho(0, 2, " olá "), Trecho(3, 4, "  "), Trecho(70, 75, "tchau")])
    assert texto == "[00:00] olá\n[01:10] tchau"


# ───────────── Word ─────────────
def test_docx_estrutura():
    from docx import Document

    md = "# Título\n## Seção\n- item **forte**\n1. um\n> citação\nTexto *itálico* normal"
    doc = Document(io.BytesIO(markdown_para_docx(md)))
    textos = [p.text for p in doc.paragraphs]
    assert any("RASCUNHO" in t for t in textos)
    assert "Título" in textos and "Seção" in textos
    assert "item forte" in textos and "Texto itálico normal" in textos
    sem_aviso = Document(io.BytesIO(markdown_para_docx(md, incluir_aviso=False)))
    assert not any("RASCUNHO" in p.text for p in sem_aviso.paragraphs)


# ───────────── privacidade do cliente LLM ─────────────
def test_recusa_endereco_remoto():
    with pytest.raises(llm.ErroPrivacidade):
        llm.validar_local("http://exemplo.com:11434")
    with pytest.raises(llm.ErroPrivacidade):
        llm.validar_local("https://192.168.0.10:11434")
    assert llm.validar_local("http://localhost:11434/") == "http://localhost:11434"
    assert llm.validar_local("http://127.0.0.1:11434") == "http://127.0.0.1:11434"


# ───────────── fluxo completo com Ollama falso ─────────────
class _OllamaFalso(BaseHTTPRequestHandler):
    pedidos: list[dict] = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        corpo = json.dumps({"models": [{"name": "falso:1b"}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        dados = json.loads(self.rfile.read(n))
        _OllamaFalso.pedidos.append(dados)
        if dados["model"] == "inexistente":
            self.send_response(404)
            self.end_headers()
            return
        resposta = "# Documento\n## Seção\nconteúdo gerado"
        self.send_response(200)
        self.end_headers()
        for pedaco in [resposta[:10], resposta[10:]]:
            self.wfile.write((json.dumps({"message": {"content": pedaco}, "done": False}) + "\n").encode())
        self.wfile.write((json.dumps({"message": {"content": ""}, "done": True}) + "\n").encode())


@pytest.fixture()
def ollama_falso():
    _OllamaFalso.pedidos.clear()
    servidor = HTTPServer(("127.0.0.1", 0), _OllamaFalso)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}"
    servidor.shutdown()


def test_listar_e_gerar_stream(ollama_falso):
    assert llm.listar_modelos(ollama_falso) == ["falso:1b"]
    meta = draft.Meta(codigo="P-01", sessao="3", data="18/12/2026", duracao="50:00")
    texto = "".join(
        draft.gerar_stream("prontuario", "[00:01] oi", "nota X", meta, "falso:1b", url=ollama_falso)
    )
    assert texto == "# Documento\n## Seção\nconteúdo gerado"
    pedido = _OllamaFalso.pedidos[-1]
    usuario = pedido["messages"][1]["content"]
    assert "P-01" in usuario and "nota X" in usuario and "[00:01] oi" in usuario
    assert "[não consta na sessão]" in pedido["messages"][0]["content"]
    assert "{codigo}" not in usuario


def test_modelo_inexistente_da_erro_claro(ollama_falso):
    with pytest.raises(llm.ErroModelo, match="ollama pull"):
        list(llm.conversar_stream("inexistente", "s", "u", url=ollama_falso))


def test_sessao_longa_resume_em_partes(ollama_falso):
    longa = "\n".join(f"[{i:02d}:00] " + "palavra " * 100 for i in range(80))  # ~8000 palavras
    assert draft.precisa_dividir(longa)
    partes = draft.dividir_em_partes(longa)
    assert len(partes) >= 2 and "\n".join(partes) == longa
    avisos = []
    texto = "".join(
        draft.gerar_stream(
            "supervisao", longa, "", draft.Meta(), "falso:1b", url=ollama_falso, avisar=avisos.append
        )
    )
    assert texto
    assert any("Resumindo parte" in a for a in avisos)
    # N chamadas de resumo + 1 final
    assert len(_OllamaFalso.pedidos) == len(partes) + 1
    assert "resumo fiel por partes" in _OllamaFalso.pedidos[-1]["messages"][1]["content"]


def test_termo_analisando_troca_nas_instrucoes():
    instr = draft.instrucoes_gerais("analisando")
    assert "[ANALISANDO]" in instr and "[PACIENTE]" not in instr


# ───────────── transcrição com modelo simulado ─────────────
def test_transcrever_com_modelo_simulado(monkeypatch):
    from types import SimpleNamespace

    from core import transcribe

    chamadas = {}

    class ModeloFalso:
        def transcribe(self, caminho, **kw):
            chamadas.update(kw, caminho=caminho)
            segs = [SimpleNamespace(start=0, end=5, text=" olá"), SimpleNamespace(start=5, end=10, text=" tchau")]
            return iter(segs), SimpleNamespace(duration=10.0)

    monkeypatch.setattr(transcribe, "_carregar_modelo", lambda t, d: ModeloFalso())
    vistos = []
    trechos = transcribe.transcrever("a.wav", vocabulario=" transferência ", progresso=vistos.append)
    assert [t.texto.strip() for t in trechos] == ["olá", "tchau"]
    assert vistos == [0.5, 1.0, 1.0]
    assert chamadas["language"] == "pt" and chamadas["vad_filter"] is True
    assert chamadas["initial_prompt"] == "transferência"
    assert transcribe.trechos_para_texto(trechos) == "[00:00] olá\n[00:05] tchau"


# ───────────── download do modelo pelo Ollama ─────────────
def test_baixar_modelo_stream_mostra_progresso(monkeypatch):
    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_lines(self):
            for d in [
                {"status": "pulling manifest"},
                {"status": "pulling abc", "total": 4000, "completed": 1000},
                {"status": "pulling abc", "total": 4000, "completed": 4000},
                {"status": "success"},
            ]:
                yield json.dumps(d).encode()

    visto = {}
    def falso_post(url, json=None, **kw):
        visto.update(url=url, corpo=json)
        return Resp()

    monkeypatch.setattr(llm.requests, "post", falso_post)
    passos = list(llm.baixar_modelo_stream("qwen2.5:7b", "http://127.0.0.1:11434"))
    assert passos[1] == ("pulling abc", 1000, 4000) and passos[-1][0] == "success"
    assert visto["url"].endswith("/api/pull") and visto["corpo"]["model"] == "qwen2.5:7b"


def test_baixar_modelo_recusa_endereco_remoto():
    with pytest.raises(llm.ErroPrivacidade):
        list(llm.baixar_modelo_stream("x", "http://exemplo.com"))
