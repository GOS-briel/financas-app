"""
Gera os ícones PROVISÓRIOS do PWA: monograma "R$" branco sobre fundo preto.

    python scripts/gerar_icones.py

Só Pillow (já vem com o pdfplumber), com a fonte embutida dele
(ImageFont.load_default: Aileron Regular). Saída:

    frontend/icons/icone-192.png            manifest
    frontend/icons/icone-512.png            manifest
    frontend/icons/icone-512-maskable.png   manifest, purpose "maskable"
    frontend/icons/apple-touch-icon-180.png iPhone (<link rel="apple-touch-icon">)
    frontend/favicon.ico                    16, 32 e 48 px

Traço misto (ADR-033): regular nos tamanhos grandes; engrossado (stroke_width)
nos pequenos do favicon, para o "R$" não sumir em 16 px. Tudo é desenhado
SUPERAMOSTRADO (8x) e reduzido com LANCZOS, então o traço extra pode ser
fracionário em pixels finais.

Para trocar pelo desenho definitivo, veja frontend/icons/LEIAME.md. Depois de
gerar, aumente VERSAO_CACHE no frontend/sw.js e rode scripts/carimbar_casca.py.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
PASTA_ICONES = RAIZ / "frontend" / "icons"
FAVICON = RAIZ / "frontend" / "favicon.ico"

TEXTO = "R$"
FUNDO = (0, 0, 0)        # = --cor-primaria (#000000) no variables.css
TINTA = (255, 255, 255)  # = --cor-fundo (#FFFFFF)
SUPERAMOSTRAGEM = 8

# Largura do "R$" em relação ao lado do ícone
LARGURA_NORMAL = 0.62
# Maskable: o "R$" inteiro (a diagonal da caixa) cabe no círculo seguro de 80%
# do lado (raio 0,4), com margem
RAIO_SEGURO = 0.40
FOLGA_MASKABLE = 0.90

# Traço extra, em pixels FINAIS, nos tamanhos pequenos, escolhido numa prancha
# comparando 0 / 0,4 / 0,6 / 0,75 / 1,0: em 16 px, de 0,6 para cima o "R$" vira
# borrão; em 32 px, 0,75 já fecha o "$"; em 48 px, 1,0 empasta.
TRACO_FAVICON = {16: 0.4, 32: 0.5, 48: 0.6}


def _desenhar(lado: int, largura_relativa: float | None = None, maskable: bool = False,
              traco: float = 0.0) -> Image.Image:
    """Desenha o "R$" centrado num quadrado preto de `lado` px."""
    grande = lado * SUPERAMOSTRAGEM
    traco_grande = round(traco * SUPERAMOSTRAGEM)

    # Acha o tamanho de fonte pela caixa do texto numa fonte de referência
    referencia = 1000
    caixa = ImageFont.load_default(size=referencia).getbbox(TEXTO, stroke_width=0)
    largura_ref, altura_ref = caixa[2] - caixa[0], caixa[3] - caixa[1]
    if maskable:
        meia_diagonal_ref = ((largura_ref / 2) ** 2 + (altura_ref / 2) ** 2) ** 0.5
        escala = (RAIO_SEGURO * grande * FOLGA_MASKABLE) / meia_diagonal_ref
    else:
        escala = (largura_relativa * grande) / largura_ref
    fonte = ImageFont.load_default(size=max(1, round(referencia * escala)))

    imagem = Image.new("RGB", (grande, grande), FUNDO)
    desenho = ImageDraw.Draw(imagem)
    x0, y0, x1, y1 = desenho.textbbox((0, 0), TEXTO, font=fonte, stroke_width=traco_grande)
    posicao = ((grande - (x1 - x0)) / 2 - x0, (grande - (y1 - y0)) / 2 - y0)
    desenho.text(posicao, TEXTO, font=fonte, fill=TINTA,
                 stroke_width=traco_grande, stroke_fill=TINTA)
    return imagem.resize((lado, lado), Image.Resampling.LANCZOS)


def gerar() -> list[Path]:
    PASTA_ICONES.mkdir(parents=True, exist_ok=True)
    gerados = []
    for nome, lado in (("icone-192.png", 192), ("icone-512.png", 512), ("apple-touch-icon-180.png", 180)):
        caminho = PASTA_ICONES / nome
        _desenhar(lado, LARGURA_NORMAL).save(caminho, optimize=True)
        gerados.append(caminho)

    caminho = PASTA_ICONES / "icone-512-maskable.png"
    _desenhar(512, maskable=True).save(caminho, optimize=True)
    gerados.append(caminho)

    # favicon.ico com uma imagem própria por tamanho (cada uma com o seu traço)
    tamanhos = sorted(TRACO_FAVICON)
    imagens = [_desenhar(lado, LARGURA_NORMAL, traco=TRACO_FAVICON[lado]) for lado in tamanhos]
    imagens[-1].save(FAVICON, format="ICO", sizes=[(lado, lado) for lado in tamanhos],
                     append_images=imagens[:-1])
    gerados.append(FAVICON)
    return gerados


if __name__ == "__main__":
    for caminho in gerar():
        print(f"{caminho.relative_to(RAIZ).as_posix():45} {caminho.stat().st_size:>7,} bytes")
