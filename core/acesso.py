"""Acesso ao app a partir do celular e de outros aparelhos.

Dois modos, ambos mantendo os dados no computador do analista:
- Tailscale (recomendado): rede privada criptografada entre os aparelhos dele, com HTTPS.
  O app continua escutando só em 127.0.0.1; o `tailscale serve` faz a ponte.
- Rede local (Wi-Fi de casa/consultório): o app escuta na rede e exige senha. É HTTP puro,
  então só serve em rede de confiança.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .biblioteca import pasta_dados

PORTA_PADRAO = 8501


# ───────────────────────── porta e endereço ─────────────────────────
def porta_livre(inicio: int = PORTA_PADRAO, tentativas: int = 20) -> int:
    for porta in range(inicio, inicio + tentativas):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", porta)) != 0:  # ninguém escutando
                return porta
    raise RuntimeError("Não encontrei uma porta livre para abrir o app.")


def porta_atual() -> int:
    return int(os.environ.get("ASSISTENTE_PORTA", PORTA_PADRAO))


def ip_rede_local() -> str | None:
    """IP do computador na rede local (sem enviar nada: o 'connect' UDP não transmite)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def modo_rede() -> bool:
    return os.environ.get("ASSISTENTE_REDE") == "1"


def exige_senha() -> bool:
    return os.environ.get("ASSISTENTE_EXIGE_SENHA") == "1" or os.environ.get("ASSISTENTE_SERVIDOR") == "1"


# ───────────────────────── QR code ─────────────────────────
def qr_svg(texto: str, escala: int = 5) -> str:
    import segno

    return segno.make(texto, error="m").svg_inline(scale=escala, border=2, dark="#1f3d3a")


def qr_terminal(texto: str) -> str:
    import io

    import segno

    saida = io.StringIO()
    segno.make(texto, error="l").terminal(out=saida, compact=True)
    return saida.getvalue()


# ───────────────────────── Tailscale ─────────────────────────
@dataclass
class EstadoTailscale:
    situacao: str  # sem_cli | desconectado | pronto | ativo | erro
    nome: str = ""  # ex.: pc-do-analista.tail1234.ts.net
    detalhe: str = ""

    @property
    def url(self) -> str:
        return f"https://{self.nome}" if self.nome and self.situacao == "ativo" else ""


def _binario_tailscale() -> str | None:
    achado = shutil.which("tailscale")
    if achado:
        return achado
    for candidato in (
        r"C:\Program Files\Tailscale\tailscale.exe",
        r"C:\Program Files (x86)\Tailscale\tailscale.exe",
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    ):
        if Path(candidato).exists():
            return candidato
    return None


def _rodar(args: list[str], timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")


def nome_tailscale() -> str:
    """Nome DNS deste computador na rede Tailscale, ou '' se não houver."""
    exe = _binario_tailscale()
    if not exe:
        return ""
    try:
        r = _rodar([exe, "status", "--json"], timeout=8)
        dados = json.loads(r.stdout or "{}")
        if dados.get("BackendState") != "Running":
            return ""
        return (dados.get("Self", {}).get("DNSName") or "").rstrip(".")
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def estado_tailscale(porta: int | None = None) -> EstadoTailscale:
    porta = porta or porta_atual()
    exe = _binario_tailscale()
    if not exe:
        return EstadoTailscale("sem_cli")
    try:
        r = _rodar([exe, "status", "--json"], timeout=8)
        dados = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return EstadoTailscale("erro", detalhe=str(e))
    if dados.get("BackendState") != "Running":
        return EstadoTailscale("desconectado", detalhe=str(dados.get("BackendState", "")))
    nome = (dados.get("Self", {}).get("DNSName") or "").rstrip(".")
    if not nome:
        return EstadoTailscale("erro", detalhe="O Tailscale não informou o nome deste computador.")
    try:
        s = _rodar([exe, "serve", "status"], timeout=8)
        ativo = f"127.0.0.1:{porta}" in s.stdout or f"localhost:{porta}" in s.stdout
    except (OSError, subprocess.SubprocessError):
        ativo = False
    return EstadoTailscale("ativo" if ativo else "pronto", nome=nome)


def ativar_tailscale_serve(porta: int | None = None) -> tuple[bool, str]:
    """Liga a ponte HTTPS do Tailscale para o app. Devolve (deu_certo, mensagem)."""
    porta = porta or porta_atual()
    exe = _binario_tailscale()
    if not exe:
        return False, "O Tailscale não está instalado."
    try:
        r = _rodar([exe, "serve", "--bg", str(porta)], timeout=25)
    except subprocess.TimeoutExpired:
        return False, "O Tailscale demorou para responder. Veja se ele pede para habilitar o HTTPS na sua conta."
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    texto = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    return r.returncode == 0, texto


# ───────────────────────── senha (modo rede local) ─────────────────────────
def _arquivo_senha() -> Path:
    return pasta_dados() / "acesso.json"


def _hash(senha: str, sal: bytes) -> str:
    return hashlib.scrypt(senha.encode(), salt=sal, n=2**14, r=8, p=1, dklen=32).hex()


def senha_definida() -> bool:
    return _arquivo_senha().exists()


def definir_senha(senha: str) -> None:
    if len(senha) < 8:
        raise ValueError("Use pelo menos 8 caracteres.")
    sal = secrets.token_bytes(16)
    _arquivo_senha().write_text(json.dumps({"sal": sal.hex(), "hash": _hash(senha, sal)}), encoding="utf-8")
    try:
        os.chmod(_arquivo_senha(), 0o600)
    except OSError:
        pass


def verificar_senha(senha: str) -> bool:
    try:
        dados = json.loads(_arquivo_senha().read_text(encoding="utf-8"))
        esperado = dados["hash"]
        calculado = _hash(senha, bytes.fromhex(dados["sal"]))
    except (OSError, ValueError, KeyError):
        return False
    return hmac.compare_digest(calculado, esperado)


class LimiteTentativas:
    """Trava por um tempo depois de muitas senhas erradas (vale para todos os acessos)."""

    def __init__(self, maximo: int = 5, bloqueio_s: int = 60) -> None:
        self.maximo, self.bloqueio_s = maximo, bloqueio_s
        self.erros = 0
        self.ate = 0.0

    def bloqueado(self, agora: float) -> float:
        return max(0.0, self.ate - agora)

    def errou(self, agora: float) -> None:
        self.erros += 1
        if self.erros >= self.maximo:
            self.ate, self.erros = agora + self.bloqueio_s, 0

    def acertou(self) -> None:
        self.erros, self.ate = 0, 0.0


def pedir_senha_no_terminal() -> None:
    """Primeira vez no modo rede: define a senha no terminal (nunca por quem se conecta)."""
    import getpass

    print("\nPrimeiro uso do acesso pela rede: crie uma senha (mínimo 8 caracteres).")
    while True:
        a = getpass.getpass("Senha: ")
        b = getpass.getpass("Repita a senha: ")
        if a != b:
            print("As senhas não conferem. Tente de novo.\n")
            continue
        try:
            definir_senha(a)
            print("Senha salva.\n")
            return
        except ValueError as e:
            print(f"{e}\n")


if __name__ == "__main__":  # python -m core.acesso senha
    if sys.argv[1:] == ["senha"]:
        pedir_senha_no_terminal()
