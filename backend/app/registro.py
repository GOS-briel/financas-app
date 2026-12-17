"""
Registro (log) dos servidores do uso diário (12.8b).

Só horário, método, rota e código de resposta. NUNCA valores nem descrições dos
lançamentos: a query string é cortada, o corpo não é lido e, nos erros, entram
só o tipo da exceção e onde ela ocorreu (a mensagem poderia citar dados).
Com rotação: no máximo (1 + COPIAS) arquivos de TAMANHO_MAXIMO cada.
"""

import logging
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

TAMANHO_MAXIMO = 1_000_000  # bytes por arquivo
COPIAS = 3


class SemDetalhes(logging.Formatter):
    """Formata sem a mensagem da exceção e sem o traceback."""

    def format(self, record):
        linha = f"{self.formatTime(record, '%Y-%m-%d %H:%M:%S')} {record.getMessage()}"
        if record.exc_info and record.exc_info[0]:
            tipo, _, rastro = record.exc_info
            linha += f" | {tipo.__name__}"
            quadros = traceback.extract_tb(rastro)
            if quadros:
                linha += f" em {Path(quadros[-1].filename).name}:{quadros[-1].lineno}"
        return linha


def abrir(nome: str, arquivo: Path, tamanho: int = TAMANHO_MAXIMO, copias: int = COPIAS) -> logging.Logger:
    """Logger "nome" gravando em "arquivo", com rotação. Chamar de novo troca o destino."""
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    destino = RotatingFileHandler(arquivo, maxBytes=tamanho, backupCount=copias, encoding="utf-8")
    destino.setFormatter(SemDetalhes())
    logger = logging.getLogger(nome)
    for antigo in list(logger.handlers):
        logger.removeHandler(antigo)
        antigo.close()
    logger.addHandler(destino)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def limpar_rota(rota: str) -> str:
    """Rota sem query string e sem caracteres que quebrem a linha do log."""
    rota = rota.split("?", 1)[0].split("#", 1)[0]
    return "".join(c if c.isprintable() and c != " " else "_" for c in rota)[:200]


def pedido(logger: logging.Logger, metodo: str, rota: str, codigo) -> None:
    logger.info("%s %s %s", limpar_rota(metodo), limpar_rota(rota), codigo)
