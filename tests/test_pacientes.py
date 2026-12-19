from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import draft, llm, pacientes

RAIZ = Path(__file__).resolve().parent.parent


def test_salvar_carregar_ordenar_e_substituir():
    pacientes.salvar_sessao("P-014", "2", "2026-03-10", "Falou do trabalho.")
    pacientes.salvar_sessao("P-014", "1", "2026-03-03", "Primeira sessão.")
    assert [s.sessao for s in pacientes.carregar("P-014")] == ["1", "2"]
    pacientes.salvar_sessao("P-014", "2", "2026-03-10", "Versão corrigida.")  # mesma sessão e data
    todas = pacientes.carregar("P-014")
    assert len(todas) == 2 and todas[1].resumo == "Versão corrigida."
    assert pacientes.listar_pacientes() == ["p-014"]


def test_codigo_vazio_e_resumo_vazio_recusados():
    with pytest.raises(pacientes.ErroPaciente):
        pacientes.salvar_sessao("  ", "1", "2026-03-03", "x")
    with pytest.raises(pacientes.ErroPaciente):
        pacientes.salvar_sessao("P-1", "1", "2026-03-03", "   ")
    assert pacientes.carregar("") == []


def test_codigo_nao_escapa_da_pasta_de_dados():
    pacientes.salvar_sessao("../../etc/x", "1", "2026-03-03", "ok")
    base = pacientes.pasta_dados() / "pacientes"
    assert all(p.parent == base for p in base.iterdir())


def test_anteriores_so_antes_da_data_e_limite():
    for i in range(1, 12):
        pacientes.salvar_sessao("P-1", str(i), f"2026-01-{i:02d}", f"r{i}")
    ant = pacientes.anteriores("P-1", "2026-01-11")
    assert len(ant) == pacientes.SESSOES_NO_CONTEXTO and ant[-1].sessao == "10"
    assert pacientes.anteriores("P-1", "2026-01-01") == []
    assert "Sessão 10 (10/01/2026): r10" in pacientes.formatar_historico(ant)


def test_apagar_sessao_e_paciente():
    a = pacientes.salvar_sessao("P-2", "1", "2026-03-03", "a")
    pacientes.salvar_sessao("P-2", "2", "2026-03-10", "b")
    pacientes.apagar_sessao("P-2", a.id)
    assert [s.resumo for s in pacientes.carregar("P-2")] == ["b"]
    pacientes.apagar_paciente("P-2")
    assert pacientes.carregar("P-2") == [] and pacientes.listar_pacientes() == []


def test_gerar_resumo_usa_so_texto_anonimizado(monkeypatch):
    visto = {}

    def falso(modelo, sistema, usuario, **kw):
        visto.update(sistema=sistema, usuario=usuario)
        return "  Resumo curto.  "

    monkeypatch.setattr(llm, "conversar", falso)
    assert pacientes.gerar_resumo("[PACIENTE] falou.", "nota", "m") == "Resumo curto."
    assert "[PACIENTE] falou." in visto["usuario"] and "não interprete" in visto["sistema"].lower()


def test_prompt_com_e_sem_historico():
    meta = draft.Meta(codigo="P-1", sessao="3", data="01/04/2026")
    _, u = draft.montar_prompt("prontuario", "texto", "", meta, historico="- Sessão 2: algo")
    assert "HISTÓRICO DE SESSÕES ANTERIORES" in u and "- Sessão 2: algo" in u
    _, u = draft.montar_prompt("prontuario", "texto", "", meta)
    assert "HISTÓRICO" not in u
    _, u = draft.montar_prompt("evolucao", "texto", "", meta)
    assert "[nenhum salvo]" in u and "Linha do tempo" in u
    assert "10." in draft.instrucoes_gerais()


def test_app_mostra_historico_e_salva_resumo(monkeypatch):
    pacientes.salvar_sessao("P-9", "1", "2026-01-05", "Falou da mudança de cidade.")
    monkeypatch.setattr(llm, "listar_modelos", lambda *a, **k: ["qwen2.5:7b"])
    monkeypatch.setattr(llm, "conversar", lambda *a, **k: "Resumo proposto.")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    next(t for t in at.text_input if t.label.startswith("Código")).set_value("P-9")
    at.run()
    assert any("1 sessão" in e.label for e in at.expander)
    assert [c for c in at.checkbox if c.label.startswith("Usar esse histórico")]
    # Sem anonimização, o botão de propor fica desligado.
    assert next(b for b in at.button if b.label == "Propor resumo da sessão").disabled
    assert not at.exception


def test_laudo_usa_finalidade_historico_e_referencias():
    meta = draft.Meta(codigo="P-1", sessao="4", data="01/04/2026", finalidade="Solicitação da escola")
    _, u = draft.montar_prompt("laudo", "texto", "", meta, referencias="Winnicott (1971)", historico="- Sessão 3: x")
    assert "Solicitação da escola" in u and "{finalidade}" not in u
    assert "Winnicott (1971)" in u and "- Sessão 3: x" in u
    assert "Identificação" in u and "Conclusão" in u and "revisar pelo analista" in u
    _, u = draft.montar_prompt("laudo", "texto", "", meta)
    assert "[nenhum salvo]" in u
    assert "laudo" in draft.DOCUMENTOS and "laudo" not in draft.PADRAO


def test_app_laudo_pede_finalidade_e_abas():
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert not [t for t in at.text_input if t.label.startswith("Para que serve o laudo")]
    ms = next(m for m in at.multiselect if m.label == "Documentos a gerar")
    ms.set_value(["prontuario", "laudo"]).run()
    assert [t for t in at.text_input if t.label.startswith("Para que serve o laudo")]
    assert [t.label for t in at.tabs] == ["1 · Sessão", "2 · Áudio", "3 · Privacidade", "4 · Notas", "5 · Obras", "6 · Documentos", "7 · Memória", "⚙️ Ajustes"]
