import pytest


@pytest.fixture(autouse=True)
def pasta_de_dados_isolada(tmp_path, monkeypatch):
    """Nenhum teste toca na biblioteca real do usuário."""
    monkeypatch.setenv("ASSISTENTE_DADOS", str(tmp_path / "dados"))
