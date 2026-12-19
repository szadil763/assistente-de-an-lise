import json
import os
import socket
import stat
import sys
import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from core import acesso, iniciar  # noqa: E402

posix = pytest.mark.skipif(sys.platform == "win32", reason="usa um 'tailscale' falso em shell")


# ───────────── senha ─────────────
def test_senha_definir_verificar_e_nao_guarda_em_texto():
    assert not acesso.senha_definida()
    acesso.definir_senha("minha-senha-forte")
    assert acesso.senha_definida()
    assert acesso.verificar_senha("minha-senha-forte")
    assert not acesso.verificar_senha("minha-senha-fort3")
    assert not acesso.verificar_senha("")
    conteudo = (acesso.pasta_dados() / "acesso.json").read_text()
    assert "minha-senha-forte" not in conteudo and "hash" in conteudo
    if sys.platform != "win32":
        assert stat.S_IMODE((acesso.pasta_dados() / "acesso.json").stat().st_mode) == 0o600


def test_senha_curta_e_recusada_e_sem_arquivo_nao_autentica():
    with pytest.raises(ValueError):
        acesso.definir_senha("curta")
    assert not acesso.verificar_senha("qualquer-coisa-longa")


def test_duas_senhas_iguais_geram_hashes_diferentes():
    acesso.definir_senha("mesma-senha-123")
    a = (acesso.pasta_dados() / "acesso.json").read_text()
    acesso.definir_senha("mesma-senha-123")
    assert a != (acesso.pasta_dados() / "acesso.json").read_text()  # sal aleatório


def test_limite_de_tentativas():
    lim = acesso.LimiteTentativas(maximo=3, bloqueio_s=60)
    for _ in range(2):
        lim.errou(100.0)
    assert lim.bloqueado(100.0) == 0
    lim.errou(100.0)
    assert 59 < lim.bloqueado(100.0) <= 60
    assert lim.bloqueado(161.0) == 0
    lim.errou(200.0); lim.acertou()
    assert lim.erros == 0


# ───────────── porta, QR e comando de abertura ─────────────
def test_porta_livre_pula_porta_ocupada():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); s.listen()
        ocupada = s.getsockname()[1]
        assert acesso.porta_livre(ocupada) > ocupada


def test_qr():
    assert acesso.qr_svg("https://pc.tail1.ts.net").lstrip().startswith("<svg")
    assert len(acesso.qr_terminal("http://192.168.0.5:8501")) > 100


def test_comando_local_nao_expoe_na_rede():
    cmd = iniciar.montar_comando(8501, rede=False, nome_tailscale="")
    assert "--server.address" not in cmd and "--server.corsAllowedOrigins" not in cmd
    assert cmd[cmd.index("--server.port") + 1] == "8501"


def test_comando_com_tailscale_e_rede():
    cmd = iniciar.montar_comando(8502, rede=True, nome_tailscale="pc.tail1.ts.net")
    assert cmd[cmd.index("--server.corsAllowedOrigins") + 1] == "https://pc.tail1.ts.net"
    assert cmd[cmd.index("--server.address") + 1] == "0.0.0.0"


# ───────────── Tailscale (CLI falso) ─────────────
FALSO = """#!/bin/sh
D="$FAKE_TS"
case "$1 $2" in
  "status --json") cat "$D/status.json" ;;
  "serve status") cat "$D/serve.txt" 2>/dev/null ;;
  "serve --bg")
    [ -f "$D/serve_falha" ] && { echo "Serve não está habilitado na sua conta" >&2; exit 1; }
    echo "https://pc.tail1.ts.net (tailnet only)\\n|-- / proxy http://127.0.0.1:$3" > "$D/serve.txt"; echo ok ;;
esac
"""


@pytest.fixture()
def ts(tmp_path, monkeypatch):
    pasta = tmp_path / "ts"; pasta.mkdir()
    exe = pasta / "tailscale"; exe.write_text(FALSO); exe.chmod(0o755)
    monkeypatch.setenv("FAKE_TS", str(pasta))
    monkeypatch.setenv("PATH", f"{pasta}{os.pathsep}{os.environ['PATH']}")

    def definir(estado="Running", nome="pc.tail1.ts.net.", ativo=False):
        (pasta / "status.json").write_text(json.dumps({"BackendState": estado, "Self": {"DNSName": nome}}))
        if ativo:
            (pasta / "serve.txt").write_text("https://pc.tail1.ts.net\n|-- / proxy http://127.0.0.1:8501\n")
    definir.pasta = pasta
    return definir


def test_tailscale_sem_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert acesso.estado_tailscale(8501).situacao == "sem_cli"
    assert acesso.nome_tailscale() == ""


@posix
def test_tailscale_desconectado_pronto_e_ativo(ts):
    ts(estado="NeedsLogin")
    assert acesso.estado_tailscale(8501).situacao == "desconectado" and acesso.nome_tailscale() == ""
    ts(estado="Running")
    e = acesso.estado_tailscale(8501)
    assert e.situacao == "pronto" and e.nome == "pc.tail1.ts.net" and e.url == ""
    ts(estado="Running", ativo=True)
    e = acesso.estado_tailscale(8501)
    assert e.situacao == "ativo" and e.url == "https://pc.tail1.ts.net"
    assert acesso.estado_tailscale(9999).situacao == "pronto"  # servindo outra porta não conta


@posix
def test_ativar_serve_e_falha_explicada(ts):
    ts()
    ok, _ = acesso.ativar_tailscale_serve(8501)
    assert ok and acesso.estado_tailscale(8501).situacao == "ativo"
    (ts.pasta / "serve.txt").unlink(); (ts.pasta / "serve_falha").write_text("")
    ok, msg = acesso.ativar_tailscale_serve(8501)
    assert not ok and "não está habilitado" in msg


# ───────────── pela interface ─────────────
def _app():
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)


def test_modo_rede_pede_senha_antes_de_mostrar_qualquer_coisa(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_EXIGE_SENHA", "1")
    acesso.definir_senha("senha-do-teste-1")
    at = _app().run()
    assert not at.exception
    assert not [b for b in at.button if b.label == "Transcrever o arquivo"]  # conteúdo escondido
    assert not at.sidebar.selectbox  # nem a barra lateral

    at.text_input[0].set_value("senha-do-teste-1")
    next(b for b in at.button if b.label == "Entrar").click().run()
    assert "autenticado" in at.session_state
    assert [b for b in at.button if b.label == "Transcrever o arquivo"]  # agora aparece


def test_modo_rede_senha_errada_nao_entra(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_EXIGE_SENHA", "1")
    acesso.definir_senha("senha-do-teste-1")
    at = _app().run()
    at.text_input[0].set_value("senha errada")
    next(b for b in at.button if b.label == "Entrar").click().run()
    assert any("incorreta" in e.value for e in at.error)
    assert "autenticado" not in at.session_state
    assert not [b for b in at.button if b.label == "Transcrever o arquivo"]


def test_modo_rede_bloqueia_apos_muitas_tentativas(monkeypatch):
    monkeypatch.setenv("ASSISTENTE_EXIGE_SENHA", "1")
    acesso.definir_senha("senha-do-teste-1")
    at = _app().run()
    for _ in range(5):
        at.text_input[0].set_value("errada").run()
        next(b for b in at.button if b.label == "Entrar").click().run()
    at.text_input[0].set_value("senha-do-teste-1").run() if at.text_input else None
    assert any("Aguarde" in w.value for w in at.warning)  # mesmo a senha certa fica travada


def test_sem_modo_rede_nao_pede_senha():
    at = _app().run()
    assert [b for b in at.button if b.label == "Transcrever o arquivo"]


def test_painel_sem_tailscale_orienta_a_instalar(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    at = _app().run()
    assert not at.exception
    assert any("Instale o Tailscale" in c.value for c in at.sidebar.caption)


@posix
def test_painel_ativa_e_mostra_link(ts):
    ts()
    at = _app().run()
    botao = next(b for b in at.sidebar.button if b.label == "Ativar o acesso pelo celular")
    botao.click().run()
    assert not at.exception
    assert any(c.value == "https://pc.tail1.ts.net" for c in at.sidebar.code)
