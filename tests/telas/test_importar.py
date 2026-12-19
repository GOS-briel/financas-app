# Importar fatura (ADRs 031 e 032) — migrado do roteiro da 12.6b (45 verificações).
#
# Sem PDF no repositório: os POSTs /fatura/importar (prévia e importação) são
# interceptados e passam a fatura FICTÍCIA pelo endpoint REAL (main.app, só com o leitor
# de PDF substituído), no MESMO banco do demo. A prévia calcula novos/já importados pela
# regra de verdade (ADR-010) e a importação grava de verdade. Da lista em diante, tudo
# usa a API do demo. O teste com a fatura real fica no fim (FATURA_PDF_PATH; pulado no CI).
import io
import re
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.policy import default
from unittest import mock

import pytest

import dados_ficticios as fatura
from apoio import SEM_SERVICE_WORKER, confere, dados, limpo, oculto, store, texto, visivel

pytestmark = [pytest.mark.telas, SEM_SERVICE_WORKER]  # ver apoio.SEM_SERVICE_WORKER

IMP = "[x-data='importar']"
N = len(fatura.LANCAMENTOS)


@dataclass
class Interceptacao:
    chamadas: list = field(default_factory=list)  # campos do formulário de cada POST
    vencimento: str | None = fatura.VENCIMENTO


def _campos(request) -> dict:
    tipo = request.headers["content-type"].encode()
    mensagem = BytesParser(policy=default).parsebytes(b"Content-Type: " + tipo + b"\r\n\r\n" + request.post_data_buffer)
    return {parte.get_param("name", header="content-disposition"): parte.get_content().strip()
            for parte in mensagem.iter_parts() if not parte.get_filename()}


@pytest.fixture
def importacao(app, frontend, demo):
    """Intercepta os POSTs de importação e os responde pelo endpoint real, com a fatura fictícia."""
    import main
    from app.db import inicializar

    estado = Interceptacao()
    origem = frontend.url.rstrip("/")

    def tratar(rota):
        campos = _campos(rota.request)
        estado.chamadas.append(campos)
        with mock.patch.object(main, "extrair_lancamentos", return_value=fatura.LANCAMENTOS), \
                mock.patch.object(main, "extrair_vencimento", return_value=estado.vencimento), \
                mock.patch.object(main, "extrair_total_fatura", return_value=fatura.TOTAL), \
                mock.patch.object(inicializar, "CAMINHO_BANCO", demo.banco):
            resposta = main.app.test_client().post(
                "/fatura/importar", content_type="multipart/form-data",
                data={"arquivo": (io.BytesIO(b"%PDF-ficticio"), "fatura.pdf"), **campos})
        rota.fulfill(status=resposta.status_code, body=resposta.get_data(),
                     headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": origem})

    app.route("**/fatura/importar", tratar)
    return estado


def _abrir(page):
    page.locator(".barra-inferior [aria-label='Importar fatura']").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'importar'")


def _escolher(page, nome="fatura.pdf", conteudo=b"%PDF-ficticio", tipo="application/pdf"):
    page.locator(f"{IMP} input[type=file]").set_input_files({"name": nome, "mimeType": tipo, "buffer": conteudo})


def _previa(page):
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"importar\"]'));"
                           " return !d.enviando && d.previa; }")
    visivel(page.locator(f"{IMP} .importar__competencia"))


def _lista_pronta(page):
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"importar\"]'));"
                           " return d.passo === 'categorizar' && !d.carregandoLista && d.total > 0; }")


def _item(page, descricao):
    return page.locator(f"{IMP} .item-importar").filter(
        has=page.locator(".lancamento__descricao", has_text=descricao)).first


def _barra(page):
    return texto(page.locator(f"{IMP} .importar__progresso p"))


def _imp(page, expressao):
    return dados(page, "importar", expressao)


def _importar(page):
    page.locator(f"{IMP} button", has_text=f"Importar {N} lançamentos").click()
    _lista_pronta(page)


def _contar_novembro(page):
    return page.evaluate("async () => (await api.lancamentos(11, 2026)).length")


def test_escolher_validacao_no_navegador_e_422(app, importacao):
    _abrir(app)
    confere(store(app, "s.telaAtiva") == "importar" and texto(app.locator(f"{IMP} h1")) == "Importar fatura"
            and _imp(app, "d.passo") == "escolher", "abre a tela")
    _escolher(app, "fatura.txt", b"texto", "text/plain")
    confere(_imp(app, "d.erroArquivo") == "Escolha o PDF da fatura (arquivo .pdf)." and not importacao.chamadas,
            "não-PDF recusado sem enviar")
    _escolher(app, "grande.pdf", bytes(6 * 1024 * 1024))
    confere(_imp(app, "d.erroArquivo") == "O arquivo tem 6 MB; o limite é 5 MB." and not importacao.chamadas,
            "acima de 5 MB recusado sem enviar", _imp(app, "d.erroArquivo"))
    confere(visivel(app.locator(f"{IMP} .importar__passo .erro-campo")), "erro visível")

    # 422: o PDF sem vencimento (o endpoint real responde pedir_do_usuario)
    importacao.vencimento = None
    _escolher(app)
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"importar\"]')).pedirMes")
    selects = app.locator(f"{IMP} .importar__mes select")
    confere(visivel(selects.first) and selects.nth(0).input_value() == str(store(app, "s.mes"))
            and selects.nth(1).input_value() == str(store(app, "s.ano")), "422: pede mês e ano")
    selects.nth(0).select_option("10")
    app.locator(f"{IMP} button", has_text="Ver prévia").click()
    _previa(app)
    ultima = importacao.chamadas[-1]
    confere(ultima.get("mes") == "10" and ultima.get("ano") == "2026" and ultima.get("simular") == "true",
            "422: reenvia com mes/ano e simular", ultima)
    confere(_imp(app, "d.textoCompetencia").endswith("(mês informado)"), '422: prévia com "(mês informado)"',
            _imp(app, "d.textoCompetencia"))
    app.locator(f"{IMP} button:visible", has_text="Escolher outro arquivo").click()
    confere(_imp(app, "d.passo") == "escolher" and _imp(app, "d.previa") is None and _imp(app, "d.competenciaInformada") is None,
            "Escolher outro arquivo volta ao passo 1")


def test_previa_nao_grava_e_importar(app, importacao):
    _abrir(app)
    antes = _contar_novembro(app)
    _escolher(app)
    _previa(app)
    ultima = importacao.chamadas[-1]
    confere(ultima.get("simular") == "true" and not ultima.get("mes"), "prévia pediu simular=true sem mes/ano", ultima)
    confere(texto(app.locator(f"{IMP} .importar__competencia")) == "Vencimento 10/11/2026 · compras de outubro · entra em Novembro 2026",
            "cabeçalho: vencimento · compras de · entra em", texto(app.locator(f"{IMP} .importar__competencia")))
    confere(texto(app.locator(f"{IMP} .importar__contagem")) == f"{N} novos · 0 já importados", "contagens")
    total = f"R$ {fatura.TOTAL:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    confere(texto(app.locator(f"{IMP} .importar__total")) == f"Total {total} · confere com a fatura", "total confere",
            texto(app.locator(f"{IMP} .importar__total")))
    confere(visivel(app.locator(f"{IMP} button", has_text=f"Importar {N} lançamentos")), "botão Importar N")
    confere(_contar_novembro(app) == antes, "prévia não gravou")

    revisao = store(app, "s.revisao")
    _importar(app)
    confere(_contar_novembro(app) == antes + N, f"importou: {N} gravados")
    confere(limpo(store(app, "s.aviso?.texto")) == f"{N} lançamentos importados" and store(app, "s.revisao") > revisao,
            "importou: aviso e revisao")
    confere(store(app, "s.importacaoEmAndamento?.mes") == 11 and store(app, "s.importacaoEmAndamento.vencimento") == fatura.VENCIMENTO,
            "competência em andamento no store")


def test_lista_barra_parcelas_e_sair_e_voltar(app, importacao):
    _abrir(app)
    _escolher(app)
    _previa(app)
    _importar(app)
    total, pendentes = _imp(app, "d.total"), _imp(app, "d.pendentes.length")
    confere(_barra(app) == f"{total - pendentes} de {total} categorizados" and total == N and pendentes == N,
            "barra X de N", (total, pendentes))
    confere(app.locator(f"{IMP} .item-importar").count() == pendentes, "lista só com os sem categoria")
    parcelas = _imp(app, "d.pendentes.filter(l => l.parcela_total).map(l => d.textoParcela(l))")
    confere(parcelas and all(re.fullmatch(r"Parcela \d+/\d+ · (última|falta 1|faltam \d+)", p) for p in parcelas)
            and {"Parcela 2/5 · faltam 3", "Parcela 5/5 · última", "Parcela 3/4 · falta 1"} <= set(parcelas),
            "texto de parcela", parcelas)
    descricoes = [texto(d) for d in app.locator(f"{IMP} .item-importar .lancamento__descricao").all()]
    confere(not any(re.search(r"Parcela \d+/\d+$", d) for d in descricoes) and "LOJA FICTICIA LTDA" in descricoes,
            "descrição sem o sufixo de parcela", descricoes)
    loja = _item(app, "LOJA ONLINE MARKETPLACE")
    confere(visivel(loja.locator(".sugestao")) and visivel(loja.locator(".sugestao button", has_text="Aceitar")),
            "sugestão visível com Aceitar")
    confere(visivel(_item(app, "APP DE TRANSPORTE").locator("button", has_text="Escolher categoria")),
            "sem sugestão: Escolher categoria")
    confere(visivel(app.locator(f"{IMP} button", has_text="Aceitar 1 sugestão")), "Aceitar N com a contagem")
    app.locator(".barra-inferior [aria-label='Dashboard']").click()
    app.locator(".barra-inferior [aria-label='Importar fatura']").click()
    _lista_pronta(app)
    confere(_imp(app, "d.passo") == "categorizar" and _imp(app, "d.pendentes.length") == pendentes, "sair e voltar retoma o passo 3")
    loja.locator(".sugestao button", has_text="Aceitar").click()
    app.wait_for_function("() => !Alpine.$data(document.querySelector('[x-data=\"importar\"]')).pendentes"
                          ".some(l => l.descricao === 'LOJA ONLINE MARKETPLACE')")
    confere(_barra(app) == f"1 de {total} categorizados", "Aceitar categoriza e a barra anda", _barra(app))


def test_seletor_compacto_criacao_e_409(app, importacao):
    _abrir(app)
    _escolher(app)
    _previa(app)
    _importar(app)
    item = _item(app, "APP DE TRANSPORTE")
    item.locator("button", has_text="Escolher categoria").click()
    icones = item.locator(".macro-icone")
    visivel(icones.first)
    confere(icones.count() == 8 and icones.nth(6).get_attribute("aria-label") == "Transporte",
            "seletor compacto com 8 ícones e aria-label")
    icones.nth(6).click()
    confere(visivel(item.locator(".pill", has_text="Combustível")), "pills da macro")
    item.locator(".pill--icone").click()
    confere(app.wait_for_function("() => document.activeElement?.matches(\".criar-sub input\")", timeout=3000) is not None,
            "criação: foco no nome")
    item.locator(".criar-sub input").fill("Aplicativo")
    item.locator(".criar-sub button", has_text="Criar e usar").click()
    app.wait_for_function("() => !Alpine.$data(document.querySelector('[x-data=\"importar\"]')).pendentes"
                          ".some(l => l.descricao === 'APP DE TRANSPORTE')")
    app_nov = app.evaluate("async () => (await api.lancamentos(11, 2026)).find(l => l.descricao === 'APP DE TRANSPORTE')")
    confere(app_nov["subcategoria_nome"] == "Aplicativo", "criar e usar categorizou")
    app_set = app.evaluate("async () => (await api.lancamentos(9, 2026)).find(l => l.descricao === 'APP DE TRANSPORTE')")
    confere((app_set["subcategoria_sugerida"] or {}).get("nome") == "Aplicativo", "ensinou: item igual em outro mês ganha a sugestão")

    alvo = _imp(app, "d.pendentes.find(l => !l.subcategoria_sugerida)")
    item = _item(app, alvo["descricao"])
    item.locator("button", has_text="Escolher categoria").click()
    item.locator(".macro-icone").nth(6).click()
    item.locator(".pill--icone").click()
    item.locator(".criar-sub input").fill("APLICATIVO")
    item.locator(".criar-sub button", has_text="Criar e usar").click()
    app.wait_for_function(f"() => !Alpine.$data(document.querySelector('[x-data=\"importar\"]')).pendentes.some(l => l.id === {alvo['id']})")
    categorizado = app.evaluate(f"async () => (await api.lancamentos(11, 2026)).find(l => l.id === {alvo['id']})")
    confere(categorizado["subcategoria_nome"] == "Aplicativo"
            and store(app, "s.categorias[6].subcategorias.filter(x => x.nome.toLowerCase() === 'aplicativo').length") == 1,
            "409: usa a existente e categoriza")


def test_aceitar_n_em_sequencia_com_falha_parcial(app, importacao):
    _abrir(app)
    _escolher(app)
    _previa(app)
    _importar(app)
    # Espiões (como no roteiro original): 3 sugestões injetadas, a 2ª falha, e mede-se
    # quantas requisições ficam em voo ao mesmo tempo
    escolhidos = app.evaluate("""() => {
        const d = Alpine.$data(document.querySelector('[x-data="importar"]'));
        const mercado = Alpine.store('app').categorias[0].subcategorias.find(s => s.nome === 'Mercado');
        const ids = d.pendentes.filter(l => !l.subcategoria_sugerida).slice(0, 3).map(l => l.id);
        const lanc = api.lancamentos, cat = api.categorizar;
        window.__espia = { emVoo: 0, max: 0, ordem: [], lanc, cat };
        api.lancamentos = async (...a) => (await lanc(...a)).map(l => (ids.includes(l.id) && l.subcategoria_id === null
            ? { ...l, subcategoria_sugerida: { id: mercado.id, nome: 'Mercado', categoria_macro_id: 1,
                                               categoria_macro_nome: 'Alimentação', confianca: 1 } } : l));
        api.categorizar = async (id, sub) => {
            const e = window.__espia; e.emVoo++; e.max = Math.max(e.max, e.emVoo); e.ordem.push(id);
            try {
                await new Promise(r => setTimeout(r, 40));
                if (id === ids[1]) throw Object.assign(new Error('500: falha simulada'), { status: 500 });
                return await cat(id, sub);
            } finally { e.emVoo--; }
        };
        return ids;
    }""")
    _imp(app, "d.carregarLista()")
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"importar\"]')).sugeridos.length === 4")
    # 3 injetadas + a LOJA ONLINE MARKETPLACE (sugestão semeada) = 4
    botao = app.locator(f"{IMP} button", has_text="Aceitar 4 sugestões")
    confere(visivel(botao), "Aceitar N mostra a contagem")
    botao.click()
    app.wait_for_function("() => !Alpine.$data(document.querySelector('[x-data=\"importar\"]')).aceitandoTodas")
    espia = app.evaluate("() => ({ max: window.__espia.max, ordem: window.__espia.ordem.length })")
    confere(espia["max"] == 1 and espia["ordem"] == 4, "em sequência (1 por vez)", espia)
    confere(_imp(app, "d.mensagem") == "3 de 4 sugestões aceitas. 1 falhou: confira o item marcado e tente de novo.",
            "mensagem de falha parcial", _imp(app, "d.mensagem"))
    falhou = app.locator(f"{IMP} .item-importar[data-id='{escolhidos[1]}'] .erro-campo")
    confere(visivel(falhou) and texto(falhou) == "Não categorizou: 500: falha simulada", "falha marcada no item")
    confere(app.locator(f"{IMP} .item-importar[data-id='{escolhidos[0]}']").count() == 0
            and app.locator(f"{IMP} .item-importar[data-id='{escolhidos[2]}']").count() == 0, "sucessos saíram da lista")
    app.evaluate("() => { api.lancamentos = window.__espia.lanc; api.categorizar = window.__espia.cat; }")


def test_terminar_depois_tudo_categorizado_e_ja_importada(app, importacao):
    _abrir(app)
    _escolher(app)
    _previa(app)
    _importar(app)
    store(app, "(s.trocarMes(9, 2026), true)")  # outro mês, para ver o Dashboard ir à competência
    app.locator(f"{IMP} button", has_text="Terminar depois").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    confere(store(app, "s.mes") == 11 and store(app, "s.importacaoEmAndamento") is not None,
            "Terminar depois: Dashboard da competência")
    app.locator(".barra-inferior [aria-label='Importar fatura']").click()
    _lista_pronta(app)
    confere(_imp(app, "d.passo") == "categorizar" and _imp(app, "d.pendentes.length") > 0, "voltar retoma de novo")

    # O resto categorizado pela API (como no roteiro original)
    app.evaluate("""async () => {
        const d = Alpine.$data(document.querySelector('[x-data="importar"]'));
        const sub = Alpine.store('app').categorias[0].subcategorias[0];
        for (const l of d.pendentes) await api.categorizar(l.id, sub.id);
        await d.carregarLista();
    }""")
    fim = app.locator(f"{IMP} .importar__fim")
    confere(visivel(fim) and texto(fim.locator("p")) == f"Tudo categorizado · {N} de {N}"
            and oculto(app.locator(f"{IMP} button", has_text="Aceitar")), "tudo categorizado")
    store(app, "(s.trocarMes(9, 2026), true)")
    fim.locator("button", has_text="Ver no Dashboard").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'dashboard'")
    confere(store(app, "s.mes") == 11 and store(app, "s.importacaoEmAndamento") is None,
            "Ver no Dashboard: mês da competência e encerra")

    app.locator(".barra-inferior [aria-label='Importar fatura']").click()
    confere(_imp(app, "d.passo") == "escolher", "depois de encerrar, começa do passo 1")
    _escolher(app)
    _previa(app)
    app.wait_for_function("() => Alpine.$data(document.querySelector('[x-data=\"importar\"]')).pendentesJaImportada !== null")
    confere(texto(app.locator(f"{IMP} .importar__contagem")) == f"0 novos · {N} já importados"
            and visivel(app.locator(f"{IMP} .importar__ja"))
            and oculto(app.locator(f"{IMP} button", has_text="Importar ")), "N = 0: já importada")
    confere(_imp(app, "d.pendentesJaImportada") == 0 and oculto(app.locator(f"{IMP} button", has_text="Categorizar os")),
            "N = 0 sem pendentes: sem atalho de categorizar")
    app.locator(f"{IMP} button", has_text="Ver no Histórico de Novembro 2026").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'historico'")
    confere(store(app, "s.mes") == 11, "Ver no Histórico do mês")


# ---------- Com a fatura REAL (FATURA_PDF_PATH; pulado no CI, ADR-024) ----------
def test_fatura_real_pelo_endpoint_de_verdade(app, fatura_teste):
    """As verificações da 12.6b ligadas aos números da fatura de teste (10/10/2026)."""
    _abrir(app)
    app.locator(f"{IMP} input[type=file]").set_input_files(str(fatura_teste))
    _previa(app)
    confere(texto(app.locator(f"{IMP} .importar__competencia")) == "Vencimento 10/10/2026 · compras de setembro · entra em Outubro 2026",
            "real: cabeçalho")
    confere(texto(app.locator(f"{IMP} .importar__contagem")) == "23 novos · 0 já importados", "real: contagens")
    confere(texto(app.locator(f"{IMP} .importar__total")) == "Total R$ 1.699,21 · confere com a fatura", "real: total confere")
    confere(visivel(app.locator(f"{IMP} button", has_text="Importar 23 lançamentos")), "real: botão Importar 23")
    app.locator(f"{IMP} button", has_text="Importar 23 lançamentos").click()
    _lista_pronta(app)
    # outubro do demo já tem 7 itens de fatura (2 sem categoria)
    confere(_barra(app) == "5 de 30 categorizados" and _imp(app, "d.pendentes.length") == 25, "real: barra 5 de 30")
    parcelas = _imp(app, "d.pendentes.filter(l => l.parcela_total).map(l => d.textoParcela(l))")
    confere(parcelas and all(re.fullmatch(r"Parcela \d+/\d+ · (última|falta 1|faltam \d+)", p) for p in parcelas),
            "real: texto de parcela")
    descricoes = [texto(d) for d in app.locator(f"{IMP} .item-importar .lancamento__descricao").all()]
    confere(not any(re.search(r"Parcela \d+/\d+$", d) for d in descricoes), "real: descrição sem o sufixo de parcela")
    app.locator(f"{IMP} button:visible", has_text="Importar outra fatura").click()
    app.locator(f"{IMP} input[type=file]").set_input_files(str(fatura_teste))
    _previa(app)
    confere(texto(app.locator(f"{IMP} .importar__contagem")) == "0 novos · 23 já importados", "real: N = 0 na segunda vez")
    app.locator(f"{IMP} button", has_text="Ver no Histórico de Outubro 2026").click()
    app.wait_for_function("() => Alpine.store('app').telaAtiva === 'historico'")
    confere(store(app, "s.mes") == 10, "real: Ver no Histórico de Outubro 2026")
