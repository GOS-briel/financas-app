# Modo escuro (12.10b, ADR-038): seletor e chave de Configurações, Automático seguindo o
# sistema, sem piscar o tema errado, localStorage que falha e uma passada pelas telas
# principais em escuro e em preto total conferindo as cores COMPUTADAS.
# É o ÚNICO arquivo de tela que troca de modo; os outros rodam sempre no claro (conftest).
import pytest

from apoio import SEM_SERVICE_WORKER, abrir_app, chega_a, confere, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]

DASH = "[x-data='dashboard']"
CONF = "[x-data='configuracoes']"
ENGRENAGEM = ".barra-inferior [title='Configurações']"
CHAVE_MODO = "financas.aparencia"
CHAVE_PRETO = "financas.escuroPretoTotal"

BRANCO, FUNDO_ESCURO, CARTAO_ESCURO, PRETO = "rgb(255, 255, 255)", "rgb(18, 18, 18)", "rgb(26, 26, 26)", "rgb(0, 0, 0)"
TEXTO_ESCURO = "rgb(237, 237, 237)"
LARANJA_ESCURO, VERMELHO_ESCURO = "rgb(253, 186, 116)", "rgb(252, 165, 165)"


def _tema(page):
    return page.evaluate("() => [document.documentElement.dataset.tema, document.documentElement.dataset.preto || null]")


def _css(page, seletor, propriedade):
    return page.locator(seletor).first.evaluate(f"e => getComputedStyle(e).{propriedade}")


def _abrir(page, frontend, sistema="light"):
    page.emulate_media(color_scheme=sistema)
    return abrir_app(page, frontend)


def _configuracoes(page):
    page.locator(ENGRENAGEM).click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'configuracoes'")


def _escolher(page, rotulo):
    page.locator(f"{CONF} .segmentado__opcao", has_text=rotulo).click()


def _chave(page):
    return page.locator(f"{CONF} .config__chave input")


def _espera_tema(page, tema, preto=None):
    # chega_a recebe uma EXPRESSÃO (não uma função: !!(função) seria sempre verdadeiro)
    return chega_a(page, f"document.documentElement.dataset.tema === '{tema}'"
                         f" && (document.documentElement.dataset.preto || null) === {'null' if preto is None else repr(preto)}")


# ---------- Automático ----------
def test_padrao_automatico_claro(page, frontend, demo):
    _abrir(page, frontend, "light")
    confere(_tema(page) == ["claro", None], "sistema claro -> claro", _tema(page))
    confere(_css(page, "body", "backgroundColor") == BRANCO, "fundo branco no claro")
    _configuracoes(page)
    confere(page.locator(f"{CONF} .segmentado__opcao input:checked").evaluate("e => e.value") == "auto",
            "o seletor abre em Automático")
    confere(not _chave(page).is_checked(), "preto total desligado por padrão")


def test_automatico_segue_o_sistema_ao_abrir_e_com_o_app_aberto(page, frontend, demo):
    _abrir(page, frontend, "dark")
    confere(_tema(page) == ["escuro", None], "sistema escuro -> escuro", _tema(page))
    confere(_css(page, "body", "backgroundColor") == FUNDO_ESCURO and _css(page, "body", "color") == TEXTO_ESCURO,
            "cores do escuro cinza")
    page.emulate_media(color_scheme="light")
    confere(_espera_tema(page, "claro"), "troca do sistema para claro com o app aberto", _tema(page))
    confere(_css(page, "body", "backgroundColor") == BRANCO, "fundo volta ao branco", [_css(page, "body", "backgroundColor"), _tema(page)])
    page.emulate_media(color_scheme="dark")
    confere(_espera_tema(page, "escuro"), "troca do sistema para escuro com o app aberto", _tema(page))


def test_theme_color_acompanha_o_modo(page, frontend, demo):
    _abrir(page, frontend, "light")
    metas = page.evaluate("() => [...document.querySelectorAll('meta[name=theme-color]')]"
                          ".map(m => [m.getAttribute('media'), m.content])")
    confere(metas == [["(prefers-color-scheme: light)", "#000000"], ["(prefers-color-scheme: dark)", "#000000"]],
            "Automático: uma tag por modo do sistema", metas)
    _configuracoes(page)
    _escolher(page, "Escuro")
    metas = page.evaluate("() => [...document.querySelectorAll('meta[name=theme-color]')]"
                          ".map(m => [m.getAttribute('media'), m.content])")
    confere(metas == [[None, "#000000"], [None, "#000000"]], "escolha manual: as duas tags valem sempre", metas)
    _escolher(page, "Automático")
    metas = page.evaluate("() => [...document.querySelectorAll('meta[name=theme-color]')].map(m => m.getAttribute('media'))")
    confere(metas == ["(prefers-color-scheme: light)", "(prefers-color-scheme: dark)"], "Automático restaura o media", metas)


# ---------- Seletor e chave ----------
def test_seletor_vale_na_hora_e_sobrevive_ao_recarregar(page, frontend, demo):
    _abrir(page, frontend, "light")
    _configuracoes(page)
    _escolher(page, "Escuro")
    confere(_espera_tema(page, "escuro"), "Escuro vale na hora, sem recarregar", _tema(page))
    confere(page.evaluate(f"localStorage.getItem('{CHAVE_MODO}')") == "escuro", "guardado no aparelho")
    page.reload()
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    confere(_tema(page) == ["escuro", None], "continua escuro depois de recarregar (sistema claro)", _tema(page))
    _configuracoes(page)
    confere(page.locator(f"{CONF} .segmentado__opcao input:checked").evaluate("e => e.value") == "escuro",
            "o seletor mostra Escuro depois de recarregar")
    _escolher(page, "Claro")
    confere(_espera_tema(page, "claro"), "Claro vale na hora", _tema(page))


def test_claro_manual_ignora_o_sistema_escuro(page, frontend, demo):
    _abrir(page, frontend, "dark")
    _configuracoes(page)
    _escolher(page, "Claro")
    confere(_espera_tema(page, "claro"), "Claro com o sistema escuro", _tema(page))
    page.emulate_media(color_scheme="light")
    page.emulate_media(color_scheme="dark")
    confere(_tema(page) == ["claro", None], "escolha manual não segue o sistema", _tema(page))
    _escolher(page, "Automático")
    confere(_espera_tema(page, "escuro"), "voltar ao Automático segue o sistema de novo", _tema(page))


def test_chave_preto_total_vale_na_hora_e_no_automatico(page, frontend, demo):
    _abrir(page, frontend, "dark")
    _configuracoes(page)
    _chave(page).check()
    confere(_espera_tema(page, "escuro", "true"), "preto total vale na hora (Automático escuro)", _tema(page))
    confere(_css(page, "body", "backgroundColor") == PRETO, "fundo preto")
    confere(page.evaluate(f"localStorage.getItem('{CHAVE_PRETO}')") == "1", "guardado no aparelho")
    page.reload()
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    confere(_tema(page) == ["escuro", "true"], "preto total sobrevive ao recarregar", _tema(page))
    page.emulate_media(color_scheme="light")
    confere(_espera_tema(page, "claro"), "sistema claro: o preto total não aparece", _tema(page))
    page.emulate_media(color_scheme="dark")
    confere(_espera_tema(page, "escuro", "true"), "sistema escuro de novo: volta ao preto total", _tema(page))
    _configuracoes(page)
    confere(_chave(page).is_checked(), "a chave aparece ligada")
    _chave(page).uncheck()
    confere(_espera_tema(page, "escuro"), "desligar a chave volta ao escuro cinza", _tema(page))
    confere(_css(page, "body", "backgroundColor") == FUNDO_ESCURO, "fundo cinza escuro")


# ---------- Sem piscar ----------
def test_tema_ja_esta_no_html_antes_do_css_ser_aplicado(page, frontend, demo):
    """O tema.js é síncrono no <head>: quando o navegador encontra o <link> do CSS, o
    atributo já existe. Também vale para a escolha manual guardada."""
    page.add_init_script(f"""
      localStorage.setItem('{CHAVE_MODO}', 'escuro'); localStorage.setItem('{CHAVE_PRETO}', '1');
      window.__temaNoCss = [];
      new MutationObserver((lista) => {{
        for (const m of lista) for (const n of m.addedNodes)
          if (n.tagName === 'LINK' && n.rel === 'stylesheet' && window.__temaNoCss.length < 3)
            window.__temaNoCss.push([document.documentElement.dataset.tema, document.documentElement.dataset.preto]);
      }}).observe(document, {{ childList: true, subtree: true }});
    """)
    _abrir(page, frontend, "light")
    vistos = page.evaluate("window.__temaNoCss")
    confere(len(vistos) >= 1 and all(v == ["escuro", "true"] for v in vistos), "tema aplicado antes do 1º CSS", vistos)


def test_automatico_escuro_ja_no_primeiro_desenho(page, frontend, demo):
    page.add_init_script("""
      window.__temaNoCss = [];
      new MutationObserver((lista) => {
        for (const m of lista) for (const n of m.addedNodes)
          if (n.tagName === 'LINK' && n.rel === 'stylesheet' && window.__temaNoCss.length < 3)
            window.__temaNoCss.push(document.documentElement.dataset.tema);
      }).observe(document, { childList: true, subtree: true });
    """)
    _abrir(page, frontend, "dark")
    vistos = page.evaluate("window.__temaNoCss")
    confere(len(vistos) >= 1 and all(v == "escuro" for v in vistos), "Automático escuro desde o 1º CSS", vistos)


# ---------- localStorage com falha ----------
def test_localstorage_que_falha_volta_ao_automatico_sem_quebrar(page, frontend, demo):
    page.add_init_script("""
      const erro = () => { throw new DOMException('bloqueado', 'SecurityError'); };
      Storage.prototype.getItem = erro; Storage.prototype.setItem = erro;
    """)
    _abrir(page, frontend, "dark")
    confere(_tema(page) == ["escuro", None], "falha na leitura -> Automático (sistema escuro)", _tema(page))
    _configuracoes(page)
    _escolher(page, "Claro")
    confere(_espera_tema(page, "claro"), "a escolha vale na sessão mesmo sem conseguir guardar", _tema(page))


# ---------- Passada pelas telas ----------
def _dashboard_mes_anterior(page):
    page.locator(".barra-inferior [aria-label='Dashboard']").click()
    page.locator(f"{DASH} [aria-label='Mês anterior']").click()
    page.wait_for_function(
        "() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
        " return d.dados !== null && !d.carregando; }")


@pytest.mark.parametrize("modo", ["escuro", "preto"])
def test_passada_pelas_telas_cores_computadas(page, frontend, demo, modo):
    preto = modo == "preto"
    fundo = PRETO if preto else FUNDO_ESCURO
    cartao = PRETO if preto else CARTAO_ESCURO
    borda = "rgb(51, 51, 51)" if preto else "rgb(44, 44, 44)"
    _abrir(page, frontend, "dark")
    _configuracoes(page)
    if preto:
        _chave(page).check()
    confere(_espera_tema(page, "escuro", "true" if preto else None), f"modo {modo} ativo", _tema(page))

    # Configurações: cartão, barra inferior e segmentado
    confere(_css(page, "body", "backgroundColor") == fundo, "fundo da página")
    confere(_css(page, f"{CONF} .config__aparencia", "backgroundColor") == cartao, "cartão")
    confere(_css(page, f"{CONF} .config__aparencia", "borderTopColor") == borda, "borda do cartão")
    confere(_css(page, ".barra-inferior", "backgroundColor") == PRETO, "barra inferior preta")
    confere(_css(page, ".barra-inferior", "borderTopColor") == borda, "borda superior da barra")
    confere(_css(page, f"{CONF} .segmentado__opcao:has(input:checked)", "backgroundColor") == TEXTO_ESCURO,
            "opção marcada: fundo claro com texto escuro")
    confere(_css(page, f"{CONF} .segmentado__opcao:has(input:checked)", "color") == fundo, "texto escuro na opção marcada")

    # Dashboard (mês anterior tem alerta e estouro)
    _dashboard_mes_anterior(page)
    confere(_css(page, "body", "color") == TEXTO_ESCURO, "texto claro")
    alerta = page.locator(f"{DASH} .categoria", has=page.locator(".categoria__nome", has_text="Compras")).locator(".barra__preenchimento")
    estouro = page.locator(f"{DASH} .categoria", has=page.locator(".categoria__nome", has_text="Esporte")).locator(".barra__preenchimento")
    confere(alerta.evaluate("e => getComputedStyle(e).backgroundColor") == LARANJA_ESCURO, "barra de alerta laranja clara")
    confere(estouro.evaluate("e => getComputedStyle(e).backgroundColor") == VERMELHO_ESCURO, "barra de estouro vermelha clara")
    educacao = page.locator(f"{DASH} .categoria", has=page.locator(".categoria__nome", has_text="Educação")).locator(".categoria__valor")
    confere(educacao.evaluate("e => getComputedStyle(e).color") == LARANJA_ESCURO, "teto zero com gasto: laranja claro")

    # Registrar
    page.locator(".barra-inferior [aria-label='Registrar lançamento']").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    confere(_css(page, "[x-data='registrar'] .macro", "borderTopColor") == "rgb(115, 115, 115)",
            "categoria (controle): borda de campo (3:1)")
    confere(_css(page, "[x-data='registrar'] .campo-valor", "color") == TEXTO_ESCURO, "valor em texto claro")

    # Histórico
    page.locator(".barra-inferior [aria-label='Histórico']").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'historico'")
    confere(_css(page, "[x-data='historico']", "color") == TEXTO_ESCURO, "Histórico em texto claro")

    # Tetos: linha herdada com fundo e tracejado do escuro
    _configuracoes(page)
    page.locator(f"{CONF} .config__item", has_text="Tetos por categoria").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'tetos'")
    herdado = "[x-data='tetos'] li.teto--herdado"
    page.wait_for_selector(herdado)
    confere(_css(page, herdado, "backgroundColor") == ("rgb(26, 26, 26)" if preto else "rgb(38, 38, 38)"), "herdado: fundo cinza")
    confere(_css(page, herdado, "borderTopStyle") == "dashed", "herdado: tracejado")
    confere(_css(page, herdado, "borderTopColor") == "rgb(163, 163, 163)", "herdado: borda clara")
    confere(visivel(page.locator(f"{herdado} .etiqueta").first), "herdado: etiqueta")
