# Registrar gasto (ADR-028) — migrado do roteiro da 12.4 (51 verificações).
import pytest

from apoio import SEM_SERVICE_WORKER, chega_a, confere, dados, iso_dias_atras, limpo, oculto, store, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]  # ver apoio.SEM_SERVICE_WORKER

REG = "[x-data='registrar']"
VALOR = "#registrar-valor"
SALVAR = f"{REG} .registrar button[type=submit]"


def _abrir(page):
    page.locator(".barra-inferior__mais").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    visivel(page.locator(VALOR))


def _valor(page) -> str:
    return limpo(page.locator(VALOR).input_value())


def _reg(page, expressao):
    return dados(page, "registrar", expressao)


def _macro(page, indice):
    return page.locator(f"{REG} .macro").nth(indice)


def _pill(page, nome):
    return page.locator(f"{REG} .pill", has_text=nome).first


def _salvar_e_voltar(page):
    page.locator(SALVAR).click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                           " return d.dados && !d.carregando && d.dados.mes === Alpine.store('app').mes; }")


def _focado_quando(page, condicao_js: str) -> bool:
    """Espera o foco cumprir a condição (a = document.activeElement). O foco vem um
    quadro depois do x-show (focarQuandoVisivel, ADR-028 G)."""
    try:
        page.wait_for_function(f"() => {{ const a = document.activeElement; return !!a && ({condicao_js}); }}", timeout=3000)
        return True
    except Exception:  # noqa: BLE001
        return False


def _focado(page, id_elemento: str) -> bool:
    return _focado_quando(page, f"a.id === '{id_elemento}'")


def test_abertura_e_mascara_de_centavos(app):
    _abrir(app)
    confere(store(app, "s.telaAtiva") == "registrar", "abre a tela registrar")
    confere(_focado(app, "registrar-valor"), "foco automático no valor")
    confere(app.locator(SALVAR).is_disabled(), "salvar desativado sem valor")
    confere(_reg(app, "d.faltando") == "Informe o valor", "texto do que falta: valor")

    campo = app.locator(VALOR)
    campo.press_sequentially("3250")
    confere(_valor(app) == "R$ 32,50" and _reg(app, "d.centavos") == 3250, "digitar 3250 -> R$ 32,50", _valor(app))
    confere(campo.evaluate("c => c.selectionStart === c.value.length"), "cursor no fim")
    campo.press("Backspace")
    confere(_valor(app) == "R$ 3,25" and _reg(app, "d.centavos") == 325, "apagar -> R$ 3,25", _valor(app))
    campo.fill("R$ 1.234,56")
    confere(_valor(app) == "R$ 1.234,56" and _reg(app, "d.centavos") == 123456, 'colar "R$ 1.234,56"', _valor(app))
    for _ in range(30):
        if not campo.input_value():
            break
        campo.press("End")
        campo.press("Backspace")
    confere(campo.input_value() == "" and _reg(app, "d.centavos") == 0, "apagar até zerar")
    campo.fill("abc")
    confere(campo.input_value() == "" and _reg(app, "d.centavos") == 0, "letras ignoradas")
    campo.press_sequentially("0")
    confere(campo.input_value() == "" and app.locator(SALVAR).is_disabled(), "zero não aparece nem salva")
    campo.fill("1234567890")
    confere(_valor(app) == "R$ 1.234.567,89", "máximo 9 dígitos", _valor(app))
    campo.press_sequentially("5")
    confere(_valor(app) == "R$ 1.234.567,89", "10º dígito ignorado", _valor(app))
    campo.fill("0,05")
    campo.press_sequentially("3")
    confere(_valor(app) == "R$ 0,53", "0,05 + 3 -> 0,53", _valor(app))
    campo.fill("3250")
    confere(_reg(app, "d.faltando") == "Escolha a subcategoria", "texto do que falta: subcategoria")


def test_grade_das_macro_e_subcategorias(app):
    _abrir(app)
    app.locator(VALOR).fill("3250")
    nomes = [texto(s) for s in app.locator(f"{REG} .macro span").all()]
    confere(nomes == ["Alimentação", "Lazer", "Compras", "Saúde", "Educação", "Esporte", "Transporte", "Outros"],
            "grade com 8 macro na ordem de id", nomes)
    icones = app.locator(f"{REG} .macro i").evaluate_all(
        "is => is.map(i => [...i.classList].find(c => c !== 'ti'))")
    confere(icones == ["ti-tools-kitchen-2", "ti-confetti", "ti-shopping-bag", "ti-heartbeat", "ti-school",
                       "ti-ball-football", "ti-car", "ti-dots"], "ícones Tabler", icones)
    _macro(app, 0).click()
    confere(_macro(app, 0).get_attribute("aria-pressed") == "true", "macro marcada com aria-pressed")
    visivel(_pill(app, "Restaurante"))
    subs = [texto(b) for b in app.locator(f"{REG} fieldset").nth(1).locator(".pill:not(.pill--icone)").all()]
    confere(subs == ["Mercado", "Restaurante"], "subcategorias na ordem da API", subs)
    _pill(app, "Restaurante").click()
    app.wait_for_function("() => !document.querySelector(\"[x-data='registrar'] .registrar button[type=submit]\").disabled")
    confere(not app.locator(SALVAR).is_disabled() and _reg(app, "d.faltando") == "", "salvar ativo com valor e sub")
    _macro(app, 1).click()
    app.wait_for_function("() => document.querySelector(\"[x-data='registrar'] .registrar button[type=submit]\").disabled")
    confere(_reg(app, "d.subId") is None and app.locator(SALVAR).is_disabled(), "trocar de macro limpa a sub")


def test_salvar_com_descricao_automatica_e_desfazer(app):
    _abrir(app)
    app.locator(VALOR).fill("3250")
    _macro(app, 0).click()
    _pill(app, "Restaurante").click()
    app.locator(f"{REG} input[maxlength='200']").fill("   ")
    _salvar_e_voltar(app)
    aviso = store(app, "s.aviso")
    confere(store(app, "s.mes") == 11, "volta ao dashboard no mês atual")
    confere(aviso and limpo(aviso["texto"]) == "Gasto salvo · R$ 32,50 em Restaurante", 'aviso "Gasto salvo"', aviso)
    confere(visivel(app.locator(".aviso__acao", has_text="Desfazer"))
            and app.locator(".aviso-regiao").first.get_attribute("aria-live") == "polite", "aviso visível com Desfazer")
    id_salvo = aviso["lancamentoId"]
    ultimo = dados(app, "dashboard", "d.dados.ultimos_lancamentos[0]")
    confere(ultimo["id"] == id_salvo and ultimo["descricao"] == "Restaurante" and ultimo["valor"] == 32.5,
            "descrição vazia -> nome da sub", ultimo)
    salvo = app.evaluate(f"async () => (await api.lancamentos(11, 2026)).find(l => l.id === {id_salvo})")
    confere(salvo["data"] == iso_dias_atras(0) and salvo["nota"] is None, "data = hoje local, nota null", salvo)

    revisao = store(app, "s.revisao")
    app.locator(".aviso__acao", has_text="Desfazer").click()
    app.wait_for_function("() => Alpine.store('app').aviso?.texto === 'Gasto desfeito'")
    confere(store(app, "s.revisao") == revisao + 1, "desfazer incrementa revisao")
    app.wait_for_function(f"() => {{ const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          f" return !d.carregando && !d.dados.ultimos_lancamentos.some(l => l.id === {id_salvo}); }}")
    confere(True, "dashboard recarregou sem o gasto")
    # O DOM acompanha o store um quadro depois (x-show/x-if): espera em vez de ler na hora
    confere(oculto(app.locator(".aviso__acao", has_text="Desfazer")), "aviso sem Desfazer após desfazer")


def test_ontem_com_descricao_e_nota(app):
    # Formulário pela metade, sai e volta: tem de reabrir limpo
    _abrir(app)
    app.locator(VALOR).fill("777")
    _macro(app, 2).click()
    app.locator(".barra-inferior [aria-label='Dashboard']").click()
    _abrir(app)
    chega_a(app, f"document.querySelector('{VALOR}').value === ''"
                 f" && Alpine.$data(document.querySelector(\"{REG}\")).macroId === null")
    confere(app.locator(VALOR).input_value() == "" and _reg(app, "d.macroId") is None
            and _reg(app, "d.opcaoData") == "hoje" and _reg(app, "d.descricao") == "", "formulário limpo ao reabrir")
    confere(_focado(app, "registrar-valor"), "foco no valor ao reabrir")
    app.locator(VALOR).fill("1000")
    _macro(app, 6).click()
    _pill(app, "Combustível").click()
    _pill(app, "Ontem").click()
    app.locator(f"{REG} input[maxlength='200']").fill("  Uber teste ")
    app.locator(f"{REG} .pill--texto").click()
    app.locator(f"{REG} textarea").fill("  nota x  ")
    _salvar_e_voltar(app)
    id_ontem = store(app, "s.aviso.lancamentoId")
    salvo = app.evaluate(f"async () => (await api.lancamentos(11, 2026)).find(l => l.id === {id_ontem})")
    confere(salvo["data"] == iso_dias_atras(1) and salvo["descricao"] == "Uber teste" and salvo["nota"] == "nota x",
            "Ontem: data, descrição e nota com trim", salvo)


def test_outra_data_e_a_janela_de_90_dias(app):
    _abrir(app)
    app.locator(VALOR).fill("4500")
    _macro(app, 1).click()
    _pill(app, "Cinema").click()
    _pill(app, "Outra data").click()
    data = app.locator(f"{REG} input[type=date]")
    # Pelo atributo, não por a.type: o WebKit do Playwright (Windows/Linux) não tem o campo
    # de data e o trata como texto (a.type === 'text'); o Safari do iPhone tem
    confere(_focado_quando(app, "a.matches(\"[x-data='registrar'] input[type=date]\")"), "outra data: foco no input date")
    confere(data.get_attribute("min") == iso_dias_atras(90) and data.get_attribute("max") == iso_dias_atras(0),
            "min = hoje-90, max = hoje", (data.get_attribute("min"), data.get_attribute("max")))
    confere(app.locator(SALVAR).is_disabled(), "outra data vazia bloqueia")
    data.fill(iso_dias_atras(91))
    confere(app.locator(SALVAR).is_disabled() and _reg(app, "d.faltando") == "Escolha uma data dos últimos 90 dias",
            "hoje-91 bloqueia")
    data.fill(iso_dias_atras(-1))
    confere(app.locator(SALVAR).is_disabled(), "amanhã bloqueia")
    data.fill(iso_dias_atras(90))
    app.wait_for_function("() => !document.querySelector(\"[x-data='registrar'] .registrar button[type=submit]\").disabled")
    confere(not app.locator(SALVAR).is_disabled(), "hoje-90 libera")
    outra = iso_dias_atras(35)
    data.fill(outra)
    _salvar_e_voltar(app)
    ano, mes = int(outra[:4]), int(outra[5:7])
    confere(store(app, "s.mes") == mes and store(app, "s.ano") == ano and dados(app, "dashboard", "d.dados.mes") == mes,
            "dashboard levado ao mês da data")
    id_outra = store(app, "s.aviso.lancamentoId")
    confere(app.evaluate(f"async () => (await api.lancamentos({mes}, {ano})).some(l => l.id === {id_outra} && l.data === '{outra}')"),
            "gasto gravado na data escolhida")


def test_criacao_inline_de_subcategoria(app):
    _abrir(app)
    app.locator(VALOR).fill("2000")
    _macro(app, 7).click()
    confere(_reg(app, "d.criando") is True, "macro sem sub abre a criação")
    confere(_focado_quando(app, "a === Alpine.$data(document.querySelector(\"[x-data='registrar']\")).$refs.novoNome"),
            "foco no nome novo")
    nome = app.locator(f"{REG} .criar-sub input")
    criar = app.locator(f"{REG} .criar-sub button", has_text="Criar e usar")
    nome.fill("   ")
    criar.click()
    confere(_reg(app, "d.erroCriar") == "Digite um nome.", "nome vazio: erro")
    nome.fill("Presentes")
    criar.click()
    app.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='registrar']\")).subSelecionada?.nome === 'Presentes'")
    id_presentes = _reg(app, "d.subId")
    confere(not _reg(app, "d.criando") and "criada" in _reg(app, "d.mensagemSub"), "criada e selecionada")
    confere(store(app, f"s.categorias[7].subcategorias.some(x => x.id === {id_presentes})"), "store atualizado")
    app.locator(f"{REG} .pill--icone").click()
    nome.fill("PRESENTES")
    criar.click()
    app.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='registrar']\")).mensagemSub.includes('já existia')")
    confere(_reg(app, "d.subId") == id_presentes and not _reg(app, "d.criando"), "nome repetido (maiúsculas): seleciona a existente")
    _macro(app, 3).click()
    app.locator(f"{REG} .pill--icone").click()
    nome.fill("Farmácia")  # "á" decomposto (NFD)
    criar.click()
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector(\"[x-data='registrar']\"));"
                          " return d.mensagemSub.includes('já existia') || d.erroCriar; }")
    confere(_reg(app, "d.subSelecionada?.nome") == "Farmácia", "nome repetido (NFD): seleciona a existente",
            _reg(app, "d.mensagemSub || d.erroCriar"))


def test_duplo_envio_e_erro_de_conexao(app):
    _abrir(app)
    app.locator(VALOR).fill("2000")
    _macro(app, 0).click()
    _pill(app, "Mercado").click()
    antes = app.evaluate("async () => (await api.lancamentos(11, 2026)).length")
    enviando = _reg(app, "(d.salvar(), d.salvar(), d.enviando)")
    confere(enviando or app.locator(SALVAR).is_disabled(), "botão desativado durante o envio")
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    app.wait_for_timeout(300)
    depois = app.evaluate("async () => (await api.lancamentos(11, 2026)).length")
    confere(depois == antes + 1, "duplo clique cria um só", (antes, depois))

    # Erro de conexão no salvar (interceptado: a requisição é derrubada)
    _abrir(app)
    app.locator(VALOR).fill("100")
    _macro(app, 0).click()
    _pill(app, "Mercado").click()
    app.route("**/lancamentos", lambda rota: rota.abort() if rota.request.method == "POST" else rota.continue_())
    app.locator(SALVAR).click()
    app.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='registrar']\")).erro")
    confere(store(app, "s.telaAtiva") == "registrar" and _reg(app, "d.erro").startswith("Não foi possível"),
            "erro de conexão fica na tela", _reg(app, "d.erro"))
    app.wait_for_function("() => !document.querySelector(\"[x-data='registrar'] .registrar button[type=submit]\").disabled")
    confere(not app.locator(SALVAR).is_disabled(), "botão reativado após erro")
