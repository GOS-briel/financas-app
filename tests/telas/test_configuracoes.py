# Configurações, aviso de versão e ponto (ADRs 029-v2 e 033) — migrado da 12.8a (15
# verificações) e da 12.7 (as 2 da engrenagem). Cartão de Backup (ADR-035) no fim.
import hashlib
import json
import tempfile
from datetime import timedelta

import pytest
import pyzipper

from apoio import AGORA, RAIZ_DO_REPOSITORIO, VERSAO_ATUAL, abrir_app, confere, oculto, store, texto, visivel
from demo_dashboard import SENHA_DEMO

pytestmark = pytest.mark.telas

ENGRENAGEM = ".barra-inferior [title='Configurações']"
AVISO = ".aviso--versao"
VERSAO_NOVA = "2099.01.01-1"
CARTAO_BACKUP = ".config__backup"
BOTAO_BACKUP = f"{CARTAO_BACKUP} button.botao-primario"
RESULTADO_BACKUP = f"{CARTAO_BACKUP} p[role='status'][aria-live]"


def _abrir_com_versao_nova(page, frontend, trocar_versao_sw):
    abrir_app(page, frontend)
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")
    page.wait_for_function("() => Alpine.store('app').pwa.versao !== null")
    trocar_versao_sw(VERSAO_NOVA)
    page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
    page.wait_for_function(f"() => Alpine.store('app').pwa.versaoNova === '{VERSAO_NOVA}'")


def test_engrenagem_abre_configuracoes(app):
    engrenagem = app.locator(ENGRENAGEM)
    confere(not engrenagem.is_disabled() and engrenagem.get_attribute("aria-label") == "Configurações", "engrenagem ativa")
    engrenagem.click()
    confere(store(app, "s.telaAtiva") == "configuracoes" and engrenagem.get_attribute("aria-current") == "page",
            "engrenagem abre Configurações")


def test_aviso_x_ponto_e_tela_de_configuracoes(page, frontend, demo, trocar_versao_sw):
    _abrir_com_versao_nova(page, frontend, trocar_versao_sw)
    confere(visivel(page.locator(AVISO)) and "Nova versão do app disponível" in texto(page.locator(AVISO)),
            "versão nova detectada e aviso aparece")
    confere(oculto(page.locator(".ponto-novidade")), "sem ponto enquanto o aviso está aberto")
    page.locator(f"{AVISO} [aria-label='Fechar aviso de versão nova']").click()
    confere(oculto(page.locator(AVISO)) and visivel(page.locator(".ponto-novidade")), "X fecha o aviso e mostra o ponto")
    engrenagem = page.locator(ENGRENAGEM)
    confere(engrenagem.get_attribute("aria-label") == "Configurações, nova versão disponível",
            "engrenagem anuncia a versão nova")
    engrenagem.click()
    tela = page.locator("[x-data='configuracoes']")
    visivel(tela.locator(".config__nova"))
    conteudo = texto(tela)
    confere(f"Versão do app {VERSAO_ATUAL}" in conteudo and "Nova versão disponível" in conteudo
            and visivel(tela.locator(".config__nova button", has_text="Atualizar")) and oculto(tela.locator("p", has_text="Em dia")),
            "Configurações: versão, Nova versão disponível e Atualizar", conteudo)
    confere(engrenagem.get_attribute("aria-current") == "page", "engrenagem com aria-current em Configurações")
    tela.locator(".config__item", has_text="Tetos por categoria").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'tetos'")
    confere(engrenagem.get_attribute("aria-current") == "page", "Tetos pelo hub, engrenagem continua ativa")


def test_aviso_espera_o_que_esta_em_andamento(page, frontend, demo, trocar_versao_sw):
    _abrir_com_versao_nova(page, frontend, trocar_versao_sw)
    confere(visivel(page.locator(AVISO)), "aviso aparece no Dashboard")
    page.locator(".barra-inferior__mais").click()
    page.wait_for_function("() => Alpine.store('app').telaAtiva === 'registrar'")
    page.locator("#registrar-valor").press_sequentially("12")
    confere(oculto(page.locator(AVISO)) and store(page, "s.telaAtiva") == "registrar", "com um gasto pela metade, o aviso espera")
    page.locator(".barra-inferior [aria-label='Dashboard']").click()
    confere(visivel(page.locator(AVISO)), "saiu do Registrar: o aviso volta")
    casos = {
        "Importar aberto": "(s.mostrarTela('importar'), true)",
        "importação em andamento": "(s.mostrarTela('dashboard'), s.importacaoEmAndamento = {mes: 10, ano: 2026, vencimento: null}, true)",
        "lançamento em edição": "(s.importacaoEmAndamento = null, s.lancamentoEmEdicao = {id: 1}, true)",
        "tetos alterados": "(s.lancamentoEmEdicao = null, s.alteracoesNaoSalvas = () => 1, true)",
    }
    for nome, expressao in casos.items():
        store(page, expressao)
        confere(oculto(page.locator(AVISO)), f"espera com {nome}")
    store(page, "(s.alteracoesNaoSalvas = () => 0, s.mostrarTela('dashboard'), true)")
    confere(visivel(page.locator(AVISO)), "sem nada em andamento, aparece")


# ---------- Cartão de Backup (ADR-035) ----------
# SEMPRE com o backup isolado do demo (ADR-036): cofre falso com SENHA_DEMO, logs/, pasta
# local e "Meu Drive" dentro do tmp_path do teste. Nunca o cofre real, o logs/ real ou o Drive.

def _foto_logs_reais():
    """O logs/ do repositório (na máquina de casa ele existe): nada dele pode mudar."""
    pasta = RAIZ_DO_REPOSITORIO / "logs"
    if not pasta.exists():
        return None
    return sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in pasta.iterdir())


@pytest.fixture
def logs_reais_intactos():
    antes = _foto_logs_reais()
    yield
    confere(_foto_logs_reais() == antes, "o logs/ real do repositório não mudou")


def _abrir_backup(page, frontend):
    abrir_app(page, frontend)
    page.locator(ENGRENAGEM).click()
    cartao = page.locator(CARTAO_BACKUP)
    visivel(cartao)
    # O cartão consulta GET /backup/status ao abrir a tela
    page.wait_for_function("() => Alpine.$data(document.querySelector(\"[x-data='configuracoes']\")).backup !== null")
    return cartao


def _fazer_backup(page):
    page.locator(BOTAO_BACKUP).click()
    confere(visivel(page.locator(BOTAO_BACKUP, has_text="Fazendo backup…")) and page.locator(BOTAO_BACKUP).is_disabled(),
            "enquanto roda: botão desabilitado com 'Fazendo backup…'")
    confere(visivel(page.locator(BOTAO_BACKUP, has_text="Fazer backup agora"), timeout=30000),
            "o backup termina e o botão volta")
    return texto(page.locator(RESULTADO_BACKUP))


def _zips(pasta):
    return sorted(p.name for p in pasta.glob("*.zip")) if pasta.exists() else []


def test_backup_nunca_feito(page, frontend, subir_demo, logs_reais_intactos):
    subir_demo()
    cartao = _abrir_backup(page, frontend)
    confere("Backup do banco" in texto(cartao) and visivel(cartao.locator("p", has_text="Nenhum backup feito ainda")),
            "sem status: 'Nenhum backup feito ainda'", texto(cartao))
    confere(oculto(cartao.locator(".faixa-alerta")), "sem alerta")
    confere(not page.locator(BOTAO_BACKUP).is_disabled(), "botão 'Fazer backup agora' disponível")
    confere(oculto(page.locator(RESULTADO_BACKUP)), "sem resultado antes de clicar")


def test_fazer_backup_agora(page, frontend, subir_demo, logs_reais_intactos):
    demo = subir_demo()
    cartao = _abrir_backup(page, frontend)
    resultado = _fazer_backup(page)
    confere(resultado == "Backup feito"
            and "texto-secundario" in (page.locator(RESULTADO_BACKUP).get_attribute("class") or ""),
            "resultado 'Backup feito', sem cor de erro", resultado)
    conteudo = texto(cartao)
    # Relógio do backup do demo = meio-dia de Brasília do HOJE, o mesmo do navegador
    confere("Último backup: hoje, 12:00" in conteudo and "Última cópia nova: hoje, 12:00" in conteudo,
            "linhas de último backup e de última cópia nova", conteudo)
    confere(oculto(cartao.locator(".faixa-alerta")), "sem alerta depois do sucesso")

    local = demo.pasta_backup / "local"
    drive = demo.pasta_backup / "Meu Drive" / "financas-backups"
    confere(len(_zips(local)) == 1 and _zips(local) == _zips(drive), "um zip na pasta local e o mesmo no 'Drive'",
            (_zips(local), _zips(drive)))
    nome = _zips(local)[0]
    confere(hashlib.sha256((local / nome).read_bytes()).digest() == hashlib.sha256((drive / nome).read_bytes()).digest(),
            "a cópia do 'Drive' é idêntica à local")
    with pyzipper.AESZipFile(local / nome) as arquivo:
        arquivo.setpassword(SENHA_DEMO.encode())
        confere(arquivo.namelist() == ["financas.db"] and arquivo.read("financas.db")[:16] == b"SQLite format 3\x00",
                "o zip abre com a senha do cofre falso e contém o banco do demo")


def test_backup_com_drive_indisponivel(page, frontend, subir_demo, logs_reais_intactos):
    demo = subir_demo("--backup-sem-drive")
    cartao = _abrir_backup(page, frontend)
    resultado = _fazer_backup(page)
    confere(resultado == "Backup só local: Drive indisponível"
            and "erro-campo" in (page.locator(RESULTADO_BACKUP).get_attribute("class") or ""),
            "resultado em cor de erro: só local", resultado)
    alerta = cartao.locator(".faixa-alerta")
    confere(visivel(alerta) and "Backup só local: Drive indisponível" in texto(alerta)
            and "Pasta do Drive não encontrada" in texto(alerta), "faixa de alerta com o motivo", texto(alerta))
    confere(len(_zips(demo.pasta_backup / "local")) == 1 and not (demo.pasta_backup / "Meu Drive").exists(),
            "a cópia ficou só na pasta local")


def test_backup_falha_sem_senha(page, frontend, subir_demo, logs_reais_intactos):
    demo = subir_demo("--backup-sem-senha")
    cartao = _abrir_backup(page, frontend)
    resultado = _fazer_backup(page)
    confere("A senha do backup não está configurada" in resultado
            and "erro-campo" in (page.locator(RESULTADO_BACKUP).get_attribute("class") or ""),
            "resultado em cor de erro: sem senha", resultado)
    alerta = cartao.locator(".faixa-alerta")
    confere(visivel(alerta) and "A senha do backup não está configurada" in texto(alerta), "faixa de alerta da falha")
    confere(visivel(cartao.locator("p", has_text="Nenhum backup feito ainda")), "nenhum backup com sucesso ainda")
    confere(_zips(demo.pasta_backup / "local") == [] and _zips(demo.pasta_backup / "Meu Drive" / "financas-backups") == [],
            "nenhum zip criado")


def test_backup_atrasado(page, frontend, subir_demo, logs_reais_intactos):
    quando = (AGORA - timedelta(days=5)).isoformat(timespec="seconds")

    def status_antigo(pasta_backup):
        (pasta_backup / "logs").mkdir()
        tentativa = {"quando": quando, "ok": True, "erro": None, "so_local": False, "sem_mudancas": False, "manual": False}
        (pasta_backup / "logs" / "backup-status.json").write_text(json.dumps({
            "versao": 1, "ultima_tentativa": tentativa,
            "ultimo_sucesso": {"quando": quando, "sem_mudancas": False},
            "ultima_copia": {"quando": quando, "arquivo": "financas-2026-11-14-120000.zip", "tamanho": 1, "hash_banco": "x"},
        }), encoding="utf-8")

    subir_demo(preparar=status_antigo)
    cartao = _abrir_backup(page, frontend)
    alerta = cartao.locator(".faixa-alerta")
    confere(visivel(alerta) and "O backup não roda há mais de 3 dias." in texto(alerta), "alerta de atraso", texto(cartao))
    confere("Último backup: 14/11, 12:00" in texto(cartao) and "Última cópia nova: 14/11, 12:00" in texto(cartao),
            "datas do último backup (5 dias antes)", texto(cartao))


def test_backup_nao_mostra_caminhos(page, frontend, subir_demo, logs_reais_intactos):
    demo = subir_demo("--backup-sem-drive")  # o caso com mais texto: resultado, alerta e detalhe
    _abrir_backup(page, frontend)
    _fazer_backup(page)
    tela = texto(page.locator("[x-data='configuracoes']"))
    proibidos = [str(demo.pasta_backup), str(demo.pasta_backup.parent),
                 tempfile.gettempdir(), str(RAIZ_DO_REPOSITORIO), ".zip", "financas-", "Meu Drive", "backup-status"]
    achados = [p for p in proibidos if p and p.lower() in tela.lower()]
    confere(not achados, "nenhum caminho, nome de arquivo ou pasta na tela", achados)
