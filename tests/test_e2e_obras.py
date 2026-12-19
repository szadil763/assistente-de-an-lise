"""Fluxo completo pela interface: biblioteca -> sugestões -> aceitar -> relato de supervisão."""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import biblioteca  # noqa: E402
from test_biblioteca import LOREM_MAE, LOREM_TRABALHO, _Falso, ollama, pdf_simples  # noqa: E402,F401

SESSAO = "[05:10] " + ("Eu sinto muita culpa pela minha mãe, ela me abandonou e eu sinto ódio e amor ao mesmo tempo " * 3)


def _rigor(at, valor):
    next(sl for sl in at.slider if sl.label == "Rigor da busca").set_value(valor)


def _app_com_biblioteca(url):
    biblioteca.indexar("mae.pdf", pdf_simples([LOREM_MAE, LOREM_MAE]), "O Luto da Mãe", "Autora A", "Klein", "bge-m3", url)
    biblioteca.indexar("trab.pdf", pdf_simples([LOREM_TRABALHO] * 2), "Psicologia do Trabalho", "Autor B", "Dejours", "bge-m3", url)
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=90)
    at.run()
    next(t for t in at.text_input if t.label == "Endereço do Ollama").set_value(url)  # endereço do Ollama (falso)
    at.run()
    assert not at.exception
    return at


def test_sugestoes_aceitas_chegam_ao_relato_de_supervisao(ollama):
    at = _app_com_biblioteca(ollama)
    at.text_area(key="transcricao").set_value(SESSAO)
    _rigor(at, 0.20)  # os vetores do teste são bem mais simples que os de um modelo real
    at.run()
    next(b for b in at.button if b.label == "Buscar sugestões nas obras").click()
    at.run()
    assert not at.exception, at.exception
    sug = at.session_state["sugestoes"]
    assert sug and sug[0].titulo == "O Luto da Mãe"

    at.checkbox(key="sug_ok_0").check()
    at.run()
    next(b for b in at.button if b.label == "Gerar rascunhos").click()
    at.run()
    assert not at.exception, at.exception

    pedidos = [c for c in _Falso.chamadas_chat if "ESTRUTURA A SEGUIR" in c]
    assert len(pedidos) == 2  # prontuário e supervisão
    prontuario = next(c for c in pedidos if "Registro de Atendimento" in c)
    supervisao = next(c for c in pedidos if "Relato de Sessão para Supervisão" in c)
    assert "Autora A, O Luto da Mãe, p. " in supervisao and "REFERÊNCIAS ACEITAS" in supervisao
    assert "REFERÊNCIAS ACEITAS" not in prontuario
    assert at.session_state["rascunho_supervisao"].startswith("# Documento")


def test_sem_aceitar_nada_vai_nenhuma_selecionada(ollama):
    at = _app_com_biblioteca(ollama)
    at.text_area(key="transcricao").set_value(SESSAO)
    _rigor(at, 0.20)  # os vetores do teste são bem mais simples que os de um modelo real
    at.run()
    next(b for b in at.button if b.label == "Buscar sugestões nas obras").click()
    at.run()
    next(b for b in at.button if b.label == "Gerar rascunhos").click()
    at.run()
    assert not at.exception, at.exception
    supervisao = next(c for c in _Falso.chamadas_chat if "Relato de Sessão para Supervisão" in c)
    assert "[nenhuma selecionada]" in supervisao


def test_botao_de_busca_desabilitado_sem_obras_ou_sem_texto(ollama):
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert next(b for b in at.button if b.label == "Buscar sugestões nas obras").disabled


def test_modelo_de_busca_nao_aparece_como_redator(ollama):
    at = _app_com_biblioteca(ollama)
    caixa = next(sb for sb in at.selectbox if sb.label == "Modelo de linguagem")
    assert caixa.options == ["falso-llm:latest"]  # bge-m3 é só de busca
