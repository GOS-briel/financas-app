# Rotas do backup (ADR-035): GET /backup/status e POST /backup/executar.
# Banco, pastas e cofre são temporários (fixtures autouse do conftest.py).

import json
import logging
import threading
import time
import urllib.error
import urllib.request

import pytest
import waitress

import main
import servir
from app import backup


@pytest.fixture
def ambiente(config_backup, monkeypatch):
    """Variáveis de usuário apontando para pastas temporárias."""
    monkeypatch.setenv(backup.VAR_LOCAL, str(config_backup.local))
    monkeypatch.setenv(backup.VAR_DRIVE, str(config_backup.drive))
    return config_backup


def esperar_fim(consultar, tentativas=200):
    for _ in range(tentativas):
        tela = consultar()
        if tela["estado"] == "parado":
            return tela
        time.sleep(0.05)
    raise AssertionError("o backup não terminou")


def test_status_antes_de_qualquer_backup(cliente_flask, ambiente):
    resposta = cliente_flask.get("/backup/status")
    assert resposta.status_code == 200
    tela = resposta.get_json()
    assert tela["estado"] == "parado" and tela["situacao"] == "nunca" and tela["alerta"] is False
    assert set(tela) == {"estado", "situacao", "alerta", "mensagem", "detalhe",
                         "ultima_verificacao", "sem_mudancas", "ultima_copia"}


def test_executar_responde_202_e_o_status_acompanha_ate_terminar(cliente_flask, ambiente):
    resposta = cliente_flask.post("/backup/executar")
    assert resposta.status_code == 202 and resposta.get_json() == {"estado": "em_andamento"}
    tela = esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
    assert tela["situacao"] == "ok" and tela["ultima_copia"] and tela["ultima_verificacao"]
    assert len(list(ambiente.local.glob("financas-*.zip"))) == 1
    assert len(list(ambiente.drive.glob("financas-*.zip"))) == 1


def test_botao_sempre_gera_copia_nova(cliente_flask, ambiente, relogio):
    for _ in range(2):
        assert cliente_flask.post("/backup/executar").status_code == 202
        esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
        relogio.avancar(minutes=5)
    assert cliente_flask.get("/backup/status").get_json()["sem_mudancas"] is False


def test_executar_com_backup_em_andamento_da_409(cliente_flask, ambiente):
    trava = backup.Trava(ambiente.arquivo_trava).adquirir()
    try:
        resposta = cliente_flask.post("/backup/executar")
        assert resposta.status_code == 409 and "em andamento" in resposta.get_json()["erro"]
        assert cliente_flask.get("/backup/status").get_json()["estado"] == "em_andamento"
    finally:
        trava.liberar()


def test_falha_aparece_no_status_com_mensagem_clara(cliente_flask, ambiente, backup_isolado):
    backup_isolado.senhas.clear()
    assert cliente_flask.post("/backup/executar").status_code == 202
    tela = esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
    assert tela["situacao"] == "falhou" and tela["alerta"] is True
    assert "senha do backup não está configurada" in tela["mensagem"]


def test_sem_variaveis_de_ambiente_a_mensagem_explica(cliente_flask, config_backup, monkeypatch):
    monkeypatch.delenv(backup.VAR_LOCAL, raising=False)
    cliente_flask.post("/backup/executar")
    tela = esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
    assert tela["situacao"] == "falhou" and "FINANCAS_BACKUP_LOCAL" in tela["mensagem"]


def test_drive_indisponivel_aparece_como_alerta_so_local(cliente_flask, ambiente, monkeypatch, tmp_path):
    monkeypatch.setenv(backup.VAR_DRIVE, str(tmp_path / "sem_drive" / "Meu Drive" / "financas-backups"))
    cliente_flask.post("/backup/executar")
    tela = esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
    assert tela["situacao"] == "so_local" and tela["alerta"] is True
    assert tela["mensagem"] == "Backup só local: Drive indisponível"


def test_rotas_nao_expoem_caminhos_nem_dados(cliente_flask, ambiente, lancamento_manual):
    lancamento_manual(descricao="DESCRICAO PRIVADA", valor=99.0)
    cliente_flask.post("/backup/executar")
    esperar_fim(lambda: cliente_flask.get("/backup/status").get_json())
    texto = cliente_flask.get("/backup/status").get_data(as_text=True)
    assert "DESCRICAO PRIVADA" not in texto and str(ambiente.local.parent) not in texto


# ---------- As rotas existem também quando o app roda pelo waitress (backend/servir.py) ----------

def test_rotas_estao_registradas_no_app_que_o_servir_usa():
    rotas = {regra.rule: regra.methods for regra in servir.main.app.url_map.iter_rules()}
    assert "GET" in rotas["/backup/status"] and "POST" in rotas["/backup/executar"]
    assert servir.main.app is main.app


def test_rotas_respondem_por_um_servidor_waitress_de_verdade(banco_temporario, ambiente):
    app = servir.RegistrarPedidos(main.app, logging.getLogger("teste.servir"))
    servidor = waitress.create_server(app, host="127.0.0.1", port=0, ipv6=False)
    fio = threading.Thread(target=servidor.run, daemon=True)
    fio.start()
    base = f"http://127.0.0.1:{servidor.effective_port}"

    def consultar():
        with urllib.request.urlopen(f"{base}/backup/status", timeout=10) as resposta:
            assert resposta.status == 200
            return json.loads(resposta.read())

    try:
        assert consultar()["situacao"] == "nunca"
        pedido = urllib.request.Request(f"{base}/backup/executar", method="POST")
        with urllib.request.urlopen(pedido, timeout=10) as resposta:
            assert resposta.status == 202
        assert esperar_fim(consultar)["situacao"] == "ok"
        with pytest.raises(urllib.error.HTTPError) as erro:  # GET na rota de POST
            urllib.request.urlopen(f"{base}/backup/executar", timeout=10)
        erro.value.close()
        assert erro.value.code == 405
    finally:
        servidor.close()
        fio.join(timeout=5)
