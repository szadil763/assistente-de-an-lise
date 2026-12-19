import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import llm, preparo

RAIZ = Path(__file__).resolve().parent.parent


def test_plano_escolhe_modelos_pelo_computador():
    assert preparo.planejar(False, 4).llm == "qwen2.5:1.5b" and preparo.planejar(False, 4).aviso
    assert preparo.planejar(False, 8).llm == "qwen2.5:3b" and not preparo.planejar(False, 8).aviso
    p = preparo.planejar(False, 16)
    assert (p.llm, p.whisper) == ("qwen2.5:7b", "medium")
    assert preparo.planejar(True, 32).whisper == "large-v3"
    assert preparo.planejar(False, 0).llm == "qwen2.5:3b"  # memória desconhecida: escolha prudente
    assert "16 GB" in p.resumo() and "sem placa" in p.resumo()


def test_baixar_whisper_reporta_progresso_e_pede_so_os_arquivos_do_modelo(monkeypatch):
    import huggingface_hub

    visto = {}

    def falso(repo, allow_patterns=None, tqdm_class=None, **k):
        visto.update(repo=repo, padroes=allow_patterns)
        b = tqdm_class(total=1000, unit="B", desc="model.bin")
        b.update(400); b.update(600)
        return "/x"

    monkeypatch.setattr(huggingface_hub, "snapshot_download", falso)
    marcas = []
    preparo.baixar_whisper("small", lambda p, t: marcas.append((round(p, 2), t)))
    assert visto["repo"] == "Systran/faster-whisper-small" and "model.bin" in visto["padroes"]
    assert [m[0] for m in marcas] == [0.4, 1.0] and "small" in marcas[0][1]


def test_baixar_whisper_erro_vira_mensagem_clara(monkeypatch):
    import huggingface_hub

    def quebra(*a, **k):
        raise OSError("sem internet")

    monkeypatch.setattr(huggingface_hub, "snapshot_download", quebra)
    with pytest.raises(preparo.ErroPreparo, match="internet"):
        preparo.baixar_whisper("small", lambda p, t: None)


def test_executar_todas_roda_so_o_que_falta_em_ordem_com_progresso_geral():
    feito = []
    estado = {"a": True, "b": False, "c": False}

    def mk(nome):
        def ex(p):
            p(0.5, "meio"); feito.append(nome); estado[nome] = True; p(1.0, "fim")
        return preparo.Etapa(nome, "", lambda n=nome: estado[n], ex)

    marcas = []
    preparo.executar_todas([mk("a"), mk("b"), mk("c")], lambda p, t: marcas.append((p, t)))
    assert feito == ["b", "c"]
    assert marcas[0][1].startswith("Passo 1 de 2") and marcas[-1] == (1.0, "Tudo pronto")
    assert all(a[0] <= b[0] for a, b in zip(marcas, marcas[1:]))


def test_etapa_manual_para_com_instrucao():
    e = preparo.Etapa("Ollama", "", lambda: False, lambda p: None, manual="rode o comando")
    with pytest.raises(preparo.ErroPreparo, match="rode o comando"):
        preparo.executar_todas([e], lambda p, t: None)


def test_etapa_que_termina_sem_ficar_pronta_acusa_erro(monkeypatch):
    monkeypatch.setattr(preparo.time, "sleep", lambda s: None)
    e = preparo.Etapa("Modelo X", "", lambda: False, lambda p: None)
    with pytest.raises(preparo.ErroPreparo, match="Modelo X"):
        preparo.executar_todas([e], lambda p, t: None)


# ───────── pela interface, com um Ollama falso que "baixa" modelos ─────────
class _Ollama(BaseHTTPRequestHandler):
    modelos: list[str] = []
    pedidos: list[str] = []

    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({"models": [{"name": m} for m in _Ollama.modelos]}).encode())

    def do_POST(self):
        dados = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200); self.end_headers()
        if self.path == "/api/pull":
            _Ollama.pedidos.append(dados["model"])
            for c in (300, 1000):
                self.wfile.write((json.dumps({"status": "pulling", "completed": c, "total": 1000}) + "\n").encode())
            self.wfile.write((json.dumps({"status": "success"}) + "\n").encode())
            _Ollama.modelos.append(dados["model"] + ":latest")


@pytest.fixture()
def ollama_vazio():
    _Ollama.modelos, _Ollama.pedidos = [], []
    srv = HTTPServer(("127.0.0.1", 0), _Ollama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_botao_preparar_tudo_baixa_o_que_falta(ollama_vazio, monkeypatch):
    monkeypatch.setattr(preparo, "whisper_pronto", lambda m: False)
    baixados = []
    monkeypatch.setattr(preparo, "baixar_whisper", lambda m, p: (baixados.append(m), p(1.0, "ok")))
    # depois do download simulado, o modelo de transcrição passa a constar como pronto
    monkeypatch.setattr(preparo, "whisper_pronto", lambda m: bool(baixados))
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90).run()
    next(t for t in at.text_input if t.label == "Endereço do Ollama").set_value(ollama_vazio)
    at.run()
    assert any("Primeira abertura" in h.value for h in at.subheader)
    assert any(m.value.startswith("⬜ Modelo de escrita") for m in at.markdown)
    assert next(b for b in at.button if b.label == "Gerar rascunhos").disabled  # ainda não dá para escrever

    next(b for b in at.button if b.label == "Preparar tudo").click()
    at.run()
    assert not at.exception, at.exception
    assert len(_Ollama.pedidos) == 2 and _Ollama.pedidos[1] == "bge-m3" and _Ollama.pedidos[0].startswith("qwen2.5:")
    assert len(baixados) == 1
    assert not any("Primeira abertura" in h.value for h in at.subheader)  # tudo pronto: o cartão some
    assert not at.error
