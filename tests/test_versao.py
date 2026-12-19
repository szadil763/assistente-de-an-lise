import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import versao

RAIZ = Path(__file__).resolve().parent.parent


def test_comparacao_de_versoes():
    assert versao.e_mais_nova("0.10.0", "0.9.9") and versao.e_mais_nova("1.0.0", "0.5.0")
    assert not versao.e_mais_nova("0.5.0", "0.5.0") and not versao.e_mais_nova("0.4.9", "0.5.0")
    assert not versao.e_mais_nova("", "0.5.0") and not versao.e_mais_nova("0.6.0", "")


def _servidor(corpo, status=200):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status); self.end_headers(); self.wfile.write(corpo)
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_consulta_ok_e_falhas_silenciosas():
    srv = _servidor(json.dumps({"tag_name": "v9.9.9"}).encode())
    assert versao.versao_publicada(f"http://127.0.0.1:{srv.server_port}/") == "9.9.9"
    srv.shutdown()
    srv = _servidor(b"erro", 403)
    assert versao.versao_publicada(f"http://127.0.0.1:{srv.server_port}/") == ""
    srv.shutdown()
    assert versao.versao_publicada("http://127.0.0.1:1/", timeout=1) == ""


def test_preferencia_persiste():
    assert versao.avisar_ligado()
    versao.definir_avisar(False)
    assert not versao.avisar_ligado()


def test_app_mostra_aviso_so_quando_ha_versao_nova(monkeypatch):
    monkeypatch.setattr(versao, "versao_publicada", lambda *a, **k: "99.0.0")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert any("versão nova do app (99.0.0)" in i.value for i in at.info)
    assert not at.exception


def test_app_sem_aviso_na_mesma_versao_ou_desligado(monkeypatch):
    monkeypatch.setattr(versao, "versao_publicada", lambda *a, **k: versao.versao_instalada())
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert not any("versão nova do app" in i.value for i in at.info)
    versao.definir_avisar(False)
    monkeypatch.setattr(versao, "versao_publicada", lambda *a, **k: "99.0.0")
    import streamlit as st; st.cache_data.clear()
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert not any("versão nova do app" in i.value for i in at.info)


def test_botao_atualizar_mostra_o_resultado_e_pede_reinicio(monkeypatch):
    from core import atualizar

    monkeypatch.setattr(versao, "versao_publicada", lambda *a, **k: "99.0.0")
    monkeypatch.delenv("ASSISTENTE_REINICIAVEL", raising=False)
    res = atualizar.Resultado(linhas=["✅ App atualizado para a versão 99.0.0"], reiniciar=True, erro=False)
    monkeypatch.setattr(atualizar, "atualizar_tudo", lambda *a, **k: res)
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    botao = [b for b in at.button if "Atualizar" in b.label][0]
    botao.click()
    at.run()
    textos = " ".join(m.value for m in at.markdown)
    assert "atualizado para a versão 99.0.0" in textos
    assert "feche o app" in textos  # fora do iniciador, pede para reabrir à mão
    monkeypatch.setenv("ASSISTENTE_REINICIAVEL", "1")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    [b for b in at.button if "Atualizar" in b.label][0].click()
    at.run()
    assert any(b.label == "Reiniciar o app agora" for b in at.button)
