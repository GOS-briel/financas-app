# Casca do PWA (ADR-033): pré-cache, manifest, ícones e o carimbo de versão.
# Testes estáticos (sem navegador): rodam no CI a cada push.
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from PIL import Image

import carimbar_casca as carimbo

FRONTEND = carimbo.FRONTEND
TEXTO_SW = (FRONTEND / "sw.js").read_text(encoding="utf-8")
PRE_CACHE = carimbo.ler_pre_cache(TEXTO_SW)
MANIFEST = json.loads((FRONTEND / "manifest.json").read_text(encoding="utf-8"))


# Pré-cache -------------------------------------------------------------------------
@pytest.mark.parametrize("caminho", PRE_CACHE)
def test_todo_arquivo_do_pre_cache_existe(caminho):
    """Um 404 no pré-cache faz o cache.addAll falhar e a instalação cair em silêncio."""
    assert carimbo.arquivo_do_caminho(FRONTEND, caminho).is_file(), f"falta {caminho} (listado no sw.js)"


def test_pre_cache_sem_repetidos_e_com_a_raiz():
    assert len(PRE_CACHE) == len(set(PRE_CACHE))
    assert "./" in PRE_CACHE and "manifest.json" in PRE_CACHE


class _Referencias(HTMLParser):
    """Coleta href/src locais do index.html (link, script)."""

    def __init__(self):
        super().__init__()
        self.locais = set()

    def handle_starttag(self, tag, atributos):
        atributos = dict(atributos)
        alvo = atributos.get("href") if tag == "link" else atributos.get("src") if tag == "script" else None
        if alvo and not re.match(r"^[a-z]+:", alvo):
            self.locais.add(alvo)


def test_tudo_que_o_index_carrega_esta_no_pre_cache():
    """Um .js/.css novo fora do pré-cache funcionaria online e quebraria offline."""
    leitor = _Referencias()
    leitor.feed((FRONTEND / "index.html").read_text(encoding="utf-8"))
    faltando = sorted(leitor.locais - set(PRE_CACHE))
    assert not faltando, f"carregados pelo index.html mas fora do PRE_CACHE do sw.js: {faltando}"


def test_index_nao_usa_cdn():
    """Bibliotecas locais em vendor/ (ADR-026-v2): nada de http(s) no index.html."""
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert not re.findall(r'(?:src|href)="https?://', html)


def test_woff2_do_css_do_tabler_esta_no_pre_cache():
    """O CSS local aponta para um único woff2, que precisa estar guardado (offline)."""
    css = (FRONTEND / "vendor/tabler-icons-3.51.0/tabler-icons.min.css").read_text(encoding="utf-8")
    urls = re.findall(r'url\("([^"]+)"\)', css)
    assert urls == ["./fonts/tabler-icons.woff2"]
    assert "vendor/tabler-icons-3.51.0/fonts/tabler-icons.woff2" in PRE_CACHE


# Manifest e ícones ----------------------------------------------------------------------
def test_manifest_tem_os_campos_decididos():
    assert MANIFEST["name"] == MANIFEST["short_name"] == "Finanças"
    assert MANIFEST["lang"] == "pt-BR" and MANIFEST["display"] == "standalone"
    assert MANIFEST["start_url"] == "./" and MANIFEST["scope"] == "./"
    propositos = {icone["purpose"] for icone in MANIFEST["icons"]}
    assert propositos == {"any", "maskable"}


@pytest.mark.parametrize("icone", MANIFEST["icons"], ids=lambda i: i["src"])
def test_icone_do_manifest_existe_com_o_tamanho_declarado(icone):
    caminho = FRONTEND / icone["src"]
    assert caminho.is_file() and icone["src"] in PRE_CACHE
    largura, altura = (int(n) for n in icone["sizes"].split("x"))
    with Image.open(caminho) as imagem:
        assert imagem.size == (largura, altura) and imagem.format == "PNG"


def test_apple_touch_icon_e_favicon():
    with Image.open(FRONTEND / "icons/apple-touch-icon-180.png") as imagem:
        assert imagem.size == (180, 180)
    with Image.open(FRONTEND / "favicon.ico") as icone:
        assert sorted(icone.info["sizes"]) == [(16, 16), (32, 32), (48, 48)]


def _valor_tema(variavel: str) -> str:
    """Resolve uma variável da camada tema até a cor primitiva do variables.css."""
    css = (FRONTEND / "css/variables.css").read_text(encoding="utf-8")
    css = css[:css.index('html[data-tema="escuro"]')]  # só o :root (modo claro, ADR-038)
    valores = dict(re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", css))
    valor = valores[variavel].strip()
    while valor.startswith("var("):
        valor = valores[valor[4:-1]].strip()
    return valor.upper()


def test_cores_do_manifest_correspondem_ao_tema():
    """Manifest = valores do modo CLARO (o manifest não tem versão escura, ADR-038):
    theme_color = --cor-primaria e background_color = --cor-fundo; as tags theme-color
    do HTML (uma por modo do sistema) levam a cor da barra, preta nos três modos."""
    assert MANIFEST["theme_color"].upper() == _valor_tema("--cor-primaria") == "#000000"
    assert MANIFEST["background_color"].upper() == _valor_tema("--cor-fundo") == "#FFFFFF"
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert '<meta name="theme-color" content="#000000" media="(prefers-color-scheme: light)" data-modo="claro">' in html
    assert '<meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)" data-modo="escuro">' in html
    tema = (FRONTEND / "js" / "tema.js").read_text(encoding="utf-8")
    assert "var COR_DA_BARRA = { claro: '#000000', escuro: '#000000', preto: '#000000' };" in tema


def test_tema_js_vem_antes_do_css_e_sem_defer():
    """Sem piscar (ADR-038): o script que põe data-tema roda no <head>, síncrono, antes do CSS."""
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert '<script src="js/tema.js"></script>' in html
    assert html.index('src="js/tema.js"') < html.index('href="css/variables.css"')


# Carimbo de versão ---------------------------------------------------------------------
def test_carimbo_em_dia():
    """Mudou arquivo do pré-cache -> aumentar VERSAO_CACHE e rodar scripts/carimbar_casca.py."""
    registro = json.loads(carimbo.REGISTRO.read_text(encoding="utf-8"))
    problema = carimbo.verificar(registro, carimbo.estado_atual())
    assert problema is None, problema


def test_versao_no_formato_do_carimbo():
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}-\d+", carimbo.ler_versao(TEXTO_SW))


# O próprio comparador: falha quando deveria --------------------------------------------
SW_MINIMO = """const VERSAO_CACHE = '{versao}';
const PRE_CACHE = [
  './',
  'app.js',
  'icone.png',
];
"""


@pytest.fixture
def casca(tmp_path):
    """Uma casca mínima em disco: index.html, app.js, icone.png e o sw.js."""
    (tmp_path / "index.html").write_bytes(b"<html>casca</html>\n")
    (tmp_path / "app.js").write_bytes(b"console.log('v1');\n")
    (tmp_path / "icone.png").write_bytes(b"\x89PNG\r\n\x1a\n-binario-")

    def sw(versao):
        (tmp_path / "sw.js").write_text(SW_MINIMO.format(versao=versao), encoding="utf-8")

    sw("2026.11.25-1")
    return tmp_path, sw


def test_comparador_passa_sem_mudancas(casca):
    pasta, _ = casca
    registro = carimbo.estado_atual(pasta)
    assert carimbo.verificar(registro, carimbo.estado_atual(pasta)) is None


def test_comparador_falha_se_arquivo_mudou_e_versao_nao(casca):
    pasta, _ = casca
    registro = carimbo.estado_atual(pasta)
    (pasta / "app.js").write_bytes(b"console.log('v2');\n")
    problema = carimbo.verificar(registro, carimbo.estado_atual(pasta))
    assert problema and "Aumente VERSAO_CACHE" in problema


def test_comparador_falha_se_binario_mudou_e_versao_nao(casca):
    pasta, _ = casca
    registro = carimbo.estado_atual(pasta)
    (pasta / "icone.png").write_bytes(b"\x89PNG\r\n\x1a\n-outro-")
    assert carimbo.verificar(registro, carimbo.estado_atual(pasta))


def test_comparador_falha_se_versao_mudou_sem_carimbar(casca):
    pasta, sw = casca
    registro = carimbo.estado_atual(pasta)
    (pasta / "app.js").write_bytes(b"console.log('v2');\n")
    sw("2026.11.25-2")
    problema = carimbo.verificar(registro, carimbo.estado_atual(pasta))
    assert problema and "carimbar_casca.py" in problema


def test_comparador_passa_depois_de_aumentar_e_carimbar(casca, tmp_path_factory):
    pasta, sw = casca
    registro_arquivo = tmp_path_factory.mktemp("registro") / "casca_versao.json"
    carimbo.carimbar(pasta, registro_arquivo)
    (pasta / "app.js").write_bytes(b"console.log('v2');\n")
    sw("2026.11.25-2")
    carimbo.carimbar(pasta, registro_arquivo)
    registro = json.loads(registro_arquivo.read_text(encoding="utf-8"))
    assert registro["versao"] == "2026.11.25-2"
    assert carimbo.verificar(registro, carimbo.estado_atual(pasta)) is None


def test_carimbar_recusa_hash_novo_com_versao_antiga(casca, tmp_path_factory):
    """Rodar o script sem aumentar a versão não pode 'apagar' a proteção."""
    pasta, _ = casca
    registro_arquivo = tmp_path_factory.mktemp("registro") / "casca_versao.json"
    carimbo.carimbar(pasta, registro_arquivo)
    (pasta / "app.js").write_bytes(b"console.log('v2');\n")
    with pytest.raises(ValueError, match="Aumente a versão"):
        carimbo.carimbar(pasta, registro_arquivo)


def test_carimbar_recusa_versao_fora_do_formato(casca, tmp_path_factory):
    pasta, sw = casca
    sw("versao-2")
    with pytest.raises(ValueError, match="AAAA.MM.DD-N"):
        carimbo.carimbar(pasta, tmp_path_factory.mktemp("registro") / "casca_versao.json")


def test_crlf_nao_muda_o_hash_de_texto(casca):
    """Checkout no Windows (CRLF) e no CI (LF) dão o mesmo hash."""
    pasta, _ = casca
    antes = carimbo.estado_atual(pasta)["hash"]
    (pasta / "app.js").write_bytes(b"console.log('v1');\r\n")
    (pasta / "index.html").write_bytes(b"<html>casca</html>\r\n")
    assert carimbo.estado_atual(pasta)["hash"] == antes


def test_crlf_em_binario_conta(casca):
    """Binário não é normalizado: um byte diferente é uma mudança."""
    pasta, _ = casca
    antes = carimbo.estado_atual(pasta)["hash"]
    (pasta / "icone.png").write_bytes(b"\x89PNG\n\x1a\n-binario-")
    assert carimbo.estado_atual(pasta)["hash"] != antes
