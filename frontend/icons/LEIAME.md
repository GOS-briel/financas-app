# Ícones do app (ADR-033)

**Provisórios:** monograma "R$" branco sobre fundo preto, gerado por
`scripts/gerar_icones.py` (Pillow, fonte embutida Aileron Regular). Vão ser
trocados pelo desenho definitivo.

## Onde ficam e para que servem

| Arquivo | Tamanho | Usado em |
|---|---|---|
| `icons/icone-192.png` | 192 × 192 | `manifest.json` (`purpose: any`) — tela inicial, lançador |
| `icons/icone-512.png` | 512 × 512 | `manifest.json` (`purpose: any`) — tela de abertura, instalação |
| `icons/icone-512-maskable.png` | 512 × 512 | `manifest.json` (`purpose: maskable`) — Android recorta no formato do aparelho |
| `icons/apple-touch-icon-180.png` | 180 × 180 | `<link rel="apple-touch-icon">` — iPhone/iPad |
| `../favicon.ico` (na raiz de `frontend/`) | 16, 32 e 48 num arquivo só | aba do navegador |

Todos são **quadrados, sem transparência, com o fundo indo até a borda**: o
sistema arredonda os cantos sozinho (iPhone e alguns Android). Não desenhe
cantos arredondados nem sombra.

## Área segura

- **Normais** (`icone-192`, `icone-512`, `apple-touch-icon-180`): o desenho pode
  ocupar quase tudo; o provisório usa ~62% da largura. Deixe ~10% de margem
  porque o iPhone arredonda bastante os cantos.
- **Maskable** (`icone-512-maskable`): o Android pode recortar em círculo, gota,
  quadrado arredondado… Só o que estiver **dentro do círculo central com
  diâmetro de 80% do lado** (raio de 205 px num ícone de 512) aparece sempre. O
  fundo precisa preencher o quadrado inteiro, porque ele aparece em alguns
  formatos.

## Traço nos tamanhos pequenos

O favicon usa **traço engrossado**: em 16, 32 e 48 px o desenho regular fica fino
demais e some. O provisório soma 0,4 px (16), 0,5 px (32) e 0,6 px (48) de traço
ao "R$". No desenho definitivo, considere uma **versão simplificada e mais grossa
para os tamanhos pequenos**, em vez de só reduzir o desenho grande.

## Como trocar pelo desenho definitivo

Escolha um dos caminhos:

1. **Substituir os arquivos:** exporte cada PNG no tamanho exato da tabela (e o
   `favicon.ico` com 16, 32 e 48) e sobrescreva os atuais, **com os mesmos nomes**.
   Nada no código muda.
2. **Ajustar o script:** mude o desenho em `scripts/gerar_icones.py` (cores,
   texto, proporções, traço) e rode `python scripts/gerar_icones.py`.

Nos dois casos, depois:

- aumente `VERSAO_CACHE` no `frontend/sw.js` e rode `python scripts/carimbar_casca.py`
  (os ícones estão no pré-cache; sem isso, quem já instalou continua com os antigos
  e o teste do carimbo falha no CI);
- rode `python -m pytest -q`: um teste confere que os ícones do manifest existem
  e têm o tamanho declarado.
