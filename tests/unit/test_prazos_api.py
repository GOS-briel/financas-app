"""
Prazos do api.js e requirements.txt (12.10a, ADR-037).

O repositório não roda JavaScript nos testes unitários: estas são conferências sobre o
TEXTO dos arquivos, para que mudar um prazo seja sempre uma decisão consciente (o
comportamento em si é coberto pelos testes de tela).
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
API_JS = (RAIZ / "frontend" / "js" / "api.js").read_text(encoding="utf-8")


def test_prazos_iniciais_num_unico_bloco():
    bloco = re.search(r"const PRAZOS_MS = \{(.*?)\};", API_JS, re.DOTALL)
    assert bloco, "api.js deve ter um bloco único PRAZOS_MS"
    valores = dict(re.findall(r"(\w+):\s*(\d+),", bloco.group(1)))
    assert valores == {"leitura": "10000", "gravacao": "15000", "importacao": "60000"}


def test_toda_chamada_passa_pelo_prazo():
    # Só o requisitar() chama o fetch, e ele sempre arma o prazo
    assert API_JS.count("fetch(") == 1
    assert "controle.abort()" in API_JS and "signal = controle.signal" in API_JS


def test_gravacoes_e_leituras_usam_o_tipo_certo():
    assert "get = (caminho) => requisitar('GET', caminho, undefined, { tipo: 'leitura', grava: false })" in API_JS
    for metodo in ("post", "put", "del"):
        assert re.search(rf"const {metodo} = .*tipo: 'gravacao', grava: true", API_JS)
    # a importação do PDF usa o prazo longo; a prévia (simular) não grava
    assert "{ tipo: 'importacao', grava: !simular }" in API_JS


def test_requirements_em_utf8_sem_bom_e_com_versoes_fixas():
    bruto = (RAIZ / "requirements.txt").read_bytes()
    assert not bruto.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")), "sem BOM (UTF-16 nem UTF-8)"
    assert b"\x00" not in bruto, "UTF-16 tem bytes nulos"
    linhas = [linha for linha in bruto.decode("utf-8").splitlines() if linha.strip()]
    assert linhas, "requirements.txt vazio"
    for linha in linhas:
        assert re.match(r"^[A-Za-z0-9_.\-]+==[0-9][^ ;]*(; .+)?$", linha), f"linha sem versão fixa (==): {linha!r}"
    # marcadores de plataforma preservados (o CI é Linux e o PC é Windows)
    texto = "\n".join(linhas)
    assert re.search(r'pywin32-ctypes==\S+; sys_platform == "win32"', texto)
    assert re.search(r'SecretStorage==\S+; sys_platform == "linux"', texto)
