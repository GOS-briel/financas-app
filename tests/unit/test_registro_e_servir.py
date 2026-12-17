"""Registro dos servidores e ponto de entrada de produção da API (12.8b)."""

import functools
import logging
import threading
import urllib.error
import urllib.request

import pytest

import main
import servidor_frontend
import servir
from app import registro


@pytest.fixture(autouse=True)
def restaurar_logging():
    """Os testes mexem em loggers globais: devolve tudo como estava."""
    nomes = ["", "waitress", main.app.logger.name, "financas.api", "financas.frontend", "teste"]
    loggers = [logging.getLogger(n) for n in nomes]
    antes = [(list(lg.handlers), lg.propagate, lg.level) for lg in loggers]
    yield
    for logger, (handlers, propagar, nivel) in zip(loggers, antes):
        for novo in [h for h in logger.handlers if h not in handlers]:
            logger.removeHandler(novo)
            novo.close()
        for antigo in [h for h in handlers if h not in logger.handlers]:
            logger.addHandler(antigo)
        logger.propagate, logger.level = propagar, nivel


def test_log_nao_leva_query_nem_quebra_de_linha(tmp_path):
    logger = registro.abrir("teste", tmp_path / "a.log")

    registro.pedido(logger, "GET", "/lancamentos?descricao=PADARIA&valor=12.34", 200)
    registro.pedido(logger, "GET", "/x\nlinha falsa", 404)

    linhas = (tmp_path / "a.log").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 2
    assert linhas[0].endswith("GET /lancamentos 200")
    assert linhas[1].endswith("GET /x_linha_falsa 404")
    assert "PADARIA" not in linhas[0] and "12.34" not in linhas[0]


def test_erro_entra_sem_a_mensagem_da_excecao(tmp_path):
    logger = registro.abrir("teste", tmp_path / "a.log")

    try:
        raise ValueError("LOJA INVENTADA R$ 99,90")
    except ValueError:
        logger.exception("Falha ao salvar")

    texto = (tmp_path / "a.log").read_text(encoding="utf-8")
    assert "Falha ao salvar | ValueError em test_registro_e_servir.py:" in texto
    assert "LOJA INVENTADA" not in texto and "99,90" not in texto
    assert len(texto.splitlines()) == 1


def test_log_gira_e_tem_tamanho_limitado(tmp_path):
    logger = registro.abrir("teste", tmp_path / "a.log", tamanho=200, copias=2)

    for _ in range(100):
        registro.pedido(logger, "GET", "/dashboard", 200)

    arquivos = sorted(p.name for p in tmp_path.iterdir())
    assert arquivos == ["a.log", "a.log.1", "a.log.2"]
    assert all((tmp_path / n).stat().st_size <= 200 for n in arquivos)


def test_executar_sobe_o_waitress_so_no_proprio_pc_e_sem_debug(tmp_path, monkeypatch):
    chamadas = []
    monkeypatch.setattr(servir, "porta_ocupada", lambda porta: False)
    monkeypatch.setattr(servir, "serve", lambda app, **kw: chamadas.append((app, kw)))

    servir.executar(tmp_path / "api.log")

    (app, opcoes), = chamadas
    assert opcoes == {"host": "127.0.0.1", "port": 5000}
    assert app.app is main.app
    assert main.app.debug is False


def test_executar_recusa_porta_ocupada(tmp_path, monkeypatch):
    monkeypatch.setattr(servir, "porta_ocupada", lambda porta: True)
    monkeypatch.setattr(servir, "serve", lambda *a, **kw: pytest.fail("não podia subir"))

    with pytest.raises(SystemExit):
        servir.executar(tmp_path / "api.log")

    assert "porta 5000 ocupada" in (tmp_path / "api.log").read_text(encoding="utf-8")


def test_middleware_registra_metodo_rota_e_codigo(tmp_path):
    logger = servir.preparar_registro(main.app, tmp_path / "api.log")
    app = servir.RegistrarPedidos(main.app, logger)
    status = []
    environ = {"REQUEST_METHOD": "GET", "PATH_INFO": "/", "QUERY_STRING": "valor=12.34",
               "SERVER_NAME": "127.0.0.1", "SERVER_PORT": "5000", "wsgi.url_scheme": "http",
               "wsgi.input": None}

    # O before_request só cria o banco se ele não existir; a rota "/" não consulta nada
    corpo = b"".join(app(environ, lambda s, c, e=None: status.append(s)))

    assert status == ["200 OK"] and corpo
    assert (tmp_path / "api.log").read_text(encoding="utf-8").rstrip().endswith("GET / 200")


def test_frontend_com_log_registra_sem_query(tmp_path):
    logger = registro.abrir("financas.frontend", tmp_path / "f.log")
    classe = type("Com", (servidor_frontend.SemCache,), {"diario": logger})
    handler = functools.partial(classe, directory=str(servidor_frontend.PASTA_FRONTEND))
    servidor = servidor_frontend.Servidor(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        urllib.request.urlopen(base + "/manifest.json?segredo=123", timeout=10).close()
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/nao-existe", timeout=10)
    finally:
        servidor.shutdown()
        servidor.server_close()
        thread.join(timeout=10)

    linhas = (tmp_path / "f.log").read_text(encoding="utf-8").splitlines()
    assert [linha.split(" ", 2)[2] for linha in linhas] == ["GET /manifest.json 200", "GET /nao-existe 404"]
