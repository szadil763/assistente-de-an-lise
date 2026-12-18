"""Gera o ícone do app (.ico) sem depender de fontes: barras de áudio num quadrado verde."""

import sys

from PIL import Image, ImageDraw


def desenhar(tam: int) -> Image.Image:
    s = tam * 4  # supersampling para bordas suaves
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill=(38, 99, 94, 255))
    alturas = [0.28, 0.55, 0.78, 0.5, 0.3]
    largura = s * 0.1
    vao = s * 0.055
    total = len(alturas) * largura + (len(alturas) - 1) * vao
    x = (s - total) / 2
    for h in alturas:
        alto = s * h
        d.rounded_rectangle(
            (x, (s - alto) / 2, x + largura, (s + alto) / 2), radius=largura / 2, fill=(255, 255, 255, 255)
        )
        x += largura + vao
    return img.resize((tam, tam), Image.LANCZOS)


if __name__ == "__main__":
    saida = sys.argv[1]
    base = desenhar(256)
    if saida.lower().endswith(".png"):
        base.save(saida, format="PNG")
    else:
        base.save(saida, format="ICO", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    print("ícone salvo em", saida)
