"""
API no uso diário: o mesmo app do main.py, servido pelo waitress (12.8b).

    python backend/servir.py

Por que não o main.py: ele sobe com debug=True, que expõe um console que executa
código (inaceitável com o acesso pelo Tailscale) e cria um segundo processo (o
recarregador), que atrapalha o "Parar Finanças". O main.py continua sendo o do
desenvolvimento.

- Escuta só em 127.0.0.1:5000, sem debug.
- Recusa porta ocupada (no Windows as requisições iriam para o outro processo).
- Registra em logs/api.log só horário, método, rota e código (app/registro.py).
"""

import logging
import socket
import sys
from pathlib import Path

from flask.logging import default_handler
from waitress import serve

import main
from app import registro

ENDERECO = "127.0.0.1"
PORTA = 5000
ARQUIVO_LOG = Path(__file__).resolve().parent.parent / "logs" / "api.log"


class RegistrarPedidos:
    """Middleware WSGI: uma linha por resposta."""

    def __init__(self, app, logger):
        self.app = app
        self.logger = logger

    def __call__(self, environ, start_response):
        def iniciar(status, cabecalhos, exc_info=None):
            registro.pedido(self.logger, environ.get("REQUEST_METHOD", "-"),
                            environ.get("PATH_INFO", "-"), status.split()[0])
            return start_response(status, cabecalhos, exc_info)

        return self.app(environ, iniciar)


def porta_ocupada(porta: int) -> bool:
    """True se já há um servidor aceitando conexões em 127.0.0.1:porta."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.settimeout(0.5)
        return sonda.connect_ex((ENDERECO, porta)) == 0


def preparar_registro(app, arquivo: Path) -> logging.Logger:
    """Manda os logs do app e do waitress para o arquivo, sem detalhes dos erros."""
    logger = registro.abrir("financas.api", arquivo)
    app.logger.removeHandler(default_handler)  # escreveria o traceback completo
    app.logger.propagate = False
    for outro in (app.logger, logging.getLogger("waitress")):
        for destino in logger.handlers:
            outro.addHandler(destino)
    # Bibliotecas (ex.: leitura de PDF) não escrevem em lugar nenhum
    logging.getLogger().addHandler(logging.NullHandler())
    return logger


def executar(arquivo_log: Path = ARQUIVO_LOG) -> None:
    logger = preparar_registro(main.app, arquivo_log)
    if porta_ocupada(PORTA):
        logger.error("porta %s ocupada: a API não subiu", PORTA)
        sys.exit(f"Já existe um servidor na porta {PORTA}. Pare-o antes.")
    main.app.debug = False
    logger.info("API iniciada em %s:%s", ENDERECO, PORTA)
    serve(RegistrarPedidos(main.app, logger), host=ENDERECO, port=PORTA)


if __name__ == "__main__":
    executar()
