"""Biblioteca local de obras: importa PDF/EPUB/Word/texto, fatia em trechos e indexa.

Tudo fica na pasta de dados do usuário (fora da pasta do app, para sobreviver a
atualizações) e nada sai do computador. Os embeddings vêm do Ollama local.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from xml.etree import ElementTree as ET

import numpy as np

from . import llm

EXTENSOES = ["pdf", "epub", "docx", "txt", "md"]
PALAVRAS_POR_TRECHO = 220
PASSO = 180  # sobreposição de 40 palavras entre trechos vizinhos


class ErroBiblioteca(Exception):
    pass


# ───────────────────────── pastas ─────────────────────────
def pasta_dados() -> Path:
    """Pasta de dados do usuário. Pode ser trocada pela variável ASSISTENTE_DADOS."""
    custom = os.environ.get("ASSISTENTE_DADOS")
    if custom:
        base = Path(custom)
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home())) / "AssistenteDeSessao"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "assistente-de-sessao"
    base.mkdir(parents=True, exist_ok=True)
    return base


def pasta_biblioteca() -> Path:
    p = pasta_dados() / "biblioteca"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ───────────────────────── modelos de dados ─────────────────────────
@dataclass
class Obra:
    id: str
    titulo: str
    autor: str
    lente: str  # rótulo livre: escola/autor de referência (ex.: "Winnicott")
    tipo: str  # pdf | epub | docx | txt
    arquivo: str
    unidades: list[str]  # rótulo de cada página/seção
    n_trechos: int
    modelo_emb: str
    criado_em: float = field(default_factory=time.time)
    ocr: bool = False  # texto veio de reconhecimento óptico: pode ter erros pontuais


@dataclass
class Trecho:
    texto: str
    u0: int  # índice da unidade (página/seção) onde começa
    u1: int  # onde termina


# ───────────────────────── extração de texto ─────────────────────────
def _limpar(texto: str) -> str:
    texto = texto.replace("\u00ad", "")  # hífen opcional
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto)  # palavra partida no fim da linha
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def _em_unidades(texto: str, prefixo: str = "parte", palavras: int = 400) -> list[tuple[str, str]]:
    """Divide um texto corrido em unidades de ~400 palavras (para txt/docx)."""
    pal = texto.split()
    return [
        (f"{prefixo} {i // palavras + 1}", " ".join(pal[i : i + palavras]))
        for i in range(0, len(pal), palavras)
    ]


def _extrair_pdf(
    dados: bytes, progresso: Callable[[float, str], None] | None = None
) -> tuple[list[tuple[str, str]], bool]:
    """Devolve (páginas, usou_ocr). PDF digitalizado passa por OCR local, se disponível."""
    from pypdf import PdfReader

    try:
        leitor = PdfReader(io.BytesIO(dados))
        if leitor.is_encrypted:
            leitor.decrypt("")
        paginas = [(str(i + 1), _limpar(p.extract_text() or "")) for i, p in enumerate(leitor.pages)]
    except Exception as e:  # noqa: BLE001
        raise ErroBiblioteca(f"Não consegui ler este PDF ({e.__class__.__name__}).") from e
    palavras = sum(len(t.split()) for _, t in paginas)
    if paginas and palavras < 30 * max(len(paginas) // 10, 1):
        from . import ocr

        if not ocr.disponivel():
            raise ErroBiblioteca(
                "Este PDF é uma digitalização (só imagens) e o OCR em português não está instalado. "
                "No Linux, instale com: sudo apt install tesseract-ocr tesseract-ocr-por. "
                "No Windows, reinstale o Assistente de Sessão (a versão atual já traz o OCR)."
            )
        try:
            bruto = ocr.ocr_pdf(dados, progresso)
        except ocr.ErroOCR as e:
            raise ErroBiblioteca(f"Não consegui ler esta digitalização: {e}") from e
        paginas = [(r, _limpar(t)) for r, t in bruto]
        if sum(len(t.split()) for _, t in paginas) < 30:
            raise ErroBiblioteca("Não consegui reconhecer texto nesta digitalização (imagem ruim ou em branco?).")
        return paginas, True
    return paginas, False


class _TextoHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []
        self.titulo = ""
        self._ignorar = 0
        self._em_titulo = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._ignorar += 1
        if tag in ("h1", "h2", "h3") and not self.titulo:
            self._em_titulo = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._ignorar = max(0, self._ignorar - 1)
        if tag in ("h1", "h2", "h3"):
            self._em_titulo = False
        if tag in ("p", "div", "br", "li", "h1", "h2", "h3"):
            self.partes.append(" ")

    def handle_data(self, data):
        if self._ignorar:
            return
        self.partes.append(data)
        if self._em_titulo and not self.titulo:
            self.titulo = data.strip()


def _extrair_epub(dados: bytes) -> list[tuple[str, str]]:
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
        container = ET.fromstring(z.read("META-INF/container.xml"))
        ns_c = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
        opf_path = container.find(".//c:rootfile", ns_c).attrib["full-path"]
        opf = ET.fromstring(z.read(opf_path))
        ns = {"o": "http://www.idpf.org/2007/opf"}
        manifesto = {i.attrib["id"]: i.attrib["href"] for i in opf.findall(".//o:manifest/o:item", ns)}
        base = os.path.dirname(opf_path)
        unidades = []
        for ref in opf.findall(".//o:spine/o:itemref", ns):
            href = manifesto.get(ref.attrib["idref"])
            if not href or not href.lower().endswith((".xhtml", ".html", ".htm")):
                continue
            caminho = os.path.normpath(os.path.join(base, href)).replace("\\", "/")
            html = z.read(caminho).decode("utf-8", errors="ignore")
            p = _TextoHTML()
            p.feed(html)
            texto = _limpar("".join(p.partes))
            if len(texto.split()) < 20:
                continue
            n = len(unidades) + 1
            rotulo = f"seção {n}" + (f" ({p.titulo[:40]})" if p.titulo else "")
            unidades.append((rotulo, texto))
    except ErroBiblioteca:
        raise
    except Exception as e:  # noqa: BLE001
        raise ErroBiblioteca(f"Não consegui ler este EPUB ({e.__class__.__name__}).") from e
    if not unidades:
        raise ErroBiblioteca("Este EPUB não tem texto legível (pode ter proteção contra cópia).")
    return unidades


def _extrair_docx(dados: bytes) -> list[tuple[str, str]]:
    from docx import Document

    try:
        doc = Document(io.BytesIO(dados))
    except Exception as e:  # noqa: BLE001
        raise ErroBiblioteca(f"Não consegui ler este Word ({e.__class__.__name__}).") from e
    return _em_unidades(_limpar("\n".join(p.text for p in doc.paragraphs)))


def extrair_com_ocr(
    nome: str, dados: bytes, progresso: Callable[[float, str], None] | None = None
) -> tuple[str, list[tuple[str, str]], bool]:
    """Como `extrair`, mas diz também se foi preciso OCR."""
    if Path(nome).suffix.lower() == ".pdf":
        paginas, usou = _extrair_pdf(dados, progresso)
        return "pdf", paginas, usou
    tipo, un = extrair(nome, dados)
    return tipo, un, False


def extrair(nome: str, dados: bytes) -> tuple[str, list[tuple[str, str]]]:
    """Devolve (tipo, [(rótulo, texto), ...])."""
    ext = Path(nome).suffix.lower().lstrip(".")
    if ext == "pdf":
        return "pdf", _extrair_pdf(dados)[0]
    if ext == "epub":
        return "epub", _extrair_epub(dados)
    if ext == "docx":
        return "docx", _extrair_docx(dados)
    if ext in ("txt", "md"):
        return "txt", _em_unidades(_limpar(dados.decode("utf-8", errors="ignore")))
    raise ErroBiblioteca(f"Formato .{ext} não suportado. Use: {', '.join(EXTENSOES)}.")


# ───────────────────────── fatiamento ─────────────────────────
def fatiar(unidades: list[tuple[str, str]]) -> list[Trecho]:
    palavras: list[tuple[str, int]] = []
    for i, (_, texto) in enumerate(unidades):
        palavras += [(w, i) for w in texto.split()]
    trechos: list[Trecho] = []
    for ini in range(0, len(palavras), PASSO):
        janela = palavras[ini : ini + PALAVRAS_POR_TRECHO]
        if len(janela) < 25 and trechos:  # resto minúsculo: já coberto pelo trecho anterior
            break
        trechos.append(Trecho(" ".join(w for w, _ in janela), janela[0][1], janela[-1][1]))
        if ini + PALAVRAS_POR_TRECHO >= len(palavras):
            break
    return trechos


def rotulo_local(obra_tipo: str, unidades: list[str], u0: int, u1: int) -> str:
    if obra_tipo == "pdf":
        a, b = unidades[u0], unidades[u1]
        return f"p. {a}" if a == b else f"p. {a}–{b}"
    return unidades[u0]


# ───────────────────────── indexação e armazenamento ─────────────────────────
def _normalizar(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norma = np.linalg.norm(m, axis=1, keepdims=True)
    norma[norma == 0] = 1.0
    return m / norma


def indexar(
    nome_arquivo: str,
    dados: bytes,
    titulo: str,
    autor: str,
    lente: str,
    modelo_emb: str,
    url: str = llm.URL_PADRAO,
    progresso: Callable[[float, str], None] | None = None,
) -> Obra:
    if progresso:
        progresso(0.0, "Lendo o arquivo…")
    tipo, unidades, usou_ocr = extrair_com_ocr(
        nome_arquivo, dados, lambda p, t: progresso(p, t) if progresso else None
    )
    trechos = fatiar(unidades)
    if not trechos:
        raise ErroBiblioteca("Não encontrei texto neste arquivo.")

    vetores: list[list[float]] = []
    lote = 16
    for i in range(0, len(trechos), lote):
        vetores += llm.embeddar(modelo_emb, [t.texto for t in trechos[i : i + lote]], url)
        if progresso:
            progresso(min((i + lote) / len(trechos), 1.0), f"Indexando… {min(i + lote, len(trechos))} de {len(trechos)} trechos")

    obra_id = hashlib.sha1(f"{nome_arquivo}{len(dados)}{time.time()}".encode()).hexdigest()[:10]
    obra = Obra(
        id=obra_id,
        titulo=titulo.strip() or Path(nome_arquivo).stem,
        autor=autor.strip(),
        lente=lente.strip(),
        tipo=tipo,
        arquivo=nome_arquivo,
        unidades=[r for r, _ in unidades],
        n_trechos=len(trechos),
        modelo_emb=modelo_emb,
        ocr=usou_ocr,
    )
    pasta = pasta_biblioteca() / obra_id
    pasta.mkdir(parents=True)
    (pasta / "meta.json").write_text(json.dumps(asdict(obra), ensure_ascii=False), encoding="utf-8")
    (pasta / "trechos.json").write_text(
        json.dumps([asdict(t) for t in trechos], ensure_ascii=False), encoding="utf-8"
    )
    np.save(pasta / "emb.npy", _normalizar(np.array(vetores)))
    return obra


def listar_obras() -> list[Obra]:
    obras = []
    for meta in sorted(pasta_biblioteca().glob("*/meta.json")):
        try:
            obras.append(Obra(**json.loads(meta.read_text(encoding="utf-8"))))
        except (OSError, ValueError, TypeError):
            continue
    return sorted(obras, key=lambda o: (o.autor.lower(), o.titulo.lower()))


def remover_obra(obra_id: str) -> None:
    alvo = (pasta_biblioteca() / obra_id).resolve()
    if alvo.parent == pasta_biblioteca().resolve() and alvo.exists():
        shutil.rmtree(alvo)


@dataclass
class Indice:
    matriz: np.ndarray
    meta: list[dict]  # um item por linha da matriz


def carregar_indice(modelo_emb: str, lentes: set[str] | None = None) -> Indice | None:
    """Carrega os trechos das obras indexadas com `modelo_emb`. `lentes` filtra por rótulo."""
    mats, meta = [], []
    for obra in listar_obras():
        if obra.modelo_emb != modelo_emb:
            continue
        if lentes and obra.lente not in lentes:
            continue
        pasta = pasta_biblioteca() / obra.id
        try:
            trechos = json.loads((pasta / "trechos.json").read_text(encoding="utf-8"))
            emb = np.load(pasta / "emb.npy")
        except (OSError, ValueError):
            continue
        if len(trechos) != len(emb):
            continue
        mats.append(emb)
        for t in trechos:
            meta.append(
                {
                    "obra_id": obra.id,
                    "titulo": obra.titulo,
                    "autor": obra.autor,
                    "lente": obra.lente,
                    "local": rotulo_local(obra.tipo, obra.unidades, t["u0"], t["u1"]),
                    "texto": t["texto"],
                }
            )
    if not mats:
        return None
    return Indice(np.vstack(mats), meta)


def obras_com_outro_modelo(modelo_emb: str) -> list[Obra]:
    return [o for o in listar_obras() if o.modelo_emb != modelo_emb]
