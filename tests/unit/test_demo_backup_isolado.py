"""Demo com o backup SEMPRE isolado (ADR-036): cofre falso, pastas temporárias, trava.

Os testes de tela sobem o demo como outro processo, onde o monkeypatch do
tests/conftest.py não chega: quem isola o backup ali é o próprio demo_dashboard.py.
"""

import os
import tempfile
from pathlib import Path

import pytest

import demo_dashboard
from app import backup


@pytest.fixture
def restaurar(monkeypatch, tmp_path):
    """O isolar_backup troca atributos do módulo e variáveis: o monkeypatch desfaz no fim.

    keyring e ARQUIVO_* já são restaurados pela fixture autouse backup_isolado; as variáveis
    recebem um valor "da máquina" para o teste provar que ele é substituído. A "pasta
    temporária do sistema" do teste é o tmp_path (o conftest raiz já troca o tempfile.tempdir).
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv(backup.VAR_LOCAL, r"Z:\pasta-real-da-maquina")
    monkeypatch.setenv(backup.VAR_DRIVE, r"Z:\Meu Drive real\financas-backups")
    monkeypatch.setattr(backup, "_agora", backup._agora)


def _dentro(caminho, pasta) -> bool:
    return Path(caminho).resolve().is_relative_to(Path(pasta).resolve())


def test_tudo_do_backup_fica_dentro_da_pasta_temporaria(tmp_path, restaurar):
    pasta = tmp_path / "backup"
    config = demo_dashboard.isolar_backup(pasta)

    for caminho in (config.local, config.drive, config.arquivo_status, config.arquivo_trava,
                    config.arquivo_log, backup.ARQUIVO_STATUS, backup.ARQUIVO_TRAVA, backup.ARQUIVO_LOG):
        assert _dentro(caminho, pasta), caminho
    # As variáveis da máquina foram substituídas, não usadas
    assert _dentro(os.environ[backup.VAR_LOCAL], pasta)
    assert _dentro(os.environ[backup.VAR_DRIVE], pasta)
    assert "Z:" not in os.environ[backup.VAR_LOCAL] + os.environ[backup.VAR_DRIVE]
    # Cofre falso com a senha pública do demo, nunca o keyring de verdade
    assert isinstance(backup.keyring, demo_dashboard.CofreFalso)
    assert backup.obter_senha() == demo_dashboard.SENHA_DEMO
    # "Meu Drive" existe: o Drive está disponível
    assert config.drive.parent.is_dir()


@pytest.mark.parametrize("pasta", [
    lambda tmp: demo_dashboard.RAIZ / "logs",              # o logs/ real do repositório
    lambda tmp: Path(tempfile.gettempdir()),                # a própria pasta temporária, inteira
    lambda tmp: Path(tempfile.gettempdir()).parent / "fora-da-temporaria",
])
def test_trava_recusa_pasta_fora_da_temporaria(tmp_path, restaurar, pasta):
    alvo = pasta(tmp_path)
    existia = alvo.exists()
    status_antes, cofre_antes = backup.ARQUIVO_STATUS, backup.keyring
    with pytest.raises(SystemExit, match="recusado"):
        demo_dashboard.isolar_backup(alvo)
    assert alvo.exists() == existia  # recusa antes de criar qualquer coisa
    assert (backup.ARQUIVO_STATUS, backup.keyring) == (status_antes, cofre_antes)  # e antes de trocar algo


def test_trava_recusa_caminho_que_escapa_da_pasta(tmp_path, restaurar, monkeypatch):
    """Se o backup passar a ler um caminho de fora (ex.: o ARQUIVO_STATUS fixo), o demo não sobe."""
    original = backup.Configuracao.do_ambiente.__func__

    def escapando(cls):
        config = original(cls)
        config.arquivo_status = demo_dashboard.RAIZ / "logs" / "backup-status.json"
        return config

    monkeypatch.setattr(backup.Configuracao, "do_ambiente", classmethod(escapando))
    with pytest.raises(SystemExit, match="fora de"):
        demo_dashboard.isolar_backup(tmp_path / "backup")


def test_sem_drive_e_sem_senha(tmp_path, restaurar):
    config = demo_dashboard.isolar_backup(tmp_path / "backup", sem_drive=True, sem_senha=True)
    assert not config.drive.parent.exists()
    with pytest.raises(backup.ErroBackup, match="senha do backup não está configurada"):
        backup.obter_senha()


def test_backup_do_demo_gera_zip_so_na_pasta_temporaria(tmp_path, restaurar, banco_temporario):
    """De ponta a ponta, no processo: o zip sai na pasta local e no "Drive" temporários."""
    pasta = tmp_path / "backup"
    config = demo_dashboard.isolar_backup(pasta)
    config.banco = banco_temporario

    resultado = backup.executar_backup(config, forcar=True)

    assert resultado["ok"] and not resultado["so_local"]
    assert [p.name for p in config.local.iterdir()] == [resultado["arquivo"]]
    assert [p.name for p in config.drive.iterdir()] == [resultado["arquivo"]]
    assert backup.ler_status(pasta / "logs" / "backup-status.json")["ultima_tentativa"]["ok"] is True


def test_relogio_do_backup_no_meio_dia_de_brasilia(restaurar):
    from datetime import date

    demo_dashboard.congelar_relogio_do_backup(date(2026, 11, 19))
    agora = backup._agora()
    assert agora.isoformat().startswith("2026-11-19T12:00:0")
    assert agora.utcoffset().total_seconds() == -3 * 3600
