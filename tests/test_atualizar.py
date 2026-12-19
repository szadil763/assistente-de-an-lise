import hashlib
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from core import atualizar, iniciar
from core.atualizar import Oferta, StatusAtualizacao as S

RAIZ = Path(__file__).resolve().parent.parent


def _zip(versao="99.0.0", req_sha=None, base_minima="0.1.0", extra=None, app="print('oi')\n"):
    req_sha = req_sha if req_sha is not None else atualizar.sha_requisitos_base()
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("app.py", app)
        z.writestr("VERSION", versao + "\n")
        z.writestr("core/iniciar.py", "x = 1\n")
        z.writestr("atualizacao.json", json.dumps({"versao": versao, "requisitos_sha256": req_sha, "base_minima": base_minima}))
        for n, c in (extra or {}).items():
            z.writestr(n, c)
    return b.getvalue()


@pytest.fixture()
def servidor():
    estado = {"zip": b"", "digest": None, "versao": "99.0.0", "sem_asset": False}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api":
                d = estado["digest"] or hashlib.sha256(estado["zip"]).hexdigest()
                assets = [] if estado["sem_asset"] else [{"name": atualizar.NOME_ZIP, "digest": "sha256:" + d,
                          "size": len(estado["zip"]), "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/zip"}]
                corpo = json.dumps({"tag_name": "v" + estado["versao"], "assets": assets}).encode()
            else:
                corpo = estado["zip"]
            self.send_response(200); self.end_headers(); self.wfile.write(corpo)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    estado["api"] = f"http://127.0.0.1:{srv.server_port}/api"
    yield estado
    srv.shutdown()


def _oferta(estado):
    estado.setdefault("zip", b"")
    return atualizar.consultar(url_api=estado["api"])


def test_caminho_feliz_baixa_promove_e_passa_a_usar(servidor):
    servidor["zip"] = _zip()
    of = _oferta(servidor)
    assert of and of.versao == "99.0.0" and of.sha256 == hashlib.sha256(servidor["zip"]).hexdigest()
    assert atualizar.pasta_do_app() == atualizar.pasta_base()
    assert atualizar.preparar(of) == S.PRONTA
    assert atualizar.promover()
    assert atualizar.versao_atualizada() == "99.0.0" and atualizar.versao_em_uso() == "99.0.0"
    assert atualizar.pasta_do_app() == atualizar.pasta_atual()
    assert not atualizar.pasta_nova().exists()


def test_segunda_atualizacao_guarda_a_anterior(servidor):
    for v in ("98.0.0", "99.0.0"):
        servidor["zip"], servidor["versao"] = _zip(v), v
        assert atualizar.preparar(_oferta(servidor)) == S.PRONTA and atualizar.promover()
    assert (atualizar.pasta_dados() / "app-anterior" / "VERSION").read_text().strip() == "98.0.0"
    atualizar.descartar_atualizada()
    assert atualizar.pasta_do_app() == atualizar.pasta_base()


def test_ja_atualizado_ou_mais_antigo_nao_baixa(servidor):
    servidor["zip"], servidor["versao"] = _zip("0.0.1"), "0.0.1"
    assert atualizar.preparar(_oferta(servidor)) == S.ATUAL
    assert not atualizar.pasta_nova().exists()


def test_assinatura_errada_e_recusada(servidor):
    servidor["zip"], servidor["digest"] = _zip(), "0" * 64
    assert atualizar.preparar(_oferta(servidor)) == S.FALHOU
    assert not atualizar.pasta_nova().exists() and not atualizar.pasta_atual().exists()


def test_zip_malicioso_com_caminho_fora_e_recusado(servidor):
    servidor["zip"] = _zip(extra={"../fora.py": "x=1"})
    assert atualizar.preparar(_oferta(servidor)) == S.FALHOU


def test_codigo_com_erro_de_sintaxe_nao_e_instalado(servidor):
    servidor["zip"] = _zip(app="def (:\n")
    assert atualizar.preparar(_oferta(servidor)) == S.FALHOU


def test_zip_com_versao_diferente_da_publicada_e_recusado(servidor):
    servidor["zip"], servidor["versao"] = _zip("99.0.0"), "99.0.1"
    assert atualizar.preparar(_oferta(servidor)) == S.FALHOU


def test_mudou_biblioteca_ou_base_minima_pede_instalador(servidor):
    servidor["zip"] = _zip(req_sha="a" * 64)
    assert atualizar.preparar(_oferta(servidor)) == S.PRECISA_INSTALADOR
    servidor["zip"] = _zip(base_minima="500.0.0")
    assert atualizar.preparar(_oferta(servidor)) == S.PRECISA_INSTALADOR
    assert not atualizar.pasta_nova().exists()


def test_sem_asset_ou_sem_rede_nao_quebra(servidor):
    servidor["sem_asset"] = True
    assert atualizar.consultar(url_api=servidor["api"]) is None
    assert atualizar.consultar(timeout=1, url_api="http://127.0.0.1:1/") is None


def test_pasta_atualizada_incompleta_ou_antiga_e_ignorada():
    p = atualizar.pasta_atual(); p.mkdir(parents=True)
    (p / "VERSION").write_text("99.0.0")  # sem app.py
    assert atualizar.pasta_do_app() == atualizar.pasta_base()
    (p / "app.py").write_text(""); (p / "core").mkdir(); (p / "core/iniciar.py").write_text("")
    (p / "VERSION").write_text("0.0.1")  # mais antiga que a base
    assert atualizar.pasta_do_app() == atualizar.pasta_base()


def test_comando_do_app_atualizado_poe_a_pasta_nova_na_frente(tmp_path):
    cmd = iniciar.montar_comando(8501, False, "", tmp_path)
    assert cmd[1] == "-c" and cmd[3] == str(tmp_path) and "app.py" in cmd and "--server.port" in cmd
    base = iniciar.montar_comando(8501, False, "", iniciar.PASTA_APP)
    assert base[1:3] == ["-m", "streamlit"]


def test_montar_zip_de_atualizacao_do_repositorio(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("montar", RAIZ / "tools/montar_atualizacao.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    z = m.main(tmp_path)
    with zipfile.ZipFile(z) as zf:
        nomes = set(zf.namelist())
        assert {"app.py", "VERSION", "core/iniciar.py", "core/atualizar.py", "atualizacao.json"} <= nomes
        assert not any(n.endswith((".pdf", ".docx", ".wav")) or n.startswith(("pacientes", "biblioteca", "gravacoes")) for n in nomes)
        info = json.loads(zf.read("atualizacao.json"))
    assert info["requisitos_sha256"] == atualizar.sha_requisitos_base()
    # e o zip real passa na validação (sintaxe de todo o código incluída)
    dados = z.read_bytes()
    atualizar._validar_zip(dados, Oferta(info["versao"], "", hashlib.sha256(dados).hexdigest(), len(dados)))


def test_se_o_app_atualizado_nao_abre_volta_para_a_base(monkeypatch, tmp_path, capsys):
    from core import acesso, versao

    ov = atualizar.pasta_atual(); (ov / "core").mkdir(parents=True)
    (ov / "app.py").write_text(""); (ov / "core/iniciar.py").write_text(""); (ov / "VERSION").write_text("99.0.0")
    versao.definir_avisar(False)
    monkeypatch.setattr(acesso, "nome_tailscale", lambda: "")
    chamadas = []

    def falso(cmd, cwd=None, env=None):
        chamadas.append(Path(cwd).resolve())
        return 1 if len(chamadas) == 1 else 0  # o atualizado cai logo ao abrir; a base abre

    monkeypatch.setattr(iniciar.subprocess, "call", falso)
    assert iniciar.main([]) == 0
    assert chamadas == [ov.resolve(), iniciar.PASTA_APP.resolve()]
    assert not ov.exists()  # foi descartado
    assert "voltando para a versão instalada" in capsys.readouterr().out


# ───────────── botão Atualizar: bibliotecas, modelos, reinício ─────────────
def test_biblioteca_nova_e_instalada_pelo_botao_e_registrada(servidor, monkeypatch):
    chamadas = []
    monkeypatch.setattr(atualizar, "instalar_requisitos", lambda caminho, prog=None: chamadas.append(Path(caminho).read_text()))
    servidor["zip"] = _zip(req_sha="b" * 64, extra={"requirements.txt": "novabib>=1\n"})
    of = _oferta(servidor)
    assert atualizar.preparar(of) == S.PRECISA_INSTALADOR  # sem permissão para instalar: só avisa
    assert chamadas == []
    assert atualizar.preparar(of, instalar_pacotes=True) == S.PRONTA
    assert chamadas == ["novabib>=1\n"]
    assert atualizar.sha_requisitos_instalados() == "b" * 64
    # a próxima versão com a mesma lista de bibliotecas não pede instalar de novo
    servidor["zip"], servidor["versao"] = _zip("99.0.1", req_sha="b" * 64), "99.0.1"
    assert atualizar.preparar(_oferta(servidor)) == S.PRONTA


def test_falha_ao_instalar_biblioteca_mantem_a_versao_atual(servidor, monkeypatch):
    def quebra(*a, **k):
        raise ValueError("sem internet")

    monkeypatch.setattr(atualizar, "instalar_requisitos", quebra)
    servidor["zip"] = _zip(req_sha="c" * 64)
    assert atualizar.preparar(_oferta(servidor), instalar_pacotes=True) == S.PACOTES_FALHARAM
    assert not atualizar.pasta_nova().exists() and not atualizar.pasta_atual().exists()
    assert atualizar.sha_requisitos_instalados() == atualizar.sha_requisitos_base()


def test_pip_de_verdade_com_arquivo_vazio_e_erro_claro(tmp_path):
    req = tmp_path / "r.txt"; req.write_text("pacote-que-nao-existe-xyz-123==9.9\n")
    with pytest.raises(ValueError):
        atualizar.instalar_requisitos(req)


def test_atualizar_tudo_atualiza_codigo_e_modelos(servidor, monkeypatch):
    from core import llm

    servidor["zip"] = _zip()
    original = atualizar.consultar
    monkeypatch.setattr(atualizar, "consultar", lambda timeout=5.0, url_api=None: original(url_api=servidor["api"]))
    puxados = []
    monkeypatch.setattr(llm, "baixar_modelo_stream", lambda m, url: iter([(puxados.append(m) or "ok", 5, 10)]))
    marcas = []
    r = atualizar.atualizar_tudo("http://127.0.0.1:11434", ["qwen2.5:7b", "bge-m3"], lambda p, t: marcas.append(p))
    assert r.reiniciar and not r.erro
    assert any("atualizado para a versão 99.0.0" in l for l in r.linhas)
    assert puxados == ["qwen2.5:7b", "bge-m3"] and sum("em dia" in l for l in r.linhas) == 2
    assert marcas[-1] == 1.0 and all(a <= b for a, b in zip(marcas, marcas[1:]))
    # já atualizado: não pede reinício
    r2 = atualizar.atualizar_tudo("http://127.0.0.1:11434", [], lambda p, t: None)
    assert not r2.reiniciar and any("já está na versão mais nova" in l for l in r2.linhas)


def test_atualizar_tudo_sem_internet_avisa_e_nao_quebra(monkeypatch):
    monkeypatch.setattr(atualizar, "consultar", lambda timeout=5.0, url_api=None: None)
    r = atualizar.atualizar_tudo("http://127.0.0.1:11434", [], lambda p, t: None)
    assert r.erro and not r.reiniciar and "sem internet" in r.linhas[0]


def test_codigo_75_reabre_o_app_sem_cair_na_base(monkeypatch):
    from core import acesso, versao

    versao.definir_avisar(False)
    monkeypatch.setattr(acesso, "nome_tailscale", lambda: "")
    codigos = iter([75, 75, 0])
    chamadas = []

    def falso(cmd, cwd=None, env=None):
        chamadas.append(env.get("ASSISTENTE_REINICIAVEL"))
        return next(codigos)

    monkeypatch.setattr(iniciar.subprocess, "call", falso)
    assert iniciar.main([]) == 0
    assert chamadas == ["1", "1", "1"]
