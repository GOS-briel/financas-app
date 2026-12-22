# Dashboard (ADR-027): verificações NOVAS na 13.1 — a 12.3 foi validada só por capturas.
# Números do demo com o relógio fixo em 19/11/2026: outubro tem os tetos e os gastos;
# novembro está vazio e herda os tetos.
import pytest

from apoio import SEM_SERVICE_WORKER, confere, dados, nome_mes, oculto, store, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]  # ver apoio.SEM_SERVICE_WORKER

DASH = "[x-data='dashboard']"
COR_ALERTA_TEXTO = "rgb(168, 66, 10)"   # --laranja-dark #A8420A (ADR-037)
COR_ESTOURADO = "rgb(180, 35, 24)"     # --vermelho-dark #B42318


def _carregado(page):
    page.wait_for_function(
        "() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
        " return d.dados !== null && !d.carregando; }")


def _categoria(page, nome):
    return page.locator(f"{DASH} .categoria").filter(has=page.locator(".categoria__nome", has_text=nome))


def test_mes_atual_vazio_herda_os_tetos(app):
    _carregado(app)
    confere(texto(app.locator(f"{DASH} h1")) == nome_mes(0), "abre no mês atual por extenso")
    confere(oculto(app.locator(f"{DASH} .faixa-mes")), "mês atual: sem a faixa de mês encerrado")
    hero = texto(app.locator(f"{DASH} .hero__corpo"))
    confere("R$ 0,00 de R$ 1.350,00" in hero, "hero: R$ 0 de tetos herdados", hero)
    confere("0% do orçamento · faltam 11 dias" in hero, "hero: percentual e prazo", hero)
    confere(texto(app.locator(f"{DASH} .dash-vazio")) == f"Nenhum gasto em {nome_mes(0)} ainda. Toque no + para registrar.",
            "mês vazio: convite a registrar")
    confere(oculto(app.locator(f"{DASH} .dash-recolhidas")), "mês vazio: sem a linha de recolhidas")


def test_mes_passado_hero_e_tetos_parciais(app):
    _carregado(app)
    app.locator(f"{DASH} [aria-label='Mês anterior']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).dados?.mes === Alpine.store('app').mes"
                          " && !Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).carregando")
    confere(visivel(app.locator(f"{DASH} .faixa-mes"))
            and texto(app.locator(f"{DASH} .faixa-mes")).startswith("Mês encerrado"), "faixa de mês encerrado")
    # O bloco dos tetos parciais tem x-show: espera aparecer antes de ler o texto
    visivel(app.locator(f"{DASH} .hero__extras"))
    hero = texto(app.locator(f"{DASH} .hero__corpo"))
    confere("R$ 963,45 de R$ 1.350,00" in hero, "hero: gasto com teto de total dos tetos", hero)
    confere("71% do orçamento · mês fechado" in hero, "hero: percentual arredondado para baixo e mês fechado", hero)
    confere("Em categorias sem teto + R$ 351,50" in hero and "Total do mês R$ 1.314,95" in hero,
            "tetos parciais: o total real não some", hero)
    confere(dados(app, "dashboard", "d.dados.hero.total_gasto") == 1314.95, "valores vêm do backend")


def test_categorias_status_e_ordem(app):
    _carregado(app)
    app.locator(f"{DASH} [aria-label='Mês anterior']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).dados?.mes === 10")
    # Os textos de estouro têm x-show: espera aparecerem antes de ler
    visivel(app.locator(f"{DASH} .categoria__estouro"))
    nomes = [texto(n) for n in app.locator(f"{DASH} .categoria__nome").all()]
    confere(set(nomes[:2]) == {"Esporte", "Educação"}, "estourados primeiro (ADR-023)", nomes)
    confere(nomes[-1] == "Sem categoria", "Sem categoria por último", nomes)
    esporte = _categoria(app, "Esporte")
    confere(texto(esporte.locator(".categoria__valor")) == "R$ 179,80 de R$ 100,00"
            and texto(esporte.locator(".categoria__estouro")) == "+R$ 79,80 acima do teto", "estourado com o excesso")
    confere("estado-estourado" in esporte.locator(".barra__preenchimento").get_attribute("class"), "barra vermelha no estouro")
    # Teto zero com gasto (ADR-037): aviso laranja, sem barra, sem "acima do teto" e sem porcentagem
    educacao = _categoria(app, "Educação")
    confere(texto(educacao.locator(".categoria__valor")) == "R$ 39,90 · teto zero", "teto 0 com gasto: R$ X · teto zero",
            texto(educacao.locator(".categoria__valor")))
    confere(educacao.locator(".barra").count() == 0, "teto 0 com gasto: sem barra")
    confere(oculto(educacao.locator(".categoria__estouro")), "teto 0 com gasto: sem a linha acima do teto")
    confere("%" not in texto(educacao), "teto 0: nunca mostra porcentagem", texto(educacao))
    confere(educacao.locator(".categoria__valor").evaluate("e => getComputedStyle(e).color") == COR_ALERTA_TEXTO,
            "teto 0 com gasto em laranja (cor de alerta)")
    compras = _categoria(app, "Compras").locator(".barra__preenchimento")
    confere("estado-alerta" in compras.get_attribute("class"), "quase no teto usa a cor de alerta")
    confere(compras.evaluate("e => getComputedStyle(e).backgroundColor") == COR_ALERTA_TEXTO,
            "barra de alerta é laranja (#A8420A)")
    confere(esporte.locator(".barra__preenchimento").evaluate("e => getComputedStyle(e).backgroundColor") == COR_ESTOURADO,
            "estourado continua vermelho")
    confere("estado-folgado" in _categoria(app, "Alimentação").locator(".barra__preenchimento").get_attribute("class"),
            "folgado")
    confere(texto(_categoria(app, "Transporte").locator(".categoria__valor")) == "R$ 180,00 · sem teto", "gasto sem teto")
    confere(texto(_categoria(app, "Sem categoria").locator(".categoria__valor")) == "R$ 171,50 · 3 para categorizar",
            "Sem categoria com a quantidade")
    botao = app.locator(f"{DASH} .botao-recolhidas")
    confere(texto(botao) == "1 categoria sem movimento" and botao.get_attribute("aria-expanded") == "false",
            "recolhidas: contagem e recolhida")
    botao.click()
    confere(visivel(app.locator(f"{DASH} .lista-recolhidas"))
            and texto(app.locator(f"{DASH} .lista-recolhidas")) == "Outros" and botao.get_attribute("aria-expanded") == "true",
            "recolhidas abrem ao tocar")
    ultimos = [texto(d) for d in app.locator(f"{DASH} .lancamento__descricao").all()]
    confere(ultimos == ["Presente de aniversário", "Cinema Centro", "Pizzaria Forno a Lenha"], "3 últimos lançamentos", ultimos)


def test_mes_futuro_e_voltar_para_hoje(app):
    _carregado(app)
    app.locator(f"{DASH} [aria-label='Próximo mês']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).dados?.mes === 12")
    confere(visivel(app.locator(f"{DASH} .faixa-mes"))
            and texto(app.locator(f"{DASH} .faixa-mes")).startswith("Mês futuro"), "faixa de mês futuro")
    confere("mês ainda não começou" in texto(app.locator(f"{DASH} .hero__corpo")), "prazo do mês futuro")
    app.locator(f"{DASH} .faixa-mes button", has_text="Voltar para hoje").click()
    app.wait_for_function("() => Alpine.store('app').mes === 11")
    confere(texto(app.locator(f"{DASH} h1")) == nome_mes(0), "Voltar para hoje")


def test_mes_sem_tetos_mostra_o_convite(app):
    _carregado(app)
    for _ in range(3):
        app.locator(f"{DASH} [aria-label='Mês anterior']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).dados?.mes === 8"
                          " && !Alpine.$data(document.querySelector('[x-data=\"dashboard\"]')).carregando")
    confere(visivel(app.locator(f"{DASH} .convite"))
            and visivel(app.locator(f"{DASH} .convite button", has_text="Definir tetos")), "convite com Definir tetos")
    confere("Total do mês" in texto(app.locator(f"{DASH} .hero__corpo")), "hero sem tetos mostra só o total")


def test_primeira_carga_e_troca_de_mes_lenta(page, frontend, demo):
    """API lenta (interceptada): esqueleto na 1ª carga (depois de ~300 ms) e conteúdo apagado na troca de mês."""
    from apoio import AGORA

    def atrasar(route):
        page.wait_for_timeout(800)
        route.continue_()

    page.context.clock.set_fixed_time(AGORA)
    page.route("**/dashboard?**", atrasar)
    page.goto(frontend.url)
    confere(visivel(page.locator(f"{DASH} .esqueleto")), "1ª carga lenta: esqueleto")
    confere(page.locator(f"{DASH} p", has_text="Carregando…").get_attribute("class") == "oculto-visualmente",
            "o texto Carregando… fica só para leitor de tela")
    _carregado(page)
    page.locator(f"{DASH} [aria-label='Mês anterior']").click()
    confere("atualizando" in (page.locator(f"{DASH} .dash-conteudo").get_attribute("class") or ""),
            "troca de mês: conteúdo anterior apagado até o novo chegar")
    _carregado(page)
    confere("atualizando" not in (page.locator(f"{DASH} .dash-conteudo").get_attribute("class") or ""), "novo mês chegou")


def test_erro_da_api_e_tentar_de_novo(app):
    _carregado(app)
    app.route("**/dashboard?**", lambda route: route.fulfill(status=500, content_type="application/json",
                                                               headers={"Access-Control-Allow-Origin": "*"},
                                                               body='{"erro": "falha simulada"}'))
    app.locator(f"{DASH} [aria-label='Mês anterior']").click()
    app.wait_for_function("() => Alpine.store('app').erroApi !== null")
    confere(visivel(app.locator(".faixa-erro")) and "falha simulada" in texto(app.locator(".faixa-erro")),
            "erro: faixa com a mensagem da API")
    confere(visivel(app.locator(f"{DASH} .dash-erro button", has_text="Tentar de novo")), "erro: Tentar de novo")
    app.unroute("**/dashboard?**")
    app.locator(f"{DASH} .dash-erro button").click()
    _carregado(app)
    confere(store(app, "s.erroApi") is None and oculto(app.locator(".faixa-erro")), "Tentar de novo carrega e limpa a faixa")
