"""Atualização automática do código do app, sem reinstalar.

O instalador traz Python + bibliotecas (a "base"). Cada versão nova publica também um zip pequeno
só com o código. O app baixa, confere a assinatura (SHA-256 informada pelo GitHub) e guarda numa
pasta do usuário; a partir da próxima abertura o app roda esse código. Se a versão nova não abrir,
volta sozinho para a anterior. Mudanças nas bibliotecas exigem o instalador completo (o app avisa).
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from typing import Callable
from pathlib import Path

import requests

from .biblioteca import pasta_dados
from .versao import API, e_mais_nova

NOME_ZIP = "AssistenteDeSessao-App.zip"
LIMITE_ZIP = 60 * 1024 * 1024  # o zip de código tem poucos MB; acima disso, algo está errado


def pasta_base() -> Path:
    """Pasta do app instalado (a base). Dentro do app atualizado, vem da variável ASSISTENTE_BASE."""
    custom = os.environ.get("ASSISTENTE_BASE")
    return Path(custom) if custom else Path(__file__).resolve().parent.parent


def _ler(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def versao_base() -> str:
    return _ler(pasta_base() / "VERSION")


def pasta_atual() -> Path:
    return pasta_dados() / "app-atual"


def pasta_nova() -> Path:
    return pasta_dados() / "app-novo"


def sha_requisitos_base() -> str:
    try:
        return hashlib.sha256((pasta_base() / "requirements.txt").read_bytes()).hexdigest()
    except OSError:
        return ""


def _arq_pacotes() -> Path:
    return pasta_dados() / "pacotes.json"


def sha_requisitos_instalados() -> str:
    """Lista de bibliotecas que o computador tem: a do instalador, ou a última instalada pelo botão Atualizar."""
    try:
        return str(json.loads(_arq_pacotes().read_text(encoding="utf-8")).get("requisitos_sha256", "")) or sha_requisitos_base()
    except (OSError, ValueError):
        return sha_requisitos_base()


def registrar_pacotes(sha: str) -> None:
    _arq_pacotes().write_text(json.dumps({"requisitos_sha256": sha}), encoding="utf-8")


Progresso = Callable[[float, str], None]


def instalar_requisitos(caminho: Path, progresso: Progresso | None = None, timeout: int = 3600) -> None:
    """pip install -r (sem -U: só o que a versão nova pede). Sem permissão de escrita (Linux), o pip usa a pasta do usuário."""
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "-r", str(caminho)]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        raise ValueError(f"não consegui iniciar o instalador de bibliotecas: {e}") from e
    vistas, ultimas = 0, []
    try:
        for linha in proc.stdout:  # type: ignore[union-attr]
            linha = linha.strip()
            if not linha:
                continue
            ultimas = (ultimas + [linha])[-6:]
            if linha.startswith(("Collecting", "Downloading", "Installing collected")):
                vistas += 1
                if progresso:
                    progresso(min(vistas / 40, 0.95), "Instalando bibliotecas… " + linha[:70])
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise ValueError("a instalação das bibliotecas demorou demais") from None
    if proc.returncode != 0:
        raise ValueError("falha ao instalar bibliotecas: " + " | ".join(ultimas[-2:]))


def versao_atualizada() -> str:
    return _ler(pasta_atual() / "VERSION")


def versao_em_uso() -> str:
    """A maior entre a base e o código atualizado que está guardado."""
    b, a = versao_base(), versao_atualizada()
    return a if a and e_mais_nova(a, b) else b


def pasta_do_app() -> Path:
    """De onde o app deve rodar: a pasta atualizada, se válida e mais nova que a base."""
    p = pasta_atual()
    if (p / "app.py").exists() and (p / "core" / "iniciar.py").exists() and e_mais_nova(versao_atualizada(), versao_base()):
        return p
    return pasta_base()


@dataclass
class Oferta:
    versao: str
    url: str
    sha256: str
    tamanho: int


def consultar(timeout: float = 5.0, url_api: str = API) -> Oferta | None:
    """Última versão publicada que tenha o zip de código. None se não deu ou não há."""
    try:
        r = requests.get(url_api, timeout=timeout, headers={"User-Agent": "assistente-de-sessao", "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        dados = r.json()
    except (requests.RequestException, ValueError):
        return None
    versao = str(dados.get("tag_name", "")).lstrip("v")
    for a in dados.get("assets", []):
        if a.get("name") == NOME_ZIP:
            digest = str(a.get("digest", ""))
            if digest.startswith("sha256:"):
                return Oferta(versao, a.get("browser_download_url", ""), digest[7:], int(a.get("size", 0)))
    return None


class StatusAtualizacao:
    PRONTA = "pronta"  # baixada e guardada; vale a partir da próxima abertura
    PACOTES_FALHARAM = "pacotes_falharam"  # a versão nova pede bibliotecas que não deu para instalar
    ATUAL = "atual"
    PRECISA_INSTALADOR = "precisa_instalador"
    FALHOU = "falhou"


def _validar_zip(dados: bytes, oferta: Oferta) -> dict:
    """Confere integridade e compatibilidade. Devolve o atualizacao.json ou levanta ValueError."""
    if len(dados) > LIMITE_ZIP or (oferta.tamanho and len(dados) != oferta.tamanho):
        raise ValueError("tamanho inesperado")
    if hashlib.sha256(dados).hexdigest() != oferta.sha256:
        raise ValueError("assinatura SHA-256 não confere")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        nomes = z.namelist()
        for n in nomes:  # nada de caminhos fora da pasta
            if n.startswith("/") or ".." in Path(n).parts or ":" in n:
                raise ValueError("caminho suspeito no zip")
        for obrigatorio in ("app.py", "VERSION", "core/iniciar.py", "atualizacao.json"):
            if obrigatorio not in nomes:
                raise ValueError(f"faltou {obrigatorio}")
        info = json.loads(z.read("atualizacao.json"))
        if z.read("VERSION").decode().strip() != oferta.versao or info.get("versao") != oferta.versao:
            raise ValueError("versão do zip diverge da publicada")
        for n in nomes:  # um erro de sintaxe derrubaria o app: melhor nem instalar
            if n.endswith(".py"):
                compile(z.read(n), n, "exec")
    return info


def preparar(oferta: Oferta, timeout: float = 60.0, instalar_pacotes: bool = False,
             progresso: Progresso | None = None) -> str:
    """Baixa e guarda em app-novo. Se a versão nova pede outras bibliotecas e `instalar_pacotes`
    for True, instala (pip). Devolve um StatusAtualizacao."""
    atual = versao_em_uso()
    if not e_mais_nova(oferta.versao, atual):
        return StatusAtualizacao.ATUAL
    try:
        if progresso:
            progresso(0.0, "Baixando o código novo…")
        r = requests.get(oferta.url, timeout=timeout, headers={"User-Agent": "assistente-de-sessao"}, stream=True)
        r.raise_for_status()
        buf = io.BytesIO()
        for bloco in r.iter_content(1 << 16):
            buf.write(bloco)
            if buf.tell() > LIMITE_ZIP:
                raise ValueError("arquivo grande demais")
        dados = buf.getvalue()
        info = _validar_zip(dados, oferta)
    except (requests.RequestException, ValueError, SyntaxError, zipfile.BadZipFile, OSError):
        return StatusAtualizacao.FALHOU
    if e_mais_nova(str(info.get("base_minima", "")), versao_base()):
        return StatusAtualizacao.PRECISA_INSTALADOR  # mudou algo que só o instalador completo traz
    mudou_pacotes = info.get("requisitos_sha256") != sha_requisitos_instalados()
    if mudou_pacotes and not instalar_pacotes:
        return StatusAtualizacao.PRECISA_INSTALADOR
    destino = pasta_nova()
    try:
        shutil.rmtree(destino, ignore_errors=True)
        destino.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            z.extractall(destino)
    except (OSError, zipfile.BadZipFile):
        shutil.rmtree(destino, ignore_errors=True)
        return StatusAtualizacao.FALHOU
    if mudou_pacotes:
        try:
            instalar_requisitos(destino / "requirements.txt", progresso)
            registrar_pacotes(str(info.get("requisitos_sha256")))
        except ValueError:
            shutil.rmtree(destino, ignore_errors=True)
            return StatusAtualizacao.PACOTES_FALHARAM
    return StatusAtualizacao.PRONTA


def promover() -> bool:
    """Troca app-atual por app-novo (se houver e for mais novo). Chamado ao abrir o app."""
    novo, atual = pasta_nova(), pasta_atual()
    if not (novo / "VERSION").exists():
        return False
    if not e_mais_nova(_ler(novo / "VERSION"), versao_em_uso()):
        shutil.rmtree(novo, ignore_errors=True)
        return False
    anterior = pasta_dados() / "app-anterior"
    try:
        shutil.rmtree(anterior, ignore_errors=True)
        if atual.exists():
            atual.replace(anterior)
        novo.replace(atual)
        return True
    except OSError:
        return False


def descartar_atualizada() -> None:
    """Chamado quando o app atualizado não abre: volta para a base."""
    shutil.rmtree(pasta_atual(), ignore_errors=True)
    shutil.rmtree(pasta_nova(), ignore_errors=True)


def atualizar_agora(timeout_consulta: float = 5.0, instalar_pacotes: bool = True, progresso: Progresso | None = None) -> str:
    """Consulta, baixa, instala bibliotecas novas (se pedir) e promove. Devolve um StatusAtualizacao."""
    oferta = consultar(timeout_consulta)
    if oferta is None:
        return StatusAtualizacao.FALHOU
    st = preparar(oferta, instalar_pacotes=instalar_pacotes, progresso=progresso)
    if st == StatusAtualizacao.PRONTA:
        promover()
    return st


@dataclass
class Resultado:
    linhas: list[str]
    reiniciar: bool = False
    erro: bool = False


def atualizar_tudo(url_ollama: str, modelos: list[str], progresso: Progresso) -> Resultado:
    """O botão Atualizar: código do app, bibliotecas que a versão nova pedir e modelos do Ollama."""
    from . import llm

    linhas: list[str] = []
    res = Resultado(linhas)
    progresso(0.02, "Procurando a versão mais nova…")
    oferta = consultar()
    if oferta is None:
        linhas.append("⚠️ Não consegui consultar a versão nova (sem internet?). Os modelos foram verificados mesmo assim.")
        res.erro = True
    else:
        st = preparar(oferta, instalar_pacotes=True, progresso=lambda p, t: progresso(0.05 + 0.4 * p, t))
        if st == StatusAtualizacao.PRONTA:
            promover()
            linhas.append(f"✅ App atualizado para a versão {oferta.versao}.")
            res.reiniciar = True
        elif st == StatusAtualizacao.ATUAL:
            linhas.append(f"✅ O app já está na versão mais nova ({versao_em_uso()}).")
        elif st == StatusAtualizacao.PRECISA_INSTALADOR:
            linhas.append(f"⚠️ A versão {oferta.versao} precisa do instalador completo (há mudanças que o botão não alcança).")
            res.erro = True
        elif st == StatusAtualizacao.PACOTES_FALHARAM:
            linhas.append("⚠️ Não consegui instalar as bibliotecas da versão nova (internet?). O app continua na versão atual.")
            res.erro = True
        else:
            linhas.append("⚠️ Não consegui baixar a versão nova. Tente de novo mais tarde.")
            res.erro = True
    # modelos já instalados no Ollama: o pull só baixa se houver versão mais nova
    prontos = [m for m in modelos if m]
    for i, m in enumerate(prontos):
        try:
            for status, feito, total in llm.baixar_modelo_stream(m, url_ollama):
                base = 0.5 + 0.5 * (i / max(len(prontos), 1))
                frac = (feito / total) if total else 0.0
                progresso(min(base + 0.5 * frac / max(len(prontos), 1), 0.99), f"Modelo {m}: {status}")
            linhas.append(f"✅ Modelo {m} em dia.")
        except llm.ErroModelo as e:
            linhas.append(f"⚠️ Modelo {m}: {e}")
            res.erro = True
    progresso(1.0, "Concluído")
    return res
