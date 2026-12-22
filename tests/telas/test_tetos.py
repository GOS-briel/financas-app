# Tetos (ADRs 029 e 029-v2) — migrado do roteiro da 12.7 (47 verificações: 45 aqui;
# as 2 da engrenagem/hub foram para test_configuracoes.py).
# Relógio fixo em 19/11/2026: novembro herda de outubro (e Lazer, de setembro).
import pytest

from apoio import SEM_SERVICE_WORKER, confere, dados, limpo, nome_mes, oculto, store, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]  # ver apoio.SEM_SERVICE_WORKER

TETOS = "[x-data='tetos']"
SALVAR = f"{TETOS} form.tetos button[type=submit]"


def _carregado(page):
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"tetos\"]'));"
                           " return !d.carregando && d.linhas.length === 8; }")


def _abrir_tetos(page):
    """Engrenagem -> Configurações -> Tetos por categoria (ADR-029-v2)."""
    page.locator(".barra-inferior [title='Configurações']").click()
    page.locator("[x-data='configuracoes'] .config__item", has_text="Tetos por categoria").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'tetos'")
    _carregado(page)


def _campo(page, id_macro):
    return page.locator(f"#teto-{id_macro}")


def _li(page, id_macro):
    return page.locator(f"{TETOS} li.teto").filter(has=page.locator(f"#teto-{id_macro}"))


def _valor(page, id_macro):
    return limpo(_campo(page, id_macro).input_value())


def _ctx(page, id_macro):
    return limpo(dados(page, "tetos", f"d.contexto(d.linhas.find(l => l.id === {id_macro}))"))


def _linha(page, id_macro, expressao):
    return dados(page, "tetos", f"(l => ({expressao}))(d.linhas.find(x => x.id === {id_macro}))")


def _alterada(page, id_macro):
    return dados(page, "tetos", f"d.alterada(d.linhas.find(l => l.id === {id_macro}))")


def _digitar(page, id_macro, digitos):
    campo = _campo(page, id_macro)
    campo.click()
    campo.press("Control+a")
    campo.press("Backspace")
    campo.press_sequentially(digitos)


def _sair(page, id_macro):
    _campo(page, id_macro).blur()


def _botao(page):
    return texto(page.locator(SALVAR))


def _esperar_salvar(page):
    page.wait_for_function("() => !Alpine.$data(document.querySelector('[x-data=\"tetos\"]')).salvando")
    _carregado(page)


def test_abertura_contexto_e_visual(app):
    _abrir_tetos(app)
    confere(store(app, "s.telaAtiva") == "tetos"
            and app.locator(".barra-inferior [title='Configurações']").get_attribute("aria-current") == "page",
            "abre a tela Tetos")
    confere(dados(app, "tetos", "d.rotuloMes") == nome_mes(0), "mês por extenso")
    confere(dados(app, "tetos", "d.linhas.map(l => l.nome).join()")
            == "Alimentação,Lazer,Compras,Saúde,Educação,Esporte,Transporte,Outros", "8 macro na ordem")
    confere(_ctx(app, 1) == f"herdado de {nome_mes(-1)} · gasto R$ 0,00", "herdado de <mês> + gasto", _ctx(app, 1))
    confere(_ctx(app, 2).startswith(f"herdado de {nome_mes(-2)}"), "herdado de 2 meses atrás", _ctx(app, 2))
    confere(_ctx(app, 4) == f"herdado de {nome_mes(-1)} · não gastar nada · gasto R$ 0,00", "teto 0: não gastar nada")
    confere(_ctx(app, 7) == "sem teto · gasto R$ 0,00" and _valor(app, 7) == ""
            and _campo(app, 7).get_attribute("placeholder") == "Sem teto", "sem teto")
    confere(_valor(app, 1) == "R$ 800,00" and _valor(app, 4) == "R$ 0,00", "valor herdado no campo")
    confere("teto--herdado" in _li(app, 1).get_attribute("class")
            and _li(app, 1).evaluate("e => getComputedStyle(e).borderTopStyle") == "dashed", "herdado com borda tracejada")
    # Herdado (ADR-037): tracejado forte (2px), fundo cinza e etiqueta "herdado"; sem teto não ganha nada disso
    confere(_li(app, 1).evaluate("e => getComputedStyle(e).borderTopWidth") == "2px", "herdado: tracejado forte")
    confere(_li(app, 1).evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(245, 245, 245)", "herdado: fundo cinza")
    confere(visivel(_li(app, 1).locator(".etiqueta")) and texto(_li(app, 1).locator(".etiqueta")) == "herdado",
            "herdado: etiqueta herdado")
    confere(_li(app, 4).locator(".etiqueta").is_visible(), "teto 0 herdado também leva a etiqueta")
    confere(oculto(_li(app, 7).locator(".etiqueta")), "sem teto: sem etiqueta")
    confere(_li(app, 7).evaluate("e => getComputedStyle(e).borderTopStyle") == "solid", "sem teto: borda comum")
    confere(oculto(app.locator(f"{TETOS} .teto__herdar")), 'sem "Voltar a herdar" em herdado/sem teto')
    confere(app.locator(SALVAR).is_disabled() and _botao(app) == "Salvar tetos", "salvar desativado sem alterações")


def test_zero_explicito_e_campo_vazio(app):
    _abrir_tetos(app)
    _campo(app, 7).click()
    _campo(app, 7).press_sequentially("0")
    confere(_valor(app, 7) == "R$ 0,00" and _linha(app, 7, "l.editado") == 0, "digitar 0 em sem teto -> R$ 0,00")
    confere(_alterada(app, 7) and _botao(app) == "Salvar tetos (1 alterado)", "zero conta como alterado", _botao(app))
    confere("teto--alterado" in _li(app, 7).get_attribute("class"), "linha alterada destacada")
    _sair(app, 7)

    _campo(app, 1).click()
    _campo(app, 1).press("Control+a")
    _campo(app, 1).press("Backspace")
    confere(_campo(app, 1).input_value() == "" and not _alterada(app, 1),
            "apagar tudo em herdada: campo vazio enquanto edita")
    _sair(app, 1)
    app.wait_for_function("() => document.querySelector('#teto-1').value !== ''")
    confere(_valor(app, 1) == "R$ 800,00" and dados(app, "tetos", "d.quantidadeAlterada") == 1,
            "ao sair volta ao herdado, sem alteração", _valor(app, 1))

    _campo(app, 8).click()
    _campo(app, 8).press_sequentially("5")
    _campo(app, 8).press("Backspace")
    confere(_campo(app, 8).input_value() == "" and _linha(app, 8, "l.editado") is None,
            "apagar até não sobrar dígito não vira R$ 0")
    _sair(app, 8)

    _digitar(app, 3, "30000")
    confere(_valor(app, 3) == "R$ 300,00" and not _alterada(app, 3), "mesmo valor herdado não conta")
    _sair(app, 3)


def test_varios_guarda_e_falha_parcial_em_sequencia(app):
    _abrir_tetos(app)
    _campo(app, 7).click()
    _campo(app, 7).press_sequentially("0")
    _sair(app, 7)
    _digitar(app, 1, "90000")
    _sair(app, 1)
    _digitar(app, 6, "12000")
    _sair(app, 6)
    confere(dados(app, "tetos", "d.quantidadeAlterada") == 3 and _botao(app) == "Salvar tetos (3 alterados)", "3 alterados")

    app.locator(f"{TETOS} [aria-label='Próximo mês']").click()
    confere(store(app, "s.mes") == 11 and store(app, "s.navegacaoPendente?.tipo") == "mes",
            "chevron não troca o mês com alterações")
    faixa = app.locator(f"{TETOS} .faixa-pendente")
    confere(visivel(faixa) and texto(faixa.locator("strong")) == "3 alterações não salvas", "faixa de pendentes")
    faixa.locator("[aria-label='Continuar editando']").click()
    confere(store(app, "s.navegacaoPendente") is None and oculto(faixa), "× cancela")
    app.locator(".barra-inferior [aria-label='Dashboard']").click()
    confere(store(app, "s.telaAtiva") == "tetos" and store(app, "s.navegacaoPendente?.nome") == "dashboard",
            "barra inferior não sai com alterações")
    faixa.locator("[aria-label='Continuar editando']").click()

    # Espião no api.definirTeto (como no roteiro original): mede quantas requisições
    # ficam em voo ao mesmo tempo e faz a do Esporte (id 6) falhar
    app.evaluate("""() => {
        const original = api.definirTeto;
        window.__espia = { emVoo: 0, max: 0, ordem: [], original };
        api.definirTeto = async (id, mes, ano, valor) => {
            const e = window.__espia; e.emVoo++; e.max = Math.max(e.max, e.emVoo); e.ordem.push(id);
            try {
                await new Promise(r => setTimeout(r, 40));
                if (id === 6) throw Object.assign(new Error('500: falha simulada'), { status: 500 });
                return await original(id, mes, ano, valor);
            } finally { e.emVoo--; }
        };
    }""")
    revisao = store(app, "s.revisao")
    app.locator(SALVAR).click()
    _esperar_salvar(app)
    espia = app.evaluate("() => ({ max: window.__espia.max, ordem: window.__espia.ordem })")
    confere(espia["max"] == 1, "em sequência (1 por vez)", espia)
    confere(dados(app, "tetos", "d.mensagem") == "2 de 3 tetos salvos. 1 não salvou: confira a linha marcada e tente de novo.",
            "mensagem de falha parcial", dados(app, "tetos", "d.mensagem"))
    confere(_alterada(app, 6) and _linha(app, 6, "l.editado") == 12000 and _linha(app, 6, "l.erro") == "500: falha simulada"
            and "teto--erro" in _li(app, 6).get_attribute("class") and _valor(app, 6) == "R$ 120,00",
            "falha fica marcada com o valor e o motivo")
    confere(not _alterada(app, 1) and _ctx(app, 1) == "definido neste mês · gasto R$ 0,00" and _valor(app, 1) == "R$ 900,00",
            "sucesso vira original", _ctx(app, 1))
    confere(_ctx(app, 7) == "definido neste mês · não gastar nada · gasto R$ 0,00", "zero salvo", _ctx(app, 7))
    confere(store(app, "s.revisao") == revisao + 1 and store(app, "s.tetos[0].valor") == 900,
            "revisao incrementada e store.tetos atualizado")
    confere(_botao(app) == "Salvar tetos (1 alterado)", "botão com o que sobrou", _botao(app))
    app.evaluate("() => { api.definirTeto = window.__espia.original; }")
    app.locator(SALVAR).click()
    _esperar_salvar(app)
    confere(dados(app, "tetos", "d.mensagem") == "1 teto salvo." and dados(app, "tetos", "d.quantidadeAlterada") == 0
            and not _linha(app, 6, "l.erro"), "tentar de novo salva o que faltou")


def test_heranca_e_voltar_a_herdar(app):
    # Ponto de partida do roteiro original: Alimentação 900 e Transporte 0 definidos em novembro
    app.evaluate("async () => { await api.definirTeto(1, 11, 2026, 900); await api.definirTeto(7, 11, 2026, 0); }")
    _abrir_tetos(app)
    app.locator(f"{TETOS} [aria-label='Próximo mês']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"tetos\"]')).mesCarregado?.mes === 12")
    _carregado(app)
    confere(dados(app, "tetos", "d.rotuloMes") == nome_mes(1), "mês seguinte")
    confere(_ctx(app, 1).startswith(f"herdado de {nome_mes(0)}") and _valor(app, 1) == "R$ 900,00", "herdado do mês editado")
    confere(_ctx(app, 7).startswith(f"herdado de {nome_mes(0)} · não gastar nada"), "zero herdado", _ctx(app, 7))
    app.locator(f"{TETOS} [aria-label='Mês anterior']").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"tetos\"]')).mesCarregado?.mes === 11")
    _carregado(app)

    herdar = _li(app, 1).locator(".teto__herdar")
    confere(visivel(herdar) and oculto(_li(app, 2).locator(".teto__herdar")), '"Voltar a herdar" só no definido neste mês')
    herdar.click()
    confere(_linha(app, 1, "l.voltarAHerdar") and _campo(app, 1).is_disabled() and dados(app, "tetos", "d.quantidadeAlterada") == 1
            and visivel(_li(app, 1).locator(".teto__marca"))
            and texto(_li(app, 1).locator(".teto__marca span").first) == "Volta a herdar ao salvar",
            'marca "Volta a herdar ao salvar" e conta')
    _li(app, 1).locator(".teto__marca button", has_text="Desfazer").click()
    confere(not _linha(app, 1, "l.voltarAHerdar") and dados(app, "tetos", "d.quantidadeAlterada") == 0
            and not _campo(app, 1).is_disabled(), "Desfazer tira do lote")
    _li(app, 1).locator(".teto__herdar").click()
    app.locator(SALVAR).click()
    _esperar_salvar(app)
    app.wait_for_function("() => document.querySelector('#teto-1').value.replace(/\\s/g, ' ').includes('800')")
    confere(_ctx(app, 1) == f"herdado de {nome_mes(-1)} · gasto R$ 0,00" and _valor(app, 1) == "R$ 800,00",
            "DELETE: volta a herdar", _ctx(app, 1))


def test_salvar_e_continuar_e_descartar(app):
    _abrir_tetos(app)
    _digitar(app, 8, "5000")
    _sair(app, 8)
    app.locator(".barra-inferior [aria-label='Dashboard']").click()
    app.locator(f"{TETOS} .faixa-pendente button", has_text="Salvar e continuar").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados && !d.carregando; }")
    outros = dados(app, "dashboard", "d.dados.categorias.find(c => c.categoria_macro?.id === 8)")
    confere(outros and outros["teto"] == 50, "Salvar e continuar navega e o Dashboard reflete", outros and outros["teto"])

    _abrir_tetos(app)
    _digitar(app, 2, "20000")
    _sair(app, 2)
    app.locator(f"{TETOS} [aria-label='Mês anterior']").click()
    app.locator(f"{TETOS} .faixa-pendente button", has_text="Descartar").click()
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"tetos\"]')).mesCarregado?.mes === 10")
    _carregado(app)
    confere(dados(app, "tetos", "d.rotuloMes") == nome_mes(-1) and dados(app, "tetos", "d.quantidadeAlterada") == 0,
            "Descartar navega para o mês pendente")
    confere(_ctx(app, 1) == "definido neste mês · gasto R$ 442,75", "gasto de referência do /dashboard", _ctx(app, 1))
    confere(_ctx(app, 5) == "definido neste mês · não gastar nada · gasto R$ 39,90", "teto 0 com gasto mostra os dois")
    confere(app.evaluate("async () => (await api.tetos(11, 2026))[1].herdado") is True, "nada gravado ao descartar")


def test_convite_do_dashboard_abre_os_tetos(app):
    store(app, "(s.trocarMes(8, 2026), true)")
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados?.mes === 8 && !d.carregando; }")
    convite = app.locator("[x-data='dashboard'] .convite")
    confere(visivel(convite) and visivel(convite.locator("button", has_text="Definir tetos")), 'convite com "Definir tetos"')
    convite.locator("button", has_text="Definir tetos").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'tetos'")
    _carregado(app)
    confere(dados(app, "tetos", "d.rotuloMes") == "Agosto 2026" and dados(app, "tetos", "d.linhas.every(l => l.original.valor === null)"),
            '"Definir tetos" abre a tela no mesmo mês')
