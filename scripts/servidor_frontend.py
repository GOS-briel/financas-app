"""
Servidor do frontend para DESENVOLVIMENTO, sem cache.

    python scripts/servidor_frontend.py              # porta 5500
    python scripts/servidor_frontend.py --porta 8000
    python scripts/servidor_frontend.py --log logs/frontend.log   # uso diário
    python scripts/servidor_frontend.py --porta 8000 --pasta <cópia do frontend>   # testes de tela

POR QUE NÃO "python -m http.server"
O http.server não manda Cache-Control. Sem ele, o navegador aplica cache
heurístico e pode reaproveitar um .js antigo logo depois de uma mudança.
Aconteceu na 12.5: index.html novo + historico.js velho (placeholder da 12.2)
= tela em branco, com "rotuloMes is not defined" no console. Aqui toda
resposta sai com "Cache-Control: no-store": o navegador sempre busca de novo.

- Serve a pasta frontend/ do repositório, onde quer que o comando seja rodado.
- Recusa porta ocupada: no Windows o servidor subiria sem acusar erro e o
  navegador continuaria falando com o processo antigo (mesma trava do
  demo_dashboard.py).
- Escuta só em 127.0.0.1. O navegador resolve "localhost" para ::1 primeiro
  e cai em 127.0.0.1 em seguida; as duas origens estão no CORS (ADR-025).

Não é coletado pelo pytest (testpaths = ["tests"]) nem entra na cobertura
(source = ["backend"]).
"""

import argparse
import functools
import http.server
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))

from app import registro  # noqa: E402  (precisa do backend no sys.path)

PASTA_FRONTEND = RAIZ / "frontend"


class SemCache(http.server.SimpleHTTPRequestHandler):
    """SimpleHTTPRequestHandler + Cache-Control: no-store em toda resposta."""

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    # Com --log (uso diário, sem janela): só horário, método, rota e código.
    # Sem --log, o registro normal no terminal.
    diario = None

    def log_request(self, code="-", size="-"):
        if self.diario is None:
            return super().log_request(code, size)
        registro.pedido(self.diario, getattr(self, "command", None) or "-",
                        getattr(self, "path", "-"), int(code) if code != "-" else code)

    def log_message(self, format, *args):
        if self.diario is None:  # sem janela não há stderr onde escrever
            super().log_message(format, *args)


class Servidor(http.server.ThreadingHTTPServer):
    """ThreadingHTTPServer com fila de conexões maior.

    O padrão do Python é 5. Pelo Tailscale Serve, o navegador pede dezenas de
    arquivos de uma vez e o excedente voltava como 502 (12.8b).
    """

    request_queue_size = 128
    diario = None

    def handle_error(self, request, client_address):
        if self.diario is None:
            return super().handle_error(request, client_address)
        self.diario.error("falha ao atender um pedido", exc_info=True)


def porta_ocupada(porta: int) -> bool:
    """True se já há um servidor aceitando conexões em 127.0.0.1:porta."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.settimeout(0.5)
        return sonda.connect_ex(("127.0.0.1", porta)) == 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve o frontend sem cache (desenvolvimento)")
    parser.add_argument("--porta", type=int, default=5500, help="porta (padrão: 5500)")
    parser.add_argument("--log", type=Path, help="arquivo de log (uso diário, sem janela)")
    # Os testes de tela (ADR-036) servem uma CÓPIA do frontend, com o endereço da API
    # trocado e o sw.js alterável sem tocar no repositório
    parser.add_argument("--pasta", type=Path, default=PASTA_FRONTEND,
                        help="pasta a servir (padrão: frontend/ do repositório)")
    args = parser.parse_args()
    porta = args.porta
    if porta_ocupada(porta):
        sys.exit(f"Já existe um servidor na porta {porta}. Pare-o antes, ou use --porta.")
    if not (args.pasta / "index.html").is_file():
        sys.exit(f"{args.pasta} não tem index.html.")

    logger = registro.abrir("financas.frontend", args.log) if args.log else None
    classe = type("SemCacheDoUso", (SemCache,), {"diario": logger}) if logger else SemCache
    handler = functools.partial(classe, directory=str(args.pasta))
    servidor = Servidor(("127.0.0.1", porta), handler)
    servidor.diario = logger
    print(f"Frontend (sem cache) em http://localhost:{porta} — Ctrl+C para parar.", flush=True)
    if logger:
        logger.info("frontend iniciado em 127.0.0.1:%s", porta)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
