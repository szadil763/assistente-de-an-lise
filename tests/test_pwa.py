import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_manifesto_e_icones_existem_e_batem():
    m = json.loads((RAIZ / "static/manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["display"] == "standalone" and m["start_url"] == "/"
    for ic in m["icons"]:
        assert (RAIZ / ic["src"].replace("/app/", "")).exists()
    assert (RAIZ / "static/icone-180.png").exists()


def test_servir_estaticos_ligado_e_empacotado():
    assert "enableStaticServing = true" in (RAIZ / ".streamlit/config.toml").read_text()
    assert "static" in (RAIZ / "linux/construir-deb.sh").read_text()
    assert "static" in (RAIZ / "windows/construir.ps1").read_text()
