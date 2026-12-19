"""Simulação completa com o paciente piloto (inventado), usando um Ollama falso."""
import re
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import biblioteca, draft, pacientes, piloto  # noqa: E402
from core.docs import markdown_para_docx  # noqa: E402
from test_biblioteca import _Falso, ollama  # noqa: E402,F401

NOMES_REAIS = ["Lúcia", "Andrade", "Helena", "Rogério", "Clara", "Santa Luzia", "São Carlos", "Luzinha"]


def _clicar(at, rotulo):
    next(b for b in at.button if b.label == rotulo).click()
    at.run()
    assert not at.exception, at.exception


def test_fluxo_completo_com_o_paciente_piloto(ollama):
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120).run()
    next(t for t in at.text_input if t.label == "Endereço do Ollama").set_value(ollama)
    at.run()

    # 1. preencher o piloto
    _clicar(at, "Preencher com o paciente piloto")
    assert at.session_state["campo_codigo"] == piloto.CODIGO and at.session_state["campo_sessao"] == "4"
    assert len(pacientes.carregar(piloto.CODIGO)) == 3
    assert any("3 sessão(ões) anterior(es)" in e.label for e in at.expander)
    assert "Helena" in at.session_state["transcricao"]  # ainda bruta, com nomes

    # 2. obra de exemplo na biblioteca
    _clicar(at, "Adicionar a obra de exemplo à biblioteca")
    assert [o.titulo for o in biblioteca.listar_obras()] == [piloto.TITULO_OBRA]

    # 3. anonimização: nenhum nome real pode sobrar
    _clicar(at, "Aplicar anonimização")
    anon = at.session_state["transcricao_anon"]
    for nome in NOMES_REAIS:
        assert nome not in anon, f"sobrou {nome}"
    assert not re.search(r"\bLu\b", anon)
    for marcador in ("[PACIENTE]", "[MÃE]", "[MARIDO]", "[FILHA]", "[ESCOLA]"):
        assert marcador in anon, marcador

    # 4. sugestões a partir da obra, aceitar a primeira
    next(sl for sl in at.slider if sl.label == "Rigor da busca").set_value(0.20)
    at.run()
    _clicar(at, "Buscar sugestões nas obras")
    sug = at.session_state["sugestoes"]
    assert sug and sug[0].titulo == piloto.TITULO_OBRA
    at.checkbox(key="sug_ok_0").check()
    at.run()

    # 5. os quatro documentos
    next(m for m in at.multiselect if m.label == "Documentos a gerar").set_value(["prontuario", "supervisao", "evolucao", "laudo"])
    at.run()
    assert at.text_input(key="campo_finalidade").value == piloto.FINALIDADE_LAUDO
    _clicar(at, "Gerar rascunhos")
    pedidos = [c for c in _Falso.chamadas_chat if "ESTRUTURA A SEGUIR" in c]
    assert len(pedidos) == 4
    por_tipo = {
        "prontuario": next(c for c in pedidos if "Registro de Atendimento" in c),
        "supervisao": next(c for c in pedidos if "Relato de Sessão para Supervisão" in c),
        "evolucao": next(c for c in pedidos if "Evolução do Acompanhamento" in c),
        "laudo": next(c for c in pedidos if "# Laudo" in c),
    }
    for tipo, pedido in por_tipo.items():
        assert "HISTÓRICO DE SESSÕES ANTERIORES" in pedido and "[MÃE]" in pedido, tipo
    assert piloto.FINALIDADE_LAUDO in por_tipo["laudo"]
    assert "REFERÊNCIAS ACEITAS" in por_tipo["supervisao"] and "[EXEMPLO]" in por_tipo["supervisao"]
    assert "REFERÊNCIAS ACEITAS" in por_tipo["laudo"]
    # privacidade: nada do que foi enviado ao modelo contém nome real
    for chamada in _Falso.chamadas_chat:
        for nome in NOMES_REAIS:
            assert nome not in chamada, f"{nome} chegou ao modelo"
    for t in ("prontuario", "supervisao", "evolucao", "laudo"):
        assert at.session_state[f"rascunho_{t}"].startswith("# Documento")
        assert len(markdown_para_docx(at.session_state[f"rascunho_{t}"], True)) > 2000  # .docx válido

    # 6. memória: propor, salvar a sessão 4
    _clicar(at, "Propor resumo da sessão")
    assert at.session_state["resumo_memoria"]
    _clicar(at, "Salvar na memória")
    assert [s.sessao for s in pacientes.carregar(piloto.CODIGO)] == ["1", "2", "3", "4"]

    # 7. remover o piloto
    _clicar(at, "Remover o piloto (memória e obra de exemplo)")
    assert pacientes.carregar(piloto.CODIGO) == [] and biblioteca.listar_obras() == []
