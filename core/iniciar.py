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

from . import acesso

PASTA_APP = Path(__file__).resolve().parent.parent


def montar_comando(porta: int, rede: bool, nome_tailscale: str) -> list[str]:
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

    cmd = montar_comando(porta, rede, acesso.nome_tailscale())
    print(f"Abrindo o Assistente de Sessão (porta {porta})...")
    print("Deixe esta janela aberta enquanto usa o app. Feche-a para encerrar.")
    try:
        return subprocess.call(cmd, cwd=PASTA_APP, env=env)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
