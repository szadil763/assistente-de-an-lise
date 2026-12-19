import io
import wave
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import acesso, gravacoes

RAIZ = Path(__file__).resolve().parent.parent


def _wav(segundos=2, taxa=16000) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(taxa)
        w.writeframes(b"\x00\x00" * taxa * segundos)
    return b.getvalue()


def test_salvar_listar_apagar_e_duracao():
    g = gravacoes.salvar(_wav(3))
    assert g.caminho.exists() and round(g.segundos) == 3 and "0 min 03 s" in g.rotulo
    g2 = gravacoes.salvar(_wav(1))  # mesmo segundo: nome não pode colidir
    assert g2.caminho != g.caminho
    assert len(gravacoes.listar()) == 2
    gravacoes.apagar(g.caminho)
    assert len(gravacoes.listar()) == 1


def test_vazio_recusado_e_nao_apaga_fora_da_caixa(tmp_path):
    with pytest.raises(ValueError):
        gravacoes.salvar(b"")
    fora = tmp_path / "sessao_x.wav"; fora.write_bytes(b"x")
    gravacoes.apagar(fora)
    assert fora.exists()


def test_nome_do_arquivo_nao_identifica_ninguem():
    g = gravacoes.salvar(_wav(1), "../../evil")
    assert g.caminho.parent == gravacoes.pasta() and g.caminho.name.startswith("sessao_")


def _app():
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)


def test_pagina_de_gravar_mostra_so_a_gravacao():
    at = _app()
    at.query_params["modo"] = "gravar"
    at.run()
    assert not at.exception
    assert any("Gravar sessão" in t.value for t in at.title)
    assert not [b for b in at.button if b.label == "Transcrever o arquivo"]


def test_pagina_de_gravar_exige_senha_no_modo_rede(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_EXIGE_SENHA", "1")
    acesso.definir_senha("senha-do-teste-1")
    at = _app()
    at.query_params["modo"] = "gravar"
    at.run()
    assert at.text_input and any("Gravar sessão" not in t.value for t in at.title)


def test_tela_principal_lista_gravacoes_recebidas(monkeypatch):
    gravacoes.salvar(_wav(2))
    at = _app().run()
    assert not at.exception
    assert any(b.label == "Transcrever esta gravação" for b in at.button)
    assert any(b.label == "Apagar esta gravação" for b in at.button)


def test_transcrever_gravacao_recebida_apaga_depois(monkeypatch):
    from core import transcribe

    class T:
        inicio, fim, texto = 0.0, 5.0, "olá"

    monkeypatch.setattr(transcribe, "transcrever", lambda *a, **k: [T()])
    g = gravacoes.salvar(_wav(2))
    at = _app().run()
    next(b for b in at.button if b.label == "Transcrever esta gravação").click().run()
    assert not at.exception
    assert "olá" in at.session_state["transcricao"]
    assert not g.caminho.exists() and gravacoes.listar() == []
