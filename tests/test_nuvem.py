import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import draft, llm, nuvem, trabalhos

RAIZ = Path(__file__).resolve().parent.parent
CHAVE = "sk-ant-chave-de-teste-123"


@pytest.fixture
def api(monkeypatch, tmp_path):
    """Servidor falso da API: guarda o que recebeu e responde em fluxo (SSE)."""
    estado = {"pedidos": [], "status": 200, "texto": ["Rascunho ", "pronto ", "com acentuação: não."]}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            estado["pedidos"].append({"corpo": corpo, "cab": dict(self.headers)})
            self.send_response(estado["status"]); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            if estado["status"] != 200:
                self.wfile.write(json.dumps({"error": {"message": "detalhe interno"}}).encode()); return
            for pedaco in estado["texto"]:
                ev = {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": pedaco}}
                self.wfile.write(f"event: content_block_delta\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
            self.wfile.write(b'event: message_stop\ndata: {"type":"message_stop"}\n\n')

        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(nuvem, "URL_API", f"http://127.0.0.1:{srv.server_port}/v1/messages")
    monkeypatch.setenv("ASSISTENTE_SERVIDOR", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", CHAVE)
    monkeypatch.setenv("ASSISTENTE_DADOS", str(tmp_path))
    yield estado
    srv.shutdown()


def _conversar(usuario="Texto anonimizado: [PACIENTE] falou da [MÃE].", nomes=(["Maria"], ["Ana = mãe"])):
    with nuvem.com_anonimizacao(*nomes):
        return llm.conversar(nuvem.modelo(), "Seja sóbrio.", usuario, url=nuvem.NUVEM)


def test_envia_texto_anonimizado_e_remonta_a_resposta_em_fluxo(api):
    assert _conversar() == "Rascunho pronto com acentuação: não."
    p = api["pedidos"][0]
    assert p["cab"]["x-api-key"] == CHAVE and p["corpo"]["stream"] is True
    assert p["corpo"]["model"] == nuvem.MODELO_PADRAO


def test_nome_que_sobrou_bloqueia_o_envio_antes_de_sair(api):
    with pytest.raises(llm.ErroPrivacidade, match="Ainda há nomes"):
        _conversar("A Maria disse que a Ana chegou.")
    assert api["pedidos"] == []  # nada foi enviado
    with pytest.raises(llm.ErroPrivacidade):
        _conversar("Meu telefone é (11) 91234-5678.")
    assert api["pedidos"] == []


def test_falha_fechada_sem_declarar_a_anonimizacao(api):
    with pytest.raises(llm.ErroPrivacidade, match="Anonimização não confirmada"):
        llm.conversar("x", "s", "texto qualquer", url=nuvem.NUVEM)
    assert api["pedidos"] == []


def test_no_computador_local_a_nuvem_e_recusada(api, monkeypatch):
    monkeypatch.delenv("ASSISTENTE_SERVIDOR")
    with pytest.raises(llm.ErroPrivacidade):
        _conversar()
    assert api["pedidos"] == []
    assert not nuvem.configurada()
    with pytest.raises(llm.ErroPrivacidade):  # o endereço não-local continua barrado
        llm.validar_local("http://exemplo.com:11434")


def test_sem_chave_explica_o_que_falta(api, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert not nuvem.configurada()
    with pytest.raises(llm.ErroModelo, match="ANTHROPIC_API_KEY"):
        _conversar()


def test_erros_da_api_viram_mensagem_clara_sem_vazar_a_chave(api):
    for status, trecho in [(401, "chave"), (429, "muitos pedidos"), (529, "sobrecarregada")]:
        api["status"] = status
        with pytest.raises(llm.ErroModelo) as e:
            _conversar()
        assert trecho in str(e.value) and CHAVE not in str(e.value)


def test_todos_os_documentos_passam_na_conferencia_de_anonimizacao(api):
    trans = "[00:01] [PACIENTE] disse que sonhou com a [MÃE].\n[00:20] Falou do trabalho e do cansaço."
    for tipo in draft.DOCUMENTOS:
        meta = draft.Meta(codigo="P-014", sessao="3", data="20/12/2026", duracao="50 min", finalidade="Escola")
        with nuvem.com_anonimizacao(["Maria"], ["Ana = mãe"]):
            saida = "".join(draft.gerar_stream(tipo, trans, "notas", meta, "x", url=nuvem.NUVEM,
                                                referencias="[ref]", historico="- Sessão 1: resumo"))
        assert saida.startswith("Rascunho"), tipo


def test_busca_nas_obras_nao_existe_no_servidor(api):
    with pytest.raises(llm.ErroModelo, match="obras"):
        llm.embeddar("bge-m3", ["a"], url=nuvem.NUVEM)


def test_app_fluxo_completo_no_servidor(api, monkeypatch):
    monkeypatch.setenv("ASSISTENTE_SENHA", "uma-senha-boa-123")
    monkeypatch.setattr(trabalhos, "iniciar_worker", lambda *a, **k: None)
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90).run()
    at.text_input[0].set_value("uma-senha-boa-123")
    [b for b in at.button if b.label == "Entrar"][0].click(); at.run()
    assert not at.exception
    at.session_state["transcricao"] = "[00:01] Maria contou que a Ana, sua mãe, ligou ontem."
    at.run()
    gerar = [b for b in at.button if b.label == "Gerar rascunhos"][0]
    assert gerar.disabled  # sem anonimizar, nada vai para a nuvem
    at.text_area(key="campo_nomes_paciente").set_value("Maria")
    at.text_area(key="campo_outros_nomes").set_value("Ana = mãe")
    at.text_area(key="campo_notas").set_value("Maria parecia cansada.")  # nome nas notas: tem de ser trocado
    at.run()
    [b for b in at.button if b.label == "Aplicar anonimização"][0].click(); at.run()
    assert "Maria" not in at.session_state["transcricao_anon"]
    [b for b in at.button if b.label == "Gerar rascunhos"][0].click(); at.run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    assert at.text_area(key="rascunho_prontuario").value.startswith("Rascunho")
    enviados = json.dumps(api["pedidos"], ensure_ascii=False)
    assert api["pedidos"] and "Maria" not in enviados and "Ana" not in enviados
    assert "[PACIENTE]" in enviados
