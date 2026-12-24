# Testes de tela (ADR-036): Playwright + pytest-playwright, com o backend DEMO de verdade.
#
# - Rodam só com `python -m pytest -m telas` (o `python -m pytest` comum roda o backend).
# - Navegador: no PC, o Edge instalado (channel "msedge"), sem baixar nada; no CI,
#   `--browser chromium --browser webkit`. WebKit local é opcional (`--browser webkit`,
#   depois de `python -m playwright install webkit`).
# - Servidores: uma CÓPIA do frontend servida pelo scripts/servidor_frontend.py na
#   porta 8000 (ou 5500) — as únicas liberadas no CORS (ADR-025) — e, a cada teste, um
#   demo NOVO (scripts/demo_dashboard.py) com banco temporário numa porta livre.
# - Relógio fixo em HOJE: o demo recebe --hoje, e o navegador, clock.set_fixed_time
#   e o fuso de Brasília (o CI roda em UTC).
# - Nunca usa o banco real: o demo recusa o financas.db e cada teste tem o seu banco.
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from apoio import FUSO, HOJE, HOST_DA_PAGINA, abrir_app

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / "scripts"
PORTAS_FRONTEND = (8000, 5500)  # as do CORS (ADR-025): a porta do frontend não pode ser qualquer uma
ENDERECO_API_NO_APP = "http://127.0.0.1:5000"


# ---------- Navegador ----------
def pytest_configure(config):
    """No PC, sem --browser/--browser-channel, usa o Edge instalado (não baixa navegador)."""
    navegadores = config.getoption("browser", default=None) or []
    if (not os.environ.get("CI") and not config.getoption("browser_channel", default=None)
            and navegadores in ([], ["chromium"])):
        config.option.browser_channel = "msedge"


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {
        **browser_context_args,
        "locale": "pt-BR",
        # 12.10b (ADR-038): os testes de tela existentes rodam SEMPRE no modo claro, sem
        # depender do modo do navegador ou do Windows (cada teste tem contexto e
        # localStorage novos). Só o test_tema.py troca de modo.
        "color_scheme": "light",
        "timezone_id": FUSO,
        "viewport": {"width": 520, "height": 900},
        "service_workers": "allow",
    }


def pytest_runtest_logreport(report):
    """No GitHub Actions, cada falha vira uma anotação ::error (nome do teste + linha do erro).

    O log do CI só abre com login; as anotações são públicas pela API (o gh não está nas
    máquinas, CLAUDE.md). Fora do CI, nada muda.
    """
    if not os.environ.get("GITHUB_ACTIONS") or not report.failed:
        return
    texto = report.longreprtext or ""
    linhas = [linha for linha in texto.splitlines() if linha.startswith("E ")]
    mensagem = (" | ".join(linhas[:3]) or (texto.splitlines() or ["?"])[-1])[:900]

    def escapar(valor: str, propriedade: bool = False) -> str:
        valor = valor.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        return valor.replace(":", "%3A").replace(",", "%2C") if propriedade else valor

    arquivo, linha = report.location[0].replace("\\", "/"), (report.location[1] or 0) + 1
    # \n antes: o -q imprime os pontos de progresso sem quebrar a linha, e o GitHub só
    # reconhece o comando no começo dela
    sys.__stdout__.write(f"\n::error file={escapar(arquivo, True)},line={linha},"
                         f"title={escapar(report.nodeid[:200], True)}::{escapar(report.when + ': ' + mensagem)}\n")
    sys.__stdout__.flush()


# ---------- Portas e processos ----------
def _porta_ocupada(porta: int) -> bool:
    # Windows + Flask: um servidor sobe numa porta ocupada sem erro; por isso a
    # checagem é por CONEXÃO, igual à dos scripts (CLAUDE.md, armadilhas)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.settimeout(0.3)
        return sonda.connect_ex(("127.0.0.1", porta)) == 0


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar_http(url: str, processo: subprocess.Popen, log: Path, segundos: float = 20) -> None:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if processo.poll() is not None:
            raise RuntimeError(f"processo terminou ao subir ({url}):\n{log.read_text(encoding='utf-8', errors='replace')}")
        try:
            with urllib.request.urlopen(url, timeout=1) as resposta:
                if resposta.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"não respondeu a tempo: {url}")


def _subir(argumentos: list[str], url_pronto: str, log: Path) -> subprocess.Popen:
    ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    with log.open("w", encoding="utf-8") as saida:
        processo = subprocess.Popen([sys.executable, *argumentos], cwd=RAIZ, stdout=saida,
                                    stderr=subprocess.STDOUT, env=ambiente)
    try:
        _esperar_http(url_pronto, processo, log)
    except Exception:
        processo.kill()
        raise
    return processo


def _derrubar(processo: subprocess.Popen) -> None:
    processo.terminate()
    try:
        processo.wait(timeout=10)
    except subprocess.TimeoutExpired:
        processo.kill()


# ---------- Frontend (sessão) ----------
@dataclass
class Frontend:
    url: str
    pasta: Path          # cópia servida (sw.js alterável sem tocar no repositório)
    url_api: str


@pytest.fixture(scope="session")
def frontend(tmp_path_factory):
    porta = next((p for p in PORTAS_FRONTEND if not _porta_ocupada(p)), None)
    if porta is None:
        pytest.exit("As portas 8000 e 5500 estão ocupadas: os testes de tela precisam de uma delas "
                    "para o frontend (são as únicas no CORS, ADR-025). Pare o servidor que está nelas.",
                    returncode=1)
    porta_api = _porta_livre()
    url_api = f"http://127.0.0.1:{porta_api}"

    pasta = tmp_path_factory.mktemp("frontend") / "frontend"
    shutil.copytree(RAIZ / "frontend", pasta)
    # Endereço da API trocado SÓ na cópia (o app e o carimbo não mudam).
    # Desde a 12.8b o api.js escolhe a base pelo endereço da página: em localhost/127.0.0.1,
    # ENDERECO_API_NO_APP; em qualquer outro, "/api" na mesma origem (ADR-034). Os testes
    # trocam o primeiro e por isso SEMPRE abrem a página em 127.0.0.1 (conferido no
    # abrir_app): em outro endereço o app iria para "/api", que o servidor da cópia não tem.
    # O ramo "/api" é coberto por tests/unit/test_api_base.py.
    api_js = pasta / "js" / "api.js"
    texto = api_js.read_text(encoding="utf-8")
    assert texto.count(f"'{ENDERECO_API_NO_APP}'") == 1, "api.js mudou: ajuste a troca do endereço da API nos testes"
    api_js.write_text(texto.replace(f"'{ENDERECO_API_NO_APP}'", f"'{url_api}'"), encoding="utf-8", newline="")

    log = tmp_path_factory.mktemp("logs") / "frontend.log"
    processo = _subir([str(SCRIPTS / "servidor_frontend.py"), "--porta", str(porta), "--pasta", str(pasta)],
                      f"http://127.0.0.1:{porta}/index.html", log)
    url = f"http://{HOST_DA_PAGINA}:{porta}/"
    assert urlsplit(url).hostname == HOST_DA_PAGINA
    yield Frontend(url=url, pasta=pasta, url_api=url_api)
    _derrubar(processo)


# ---------- Demo (um por teste: banco novo, ordem não importa) ----------
@dataclass
class Demo:
    url: str
    banco: Path
    pasta_backup: Path   # backup isolado do demo: cofre falso, logs/, local e "Meu Drive" (ADR-036)


@pytest.fixture
def subir_demo(frontend, tmp_path):
    """Fábrica: sobe o demo (um por teste) com opções extras, ex. ["--backup-sem-drive"].

    O backup do demo é SEMPRE isolado pelo próprio demo_dashboard.py (o monkeypatch do
    tests/conftest.py não chega a outro processo): --pasta-backup dentro do tmp_path.
    `preparar(pasta_backup)` roda antes de subir (ex.: gravar um backup-status.json).
    """
    processos = []

    def subir(*opcoes: str, preparar=None) -> Demo:
        assert not processos, "um demo por teste (a porta da API é uma só)"
        porta = int(frontend.url_api.rsplit(":", 1)[1])
        banco = tmp_path / "demo.db"
        pasta_backup = tmp_path / "backup"
        pasta_backup.mkdir()
        if preparar:
            preparar(pasta_backup)
        processos.append(_subir([str(SCRIPTS / "demo_dashboard.py"), "--porta", str(porta),
                                 "--hoje", HOJE.isoformat(), "--banco", str(banco),
                                 "--pasta-backup", str(pasta_backup), *opcoes],
                                f"{frontend.url_api}/categorias/macro", tmp_path / "demo.log"))
        return Demo(url=frontend.url_api, banco=banco, pasta_backup=pasta_backup)

    yield subir
    for processo in processos:
        _derrubar(processo)


@pytest.fixture
def demo(subir_demo):
    return subir_demo()


# ---------- Versão nova do Service Worker ----------
@pytest.fixture
def trocar_versao_sw(frontend):
    """Troca o VERSAO_CACHE do sw.js DA CÓPIA servida (simula um deploy) e restaura no fim."""
    sw = frontend.pasta / "sw.js"
    original = sw.read_text(encoding="utf-8")

    def trocar(nova: str) -> None:
        sw.write_text(re.sub(r"const VERSAO_CACHE = '[^']+';", f"const VERSAO_CACHE = '{nova}';", original),
                      encoding="utf-8", newline="")

    yield trocar
    sw.write_text(original, encoding="utf-8", newline="")


# ---------- O app aberto ----------
@pytest.fixture
def app(page, frontend, demo):
    """Página com o app carregado: relógio fixo, demo novo, categorias prontas."""
    return abrir_app(page, frontend)
