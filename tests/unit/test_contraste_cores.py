"""
Contraste das cores de estado (12.10a, ADR-037): o laranja de alerta e o cinza do
"herdado" precisam passar no WCAG AA. Lê os valores direto do variables.css, então
trocar uma cor sem conferir o contraste faz o teste falhar.

AA: texto normal >= 4,5:1; elementos gráficos (barras) >= 3:1.
"""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).resolve().parents[2] / "frontend" / "css" / "variables.css").read_text(encoding="utf-8")


def cor(nome: str) -> str:
    achado = re.search(rf"--{re.escape(nome)}:\s*(#[0-9A-Fa-f]{{6}})\s*;", CSS)
    assert achado, f"variável --{nome} não encontrada (ou não é um hexadecimal) em variables.css"
    return achado.group(1)


def luminancia(hexa: str) -> float:
    def canal(valor: int) -> float:
        c = valor / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    clara, escura = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


def test_alerta_laranja_texto_sobre_o_fundo_passa_aa():
    assert contraste(cor("laranja-dark"), cor("laranja-light")) >= 4.5


@pytest.mark.parametrize("fundo", ["branco", "cinza-200"])  # branco (tela) e o trilho da barra
def test_alerta_laranja_barra_passa_3_para_1(fundo):
    assert contraste(cor("laranja-dark"), cor(fundo)) >= 3.0


def test_alerta_usa_a_familia_laranja():
    assert re.search(r"--cor-estado-alerta:\s*var\(--laranja-light\)", CSS)
    assert re.search(r"--cor-estado-alerta-texto:\s*var\(--laranja-dark\)", CSS)
    assert "amarelo" not in CSS


def test_estourado_continua_vermelho_e_distinto_do_alerta():
    assert re.search(r"--cor-estado-estourado-texto:\s*var\(--vermelho-dark\)", CSS)
    assert cor("vermelho-dark") != cor("laranja-dark")


def test_valor_herdado_passa_aa_sobre_o_fundo_cinza():
    # --cinza-600 é o valor do campo em linha herdada, sobre o fundo --cinza-100
    assert contraste(cor("cinza-600"), cor("cinza-100")) >= 4.5
    assert contraste(cor("cinza-700"), cor("cinza-100")) >= 4.5  # a etiqueta "herdado"
