"""
Base da API no frontend (12.8b): no PC, a porta 5000; fora dele, "/api".

São conferências sobre o texto dos arquivos (o repositório não roda JavaScript
nos testes): protegem a regra de ser desfeita sem querer.
"""

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def ler(caminho: str) -> str:
    return (FRONTEND / caminho).read_text(encoding="utf-8")


def test_so_localhost_e_127_usam_a_porta_5000():
    hosts = re.search(r"const NO_PROPRIO_PC = \[(.*?)\]\.includes\(window\.location\.hostname\)", ler("js/api.js"))

    assert hosts, "api.js deve escolher a base pelo window.location.hostname"
    assert re.findall(r"'([^']+)'", hosts.group(1)) == ["localhost", "127.0.0.1"]


def test_base_local_e_base_relativa():
    assert "const BASE_URL = NO_PROPRIO_PC ? 'http://127.0.0.1:5000' : '/api';" in ler("js/api.js")


def test_service_worker_nao_guarda_nada_da_api():
    lista = re.search(r"const PRE_CACHE = \[(.*?)\];", ler("sw.js"), re.S).group(1)
    caminhos = re.findall(r"'([^']+)'", lista)

    assert caminhos
    assert not [c for c in caminhos if c.lstrip("./").split("/")[0] == "api"]


@pytest.mark.parametrize("caminho", ["js/api.js", "sw.js"])
def test_nenhum_endereco_da_rede_privada_no_codigo(caminho):
    # Repositório público: o endereço .ts.net nunca entra no código
    assert ".ts.net" not in ler(caminho)
