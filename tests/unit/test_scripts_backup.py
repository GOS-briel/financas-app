# Scripts do backup (ADR-035): configurar_senha_backup, fazer_backup e restaurar_backup.
# Cofre falso, banco e pastas temporários (fixtures autouse do conftest.py).

import hashlib
import inspect
import sqlite3
from pathlib import Path

import pyzipper
import pytest

import configurar_senha_backup
import fazer_backup
import restaurar_backup
from app import backup

SENHA_DE_TESTE = "senha-de-teste-bem-longa-123"
SENHA_NOVA = "uma-frase-nova-bem-comprida-99"


def digitar(*respostas):
    fila = list(respostas)
    return lambda _pergunta: fila.pop(0)


# ---------- configurar_senha_backup ----------

def test_grava_a_senha_no_cofre_e_nao_a_imprime(backup_isolado):
    saida = []
    codigo = configurar_senha_backup.main(pedir=digitar(SENHA_NOVA, SENHA_NOVA), imprimir=saida.append)
    assert codigo == 0
    assert backup_isolado.senhas[(backup.SERVICO_COFRE, backup.USUARIO_COFRE)] == SENHA_NOVA
    assert SENHA_NOVA not in "\n".join(saida)
    assert any("papel" in linha for linha in saida)  # lembra de anotar


def test_recusa_senha_curta_sem_gravar(backup_isolado):
    saida = []
    assert configurar_senha_backup.main(pedir=digitar("curta-demais"), imprimir=saida.append) == 1
    assert backup_isolado.senhas == {}
    assert any("pelo menos 20" in linha for linha in saida)
    assert "curta-demais" not in "\n".join(saida)


def test_exige_exatamente_20_ou_mais_e_para_no_limite():
    assert configurar_senha_backup.validar("x" * 19) is not None
    assert configurar_senha_backup.validar("x" * 20) is None
    assert configurar_senha_backup.validar("x" * 129) is not None


def test_recusa_quando_as_duas_digitacoes_diferem(backup_isolado):
    saida = []
    assert configurar_senha_backup.main(pedir=digitar(SENHA_NOVA, SENHA_NOVA + "x"), imprimir=saida.append) == 1
    assert backup_isolado.senhas == {}
    assert SENHA_NOVA not in "\n".join(saida)


def test_trocar_senha_existente_pede_confirmacao(backup_isolado):
    backup_isolado.set_password(backup.SERVICO_COFRE, backup.USUARIO_COFRE, SENHA_DE_TESTE)
    saida = []
    assert configurar_senha_backup.main(pedir=digitar(), perguntar=lambda _: "não", imprimir=saida.append) == 1
    assert backup.obter_senha() == SENHA_DE_TESTE
    assert configurar_senha_backup.main(
        pedir=digitar(SENHA_NOVA, SENHA_NOVA), perguntar=lambda _: "sim", imprimir=saida.append) == 0
    assert backup.obter_senha() == SENHA_NOVA


def test_falha_do_cofre_vira_mensagem_sem_vazar_a_senha(backup_isolado, monkeypatch):
    def quebra(*a):
        raise RuntimeError(f"detalhe com {SENHA_NOVA}")

    monkeypatch.setattr(backup_isolado, "set_password", quebra)
    saida = []
    assert configurar_senha_backup.main(pedir=digitar(SENHA_NOVA, SENHA_NOVA), imprimir=saida.append) == 1
    assert SENHA_NOVA not in "\n".join(saida)


def test_senha_nunca_vem_de_argumento_nem_de_variavel():
    codigo = inspect.getsource(configurar_senha_backup)
    for proibido in ("sys.argv", "argparse", "os.environ", "getenv", "open(", "write_text"):
        assert proibido not in codigo.split('"""', 2)[2], proibido
    assert "getpass" in codigo


# ---------- fazer_backup ----------

@pytest.fixture
def ambiente(config_backup, monkeypatch, lancamento_manual):
    lancamento_manual(descricao="UM GASTO", valor=5.0)
    monkeypatch.setenv(backup.VAR_LOCAL, str(config_backup.local))
    monkeypatch.setenv(backup.VAR_DRIVE, str(config_backup.drive))
    return config_backup


def test_fazer_backup_codigo_0_e_depois_sem_mudancas(ambiente, capsys):
    assert fazer_backup.main([]) == 0
    assert "Backup feito" in capsys.readouterr().out
    assert fazer_backup.main([]) == 0
    assert "sem mudanças" in capsys.readouterr().out
    assert len(list(ambiente.local.glob("financas-*.zip"))) == 1


def test_fazer_backup_forcar_gera_outra(ambiente, relogio):
    fazer_backup.main([])
    relogio.avancar(minutes=2)
    assert fazer_backup.main(["--forcar"]) == 0
    assert len(list(ambiente.local.glob("financas-*.zip"))) == 1  # a do mesmo dia substitui a anterior


def test_fazer_backup_codigo_1_sem_senha(ambiente, backup_isolado, capsys):
    backup_isolado.senhas.clear()
    assert fazer_backup.main([]) == 1
    assert "senha do backup não está configurada" in capsys.readouterr().err


def test_fazer_backup_codigo_2_so_local(ambiente, monkeypatch, tmp_path):
    monkeypatch.setenv(backup.VAR_DRIVE, str(tmp_path / "x" / "y" / "z"))
    assert fazer_backup.main([]) == 2


def test_fazer_backup_codigo_3_ja_em_andamento(ambiente):
    trava = backup.Trava(ambiente.arquivo_trava).adquirir()
    try:
        assert fazer_backup.main([]) == 3
    finally:
        trava.liberar()


# ---------- restaurar_backup ----------

@pytest.fixture
def banco_proprio(ambiente, monkeypatch, tmp_path):
    """O "banco real" da restauração, numa pasta só dele (como backend/app/db no projeto)."""
    pasta = tmp_path / "pasta_do_banco"
    pasta.mkdir()
    destino = pasta / "financas.db"
    destino.write_bytes(ambiente.banco.read_bytes())
    monkeypatch.setattr(restaurar_backup.inicializar, "CAMINHO_BANCO", destino)
    return destino


@pytest.fixture
def copia(ambiente, banco_proprio):
    fazer_backup.main([])
    return next(ambiente.local.glob("financas-*.zip"))


def sha(caminho):
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def test_restaurar_extrai_numa_pasta_nova_e_mostra_as_contagens(copia, banco_proprio, tmp_path):
    saida, banco_antes = [], sha(banco_proprio)
    destino = tmp_path / "restaurado"
    codigo = restaurar_backup.main([str(copia), "--destino", str(destino)], pedir=digitar(SENHA_DE_TESTE),
                                   imprimir=saida.append)
    assert codigo == 0 and (destino / "financas.db").is_file()
    texto = "\n".join(saida)
    assert "integrity_check): ok" in texto and "lancamentos" in texto
    assert "NÃO foi alterado" in texto
    conexao = sqlite3.connect(destino / "financas.db")
    try:
        assert conexao.execute("SELECT count(*) FROM lancamentos").fetchone()[0] == 1
    finally:
        conexao.close()
    assert sha(banco_proprio) == banco_antes  # o banco "real" (aqui, uma cópia temporária) não mudou


def test_restaurar_sem_destino_cria_pasta_ao_lado_do_zip(copia):
    assert restaurar_backup.main([str(copia)], pedir=digitar(SENHA_DE_TESTE), imprimir=lambda _: None) == 0
    assert list(copia.parent.glob("restaurado-*/financas.db"))


def test_restaurar_com_senha_errada_nao_deixa_pasta(copia, tmp_path):
    destino = tmp_path / "restaurado"
    saida = []
    assert restaurar_backup.main([str(copia), "--destino", str(destino)], pedir=digitar("senha errada qualquer 12345"),
                                 imprimir=saida.append) == 1
    assert not destino.exists()
    assert "Não abriu" in "\n".join(saida)


def test_restaurar_recusa_a_pasta_do_banco_real_e_pastas_dentro_dela(copia, banco_proprio):
    banco_antes = sha(banco_proprio)
    for destino in (banco_proprio.parent, banco_proprio.parent / "sub"):
        saida = []
        assert restaurar_backup.main([str(copia), "--destino", str(destino)], pedir=digitar(SENHA_DE_TESTE),
                                     imprimir=saida.append) == 1
        assert "pasta do banco real" in "\n".join(saida)
    assert sha(banco_proprio) == banco_antes


def test_restaurar_recusa_pasta_que_contem_a_do_banco_real(copia, banco_proprio):
    assert restaurar_backup.main([str(copia), "--destino", str(banco_proprio.parent.parent)],
                                 pedir=digitar(SENHA_DE_TESTE), imprimir=lambda _: None) == 1


def test_restaurar_nunca_sobrescreve_pasta_com_arquivos(copia, tmp_path):
    destino = tmp_path / "ocupada"
    destino.mkdir()
    (destino / "financas.db").write_bytes(b"importante")
    assert restaurar_backup.main([str(copia), "--destino", str(destino)], pedir=digitar(SENHA_DE_TESTE),
                                 imprimir=lambda _: None) == 1
    assert (destino / "financas.db").read_bytes() == b"importante"


def test_restaurar_arquivo_inexistente(tmp_path):
    saida = []
    assert restaurar_backup.main([str(tmp_path / "nao-existe.zip")], imprimir=saida.append) == 1


def test_restaurar_zip_com_conteudo_inesperado(tmp_path, ambiente):
    estranho = tmp_path / "estranho.zip"
    with pyzipper.AESZipFile(estranho, "w", encryption=pyzipper.WZ_AES) as z:
        z.setpassword(SENHA_DE_TESTE.encode())
        z.writestr("outra-coisa.txt", b"x")
    assert restaurar_backup.main([str(estranho), "--destino", str(tmp_path / "d")],
                                 pedir=digitar(SENHA_DE_TESTE), imprimir=lambda _: None) == 1
    assert not (tmp_path / "d").exists()


def test_restaurar_usa_senha_digitada_e_nao_a_do_cofre(copia, backup_isolado, tmp_path):
    """O teste de restauração prova o PAPEL: a senha do cofre não pode ser usada por baixo dos panos."""
    backup_isolado.set_password(backup.SERVICO_COFRE, backup.USUARIO_COFRE, "outra-senha-no-cofre-1234567")
    codigo = restaurar_backup.main([str(copia), "--destino", str(tmp_path / "r")],
                                   pedir=digitar(SENHA_DE_TESTE), imprimir=lambda _: None)
    assert codigo == 0
    assert "keyring" not in inspect.getsource(restaurar_backup.main)
