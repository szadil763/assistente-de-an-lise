import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from core import biblioteca, ocr

pytestmark = pytest.mark.skipif(not ocr.disponivel(), reason="Tesseract com português não instalado")

FRASES = [
    "A criança expressou ansiedade e culpa diante da mãe.",
    "A reparação aparece na brincadeira com os bonecos.",
    "Na sessão seguinte, o pai ficou em silêncio e chorou.",
    "O conflito edipiano reaparece em forma de coração.",
]


def _fonte(tam=34):
    for caminho in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "C:/Windows/Fonts/times.ttf"):
        if Path(caminho).exists():
            return ImageFont.truetype(caminho, tam)
    return ImageFont.load_default()


def _pagina(girar=0):
    img = Image.new("RGB", (1240, 1754), "white")
    d = ImageDraw.Draw(img)
    y = 150
    for _ in range(3):
        for f in FRASES:
            d.text((100, y), f, fill="black", font=_fonte())
            y += 70
        y += 40
    return img.rotate(girar, expand=True) if girar else img


def _pdf_escaneado(paginas):
    b = io.BytesIO()
    paginas[0].save(b, format="PDF", save_all=True, append_images=paginas[1:], resolution=150)
    return b.getvalue()


def test_ocr_preserva_acentos():
    texto = ocr.ocr_pdf(_pdf_escaneado([_pagina()]))[0][1]
    for palavra in ("criança", "ansiedade", "mãe", "reparação", "sessão", "coração"):
        assert palavra in texto


def test_ocr_corrige_pagina_girada():
    texto = ocr.ocr_pdf(_pdf_escaneado([_pagina(girar=90)]))[0][1]
    assert "criança" in texto and "reparação" in texto


def test_biblioteca_indexa_pdf_digitalizado_e_marca_ocr(monkeypatch):
    from core import llm

    monkeypatch.setattr(llm, "embeddar", lambda modelo, textos, url: [[1.0, 0.0, 0.0]] * len(textos))
    marcas = []
    obra = biblioteca.indexar("scan.pdf", _pdf_escaneado([_pagina(), _pagina()]), "Teste", "Autora", "Klein",
                              "bge-m3", progresso=lambda p, t: marcas.append(t))
    assert obra.ocr is True and obra.n_trechos >= 1
    assert any("OCR" in m for m in marcas)
    assert biblioteca.listar_obras()[0].ocr is True
    trechos = biblioteca.carregar_indice("bge-m3").meta
    assert any("criança" in t.get("texto", "") for t in trechos)


def test_pdf_com_texto_nao_usa_ocr(monkeypatch):
    from tests.test_biblioteca import pdf_simples

    monkeypatch.setattr(ocr, "ocr_pdf", lambda *a, **k: pytest.fail("não deveria rodar OCR"))
    _, un, usou = biblioteca.extrair_com_ocr("a.pdf", pdf_simples(["texto " * 40, "mais " * 40]))
    assert usou is False and len(un) == 2


def test_obra_antiga_sem_campo_ocr_continua_carregando():
    import json
    from dataclasses import asdict

    from core.biblioteca import Obra

    d = asdict(Obra(id="x", titulo="t", autor="a", lente="l", tipo="pdf", arquivo="a.pdf", unidades=[], n_trechos=0, modelo_emb="m"))
    d.pop("ocr")
    assert Obra(**json.loads(json.dumps(d))).ocr is False
