# Backup do banco (ADR-035): cópia, zip trancado, teste F1, retenção, trava e status.
#
# Só bancos temporários, cofre falso e pastas temporárias (fixtures autouse em conftest.py):
# nenhum teste toca o banco real, o Drive real, o cofre real do Windows ou a pasta logs/.

import errno
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta

import pyzipper
import pytest

from app import backup
from app.db import inicializar

SENHA_DE_TESTE = "senha-de-teste-bem-longa-123"  # a mesma que o conftest.py grava no cofre falso


@pytest.fixture
def banco_com_dados(banco_temporario, lancamento_manual):
    lancamento_manual(descricao="COMPRA SECRETA DO TESTE", valor=12.5)
    lancamento_manual(descricao="OUTRA COMPRA", valor=30.0, data="2026-10-21")
    return banco_temporario


@pytest.fixture
def config(config_backup, banco_com_dados, relogio):
    return config_backup


def zips(pasta):
    return sorted(p.name for p in pasta.glob("financas-*.zip"))


def hash_do(arquivo):
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


# ---------- Cópia e zip ----------

def test_backup_cria_zip_trancado_que_abre_com_a_senha(config):
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["ok"] and not resultado["sem_mudancas"] and not resultado["so_local"]
    local = zips(config.local)
    assert len(local) == 1
    assert zips(config.drive) == local
    assert hash_do(config.local / local[0]) == hash_do(config.drive / local[0])
    # nenhuma sobra: .parcial, pastas temporárias
    assert not list(config.local.glob("*.parcial")) and not list(config.drive.glob("*.parcial"))
    with pyzipper.AESZipFile(config.local / local[0]) as zip_:
        assert zip_.namelist() == ["financas.db"]
        with pytest.raises(RuntimeError):
            zip_.setpassword(b"senha errada")
            zip_.read("financas.db")
        zip_.setpassword(SENHA_DE_TESTE.encode())
        assert zip_.read("financas.db").startswith(b"SQLite format 3")


def test_zip_nao_deixa_o_conteudo_em_claro(config):
    backup.executar_backup(config, forcar=True)
    bruto = (config.local / zips(config.local)[0]).read_bytes()
    assert b"SQLite format" not in bruto
    assert b"COMPRA SECRETA DO TESTE" not in bruto


def test_origem_nao_e_alterada_e_a_pasta_temporaria_some(config, pasta_temp_monitorada):
    antes = hash_do(config.banco)
    backup.executar_backup(config, forcar=True)
    assert hash_do(config.banco) == antes
    assert not list(pasta_temp_monitorada.glob("financas_*"))


def test_backup_nunca_usa_o_banco_real(config):
    real = backup.RAIZ / "backend" / "app" / "db" / "financas.db"
    assert config.banco.resolve() != real.resolve()
    assert inicializar.CAMINHO_BANCO.resolve() != real.resolve()


def test_copia_e_consistente_mesmo_com_outra_conexao_escrevendo(config):
    """O app pode estar gravando: a cópia traz só o que já foi confirmado (commit)."""
    import sqlite3
    escritor = sqlite3.connect(config.banco, isolation_level=None)
    try:
        escritor.execute("BEGIN IMMEDIATE")
        escritor.execute("INSERT INTO lancamentos (data, descricao, valor, origem, criado_em) "
                         "VALUES ('2026-10-22', 'NAO CONFIRMADO', 1, 'manual', '2026-10-22T12:00:00')")
        backup.executar_backup(config, forcar=True)
    finally:
        escritor.execute("ROLLBACK")
        escritor.close()
    pasta = config.local.parent / "conferencia"
    with pyzipper.AESZipFile(config.local / zips(config.local)[0]) as zip_:
        zip_.setpassword(SENHA_DE_TESTE.encode())
        zip_.extract("financas.db", pasta)
    conexao = sqlite3.connect(pasta / "financas.db")
    try:
        assert conexao.execute("SELECT count(*) FROM lancamentos").fetchone()[0] == 2
    finally:
        conexao.close()


def test_copia_do_banco_e_pela_api_de_backup_do_sqlite_e_so_leitura():
    import inspect
    codigo = inspect.getsource(backup._copiar_banco)
    assert ".backup(" in codigo and "mode=ro" in codigo
    assert "copyfile" not in codigo and "copy2" not in codigo


def test_banco_com_dados_novos_gera_copia_nova(config, relogio, lancamento_manual):
    backup.executar_backup(config)
    lancamento_manual(descricao="GASTO NOVO", valor=1.0)
    relogio.avancar(minutes=5)
    resultado = backup.executar_backup(config)
    assert not resultado["sem_mudancas"]
    assert len(zips(config.local)) == 1  # mesmo dia: fica só a última
    assert zips(config.drive) == zips(config.local)


def test_diaria_sem_mudancas_nao_gera_arquivo_novo(config, relogio):
    backup.executar_backup(config)
    unico = zips(config.local)
    relogio.avancar(days=1)
    resultado = backup.executar_backup(config)
    assert resultado["sem_mudancas"] and resultado["mensagem"] == "Backup feito (sem mudanças)"
    assert zips(config.local) == unico
    tela = backup.status_para_tela(config)
    assert tela["sem_mudancas"] is True and tela["situacao"] == "ok"


def test_manual_sempre_gera_copia_nova_e_fica_so_a_ultima_do_dia(config, relogio):
    backup.executar_backup(config, forcar=True)
    primeira = zips(config.local)
    relogio.avancar(minutes=10)
    resultado = backup.executar_backup(config, forcar=True)
    assert not resultado["sem_mudancas"]
    segunda = zips(config.local)
    assert len(segunda) == 1 and segunda != primeira
    assert zips(config.drive) == segunda


def test_cada_dia_com_mudanca_guarda_uma_copia(config, relogio, lancamento_manual):
    for dia in range(3):
        lancamento_manual(descricao=f"GASTO {dia}", valor=1.0 + dia)
        backup.executar_backup(config)
        relogio.avancar(days=1)
    assert len(zips(config.local)) == 3


# ---------- Teste F1 (a cópia só vale se abrir e conferir) ----------

def _zip_com(config, destino, conteudo_db: bytes):
    with pyzipper.AESZipFile(destino, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as z:
        z.setpassword(SENHA_DE_TESTE.encode())
        z.setencryption(pyzipper.WZ_AES, nbits=256)
        z.writestr("financas.db", conteudo_db)


def test_f1_reprova_zip_com_banco_corrompido_e_preserva_a_copia_valida(config, relogio, monkeypatch, lancamento_manual):
    backup.executar_backup(config, forcar=True)
    valida = zips(config.local)
    lancamento_manual(descricao="OUTRO", valor=2.0)
    relogio.avancar(days=1)
    monkeypatch.setattr(backup, "_criar_zip", lambda banco, destino, senha: _zip_com(config, destino, b"isto nao e sqlite" * 100))
    with pytest.raises(backup.ErroBackup, match="não abriu"):
        backup.executar_backup(config, forcar=True)
    assert zips(config.local) == valida and zips(config.drive) == valida
    assert not list(config.local.glob("*.parcial"))
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "falhou" and tela["alerta"] is True
    assert tela["ultima_verificacao"] is not None  # o último sucesso continua sendo o antigo


def test_f1_reprova_contagem_diferente(config, monkeypatch, tmp_path):
    def zip_com_menos_linhas(banco, destino, senha):
        menor = tmp_path / "menor.db"
        backup._copiar_banco(config.banco, menor)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(menor)) as conexao, conexao:
            conexao.execute("DELETE FROM lancamentos")
        _zip_com(config, destino, menor.read_bytes())

    monkeypatch.setattr(backup, "_criar_zip", zip_com_menos_linhas)
    with pytest.raises(backup.ErroBackup, match="não confere"):
        backup.executar_backup(config, forcar=True)
    assert zips(config.local) == [] and zips(config.drive) == []


def test_f1_reprova_senha_errada(config):
    backup.executar_backup(config, forcar=True)
    arquivo = config.local / zips(config.local)[0]
    with pytest.raises(backup.ErroBackup):
        backup.verificar_zip(arquivo, "outra-senha-qualquer-123456", {})


def test_limpeza_nao_roda_quando_a_copia_nova_reprova(config, relogio, monkeypatch):
    antigos = [config.local / f"financas-2026-0{m}-15-120000.zip" for m in (1, 2, 3)]
    config.local.mkdir()
    for arquivo in antigos:
        arquivo.write_bytes(b"x")
    chamadas = []
    monkeypatch.setattr(backup, "aplicar_retencao", lambda *a, **k: chamadas.append(1) or [])
    monkeypatch.setattr(backup, "_criar_zip", lambda banco, destino, senha: _zip_com(config, destino, b"lixo" * 50))
    with pytest.raises(backup.ErroBackup):
        backup.executar_backup(config, forcar=True)
    assert chamadas == [] and all(a.exists() for a in antigos)


# ---------- Falhas com mensagem clara ----------

def test_senha_nao_configurada(config, backup_isolado):
    backup_isolado.senhas.clear()
    with pytest.raises(backup.ErroBackup, match="senha do backup não está configurada"):
        backup.executar_backup(config, forcar=True)
    assert not config.local.exists() or zips(config.local) == []
    assert backup.status_para_tela(config)["situacao"] == "falhou"


def test_cofre_indisponivel_da_mensagem_clara_sem_vazar_o_erro_original(config, backup_isolado, monkeypatch):
    def quebra(*a):
        raise RuntimeError("detalhe interno que não deve aparecer")

    monkeypatch.setattr(backup_isolado, "get_password", quebra)
    with pytest.raises(backup.ErroBackup, match="Gerenciador de Credenciais") as erro:
        backup.executar_backup(config, forcar=True)
    assert "detalhe interno" not in str(erro.value)


def test_pasta_local_nao_definida(config):
    config.local = None
    with pytest.raises(backup.ErroBackup, match="FINANCAS_BACKUP_LOCAL"):
        backup.executar_backup(config, forcar=True)


def test_banco_inexistente(config):
    config.banco = config.banco.parent / "nao-existe.db"
    with pytest.raises(backup.ErroBackup, match="não foi encontrado"):
        backup.executar_backup(config, forcar=True)


def test_disco_cheio_no_local(config, monkeypatch):
    def cheio(banco, destino, senha):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(backup, "_criar_zip", cheio)
    with pytest.raises(backup.ErroBackup, match="Sem espaço em disco na pasta local"):
        backup.executar_backup(config, forcar=True)
    assert not list(config.local.glob("*.parcial"))


def test_erro_inesperado_vira_mensagem_generica_e_fica_no_status(config, monkeypatch):
    monkeypatch.setattr(backup, "_copiar_banco", lambda o, d: 1 / 0)
    with pytest.raises(backup.ErroBackup, match="Erro inesperado"):
        backup.executar_backup(config, forcar=True)
    assert backup.status_para_tela(config)["situacao"] == "falhou"


# ---------- Drive indisponível: guarda o local e avisa ----------

def test_drive_ausente_guarda_so_local_e_avisa(config):
    config.drive = config.drive.parent.parent / "G_que_nao_existe" / "Meu Drive" / "financas-backups"
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["so_local"] and "Drive" in resultado["mensagem"]
    assert len(zips(config.local)) == 1
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "so_local" and tela["alerta"] is True
    assert tela["mensagem"] == "Backup só local: Drive indisponível"
    assert "Google Drive" in tela["detalhe"]
    assert tela["ultima_copia"] is not None


def test_drive_nao_definido_tambem_e_so_local(config):
    config.drive = None
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["so_local"]
    assert "FINANCAS_BACKUP_DRIVE" in backup.status_para_tela(config)["detalhe"]


def test_pasta_do_drive_e_criada_se_o_meu_drive_existe(config):
    assert not config.drive.exists()
    backup.executar_backup(config, forcar=True)
    assert config.drive.is_dir() and len(zips(config.drive)) == 1


def test_disco_cheio_no_drive(config, monkeypatch):
    def cheio(origem, destino):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(backup.shutil, "copyfile", cheio)
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["so_local"] and len(zips(config.local)) == 1
    assert "Sem espaço em disco no Drive" in backup.status_para_tela(config)["detalhe"]


def test_drive_volta_e_recebe_a_copia_que_faltava(config, relogio):
    drive = config.drive
    config.drive = None
    backup.executar_backup(config)  # só local
    config.drive = drive
    relogio.avancar(days=1)
    resultado = backup.executar_backup(config)  # banco igual: só confere e completa o Drive
    assert resultado["sem_mudancas"] and not resultado["so_local"]
    assert zips(config.drive) == zips(config.local)


# ---------- Escrita segura (.parcial) ----------

def test_drive_so_ve_o_nome_definitivo_depois_de_pronto(config, monkeypatch):
    copiar = backup.shutil.copyfile
    nomes_durante_a_copia = []

    def espia(origem, destino):
        nomes_durante_a_copia.append(os.fspath(destino))
        resultado = copiar(origem, destino)
        # no meio do caminho (arquivo gravado, ainda sem renomear) não existe nome válido no Drive
        assert zips(config.drive) == []
        return resultado

    monkeypatch.setattr(backup.shutil, "copyfile", espia)
    backup.executar_backup(config, forcar=True)
    assert nomes_durante_a_copia and nomes_durante_a_copia[0].endswith(".zip.parcial")
    assert len(zips(config.drive)) == 1


def test_falha_no_meio_nao_deixa_arquivo_com_nome_valido_nem_parcial(config, monkeypatch):
    def quebra_no_meio(banco, destino, senha):
        destino.write_bytes(b"meio do zip")
        raise OSError(errno.EIO, "erro de leitura")

    monkeypatch.setattr(backup, "_criar_zip", quebra_no_meio)
    with pytest.raises(backup.ErroBackup):
        backup.executar_backup(config, forcar=True)
    assert zips(config.local) == [] and not list(config.local.glob("*.parcial"))


def test_falha_na_copia_para_o_drive_nao_deixa_parcial(config, monkeypatch):
    def quebra(origem, destino):
        destino.write_bytes(b"meio")
        raise OSError(errno.EIO, "erro de rede")

    monkeypatch.setattr(backup.shutil, "copyfile", quebra)
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["so_local"]
    assert not list(config.drive.glob("*"))


def test_cada_copia_no_drive_e_conferida_pelo_hash(config, monkeypatch):
    def copia_corrompida(origem, destino):
        destino.write_bytes(b"outra coisa")

    monkeypatch.setattr(backup.shutil, "copyfile", copia_corrompida)
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["so_local"]
    assert zips(config.drive) == []


# ---------- Retenção ----------

def _nome(dia: datetime) -> str:
    return f"financas-{dia:%Y-%m-%d-%H%M%S}.zip"


def test_retencao_30_diarias_mais_1_por_mes_em_12_meses(tmp_path):
    pasta = tmp_path / "r"
    pasta.mkdir()
    inicio = datetime(2025, 11, 1, 20, 0, 0)
    hoje = datetime(2026, 12, 17, 20, 0, 0)
    dia = inicio
    while dia <= hoje:
        (pasta / _nome(dia)).write_bytes(b"x")
        dia += timedelta(days=1)
    (pasta / _nome(hoje.replace(hour=9))).write_bytes(b"x")  # mais velha no MESMO dia
    (pasta / "notas.txt").write_text("não é cópia")
    removidas = backup.aplicar_retencao(pasta, hoje.date())

    ficaram = {p.name for p in pasta.glob("financas-*.zip")}
    esperadas = set()
    for n in range(30):  # últimos 30 dias com cópia (um por dia: a mais recente)
        esperadas.add(_nome(hoje - timedelta(days=n)))
    for ano, mes, ultimo in [(2026, 1, 31), (2026, 2, 28), (2026, 3, 31), (2026, 4, 30), (2026, 5, 31),
                             (2026, 6, 30), (2026, 7, 31), (2026, 8, 31), (2026, 9, 30), (2026, 10, 31),
                             (2026, 11, 30)]:
        esperadas.add(_nome(datetime(ano, mes, ultimo, 20, 0, 0)))
    assert ficaram == esperadas
    assert _nome(hoje.replace(hour=9)) in removidas  # no mesmo dia, só a última
    assert _nome(datetime(2025, 12, 31, 20, 0, 0)) in removidas  # 13 meses atrás: fora
    assert (pasta / "notas.txt").exists()  # nunca mexe no que não é cópia


def test_retencao_nunca_apaga_a_copia_mais_recente(tmp_path):
    pasta = tmp_path / "r"
    pasta.mkdir()
    velha = pasta / _nome(datetime(2020, 1, 1, 10, 0, 0))
    velha.write_bytes(b"x")
    assert backup.aplicar_retencao(pasta, date(2026, 12, 17)) == []
    assert velha.exists()


def test_retencao_remove_parcial_antigo_e_preserva_o_recente(tmp_path):
    pasta = tmp_path / "r"
    pasta.mkdir()
    antigo = pasta / "financas-2026-10-01-100000.zip.parcial"
    recente = pasta / "financas-2026-10-02-100000.zip.parcial"
    antigo.write_bytes(b"x")
    recente.write_bytes(b"x")
    velho = time.time() - 3600
    os.utime(antigo, (velho, velho))
    backup.aplicar_retencao(pasta, date(2026, 10, 22))
    assert not antigo.exists() and recente.exists()


def test_retencao_roda_no_local_e_no_drive_depois_de_conferir(config, relogio):
    for pasta in (config.local, config.drive):
        pasta.mkdir(parents=True, exist_ok=True)
        for n in range(35):  # 35 dias de cópias velhas (2024)
            (pasta / _nome(datetime(2024, 1, 1, 10, 0, 0) + timedelta(days=n))).write_bytes(b"x")
    backup.executar_backup(config, forcar=True)
    for pasta in (config.local, config.drive):
        nomes = zips(pasta)
        assert len(nomes) == 30  # a nova + as 29 mais recentes das velhas
        assert _nome(datetime(2024, 1, 1, 10, 0, 0)) not in nomes  # as mais antigas saíram dos dois
        assert any(n.startswith("financas-2026-10-22") for n in nomes)


# ---------- Trava ----------

def test_segundo_backup_ao_mesmo_tempo_e_recusado(config):
    trava = backup.Trava(config.arquivo_trava).adquirir()
    try:
        with pytest.raises(backup.BackupEmAndamento):
            backup.executar_backup(config, forcar=True)
        assert backup.status_para_tela(config)["estado"] == "em_andamento"
        assert backup.ler_status(config.arquivo_status) == {}  # recusa não suja o status
    finally:
        trava.liberar()
    assert backup.status_para_tela(config)["estado"] == "parado"


def test_trava_de_processo_que_nao_existe_mais_e_removida(config):
    morto = subprocess.Popen([sys.executable, "-c", "pass"])
    morto.wait()
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text(json.dumps({"pid": morto.pid, "inicio": time.time(), "token": "velha"}))
    backup.executar_backup(config, forcar=True)
    assert not config.arquivo_trava.exists()
    assert "trava abandonada removida" in config.arquivo_log.read_text(encoding="utf-8")


def test_trava_com_mais_de_10_minutos_e_abandonada_mesmo_com_processo_vivo(config):
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text(json.dumps({"pid": os.getpid(), "inicio": time.time() - 601, "token": "velha"}))
    backup.executar_backup(config, forcar=True)  # não trava
    assert "trava abandonada removida" in config.arquivo_log.read_text(encoding="utf-8")


def test_trava_recente_de_processo_vivo_nao_e_abandonada(config):
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text(json.dumps({"pid": os.getpid(), "inicio": time.time() - 30, "token": "viva"}))
    with pytest.raises(backup.BackupEmAndamento):
        backup.executar_backup(config, forcar=True)
    assert config.arquivo_trava.exists()


def test_trava_vazia_recente_espera_e_vazia_antiga_e_abandonada(config):
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text("")
    with pytest.raises(backup.BackupEmAndamento):  # outro processo pode estar escrevendo agora
        backup.executar_backup(config, forcar=True)
    velho = time.time() - 700
    os.utime(config.arquivo_trava, (velho, velho))
    backup.executar_backup(config, forcar=True)


def test_liberar_so_remove_a_propria_trava(config):
    primeira = backup.Trava(config.arquivo_trava).adquirir()
    outra = backup.Trava(config.arquivo_trava)  # nunca adquiriu
    outra.liberar()
    assert config.arquivo_trava.exists()
    primeira.liberar()
    assert not config.arquivo_trava.exists()


def test_processo_existe_para_vivo_e_morto():
    assert backup.processo_existe(os.getpid())
    morto = subprocess.Popen([sys.executable, "-c", "pass"])
    morto.wait()
    assert not backup.processo_existe(morto.pid)


def test_trava_e_liberada_mesmo_quando_o_backup_falha(config, backup_isolado):
    backup_isolado.senhas.clear()
    with pytest.raises(backup.ErroBackup):
        backup.executar_backup(config, forcar=True)
    assert not config.arquivo_trava.exists()


def test_segundo_plano_trava_na_hora_e_libera_no_fim(config, monkeypatch):
    liberar = threading.Event()
    original = backup._fazer_backup

    def lento(*args):
        liberar.wait(10)
        return original(*args)

    monkeypatch.setattr(backup, "_fazer_backup", lento)
    backup.iniciar_em_segundo_plano(config)
    assert backup.status_para_tela(config)["estado"] == "em_andamento"
    with pytest.raises(backup.BackupEmAndamento):
        backup.iniciar_em_segundo_plano(config)
    liberar.set()
    for _ in range(100):
        if backup.status_para_tela(config)["estado"] == "parado":
            break
        time.sleep(0.05)
    tela = backup.status_para_tela(config)
    assert tela["estado"] == "parado" and tela["situacao"] == "ok"


# ---------- Arquivo de status ----------

def test_status_e_gravado_por_troca_e_nao_deixa_temporario(tmp_path):
    arquivo = tmp_path / "s" / "backup-status.json"
    backup.gravar_status(arquivo, {"a": 1})
    backup.gravar_status(arquivo, {"a": 2})
    assert backup.ler_status(arquivo) == {"a": 2}
    assert sorted(p.name for p in arquivo.parent.iterdir()) == ["backup-status.json"]


def test_status_antigo_sobrevive_se_a_gravacao_nova_quebrar(tmp_path, monkeypatch):
    arquivo = tmp_path / "backup-status.json"
    backup.gravar_status(arquivo, {"a": 1})

    def quebra(*a, **k):
        raise OSError(errno.ENOSPC, "cheio")

    monkeypatch.setattr(backup.json, "dump", quebra)
    with pytest.raises(OSError):
        backup.gravar_status(arquivo, {"a": 2})
    assert backup.ler_status(arquivo) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["backup-status.json"]


def test_status_usa_os_replace_e_tenta_de_novo_se_o_arquivo_esta_em_uso(tmp_path, monkeypatch):
    arquivo = tmp_path / "backup-status.json"
    trocar = os.replace
    tentativas = []

    def em_uso(origem, destino):
        tentativas.append(1)
        if len(tentativas) < 3:
            raise PermissionError("em uso")
        return trocar(origem, destino)

    monkeypatch.setattr(backup.os, "replace", em_uso)
    backup.gravar_status(arquivo, {"a": 1})
    assert len(tentativas) == 3 and backup.ler_status(arquivo) == {"a": 1}


def test_status_ilegivel_vira_vazio(tmp_path):
    arquivo = tmp_path / "s.json"
    arquivo.write_text("{ quebrado")
    assert backup.ler_status(arquivo) == {}
    assert backup.ler_status(tmp_path / "nao-existe.json") == {}


# ---------- O que a tela mostra ----------

def test_status_nunca_rodou(config):
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "nunca" and tela["alerta"] is False and tela["ultima_verificacao"] is None


def test_status_ok_nao_e_alerta(config):
    backup.executar_backup(config)
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "ok" and tela["alerta"] is False
    assert tela["ultima_verificacao"] and tela["ultima_copia"] and tela["estado"] == "parado"


def test_alerta_so_depois_de_3_dias_sem_rodar(config, relogio):
    backup.executar_backup(config)
    relogio.avancar(days=3)
    assert backup.status_para_tela(config)["alerta"] is False
    relogio.avancar(hours=1)
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "atrasado" and tela["alerta"] is True and "3 dias" in tela["mensagem"]


def test_alerta_quando_a_ultima_verificacao_falhou(config, backup_isolado):
    backup.executar_backup(config)
    backup_isolado.senhas.clear()
    with pytest.raises(backup.ErroBackup):
        backup.executar_backup(config, forcar=True)
    tela = backup.status_para_tela(config)
    assert tela["alerta"] is True and "senha" in tela["mensagem"]
    assert tela["ultima_verificacao"] is not None  # a última que deu certo continua à vista


def test_status_nao_traz_caminho_nem_dado_do_banco(config):
    backup.executar_backup(config, forcar=True)
    texto = json.dumps(backup.status_para_tela(config)) + config.arquivo_status.read_text(encoding="utf-8")
    assert str(config.local.parent) not in texto and "COMPRA SECRETA" not in texto


# ---------- A senha nunca vaza ----------

def test_senha_nao_aparece_em_log_status_nem_saida(config, capsys, backup_isolado):
    backup.executar_backup(config, forcar=True)
    backup_isolado.senhas.clear()
    with pytest.raises(backup.ErroBackup):
        backup.executar_backup(config, forcar=True)
    saida = capsys.readouterr()
    guardados = (config.arquivo_log.read_text(encoding="utf-8") + config.arquivo_status.read_text(encoding="utf-8")
                 + saida.out + saida.err)
    assert SENHA_DE_TESTE not in guardados
    todos = [p for p in config.local.parent.rglob("*") if p.is_file() and p.suffix in (".log", ".json", ".txt")]
    assert all(SENHA_DE_TESTE not in p.read_text(encoding="utf-8", errors="ignore") for p in todos)


def test_log_nao_traz_valores_nem_descricoes(config):
    backup.executar_backup(config, forcar=True)
    texto = config.arquivo_log.read_text(encoding="utf-8")
    assert "COMPRA" not in texto and "12.5" not in texto and "backup iniciado" in texto


# ---------- Configuração ----------

def test_configuracao_le_as_variaveis_na_hora(monkeypatch, tmp_path):
    monkeypatch.setenv(backup.VAR_LOCAL, str(tmp_path / "L"))
    monkeypatch.setenv(backup.VAR_DRIVE, "  ")
    config = backup.Configuracao.do_ambiente()
    assert config.local == tmp_path / "L" and config.drive is None
    assert config.arquivo_status == backup.ARQUIVO_STATUS  # os testes trocam por uma pasta temporária


def test_senha_configurada_e_gravar(backup_isolado):
    assert not backup.senha_configurada()
    backup.gravar_senha("x" * 25)
    assert backup.senha_configurada() and backup.obter_senha() == "x" * 25


# ---------- Caminhos de erro (cobertura do que ficava sem teste) ----------

def test_banco_ilegivel_da_mensagem_clara_e_nao_gera_copia(config):
    config.banco.write_bytes(b"isto nao e um banco sqlite" * 100)
    with pytest.raises(backup.ErroBackup, match="Não foi possível ler o banco"):
        backup.executar_backup(config, forcar=True)
    assert zips(config.local) == [] and zips(config.drive) == []
    assert backup.status_para_tela(config)["situacao"] == "falhou"


def test_banco_de_origem_que_falha_na_integridade_nao_vira_backup(config, monkeypatch):
    monkeypatch.setattr(backup, "_analisar_banco", lambda arquivo: (False, {}))
    with pytest.raises(backup.ErroBackup, match="verificação de integridade"):
        backup.executar_backup(config, forcar=True)
    assert zips(config.local) == [] and zips(config.drive) == []


def test_verificar_zip_recusa_conteudo_inesperado(tmp_path):
    estranho = tmp_path / "estranho.zip"
    with pyzipper.AESZipFile(estranho, "w", encryption=pyzipper.WZ_AES) as z:
        z.setpassword(SENHA_DE_TESTE.encode())
        z.writestr("outra-coisa.txt", b"x")
    with pytest.raises(backup.ErroBackup, match="não abriu"):
        backup.verificar_zip(estranho, SENHA_DE_TESTE, {})


def test_gravar_status_desiste_depois_de_10_tentativas_e_nao_deixa_temporario(tmp_path, monkeypatch):
    def sempre_em_uso(origem, destino):
        raise PermissionError("em uso")

    monkeypatch.setattr(backup.os, "replace", sempre_em_uso)
    monkeypatch.setattr(backup.time, "sleep", lambda segundos: None)
    with pytest.raises(PermissionError):
        backup.gravar_status(tmp_path / "backup-status.json", {"a": 1})
    assert list(tmp_path.iterdir()) == []


def test_status_com_data_ilegivel_vira_alerta(config):
    backup.gravar_status(config.arquivo_status, {"ultima_tentativa": {"quando": "ontem", "ok": True}})
    tela = backup.status_para_tela(config)
    assert tela["situacao"] == "falhou" and tela["alerta"] is True and "ilegível" in tela["mensagem"]


def test_remover_ignora_erro_de_disco():
    class Travado:
        def unlink(self, missing_ok=False):
            raise PermissionError("em uso")

    backup._remover(Travado())  # não levanta


def test_retencao_continua_quando_nao_consegue_apagar(tmp_path, monkeypatch):
    pasta = tmp_path / "r"
    pasta.mkdir()
    for dia in range(40):
        (pasta / _nome(datetime(2026, 1, 1, 10, 0, 0) + timedelta(days=dia))).write_bytes(b"x")
    parcial = pasta / "financas-2026-01-01-100000.zip.parcial"
    parcial.write_bytes(b"x")
    velho = time.time() - 3600
    os.utime(parcial, (velho, velho))

    def nao_apaga(self, missing_ok=False):
        raise PermissionError("em uso")

    monkeypatch.setattr(backup.Path, "unlink", nao_apaga)
    assert backup.aplicar_retencao(pasta, date(2026, 2, 15)) == []  # nada apagado, nada quebrou
    assert parcial.exists() and len(list(pasta.glob("financas-*.zip"))) == 40


def test_retencao_registra_no_log_o_que_removeu_e_o_que_nao_conseguiu(tmp_path, monkeypatch):
    import logging

    mensagens = []

    class Coletor(logging.Handler):
        def emit(self, registro):
            mensagens.append(registro.getMessage())

    log = logging.getLogger("teste.retencao")
    log.addHandler(Coletor())
    log.setLevel(logging.INFO)
    pasta = tmp_path / "r"
    pasta.mkdir()
    parcial = pasta / "financas-2026-01-01-100000.zip.parcial"
    parcial.write_bytes(b"x")
    velho = time.time() - 3600
    os.utime(parcial, (velho, velho))
    for dia in range(32):
        (pasta / _nome(datetime(2026, 1, 1, 10, 0, 0) + timedelta(days=dia))).write_bytes(b"x")
    backup.aplicar_retencao(pasta, date(2026, 2, 5), log)
    assert any("sobra .parcial removida" in m for m in mensagens)
    assert any("removeu" in m for m in mensagens)

    def nao_apaga(self, missing_ok=False):
        raise PermissionError("em uso")

    for dia in range(32, 45):
        (pasta / _nome(datetime(2026, 1, 1, 10, 0, 0) + timedelta(days=dia))).write_bytes(b"x")
    monkeypatch.setattr(backup.Path, "unlink", nao_apaga)
    try:
        backup.aplicar_retencao(pasta, date(2026, 2, 20), log)
    finally:
        monkeypatch.undo()
    assert any("não foi possível remover a cópia antiga" in m for m in mensagens)


def test_liberar_a_trava_nao_quebra_se_o_arquivo_nao_pode_ser_apagado(config, monkeypatch):
    trava = backup.Trava(config.arquivo_trava).adquirir()

    def nao_apaga(self, missing_ok=False):
        raise PermissionError("em uso")

    monkeypatch.setattr(backup.Path, "unlink", nao_apaga)
    try:
        trava.liberar()  # não levanta
    finally:
        monkeypatch.undo()
    assert config.arquivo_trava.exists()
    trava.liberar()


def test_retencao_ignora_nome_com_data_impossivel(tmp_path):
    pasta = tmp_path / "r"
    pasta.mkdir()
    estranho = pasta / "financas-2026-13-45-999999.zip"
    estranho.write_bytes(b"x")
    recente = pasta / _nome(datetime(2026, 10, 22, 10, 0, 0))
    recente.write_bytes(b"x")
    backup.aplicar_retencao(pasta, date(2026, 10, 22))
    assert estranho.exists() and recente.exists()  # nunca apaga o que não reconhece como cópia


def test_falha_na_limpeza_nao_derruba_o_backup_nem_vira_drive_indisponivel(config, monkeypatch):
    def quebra(*args, **kwargs):
        raise OSError(errno.EIO, "erro de disco")

    monkeypatch.setattr(backup, "aplicar_retencao", quebra)
    resultado = backup.executar_backup(config, forcar=True)
    assert resultado["ok"] and not resultado["so_local"]
    log = config.arquivo_log.read_text(encoding="utf-8")
    assert "limpar a pasta local" in log and "limpar a pasta do Drive" in log
    assert len(zips(config.local)) == 1 and len(zips(config.drive)) == 1


def test_senha_configurada_e_falso_se_o_cofre_quebra(backup_isolado, monkeypatch):
    def quebra(*a):
        raise RuntimeError("cofre travado")

    monkeypatch.setattr(backup_isolado, "get_password", quebra)
    assert backup.senha_configurada() is False


def test_falha_ao_iniciar_a_thread_libera_a_trava(config, monkeypatch):
    def nao_inicia(self):
        raise RuntimeError("sem threads")

    monkeypatch.setattr(backup.threading.Thread, "start", nao_inicia)
    with pytest.raises(RuntimeError):
        backup.iniciar_em_segundo_plano(config)
    assert not config.arquivo_trava.exists()


# Trava: casos de corrida e de arquivo estranho

def test_trava_json_sem_pid_e_abandonada(config):
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text(json.dumps({"qualquer": "coisa"}))
    assert backup._trava_abandonada(config.arquivo_trava, 600) is True
    backup.executar_backup(config, forcar=True)


def test_trava_que_sumiu_enquanto_se_olhava_nao_e_abandonada(tmp_path):
    assert backup._trava_abandonada(tmp_path / "nao-existe.lock", 600) is False


def _trava_morta(config):
    morto = subprocess.Popen([sys.executable, "-c", "pass"])
    morto.wait()
    config.arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    config.arquivo_trava.write_text(json.dumps({"pid": morto.pid, "inicio": time.time(), "token": "a"}))


def test_trava_trocada_por_outro_processo_durante_a_remocao_tenta_de_novo(config, monkeypatch):
    _trava_morta(config)
    ler = backup._ler_trava
    chamadas = []

    def ler_com_troca(arquivo):
        dados = ler(arquivo)
        chamadas.append(1)
        if len(chamadas) == 3 and dados:  # na conferência antes de apagar, outro processo já a trocou
            dados = {**dados, "token": "trocada"}
        return dados

    monkeypatch.setattr(backup, "_ler_trava", ler_com_troca)
    trava = backup.Trava(config.arquivo_trava).adquirir()
    assert trava.arquivo.exists()
    trava.liberar()


def test_trava_apagada_por_outro_processo_na_hora_de_remover(config, monkeypatch):
    _trava_morta(config)
    original = backup.Path.unlink

    def apaga_e_reclama(self, missing_ok=False):
        original(self)
        raise FileNotFoundError("já tinha sumido")

    monkeypatch.setattr(backup.Path, "unlink", apaga_e_reclama)
    trava = backup.Trava(config.arquivo_trava).adquirir()
    monkeypatch.undo()
    trava.liberar()
    assert not config.arquivo_trava.exists()


def test_trava_que_nao_da_para_remover_conta_como_em_andamento(config, monkeypatch):
    _trava_morta(config)

    def nao_apaga(self, missing_ok=False):
        raise PermissionError("em uso")

    monkeypatch.setattr(backup.Path, "unlink", nao_apaga)
    try:
        with pytest.raises(backup.BackupEmAndamento):
            backup.Trava(config.arquivo_trava).adquirir()
    finally:
        monkeypatch.undo()  # a limpeza dos fixtures também apaga arquivos


def test_trava_desiste_depois_de_3_tentativas(config, monkeypatch):
    def ocupado(*args, **kwargs):
        raise FileExistsError

    monkeypatch.setattr(backup.os, "open", ocupado)
    monkeypatch.setattr(backup, "_trava_abandonada", lambda arquivo, validade: True)
    monkeypatch.setattr(backup.Path, "unlink", lambda self, missing_ok=False: None)
    with pytest.raises(backup.BackupEmAndamento):
        backup.Trava(config.arquivo_trava).adquirir()


def test_nome_da_copia_segue_o_padrao_e_so_ele_entra_na_retencao(config):
    backup.executar_backup(config, forcar=True)
    assert all(backup.PADRAO_NOME.match(nome) for nome in zips(config.local))
