# Polimento da 12.10a (ADR-037): prazos do api.js (T2/M2), "Salvando…" e esqueleto só depois
# de ~300 ms (S2), teto zero, cores de alerta, recarga ao voltar do segundo plano, Enter no PC
#
# As requisições "paradas" ficam RETIDAS pela rota (sem responder) e o teste as solta ou derruba:
# assim o relógio do teste não depende de um atraso fixo dentro do handler.
import pytest

from apoio import (AGORA, SEM_SERVICE_WORKER, abrir_app, chega_a, confere, dados, limpo, oculto, store, texto,
                   visivel)

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]

REG = "[x-data='registrar']"
VALOR = "#registrar-valor"
SALVAR = f"{REG} .registrar button[type=submit]"
DASH = "[x-data='dashboard']"
TETOS = "[x-data='tetos']"
LARANJA_TEXTO = "rgb(168, 66, 10)"
LARANJA_FUNDO = "rgb(255, 241, 224)"
ENGRENAGEM = ".barra-inferior [title='Configurações']"
MENSAGEM_M2 = "Não deu para confirmar se salvou. Confira no Histórico antes de tentar de novo."


class Retida:
    """Retém (sem responder) as requisições que casam com o padrão e o método."""

    def __init__(self, page, padrao: str, metodo: str = "GET"):
        self.rotas = []
        self.metodo = metodo

        def tratar(rota):
            if rota.request.method == self.metodo:
                self.rotas.append(rota)
            else:
                rota.continue_()  # ex.: o OPTIONS do CORS

        self.page, self.padrao = page, padrao
        page.route(padrao, tratar)

    @property
    def quantas(self) -> int:
        return len(self.rotas)

    def soltar(self):
        self.page.unroute(self.padrao)
        for rota in self.rotas:
            try:
                rota.continue_()
            except Exception:  # noqa: BLE001 — a página pode já ter desistido do pedido
                pass
        self.rotas = []

    def derrubar(self):
        self.page.unroute(self.padrao)
        for rota in self.rotas:
            try:
                rota.abort()
            except Exception:  # noqa: BLE001
                pass
        self.rotas = []


def _abrir(page):
    page.locator(".barra-inferior__mais").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    visivel(page.locator(VALOR))


def _preencher(page, centavos="1000"):
    page.locator(VALOR).fill(centavos)
    page.locator(f"{REG} .macro").nth(0).click()
    page.locator(f"{REG} .pill", has_text="Mercado").first.click()


def _digitar_teto(page, macro: int, digitos: str):
    campo = page.locator(f"#teto-{macro}")
    campo.click()
    campo.press("Control+a")
    campo.press_sequentially(digitos)
    campo.blur()


def _prazos(page, **ms):
    for tipo, valor in ms.items():
        page.evaluate(f"() => {{ api.PRAZOS_MS.{tipo} = {valor}; }}")


def _contar_lancamentos(page) -> int:
    return page.evaluate("async () => (await api.lancamentos(11, 2026)).length")


# ---------- T2/M2: gravação que estoura o prazo ----------
def test_gravacao_que_estoura_o_prazo_avisa_sem_afirmar_nada(app):
    _abrir(app)
    _preencher(app)
    _prazos(app, gravacao=600)
    retida = Retida(app, "**/lancamentos", "POST")
    try:
        app.locator(SALVAR).click()
        confere(chega_a(app, "Alpine.$data(document.querySelector(\"[x-data='registrar']\")).erro", 5000),
                "o prazo estoura e a tela mostra o aviso")
        confere(dados(app, "registrar", "d.erro") == MENSAGEM_M2, "mensagem M2 completa", dados(app, "registrar", "d.erro"))
        confere(store(app, "s.telaAtiva") == "registrar", "continua no formulário")
        confere(limpo(app.locator(VALOR).input_value()) == "R$ 10,00", "o valor continua preenchido")
        confere(dados(app, "registrar", "d.subSelecionada?.nome") == "Mercado", "a categoria continua escolhida")
        confere(visivel(app.locator(f"{REG} button", has_text="Ver Histórico")), "botão Ver Histórico")
        confere(not app.locator(SALVAR).is_disabled(), "Salvar liberado de novo")
        app.locator(f"{REG} button:visible", has_text="Ver Histórico").click()
        app.wait_for_function("() => Alpine.store('app').telaAtiva === 'historico'")
        confere(store(app, "s.mes") == 11, "Ver Histórico abre o mês do gasto")
    finally:
        retida.derrubar()


def test_leitura_que_estoura_o_prazo_vira_erro_com_tentar_de_novo(app):
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados !== null && !d.carregando; }")
    _prazos(app, leitura=600)
    retida = Retida(app, "**/dashboard?**")
    try:
        app.locator(f"{DASH} [aria-label='Mês anterior']").click()
        confere(visivel(app.locator(f"{DASH} .dash-erro button", has_text="Tentar de novo"), timeout=5000),
                "leitura sem resposta: Tentar de novo")
        confere("O PC não respondeu a tempo" in texto(app.locator(".faixa-erro")), "faixa de erro explica",
                texto(app.locator(".faixa-erro")))
        retida.soltar()
        app.locator(f"{DASH} .dash-erro button").click()
        confere(chega_a(app, "Alpine.store('app').erroApi === null"), "Tentar de novo recupera")
    finally:
        retida.derrubar()


def test_prazo_nao_derruba_resposta_normal(app):
    # prazo curto, mas a API responde na hora: nada muda
    _prazos(app, leitura=3000, gravacao=3000)
    confere(app.evaluate("async () => (await api.categorias()).length") == 8, "leitura normal dentro do prazo")
    confere(app.evaluate("async () => { try { await api.tetos(11, 2026); return 'ok'; } catch (e) { return e.name; } }") == "ok",
            "sem falso alarme")


def test_gravacao_incerta_nos_tetos_para_a_fila_e_oferece_recarregar(app):
    app.locator(ENGRENAGEM).click()
    app.locator("[x-data='configuracoes'] .config__item", has_text="Tetos por categoria").click()
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"tetos\"]'));"
                          " return !d.carregando && d.linhas.length === 8; }")
    for macro in (1, 2):
        _digitar_teto(app, macro, "90000")
    _prazos(app, gravacao=600)
    retida = Retida(app, "**/tetos", "PUT")
    try:
        app.locator(f"{TETOS} form.tetos button[type=submit]").click()
        confere(chega_a(app, "Alpine.$data(document.querySelector(\"[x-data='tetos']\")).incerto", 5000), "tetos: dúvida")
        confere(retida.quantas == 1, "a fila parou no primeiro: não repete a espera", retida.quantas)
        linha = app.locator(f"{TETOS} li.teto").filter(has=app.locator("#teto-1"))
        confere(chega_a(app, "document.querySelector('#teto-1').closest('li').innerText"
                            ".includes('Recarregue os tetos antes de tentar de novo.')"),
                "mensagem manda recarregar os tetos", texto(linha))
        confere("Não salvou:" not in texto(linha), "a frase de prazo já é completa, sem prefixo", texto(linha))
        confere(visivel(app.locator(f"{TETOS} button:visible", has_text="Recarregar")), "botão Recarregar")
        retida.soltar()
        app.locator(f"{TETOS} button:visible", has_text="Recarregar").click()
        confere(chega_a(app, "!Alpine.$data(document.querySelector(\"[x-data='tetos']\")).incerto"), "Recarregar limpa a dúvida")
        confere(dados(app, "tetos", "d.linhas.find(l => l.id === 1).editado") == 90000, "o valor digitado continua")
    finally:
        retida.derrubar()


def test_apagar_sem_resposta_no_historico_recarrega_a_lista(app):
    app.evaluate("() => Alpine.store('app').trocarMes(10, 2026)")
    app.evaluate("() => Alpine.store('app').mostrarTela('historico')")
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"historico\"]'));"
                          " return d.dashboard !== null && !d.carregando && d.lancamentos.length > 0; }")
    dados(app, "historico", "(d.abertos = Object.fromEntries(d.grupos.map(g => [g.chave, true])), 1)")
    _prazos(app, gravacao=600)
    retida = Retida(app, "**/lancamentos/*", "DELETE")
    try:
        app.evaluate("() => { const d = Alpine.$data(document.querySelector('[x-data=\"historico\"]')); d.apagar(d.lancamentos[0]); }")
        confere(chega_a(app, "Alpine.$data(document.querySelector(\"[x-data='historico']\")).erroItem.incerto", 5000),
                "apagar sem resposta: dúvida")
        botao = app.locator("[x-data='historico'] button:visible", has_text="Ver Histórico")
        confere(visivel(botao), "no Histórico o Ver Histórico aparece")
        retida.soltar()
        botao.first.click()
        confere(chega_a(app, "!Alpine.$data(document.querySelector(\"[x-data='historico']\")).erroItem.incerto"),
                "Ver Histórico recarrega a lista (e limpa o aviso)")
    finally:
        retida.derrubar()


def test_criar_subcategoria_sem_resposta_pede_para_recarregar_as_categorias(app):
    _abrir(app)
    app.locator(f"{REG} .macro").nth(0).click()
    app.locator(f"{REG} .pill--icone").click()
    app.locator(f"{REG} .criar-sub input").fill("Padaria nova")
    _prazos(app, gravacao=600)
    retida = Retida(app, "**/subcategorias", "POST")
    try:
        app.locator(f"{REG} .criar-sub button", has_text="Criar e usar").click()
        confere(chega_a(app, "Alpine.$data(document.querySelector(\"[x-data='registrar']\")).erroCriarIncerto", 5000),
                "criar subcategoria: dúvida")
        confere("Recarregue as categorias antes de tentar de novo." in dados(app, "registrar", "d.erroCriar"),
                "mensagem manda recarregar as categorias")
        retida.soltar()
        app.locator(f"{REG} button:visible", has_text="Recarregar").click()
        confere(chega_a(app, "!Alpine.$data(document.querySelector(\"[x-data='registrar']\")).erroCriarIncerto"),
                "Recarregar limpa")
    finally:
        retida.derrubar()


def test_backup_sem_resposta_do_pedido_pede_para_recarregar_o_estado(page, frontend, demo):
    abrir_app(page, frontend)
    page.locator(ENGRENAGEM).click()
    page.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='configuracoes']\")).backup !== null")
    _prazos(page, gravacao=600)
    retida = Retida(page, "**/backup/executar", "POST")
    try:
        page.locator("[x-data='configuracoes'] .config__backup button.botao-primario").click()
        confere(chega_a(page, "Alpine.$data(document.querySelector(\"[x-data='configuracoes']\")).backupIncerto", 5000),
                "backup: dúvida")
        confere("Recarregue o estado do backup antes de tentar de novo." in dados(page, "configuracoes", "d.resultadoBackup"),
                "mensagem do backup")
        retida.soltar()
        page.locator("[x-data='configuracoes'] button:visible", has_text="Recarregar").click()
        confere(chega_a(page, "!Alpine.$data(document.querySelector(\"[x-data='configuracoes']\")).backupIncerto"), "limpa")
    finally:
        retida.derrubar()


# ---------- S2: "Salvando…" e esqueleto só depois de ~300 ms ----------
def test_salvando_so_depois_de_300ms_com_o_botao_bloqueado_na_hora(app):
    _abrir(app)
    _preencher(app)
    retida = Retida(app, "**/lancamentos", "POST")
    try:
        # clique + leitura no MESMO quadro: sem corrida com o relógio do teste
        antes = app.evaluate("""async () => {
            const botao = document.querySelector("[x-data='registrar'] .registrar button[type=submit]");
            window.__t0 = performance.now();
            botao.click();
            await Alpine.nextTick();
            return [botao.disabled, botao.textContent.trim()];
        }""")
        confere(antes == [True, "Salvar gasto"], "na hora: bloqueado, mas ainda 'Salvar gasto'", antes)
        app.wait_for_function("() => document.querySelector(\"[x-data='registrar'] .registrar button[type=submit]\")"
                              ".textContent.trim() === 'Salvando…'", timeout=3000)
        decorrido = app.evaluate("() => performance.now() - window.__t0")
        confere(250 <= decorrido <= 1500, "o texto muda só depois de ~300 ms", decorrido)
        retida.soltar()
        app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    finally:
        retida.derrubar()


def test_resposta_rapida_nunca_mostra_salvando(app):
    _abrir(app)
    _preencher(app)
    app.evaluate("""() => {
        window.__textos = new Set();
        const botao = document.querySelector("[x-data='registrar'] .registrar button[type=submit]");
        new MutationObserver(() => window.__textos.add(botao.textContent.trim()))
            .observe(botao, { childList: true, characterData: true, subtree: true });
    }""")
    app.locator(SALVAR).click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    confere("Salvando…" not in app.evaluate("() => [...window.__textos]"), "API rápida: nunca aparece Salvando…")


def test_esqueleto_so_depois_de_300ms_e_so_na_primeira_carga(page, frontend, demo):
    page.context.clock.set_fixed_time(AGORA)
    # Chega rápido (resposta imediata): o esqueleto nunca aparece
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
        window.__esqueletoVisto = 0;
        const olhar = () => document.querySelectorAll('.esqueleto').forEach((e) => {
            if (e.style.display !== 'none' && e.getClientRects().length > 0) window.__esqueletoVisto++;
        });
        new MutationObserver(olhar).observe(document.body, { subtree: true, attributes: true, childList: true });
    });""")
    page.goto(frontend.url)
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                           " return d.dados !== null && !d.carregando; }")
    page.wait_for_timeout(500)
    confere(page.evaluate("() => window.__esqueletoVisto") == 0, "carga rápida: o esqueleto nunca aparece")

    # Histórico pela primeira vez, com a API parada: só aparece depois de ~300 ms
    retida = Retida(page, "**/dashboard?**")
    try:
        page.evaluate("() => Alpine.store('app').mostrarTela('historico')")
        page.wait_for_timeout(100)
        confere(not page.locator("[x-data='historico'] .esqueleto").is_visible(), "aos 100 ms ainda não há esqueleto")
        confere(visivel(page.locator("[x-data='historico'] .esqueleto"), timeout=3000), "depois de ~300 ms o esqueleto aparece")
        confere(page.locator("[x-data='historico'] .esqueleto").get_attribute("aria-hidden") == "true",
                "esqueleto escondido de leitor de tela")
        retida.soltar()
        confere(oculto(page.locator("[x-data='historico'] .esqueleto"), timeout=5000), "some quando os dados chegam")
    finally:
        retida.derrubar()


@pytest.mark.parametrize("tela", ["tetos", "importar"])
def test_esqueleto_nas_outras_telas(app, tela):
    retida = Retida(app, "**/tetos?**") if tela == "tetos" else Retida(app, "**/lancamentos?**")
    try:
        if tela == "importar":
            # a lista de categorização só existe com uma importação em andamento
            app.evaluate("() => { Alpine.store('app').importacaoEmAndamento = { mes: 10, ano: 2026, vencimento: '2026-10-10' }; }")
        app.evaluate(f"() => Alpine.store('app').mostrarTela('{tela}')")
        confere(visivel(app.locator(f"[x-data='{tela}'] .esqueleto"), timeout=3000), f"{tela}: esqueleto depois de ~300 ms")
    finally:
        retida.derrubar()


def test_esqueleto_parado_com_movimento_reduzido(page, frontend, demo):
    page.emulate_media(reduced_motion="reduce")
    page.context.clock.set_fixed_time(AGORA)
    page.goto(frontend.url)
    estilo = page.evaluate("""() => {
        const e = document.querySelector('.esqueleto__linha');
        return getComputedStyle(e).animationName;
    }""")
    confere(estilo == "none", "prefers-reduced-motion: sem animação", estilo)
    page.emulate_media(reduced_motion="no-preference")
    estilo = page.evaluate("() => getComputedStyle(document.querySelector('.esqueleto__linha')).animationName")
    confere(estilo == "esqueleto-pulso", "sem a preferência: pulsa", estilo)
    duracao = page.evaluate("() => getComputedStyle(document.querySelector('.esqueleto__linha')).animationDuration")
    confere(duracao == "1.5s", "pulso de ~1,5 s", duracao)


# ---------- Teto zero ----------
def test_teto_zero_sem_gasto_diz_sem_gastos_permitidos(app):
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados !== null && !d.carregando; }")
    saude = app.locator(f"{DASH} .categoria").filter(has=app.locator(".categoria__nome", has_text="Saúde"))
    confere(texto(saude.locator(".categoria__valor")) == "Sem gastos permitidos", "teto zero sem gasto",
            texto(saude.locator(".categoria__valor")))
    confere(saude.locator(".barra").count() == 0, "sem barra")
    confere("%" not in texto(saude), "nunca '0% do teto'", texto(saude))
    confere(saude.locator(".categoria__valor").evaluate("e => getComputedStyle(e).color") != LARANJA_TEXTO,
            "sem gasto não é aviso")


# ---------- Cores de alerta ----------
def test_cores_de_alerta_sao_laranja_em_todos_os_lugares(app):
    cores = app.evaluate("""() => {
        const medir = (classe) => {
            const e = document.createElement('p');
            e.className = classe;
            document.body.append(e);
            const estilo = getComputedStyle(e);
            const r = [estilo.backgroundColor, estilo.color];
            e.remove();
            return r;
        };
        return { faixaAlerta: medir('faixa-alerta'), faixaPendente: medir('faixa-pendente'),
                 totalAlerta: medir('importar__total--alerta') };
    }""")
    confere(cores["faixaAlerta"] == [LARANJA_FUNDO, LARANJA_TEXTO], "faixa do cartão de Backup", cores["faixaAlerta"])
    confere(cores["faixaPendente"] == [LARANJA_FUNDO, LARANJA_TEXTO], "faixa de alterações não salvas", cores["faixaPendente"])
    confere(cores["totalAlerta"][1] == LARANJA_TEXTO, "total da fatura que não confere", cores["totalAlerta"])


# ---------- Enter no PC (comportamento atual, travado) ----------
def test_enter_salva_quando_completo_e_nao_faz_nada_quando_incompleto(app):
    _abrir(app)
    app.locator(VALOR).fill("500")
    app.locator(VALOR).press("Enter")
    app.wait_for_timeout(500)
    confere(store(app, "s.telaAtiva") == "registrar", "incompleto: Enter não salva")
    confere(_contar_lancamentos(app) == 0, "incompleto: nada gravado")
    _preencher(app, "1234")
    app.locator(VALOR).press("Enter")
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    confere(_contar_lancamentos(app) == 1, "completo: Enter salva (como sempre)")


# ---------- Recarga ao voltar do segundo plano ----------
OCULTAR = """() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
    document.dispatchEvent(new Event('visibilitychange'));
}"""
MOSTRAR = """() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
    document.dispatchEvent(new Event('visibilitychange'));
}"""


def _pedidos(page, trecho: str) -> list:
    lista = []
    page.on("request", lambda r: lista.append(r.url) if trecho in r.url and r.method == "GET" else None)
    return lista


def _voltar_do_segundo_plano(page, segundos_oculto=0.4):
    page.evaluate(OCULTAR)
    page.wait_for_timeout(int(segundos_oculto * 1000))
    page.evaluate(MOSTRAR)


def test_voltar_do_segundo_plano_recarrega_dashboard_e_ignora_troca_rapida(app):
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados !== null && !d.carregando; }")
    app.evaluate("() => { Alpine.store('app').segundosOcultoParaRecarregar = 0.3; }")
    pedidos = _pedidos(app, "/dashboard?")
    _voltar_do_segundo_plano(app, 0.05)  # troca rápida de app: nada
    app.wait_for_timeout(500)
    confere(len(pedidos) == 0, "troca rápida (abaixo do limite) não recarrega", pedidos)
    _voltar_do_segundo_plano(app, 0.5)
    app.wait_for_timeout(600)
    confere(len(pedidos) == 1, "voltou depois do limite: o Dashboard recarrega", pedidos)


def test_voltar_do_segundo_plano_com_o_pc_suspenso_mostra_o_erro_dentro_do_prazo(app):
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                          " return d.dados !== null && !d.carregando; }")
    app.evaluate("() => { Alpine.store('app').segundosOcultoParaRecarregar = 0.3; }")
    _prazos(app, leitura=700)
    retida = Retida(app, "**/dashboard?**")  # o PC "suspenso": a conexão fica pendurada
    try:
        _voltar_do_segundo_plano(app, 0.5)
        confere(visivel(app.locator(f"{DASH} .dash-erro button", has_text="Tentar de novo"), timeout=5000),
                "erro com Tentar de novo dentro do prazo")
        confere("não respondeu a tempo" in texto(app.locator(".faixa-erro")), "a faixa explica", texto(app.locator(".faixa-erro")))
    finally:
        retida.derrubar()


def test_voltar_do_segundo_plano_recarrega_historico_e_tetos_sem_perder_o_digitado(app):
    app.evaluate("() => { Alpine.store('app').segundosOcultoParaRecarregar = 0.3; }")
    app.evaluate("() => Alpine.store('app').mostrarTela('historico')")
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"historico\"]'));"
                          " return d.dashboard !== null && !d.carregando; }")
    pedidos = _pedidos(app, "/lancamentos?")
    _voltar_do_segundo_plano(app, 0.5)
    app.wait_for_timeout(600)
    confere(len(pedidos) == 1, "Histórico recarrega ao voltar", pedidos)

    app.locator(ENGRENAGEM).click()
    app.locator("[x-data='configuracoes'] .config__item", has_text="Tetos por categoria").click()
    app.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"tetos\"]'));"
                          " return !d.carregando && d.linhas.length === 8; }")
    _digitar_teto(app, 1, "90000")
    pedidos_tetos = _pedidos(app, "/tetos?")
    _voltar_do_segundo_plano(app, 0.5)
    app.wait_for_timeout(700)
    confere(len(pedidos_tetos) == 1, "Tetos recarrega ao voltar", pedidos_tetos)
    confere(dados(app, "tetos", "d.linhas.find(l => l.id === 1).editado") == 90000
            and dados(app, "tetos", "d.quantidadeAlterada") == 1, "o que foi digitado nos Tetos é preservado")


def test_voltar_do_segundo_plano_no_registrar_nao_recarrega_nem_apaga_o_formulario(app):
    _abrir(app)
    _preencher(app, "777")
    app.evaluate("() => { Alpine.store('app').segundosOcultoParaRecarregar = 0.3; }")
    pedidos = _pedidos(app, "/dashboard?")
    _voltar_do_segundo_plano(app, 0.5)
    app.wait_for_timeout(600)
    confere(len(pedidos) == 0, "Registrar: nenhuma recarga", pedidos)
    confere(limpo(app.locator(VALOR).input_value()) == "R$ 7,77", "o formulário continua preenchido")
