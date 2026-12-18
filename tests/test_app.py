import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _app():
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30)
    return at.run()


def test_app_abre_sem_erros_mesmo_sem_ollama():
    at = _app()
    assert not at.exception
    assert any("Assistente de Sessão" in t.value for t in at.title)


def test_anonimizacao_pela_interface():
    at = _app()
    at.text_area(key="transcricao").set_value("[00:01] A Maria falou com o Carlos.")
    at.run()
    areas = {a.label: a for a in at.text_area}
    areas["Nome e apelidos do paciente (um por linha)"].set_value("Maria")
    at.run()
    areas = {a.label: a for a in at.text_area}
    areas["Outras pessoas, lugares e instituições (um por linha)"].set_value("Carlos = marido")
    at.run()
    next(b for b in at.button if b.label == "Aplicar anonimização").click()
    at.run()
    assert not at.exception
    assert at.session_state["transcricao_anon"] == "[00:01] A [PACIENTE] falou com o [MARIDO]."


def test_botao_gerar_desabilitado_sem_texto():
    at = _app()
    botao = next(b for b in at.button if b.label == "Gerar rascunhos")
    assert botao.disabled


def test_sem_ollama_mostra_orientacao_amigavel():
    at = _app()
    avisos = [e.value for e in at.error]
    assert any("Ollama" in a and "não está aberto" in a for a in avisos)
    assert any(b.label == "Verificar de novo" for b in at.button)
