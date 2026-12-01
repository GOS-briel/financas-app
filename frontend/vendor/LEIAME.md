# vendor/ — bibliotecas locais (ADR-026-v2)

Cópias locais das bibliotecas que antes vinham da CDN, para o app abrir
offline (Service Worker, ADR-033). **As versões são as mesmas de antes.**
Sem SRI no `index.html`: a integridade é garantida pelo Git e pelas
conferências abaixo, feitas no download.

> **Mudou um arquivo daqui? Aumente `VERSAO_CACHE` no `frontend/sw.js` e rode
> `python scripts/carimbar_casca.py`** (o teste do carimbo no CI cobra isso).

## Arquivos

SHA-256 do conteúdo como está no repositório (finais de linha LF).

| Arquivo | Bytes | SHA-256 |
|---|---|---|
| `alpinejs-3.17.5/cdn.min.js` | 55.935 | `b4036e9e9ac22fa6f6ae1ba292e015e1f3e9c85d0d79e73e4c8eb9bb139b522e` |
| `alpinejs-3.17.5/LICENSE.md` | 1.092 | `08b7502da6e7aa1d0bbdc97d220fbf669b9366c61bd0f072238283c89bc4773a` |
| `tabler-icons-3.51.0/tabler-icons.min.css` (ajustado, ver abaixo) | 215.113 | `d8946db51843b02a052cc7d1aa40aba448249a8723b58d8918b8199cb28f3258` |
| `tabler-icons-3.51.0/fonts/tabler-icons.woff2` | 511.560 | `28da62b3ad5079355a71c6f2dc6b9184b810873f355809bbaaa9de235f8f37ab` |
| `tabler-icons-3.51.0/LICENSE` | 1.073 | `b740a1d46122672da62833e97f7e7c8a13fa85cbc7445b584b297cc00dde93db` |

## De onde veio cada um e a prova (2026-11-25, etapa 12.8a)

**Alpine.js 3.17.5 — `cdn.min.js`**
- Origem: `https://cdnjs.cloudflare.com/ajax/libs/alpinejs/3.17.5/cdn.min.js`.
- Prova: o SHA-512 do arquivo baixado é **igual ao SRI que o `index.html` usava**
  (`sha512-6KnFhHgmSX+kDsTz55gSTvN6Q7LnjIregXoc1Tz/wvv2TLjJQ41zneZbAiHogivc0Q71Tv1OLxK9GDRjZQyscQ==`).
- Licença (MIT): `LICENSE.md` da tag `v3.17.5` do repositório oficial
  (`https://raw.githubusercontent.com/alpinejs/alpine/v3.17.5/LICENSE.md`);
  o pacote do npm não traz o arquivo.

**Tabler Icons 3.51.0 — `tabler-icons.min.css` (original)**
- Origem: `https://cdnjs.cloudflare.com/ajax/libs/tabler-icons/3.51.0/tabler-icons.min.css`.
- Prova: o SHA-512 do arquivo baixado (antes do ajuste) é **igual ao SRI que o
  `index.html` usava**
  (`sha512-rNRApBa8uVGZdkCyRt5p1VKY6XlAN5iXbKtJfpMassLFruWL5L/IOJmA5jFPU7R/HgVK9+Th0rUiPTFRYss4pg==`).

**Tabler Icons 3.51.0 — `fonts/tabler-icons.woff2` e `LICENSE`**
- Origem: o pacote `@tabler/icons-webfont@3.51.0` do registry do npm
  (`https://registry.npmjs.org/@tabler/icons-webfont/-/icons-webfont-3.51.0.tgz`,
  9.679.741 bytes), arquivos `package/dist/fonts/tabler-icons.woff2` e `package/LICENSE`.
- Prova: o SHA-512 do `.tgz` é **igual ao `dist.integrity` publicado pelo registry**
  (`sha512-ahE1MP7xMAUupt+BUee6dIComS6L6kba9o5OuJd2LiZhNMV6ulXO9Z/BcxNO2N2pPZw/y8cVx25ow68Gjas8yA==`).
- Conferência cruzada: o woff2 do pacote é byte a byte igual ao
  `fonts/tabler-icons.woff2` do cdnjs na mesma versão (mesmo SHA-256 acima), e a
  `LICENSE` é igual à do unpkg (`@tabler/icons-webfont@3.51.0/LICENSE`). Licença: MIT.

## O ajuste no CSS do Tabler

O CSS original divide a fonte em **48 `@font-face`**, cada um com o seu woff2
(`tabler-icons.core.woff2`, `tabler-icons.arrows-1.woff2`, …) e um `unicode-range`.
Para a casca offline, ele passou a ter **um único `@font-face`**, apontando para a
fonte completa num arquivo só:

```css
@font-face{font-family:"tabler-icons";font-style:normal;font-weight:400;src:url("./fonts/tabler-icons.woff2") format("woff2")}
```

Como foi feito: os 48 blocos `@font-face{…}` foram removidos e o bloco acima entrou
no lugar do primeiro. **Nada mais mudou**: o comentário de licença no topo e as
5.296 classes `.ti-*` estão intactos. Só woff2 (os formatos woff e ttf não vêm).

## Evolução prevista (12.10)

- **Subsetting:** a fonte completa tem 5.296 ícones; o app usa ~24. Gerar um woff2 só
  com os usados reduz os 511 KB para poucos KB (ADR-026-v2).
- **Alternativa B3:** trocar a webfont por SVGs inline dos ícones usados.
