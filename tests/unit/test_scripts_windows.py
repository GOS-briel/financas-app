"""Scripts de iniciar/parar (12.8b): conferências sobre o texto (o CI não roda o Windows)."""

import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
NOMES = ["financas_comum.ps1", "iniciar_financas.ps1", "parar_financas.ps1"]


@pytest.mark.parametrize("nome", NOMES)
def test_tem_bom_para_o_powershell_5_ler_os_acentos(nome):
    assert (SCRIPTS / nome).read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.parametrize("nome", NOMES)
def test_sem_caminho_absoluto_nem_endereco_da_rede(nome):
    texto = (SCRIPTS / nome).read_text(encoding="utf-8-sig")

    assert not re.search(r"\b[A-Za-z]:\\", texto)
    assert ".ts.net" not in texto


@pytest.mark.parametrize("nome", NOMES)
def test_nunca_liga_o_funnel_nem_muda_a_politica_do_sistema(nome):
    texto = (SCRIPTS / nome).read_text(encoding="utf-8-sig")

    assert not re.search(r"'funnel'|tailscale funnel", texto)
    assert "Set-ExecutionPolicy" not in texto


def test_iniciar_recria_as_duas_regras():
    comum = (SCRIPTS / "financas_comum.ps1").read_text(encoding="utf-8-sig")

    assert "'/' = 'http://127.0.0.1:5500'; '/api' = 'http://127.0.0.1:5000'" in comum
