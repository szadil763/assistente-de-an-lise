"""Abre o app com as opções certas. Uso: python -m core.iniciar [--rede]

--rede: deixa o app acessível por outros aparelhos da mesma rede Wi-Fi, exigindo senha.
Sem --rede o app escuta só neste computador (127.0.0.1); o acesso por Tailscale funciona
assim mesmo, porque o Tailscale se conecta localmente.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import time

from . import acesso, atualizar, versao

PASTA_APP = Path(__file__).resolve().parent.parent


_BOOTSTRAP = (
    "import sys; sys.path.insert(0, sys.argv[1]); sys.argv = ['streamlit'] + sys.argv[2:]; "
    "from streamlit.web.cli import main; main()"
)


def montar_comando(porta: int, rede: bool, nome_tailscale: str, pasta: Path | None = None) -> list[str]:
    if pasta is not None and Path(pasta).resolve() != PASTA_APP.resolve():
        # App atualizado: a pasta nova entra na frente do caminho de importação, de forma explícita.
        cmd = [sys.executable, "-c", _BOOTSTRAP, str(pasta), "run", "app.py", "--server.port", str(porta)]
    else:
        cmd = [sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", str(porta)]
    if nome_tailscale:
        # Rede de segurança: se o proxy reescrever o Host, esta origem continua aceita.
        cmd += ["--server.corsAllowedOrigins", f"https://{nome_tailscale}"]
    if rede:
        cmd += ["--server.address", "0.0.0.0"]
    return cmd


def main(argv: list[str]) -> int:
    rede = "--rede" in argv
    porta = acesso.porta_livre()
    env = os.environ.copy()
    env["ASSISTENTE_PORTA"] = str(porta)
    env.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")

    if rede:
        if not acesso.senha_definida():
            acesso.pedir_senha_no_terminal()
        env["ASSISTENTE_REDE"] = "1"
        env["ASSISTENTE_EXIGE_SENHA"] = "1"
        ip = acesso.ip_rede_local()
        print("=" * 62)
        print("ACESSO PELA REDE LIGADO (Wi-Fi de casa ou do consultório)")
        if ip:
            url = f"http://{ip}:{porta}"
            print(f"No celular, conectado ao MESMO Wi-Fi, abra:  {url}")
            try:
                print(acesso.qr_terminal(url))
            except Exception:  # noqa: BLE001 - o QR é só um conforto
                pass
        else:
            print("Não consegui descobrir o IP do computador na rede.")
        print("Atenção: esta conexão NÃO é criptografada. Use só em rede de confiança.")
        print("Fora de casa, prefira o Tailscale (veja o README).")
        print("=" * 62)

    if versao.avisar_ligado():
        atualizar.promover()  # atualização baixada na vez anterior
        print("Procurando atualizações…")
        st = atualizar.atualizar_agora()
        if st == atualizar.StatusAtualizacao.PRONTA:
            print(f"Atualizado para a versão {atualizar.versao_em_uso()}.")
        elif st == atualizar.StatusAtualizacao.PRECISA_INSTALADOR:
            print("Há uma versão nova que precisa do instalador completo (o app avisa na tela).")

    env["ASSISTENTE_BASE"] = str(PASTA_APP)
    nome_ts = acesso.nome_tailscale()
    print(f"Abrindo o Assistente de Sessão (porta {porta})...")
    print("Deixe esta janela aberta enquanto usa o app. Feche-a para encerrar.")
    try:
        pasta = atualizar.pasta_do_app()
        if pasta.resolve() != PASTA_APP.resolve():
            inicio = time.time()
            codigo = subprocess.call(montar_comando(porta, rede, nome_ts, pasta), cwd=pasta, env=env)
            if codigo == 0 or time.time() - inicio > 30:
                return codigo
            print("A versão atualizada não abriu; voltando para a versão instalada.")
            atualizar.descartar_atualizada()
        return subprocess.call(montar_comando(porta, rede, nome_ts), cwd=PASTA_APP, env=env)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
