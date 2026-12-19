# Histórico (ADR-030) — migrado do roteiro da 12.5 (51 verificações).
# Relógio fixo em 19/11/2026: setembro é o "retrasado" e outubro, o "passado" do demo.
import pytest

from apoio import SEM_SERVICE_WORKER, chega_a, confere, dados, limpo, nome_mes, oculto, store, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]  # ver apoio.SEM_SERVICE_WORKER

HIST = "[x-data='historico']"
REG = "[x-data='registrar']"
SALVAR = f"{REG} .registrar button[type=submit]"


def _carregado(page):
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"historico\"]'));"
                           " return d.dashboard && !d.carregando; }")


def _abrir(page, meses_atras=0):
    page.locator(".barra-inferior [aria-label='Histórico']").click()
    _carregado(page)
    for _ in range(meses_atras):
        alvo = dados(page, "historico", "d.mesCarregado.mes")
        page.locator(f"{HIST} [aria-label='Mês anterior']").click()
        page.wait_for_function(f"() => {{ const d = Alpine.$data(document.querySelector('[x-data=\"historico\"]'));"
                               f" return d.mesCarregado.mes !== {alvo} && !d.carregando; }}")


def _grupo(page, nome):
    return page.locator(f"{HIST} .grupo").filter(has=page.locator(".grupo__nome", has_text=nome)).first


def _cab(page, nome):
    return texto(_grupo(page, nome).locator(".grupo__total"))


def _aberto(page, nome):
    return _grupo(page, nome).locator(".grupo__cabecalho").get_attribute("aria-expanded") == "true"


def _item(page, descricao):
    return page.locator(f"{HIST} .lancamento--historico").filter(
        has=page.locator(".lancamento__descricao", has_text=descricao)).first


def _resumo(page):
    return texto(page.locator(f"{HIST} .historico__resumo"))


def _abrir_grupo(page, nome):
    if not _aberto(page, nome):
        _grupo(page, nome).locator(".grupo__cabecalho").click()
    visivel(_grupo(page, nome).locator(".lista-lancamentos"))


def _abrir_item(page, descricao):
    _item(page, descricao).locator(".lancamento__toggle").click()
    visivel(_item(page, descricao).locator(".lancamento__acoes"))


def _reg(page, expressao):
    return dados(page, "registrar", expressao)


def _voltar_ao_historico(page):
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'historico'")
    _carregado(page)


def test_demo_e_mes_atual_vazio(app):
    hero = app.evaluate("async () => (await api.dashboard(10, 2026)).hero")
    confere(hero["gasto_com_teto"] == 963.45 and hero["total_teto"] == 1350 and hero["total_gasto"] == 1314.95,
            "demo: mês passado inalterado", hero)
    loja = app.evaluate("async () => (await api.lancamentos(10, 2026)).find(l => l.descricao === 'LOJA ONLINE MARKETPLACE')")
    confere(loja["subcategoria_sugerida"]["nome"] == "Roupas", "demo: sugestão semeada (normalizar_padrao)")
    _abrir(app)
    navegacao = app.locator(".barra-inferior [aria-label='Histórico']")
    confere(store(app, "s.telaAtiva") == "historico" and navegacao.get_attribute("aria-current") == "page", "abre o Histórico")
    confere(visivel(app.locator(f"{HIST} .dash-vazio"))
            and texto(app.locator(f"{HIST} .dash-vazio")) == f"Nenhum lançamento em {nome_mes(0)}.", "mês atual vazio")


def test_criterio_4_voltar_dois_meses_e_ver_uma_categoria(app):
    _abrir(app, meses_atras=2)
    confere(dados(app, "historico", "d.rotuloMes") == nome_mes(-2) and visivel(app.locator(f"{HIST} .faixa-mes")),
            "voltou 2 meses")
    confere(_resumo(app) == "6 lançamentos · R$ 425,30", "topo: N lançamentos · total do /dashboard", _resumo(app))
    nomes = [texto(n) for n in app.locator(f"{HIST} .grupo__nome").all()]
    confere(nomes == ["Alimentação", "Esporte", "Saúde", "Lazer", "Sem categoria"],
            "grupos por gasto, Sem categoria por último", nomes)
    confere(_cab(app, "Alimentação") == "2 · R$ 269,80", "cabeçalho: quantidade · total", _cab(app, "Alimentação"))
    confere(_aberto(app, "Alimentação") and _aberto(app, "Esporte") and not _aberto(app, "Saúde") and not _aberto(app, "Lazer"),
            "2 maiores abertas, resto recolhido")
    confere(_aberto(app, "Sem categoria"), "Sem categoria aberta")
    itens = [texto(d) for d in _grupo(app, "Alimentação").locator(".lancamento__descricao").all()]
    confere(itens == ["Padaria do bairro", "SUPERMERCADO BOM PRECO"], "itens em data desc", itens)
    confere(texto(_item(app, "Padaria do bairro").locator(".lancamento__detalhe")) == "08/09 · Mercado · manual",
            "detalhe: data · sub · origem")
    _grupo(app, "Saúde").locator(".grupo__cabecalho").click()
    confere(visivel(_item(app, "Farmácia Saúde")) and _aberto(app, "Saúde"), "abrir uma categoria recolhida")
    confere(oculto(_item(app, "APP DE TRANSPORTE").locator(".lancamento__acoes")), "ações escondidas antes do toque")
    _item(app, "APP DE TRANSPORTE").locator(".lancamento__toggle").click()
    confere(visivel(_item(app, "APP DE TRANSPORTE").locator(".lancamento__acoes")), "toque revela Editar · Apagar")


def test_editar_importado_categorizar_antes_da_nota(app):
    _abrir(app, meses_atras=2)
    _abrir_item(app, "APP DE TRANSPORTE")
    _item(app, "APP DE TRANSPORTE").locator("button", has_text="Editar").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    confere(texto(app.locator(f"{REG} h1")) == "Editar gasto", "modo edição")
    confere(visivel(app.locator(".aviso-importado")) and app.locator("#registrar-valor").is_disabled()
            and limpo(app.locator("#registrar-valor").input_value()) == "R$ 24,90"
            and app.locator(f"{REG} input[maxlength='200']").is_disabled()
            and texto(app.locator(f"{REG} .registrar__grupo .numero").first).startswith("01/09/2026"),
            "importado: aviso e campos travados")
    app.wait_for_timeout(200)
    confere(app.evaluate("() => document.activeElement?.id") != "registrar-valor", "importado sem foco no valor")
    confere(texto(app.locator(SALVAR)) == "Salvar alterações" and _reg(app, "d.faltando") == "Escolha a subcategoria",
            'botão "Salvar alterações" e o que falta')
    app.locator(f"{REG} .macro").nth(6).click()
    app.locator(f"{REG} .pill--icone").click()
    app.locator(f"{REG} .criar-sub input").fill("Aplicativo")
    app.locator(f"{REG} .criar-sub button", has_text="Criar e usar").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='registrar']\")).subSelecionada?.nome === 'Aplicativo'")
    app.locator(f"{REG} .pill--texto").click()
    app.locator(f"{REG} textarea").fill("corrida")

    # Nota falha (interceptada): a categoria fica salva e a base local muda
    chamadas = {"categorizar": 0, "put": 0, "falhar": True}

    def contar_categorizar(rota):
        chamadas["categorizar"] += 1
        rota.continue_()

    def put_nota(rota):
        if rota.request.method != "PUT":
            rota.continue_()
            return
        chamadas["put"] += 1
        if chamadas["falhar"]:
            rota.fulfill(status=500, content_type="application/json", body='{"erro": "falha simulada"}',
                         headers={"Access-Control-Allow-Origin": "*"})
        else:
            rota.continue_()

    app.route("**/lancamentos/*/categorizar", contar_categorizar)
    app.route("**/lancamentos/*", put_nota)
    app.locator(SALVAR).click()
    app.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='registrar']\")).erro")
    confere(store(app, "s.telaAtiva") == "registrar"
            and _reg(app, "d.erro") == "Categoria salva, mas a nota não: 500: falha simulada. Toque em Salvar de novo.",
            "nota falhou: fica na tela com a categoria salva", _reg(app, "d.erro"))
    app_db = app.evaluate("async () => (await api.lancamentos(9, 2026)).find(l => l.descricao === 'APP DE TRANSPORTE')")
    confere(chamadas["categorizar"] == 1 and chamadas["put"] == 1 and app_db["subcategoria_nome"] == "Aplicativo"
            and app_db["nota"] is None, "categorizar foi antes do PUT", chamadas)
    chamadas["falhar"] = False
    app.locator(SALVAR).click()
    _voltar_ao_historico(app)
    app_db = app.evaluate("async () => (await api.lancamentos(9, 2026)).find(l => l.descricao === 'APP DE TRANSPORTE')")
    confere(chamadas["categorizar"] == 1 and chamadas["put"] == 2 and app_db["nota"] == "corrida",
            "Salvar de novo manda só a nota", chamadas)
    aviso = store(app, "s.aviso")
    confere(dados(app, "historico", "d.rotuloMes") == nome_mes(-2) and limpo(aviso["texto"]) == "Gasto atualizado"
            and not aviso["lancamentoId"], "volta ao Histórico no mesmo mês com aviso")
    confere(_grupo(app, "Sem categoria").count() == 0 and _cab(app, "Transporte") == "1 · R$ 24,90", "item mudou de grupo")


def _ensinar_aplicativo_em_setembro(page):
    """Estado do roteiro original: o APP DE TRANSPORTE de setembro já foi categorizado (ensina)."""
    page.evaluate("""async () => {
        const sub = await api.criarSubcategoria('Aplicativo', 7);
        const app = (await api.lancamentos(9, 2026)).find(l => l.descricao === 'APP DE TRANSPORTE');
        await api.categorizar(app.id, sub.id);
        await Alpine.store('app').recarregarCategorias();
    }""")


def test_sugestoes_aceitar_e_escolher(app):
    _ensinar_aplicativo_em_setembro(app)
    _abrir(app, meses_atras=1)
    confere(dados(app, "historico", "d.rotuloMes") == nome_mes(-1) and _resumo(app) == "13 lançamentos · R$ 1.314,95",
            "mês passado", _resumo(app))
    nomes = [texto(n) for n in app.locator(f"{HIST} .grupo__nome").all()]
    confere(nomes == ["Alimentação", "Compras", "Transporte", "Esporte", "Lazer", "Educação", "Sem categoria"],
            "ordem dos grupos", nomes)
    sugestao_app = _item(app, "APP DE TRANSPORTE").locator(".sugestao")
    confere(visivel(sugestao_app) and texto(sugestao_app.locator("strong")) == "Aplicativo",
            "sugestão aprendida aparece no outro igual")
    confere(texto(_item(app, "LOJA ONLINE MARKETPLACE").locator(".sugestao strong")) == "Roupas", "sugestão semeada visível")
    confere(_cab(app, "Sem categoria") == "3 · R$ 171,50", "Sem categoria antes", _cab(app, "Sem categoria"))

    _item(app, "LOJA ONLINE MARKETPLACE").locator(".sugestao button", has_text="Aceitar").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"historico\"]')).lancamentos"
                          ".find(l => l.descricao === 'LOJA ONLINE MARKETPLACE')?.subcategoria_id !== null")
    _carregado(app)
    confere(_cab(app, "Sem categoria") == "2 · R$ 113,70", "Aceitar: Sem categoria atualizada", _cab(app, "Sem categoria"))
    confere(_cab(app, "Compras") == "3 · R$ 312,80"
            and _grupo(app, "Compras").locator(".lancamento__descricao", has_text="LOJA ONLINE MARKETPLACE").count() == 1
            and oculto(_item(app, "LOJA ONLINE MARKETPLACE").locator(".sugestao")),
            "Aceitar: grupo de destino atualizado", _cab(app, "Compras"))
    confere(_resumo(app) == "13 lançamentos · R$ 1.314,95", "Aceitar: topo coerente", _resumo(app))
    loja = app.evaluate("async () => (await api.lancamentos(10, 2026)).find(l => l.descricao === 'LOJA ONLINE MARKETPLACE')")
    confere(loja["subcategoria_nome"] == "Roupas" and loja["subcategoria_sugerida"] is None, "Aceitar categoriza (sugestão some)")

    _item(app, "APP DE TRANSPORTE").locator(".sugestao button", has_text="Escolher").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    confere(_reg(app, "d.modoEdicao && d.importado && d.subId === null"), "Escolher abre o modo edição")
    _reg(app, "d.cancelarEdicao()")
    _voltar_ao_historico(app)
    confere(store(app, "s.telaAtiva") == "historico" and store(app, "s.lancamentoEmEdicao") is None, "Cancelar volta ao Histórico")


def test_apagar_com_confirmacao_inline(app):
    _abrir(app, meses_atras=1)
    _abrir_item(app, "Presente de aniversário")
    _item(app, "Presente de aniversário").locator(".lancamento__acoes button", has_text="Apagar").click()
    confirmacao = _item(app, "Presente de aniversário").locator(".confirmar-apagar")
    confere(visivel(confirmacao) and texto(confirmacao.locator("p")).startswith("Apagar este gasto?")
            and oculto(confirmacao.locator("p span")), "confirmação inline (manual, sem aviso de fatura)")
    confirmacao.locator("button", has_text="Cancelar").click()
    confere(oculto(confirmacao) and visivel(_item(app, "Presente de aniversário")), "Cancelar não apaga")

    _abrir_grupo(app, "Transporte")  # começa recolhido
    _abrir_item(app, "POSTO AVENIDA")
    _item(app, "POSTO AVENIDA").locator(".lancamento__acoes button", has_text="Apagar").click()
    conf_posto = _item(app, "POSTO AVENIDA").locator(".confirmar-apagar")
    confere(visivel(conf_posto.locator("p span"))
            and texto(conf_posto.locator("p")) == "Apagar este gasto? Ele volta se você reimportar a fatura.",
            "importado: avisa que volta na reimportação")
    conf_posto.locator("button", has_text="Cancelar").click()

    revisao = store(app, "s.revisao")
    _abrir_item(app, "Presente de aniversário")
    _item(app, "Presente de aniversário").locator(".lancamento__acoes button", has_text="Apagar").click()
    _item(app, "Presente de aniversário").locator(".confirmar-apagar button", has_text="Apagar").click()
    app.wait_for_function("() => !Alpine.$data(document.querySelector('[x-data=\"historico\"]')).lancamentos"
                          ".some(l => l.descricao === 'Presente de aniversário')")
    _carregado(app)
    confere(store(app, "s.revisao") == revisao + 1 and _resumo(app) == "12 lançamentos · R$ 1.239,95",
            "apagado: revisao++ e topo atualizado", _resumo(app))
    # Banco limpo (independente): sobram APP DE TRANSPORTE e LOJA ONLINE MARKETPLACE
    confere(_cab(app, "Sem categoria") == "2 · R$ 96,50", "apagado: Sem categoria atualizada", _cab(app, "Sem categoria"))


def test_editar_manual_valor_e_mudanca_de_mes(app):
    _abrir(app, meses_atras=1)
    _abrir_grupo(app, "Lazer")  # começa recolhido
    _abrir_item(app, "Cinema Centro")
    _item(app, "Cinema Centro").locator("button", has_text="Editar").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    chega_a(app, f"Alpine.$data(document.querySelector(\"{REG}\")).descricao === 'Cinema Centro'"
                 " && document.querySelector('#registrar-valor').value !== ''")
    confere(limpo(app.locator("#registrar-valor").input_value()) == "R$ 46,00" and _reg(app, "d.descricao") == "Cinema Centro"
            and _reg(app, "d.opcaoData") == "outra" and _reg(app, "d.dataOutra") == "2026-10-20"
            and _reg(app, "d.subSelecionada?.nome") == "Cinema"
            and app.locator(f"{REG} .macro").nth(1).get_attribute("aria-pressed") == "true", "manual preenchido")
    app.wait_for_function("() => document.activeElement?.id === 'registrar-valor'", timeout=3000)
    confere(True, "manual: foco no valor")

    puts = []
    app.route("**/lancamentos/*", lambda rota: (puts.append(1) if rota.request.method == "PUT" else None, rota.continue_()))
    app.locator(SALVAR).click()
    _voltar_ao_historico(app)
    confere(len(puts) == 0, "nada mudou: volta sem requisição")

    _abrir_item(app, "Cinema Centro")
    _item(app, "Cinema Centro").locator("button", has_text="Editar").click()
    campo = app.locator("#registrar-valor")
    visivel(campo)
    campo.fill("5000")
    app.locator(SALVAR).click()
    _voltar_ao_historico(app)
    confere(len(puts) == 1 and limpo(store(app, "s.aviso.texto")) == "Gasto atualizado" and _cab(app, "Lazer") == "1 · R$ 50,00",
            "manual: valor atualizado, aviso, grupo", _cab(app, "Lazer"))

    _abrir_item(app, "Pizzaria Forno a Lenha")
    _item(app, "Pizzaria Forno a Lenha").locator("button", has_text="Editar").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    app.locator(f"{REG} .pill", has_text="Hoje").first.click()
    app.locator(SALVAR).click()
    _voltar_ao_historico(app)
    confere(dados(app, "historico", "d.rotuloMes") == nome_mes(-1) and _item(app, "Pizzaria Forno a Lenha").count() == 0,
            "mudou de mês: fica no mês, item some")
    confere(limpo(store(app, "s.aviso.texto")) == f"Gasto atualizado · agora em {nome_mes(0)}", "aviso com o mês novo")


def test_data_original_antiga_e_mais_no_meio_da_edicao(app):
    base = app.evaluate("async () => (await api.lancamentos(10, 2026)).find(l => l.descricao === 'Feira do bairro')")
    store(app, f"(s.editarLancamento({{...{__import__('json').dumps(base)}, data: '2026-01-10'}}), true)")
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    visivel(app.locator(f"{REG} input[type=date]"))
    confere(_reg(app, "d.opcaoData") == "outra" and _reg(app, "d.dataOutra") == "2026-01-10",
            'data antiga: pill "Outra" e input preenchido')
    confere(visivel(app.locator(f"{REG} p", has_text="fora dos últimos 90 dias")) and _reg(app, "d.faltando") == ""
            and not app.locator(SALVAR).is_disabled(), "data antiga: dica e manter é permitido")
    app.locator(f"{REG} input[type=date]").fill("2026-01-11")
    confere(_reg(app, "d.faltando") == "Escolha uma data dos últimos 90 dias" and app.locator(SALVAR).is_disabled(),
            "data antiga: trocar exige a janela")
    app.locator(f"{REG} .pill", has_text="Ontem").first.click()
    confere(_reg(app, "d.faltando") == "", "data antiga: trocar por recente libera")

    app.locator(".barra-inferior__mais").click()
    app.wait_for_function("() => !Alpine.$data(document.querySelector(\"[x-data='registrar']\")).modoEdicao")
    app.wait_for_function("() => document.activeElement?.id === 'registrar-valor'", timeout=3000)
    confere(texto(app.locator(f"{REG} h1")) == "Registrar gasto" and app.locator("#registrar-valor").input_value() == ""
            and store(app, "s.lancamentoEmEdicao") is None, "+ no meio da edição: formulário novo")
