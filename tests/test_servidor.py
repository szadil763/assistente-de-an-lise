import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import acesso, servidor, trabalhos
from core.transcribe import Trecho

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSISTENTE_DADOS", str(tmp_path))
    monkeypatch.delenv("ASSISTENTE_SERVIDOR", raising=False)
    monkeypatch.delenv("ASSISTENTE_SENHA", raising=False)
    monkeypatch.setattr(trabalhos, "_thread", None)
    yield tmp_path


def _fake(trechos=None, falha=None):
    def f(caminho, tamanho_modelo, dispositivo, vocabulario, progresso):
        assert Path(caminho).exists()
        if falha:
            raise RuntimeError(falha)
        progresso(0.5); progresso(1.0)
        return trechos or [Trecho(0, 3, "Olá, doutora."), Trecho(3, 7, "Eu sonhei com minha mãe.")]
    return f


def test_modo_servidor_exige_senha_e_cria_a_partir_do_ambiente(monkeypatch):
    assert not acesso.exige_senha()
    monkeypatch.setenv("ASSISTENTE_SERVIDOR", "1")
    assert acesso.exige_senha() and servidor.modo_servidor()
    assert servidor.garantir_senha() is False  # sem ASSISTENTE_SENHA
    monkeypatch.setenv("ASSISTENTE_SENHA", "curta")
    with pytest.raises(ValueError):
        servidor.garantir_senha()
    monkeypatch.setenv("ASSISTENTE_SENHA", "uma-senha-boa-123")
    assert servidor.garantir_senha() is True and acesso.verificar_senha("uma-senha-boa-123")
    assert not acesso.verificar_senha("outra-senha")
    monkeypatch.setenv("ASSISTENTE_SENHA", "trocada-no-env-456")
    assert servidor.garantir_senha() is False  # não sobrescreve a senha existente
    assert acesso.verificar_senha("uma-senha-boa-123")


def test_trabalho_transcreve_guarda_texto_e_apaga_o_audio():
    t = trabalhos.criar(b"RIFFfake", ".WAV", "small", "cpu", "")
    assert t.caminho_audio.exists() and t.sufixo == ".wav"
    assert trabalhos.processar_pendentes(_fake()) == 1
    t = trabalhos.obter(t.id)
    assert t.estado == trabalhos.PRONTO and t.progresso == 1.0 and t.duracao == "00:07"
    assert "Eu sonhei com minha mãe." in trabalhos.texto(t)
    assert not t.caminho_audio.exists()  # o áudio não fica no servidor


def test_falha_tenta_de_novo_e_depois_desiste_apagando_o_audio():
    t = trabalhos.criar(b"x" * 10)
    trabalhos.processar_pendentes(_fake(falha="sem memória"))
    t = trabalhos.obter(t.id)
    assert t.estado == trabalhos.ERRO and "sem memória" in t.erro and t.tentativas == trabalhos.MAX_TENTATIVAS
    assert not t.caminho_audio.exists()


def test_fila_respeita_a_ordem_e_reinicio_recoloca_interrompidos():
    a = trabalhos.criar(b"a"); time.sleep(0.01); b = trabalhos.criar(b"b")
    ordem = []
    def f(caminho, **kw):
        ordem.append(Path(caminho).read_bytes()); return [Trecho(0, 1, "x")]
    trabalhos.processar_pendentes(f)
    assert ordem == [b"a", b"b"]
    c = trabalhos.criar(b"c")
    c.estado = trabalhos.TRANSCREVENDO; c.salvar()  # o servidor caiu no meio
    trabalhos._recolocar_interrompidos()
    assert trabalhos.obter(c.id).estado == trabalhos.NA_FILA


def test_texto_antigo_e_apagado_pela_retencao(monkeypatch):
    t = trabalhos.criar(b"a"); trabalhos.processar_pendentes(_fake())
    assert trabalhos.limpar_antigos() == 0
    assert trabalhos.limpar_antigos(time.time() + 8 * 86400) == 1
    assert trabalhos.listar() == []
    monkeypatch.setenv("ASSISTENTE_RETENCAO_DIAS", "30")
    t = trabalhos.criar(b"a"); trabalhos.processar_pendentes(_fake())
    assert trabalhos.limpar_antigos(time.time() + 8 * 86400) == 0


def test_audio_vazio_e_recusado():
    with pytest.raises(ValueError):
        trabalhos.criar(b"")


def test_worker_em_segundo_plano_processa_sozinho():
    trabalhos.iniciar_worker(_fake())
    t = trabalhos.criar(b"abc")
    for _ in range(100):
        if trabalhos.obter(t.id).estado == trabalhos.PRONTO:
            break
        time.sleep(0.1)
    assert trabalhos.obter(t.id).estado == trabalhos.PRONTO


def test_app_no_servidor_pede_senha_e_mostra_a_fila(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_SERVIDOR", "1")
    monkeypatch.setenv("ASSISTENTE_SENHA", "uma-senha-boa-123")
    monkeypatch.setattr(trabalhos, "iniciar_worker", lambda *a, **k: None)
    t = trabalhos.criar(b"a"); trabalhos.processar_pendentes(_fake())
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert at.text_input[0].label == "Senha" and not at.exception
    assert not any("Atualizar" in b.label for b in at.button)  # nada de instalador no servidor
    at.text_input[0].set_value("uma-senha-boa-123")
    [b for b in at.button if b.label == "Entrar"][0].click(); at.run()
    assert not at.exception
    usar = [b for b in at.button if b.label == "Usar este texto"]
    assert usar, [b.label for b in at.button]
    usar[0].click(); at.run()
    assert "Eu sonhei com minha mãe." in at.text_area(key="transcricao").value


def test_app_no_servidor_recusa_senha_errada(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_SERVIDOR", "1")
    monkeypatch.setenv("ASSISTENTE_SENHA", "uma-senha-boa-123")
    monkeypatch.setattr(trabalhos, "iniciar_worker", lambda *a, **k: None)
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    at.text_input[0].set_value("errada-errada")
    [b for b in at.button if b.label == "Entrar"][0].click(); at.run()
    assert any("incorreta" in e.value for e in at.error)
    assert not any(t.label == "Transcrição (editável; os tempos entre colchetes servem para citar trechos)" for t in at.text_area)
