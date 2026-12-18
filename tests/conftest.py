import pytest


@pytest.fixture(autouse=True)
def pasta_de_dados_isolada(tmp_path, monkeypatch):
    """Nenhum teste toca na biblioteca real do usuário."""
    monkeypatch.setenv("ASSISTENTE_DADOS", str(tmp_path / "dados"))


@pytest.fixture(autouse=True)
def caches_limpos():
    """Os caches do Streamlit valem para o processo todo; cada teste começa do zero."""
    import streamlit as st

    st.cache_data.clear()
    st.cache_resource.clear()
    yield
