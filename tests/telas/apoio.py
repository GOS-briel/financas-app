# Ajudantes dos testes de tela (ADR-036). Importados como `from apoio import ...`
# (tests/telas está no pythonpath do pyproject.toml).
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

RAIZ_DO_REPOSITORIO = Path(__file__).resolve().parents[2]

# Versão atual da casca, lida do sw.js do repositório (o carimbo é a fonte, ADR-033)
VERSAO_ATUAL = re.search(r"const VERSAO_CACHE = '([^']+)';",
                         (RAIZ_DO_REPOSITORIO / "frontend" / "sw.js").read_text(encoding="utf-8")).group(1)

# Relógio fixo: "hoje" dos testes (o demo semeia os meses relativos a esta data)
HOJE = date(2026, 11, 19)
AGORA = datetime(2026, 11, 19, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
FUSO = "America/Sao_Paulo"

# A página dos testes é SEMPRE aberta aqui: é o endereço em que o api.js usa a API direta
# (trocada na cópia pelo conftest) e não "/api" (12.8b, ADR-034)
HOST_DA_PAGINA = "127.0.0.1"

# Telas que não testam o Service Worker rodam com ele BLOQUEADO. No WebKit, todo pedido da
# página entra no evento fetch do SW (mesmo os da API, que o sw.js deixa seguir sem
# respondWith), e o page.route do Playwright não enxerga pedidos que passam por um SW: os
# testes que simulam erro/atraso da API esperavam para sempre. O SW é testado em
# test_pwa.py e test_configuracoes.py, com ele ligado.
SEM_SERVICE_WORKER = pytest.mark.browser_context_args(service_workers="block")

NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
             "Setembro", "Outubro", "Novembro", "Dezembro"]


def confere(condicao, descricao: str, detalhe=None) -> None:
    """Uma verificação (é o que a tabela de verificações por tela conta)."""
    assert condicao, descricao + (f" -> {detalhe!r}" if detalhe is not None else "")


def store(page, expressao: str):
    """Avalia uma expressão com `s` = Alpine.store('app')."""
    return page.evaluate(f"() => {{ const s = Alpine.store('app'); return ({expressao}); }}")


def dados(page, componente: str, expressao: str):
    """Avalia uma expressão com `d` = dados do componente Alpine (x-data=componente)."""
    return page.evaluate(
        "() => { const d = Alpine.$data(document.querySelector('[x-data=\"" + componente + "\"]')); "
        f"return ({expressao}); }}")


def visivel(locator, timeout: float = 5000) -> bool:
    """Espera o elemento aparecer. O x-show do Alpine só aplica no quadro seguinte
    (ADR-028 G): ler is_visible() logo depois de uma ação dá falso negativo."""
    try:
        locator.first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 — timeout do Playwright
        return False


def oculto(locator, timeout: float = 5000) -> bool:
    """Espera o elemento sumir (ou não existir), pelo mesmo motivo do visivel()."""
    try:
        locator.first.wait_for(state="hidden", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001
        return False


def texto(locator) -> str:
    """innerText sem espaço inquebrável e com espaços normalizados."""
    return re.sub(r"\s+", " ", locator.inner_text().replace(" ", " ")).strip()


def limpo(valor: str) -> str:
    return re.sub(r"\s+", " ", (valor or "").replace(" ", " ")).strip()


def abrir_app(page, frontend):
    """Abre o app com o relógio fixo e espera as categorias (que só chegam se a API do
    demo foi achada). Exige a página em HOST_DA_PAGINA (ver o conftest)."""
    page.context.clock.set_fixed_time(AGORA)
    page.goto(frontend.url)
    host = page.evaluate("location.hostname")
    assert host == HOST_DA_PAGINA, f"página aberta em {host}: o api.js usaria '/api' (12.8b)"
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    return page


def chega_a(page, condicao_js: str, timeout: float = 5000) -> bool:
    """Espera a condição JS ficar verdadeira (True) ou o tempo acabar (False), para usar
    dentro do confere(). Trocar de tela e preencher/limpar o formulário não acontecem no
    mesmo quadro: conferir logo depois da troca dava corrida (falhava às vezes no
    Chromium do CI e sempre no WebKit)."""
    try:
        page.wait_for_function(f"() => !!({condicao_js})", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 — timeout do Playwright
        return False


def esperar(page, funcao_js: str, timeout: float = 10000) -> None:
    page.wait_for_function(funcao_js, timeout=timeout)


def mes_relativo(deslocamento: int) -> tuple[int, int]:
    indice = HOJE.year * 12 + (HOJE.month - 1) + deslocamento
    return indice % 12 + 1, indice // 12


def nome_mes(deslocamento: int) -> str:
    mes, ano = mes_relativo(deslocamento)
    return f"{NOMES_MES[mes - 1]} {ano}"


def iso_dias_atras(dias: int) -> str:
    return (HOJE - timedelta(days=dias)).isoformat()


def so_chromium(browser_name: str, motivo: str) -> None:
    if browser_name != "chromium":
        pytest.skip(f"só no Chromium: {motivo}")
