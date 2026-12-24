"""
Contraste das cores nos TRÊS modos (12.10a e 12.10b, ADR-037 e ADR-038): claro, escuro
e preto total. Lê os valores direto do variables.css (camadas :root, escuro e preto
total, resolvendo os var()), então trocar uma cor sem conferir o contraste faz o
teste falhar.

AA: texto normal >= 4,5:1; elementos gráficos (barras, bordas de controles) >= 3:1.
Para ver a tabela: python tests/unit/test_contraste_cores.py
"""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).resolve().parents[2] / "frontend" / "css" / "variables.css").read_text(encoding="utf-8")

MODOS = ("claro", "escuro", "preto")


def _bloco(abertura: str) -> dict[str, str]:
    inicio = CSS.index(abertura)
    fim = CSS.index("\n}", inicio)
    return dict(re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", CSS[inicio:fim]))


def _variaveis(modo: str) -> dict[str, str]:
    valores = _bloco(":root {")
    if modo in ("escuro", "preto"):
        valores.update(_bloco('html[data-tema="escuro"] {'))
    if modo == "preto":
        valores.update(_bloco('html[data-tema="escuro"][data-preto="true"] {'))
    return valores


def resolver(modo: str, nome: str) -> str:
    """Cor (#RRGGBB) de uma variável num modo, seguindo os var()."""
    valores = _variaveis(modo)
    valor = valores[f"--{nome}"].strip()
    while valor.startswith("var("):
        valor = valores[valor[4:-1]].strip()
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", valor), f"--{nome} ({modo}) não resolve para um hexadecimal: {valor}"
    return valor.upper()


def cor(nome: str) -> str:  # compatível com os testes da 12.10a (variáveis do :root)
    return resolver("claro", nome)


def luminancia(hexa: str) -> float:
    def canal(valor: int) -> float:
        c = valor / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    clara, escura = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


# (descrição, frente, fundo, mínimo, modos). Frente e fundo são nomes de variável.
TEXTO, GRAFICO = 4.5, 3.0
TODOS = MODOS
ESCUROS = ("escuro", "preto")
PARES = [
    ("texto / fundo", "cor-texto", "cor-fundo", TEXTO, TODOS),
    ("texto / cartão", "cor-texto", "cor-cartao", TEXTO, TODOS),
    ("secundário / fundo", "cor-texto-secundario", "cor-fundo", TEXTO, TODOS),
    ("secundário / cartão", "cor-texto-secundario", "cor-cartao", TEXTO, TODOS),
    ("secundário / barra inferior", "cor-texto-secundario", "cor-barra", TEXTO, TODOS),
    ("ícone ativo / barra inferior", "cor-primaria", "cor-barra", TEXTO, TODOS),
    ("texto do botão / botão", "cor-fundo", "cor-primaria", TEXTO, TODOS),
    ("alerta: texto / fundo", "cor-estado-alerta-texto", "cor-estado-alerta", TEXTO, TODOS),
    ("estourado: texto / fundo", "cor-estado-estourado-texto", "cor-estado-estourado", TEXTO, TODOS),
    ("folgado: texto / fundo", "cor-estado-folgado-texto", "cor-estado-folgado", TEXTO, TODOS),
    ("alerta: barra / trilho", "cor-estado-alerta-texto", "cor-borda", GRAFICO, TODOS),
    ("estourado: barra / trilho", "cor-estado-estourado-texto", "cor-borda", GRAFICO, TODOS),
    ("folgado: barra / trilho", "cor-estado-folgado-texto", "cor-borda", GRAFICO, TODOS),
    ("barra normal / trilho", "cor-primaria", "cor-borda", GRAFICO, TODOS),
    ("alerta: barra / fundo", "cor-estado-alerta-texto", "cor-fundo", GRAFICO, TODOS),
    ("estourado: barra / fundo", "cor-estado-estourado-texto", "cor-fundo", GRAFICO, TODOS),
    ("herdado: valor / fundo", "cor-herdado-texto", "cor-herdado-fundo", TEXTO, TODOS),
    ("herdado: etiqueta / fundo", "cor-etiqueta-texto", "cor-herdado-fundo", TEXTO, TODOS),
    ("herdado: tracejado / fundo", "cor-herdado-borda", "cor-herdado-fundo", GRAFICO, TODOS),
    # Bordas de campos, pílulas e seletores: no escuro precisam de 3:1 (no claro a borda
    # é o cinza suave de sempre, decisão anterior à 12.10b)
    ("borda do campo / fundo", "cor-borda-campo", "cor-fundo", GRAFICO, ESCUROS),
    ("borda do campo / cartão", "cor-borda-campo", "cor-cartao", GRAFICO, ESCUROS),
    # Preto total: o aviso tem fundo preto e a borda leva a cor do estado
    ("alerta: borda / fundo (preto total)", "cor-estado-alerta-borda", "cor-estado-alerta", GRAFICO, ("preto",)),
    ("estourado: borda / fundo (preto total)", "cor-estado-estourado-borda", "cor-estado-estourado", GRAFICO, ("preto",)),
    ("folgado: borda / fundo (preto total)", "cor-estado-folgado-borda", "cor-estado-folgado", GRAFICO, ("preto",)),
]


def _casos():
    return [pytest.param(modo, frente, fundo, minimo, id=f"{modo}: {descricao}")
            for descricao, frente, fundo, minimo, modos in PARES for modo in modos]


@pytest.mark.parametrize("modo,frente,fundo,minimo", _casos())
def test_par_de_cores_passa_no_aa(modo, frente, fundo, minimo):
    razao = contraste(resolver(modo, frente), resolver(modo, fundo))
    assert razao >= minimo, f"{frente} sobre {fundo} ({modo}): {razao:.2f}:1, pede {minimo}"


def test_preto_total_tem_fundo_e_cartao_pretos_e_escuro_nao():
    assert resolver("preto", "cor-fundo") == resolver("preto", "cor-cartao") == "#000000"
    assert resolver("escuro", "cor-fundo") != "#000000"
    assert resolver("escuro", "cor-cartao") != resolver("escuro", "cor-fundo")
    assert resolver("claro", "cor-fundo") == "#FFFFFF"


def test_escuro_nao_tem_fundo_pastel_claro_nos_alertas():
    for modo in ESCUROS:
        for estado in ("alerta", "estourado", "folgado"):
            assert luminancia(resolver(modo, f"cor-estado-{estado}")) < 0.02, (modo, estado)


def test_todo_modo_define_as_mesmas_variaveis_de_tema():
    """Nenhuma variável de tema do claro pode ficar sem valor nos outros modos."""
    for modo in ESCUROS:
        for nome in _variaveis("claro"):
            if nome.startswith("--cor-") and _variaveis("claro")[nome].strip() != "transparent":
                resolver(modo, nome[2:])  # levanta se não resolver


def test_alerta_usa_a_familia_laranja():
    assert re.search(r"--cor-estado-alerta:\s*var\(--laranja-light\)", CSS)
    assert re.search(r"--cor-estado-alerta-texto:\s*var\(--laranja-dark\)", CSS)
    assert "amarelo" not in CSS


def test_estourado_continua_vermelho_e_distinto_do_alerta():
    for modo in TODOS:
        assert resolver(modo, "cor-estado-estourado-texto") != resolver(modo, "cor-estado-alerta-texto")
    assert re.search(r"--cor-estado-estourado-texto:\s*var\(--vermelho-dark\)", CSS)


def tabela() -> str:
    linhas = ["| Par | Modo | Contraste | Mínimo |", "|---|---|---|---|"]
    for descricao, frente, fundo, minimo, modos in PARES:
        for modo in modos:
            a, b = resolver(modo, frente), resolver(modo, fundo)
            linhas.append(f"| {descricao} ({a} / {b}) | {modo} | {contraste(a, b):.2f} | {minimo:g} |")
    return "\n".join(linhas)


if __name__ == "__main__":
    print(tabela())
