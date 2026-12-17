"""Servidor do frontend: fila de conexões, escuta local e no-store (12.8b)."""

import functools
import sys
import threading
import urllib.request

import servidor_frontend


def test_fila_de_conexoes_aguenta_a_rajada_do_navegador():
    assert servidor_frontend.Servidor.request_queue_size == 128


def test_main_usa_o_servidor_com_fila_maior_e_so_escuta_no_proprio_pc(monkeypatch):
    criados = []

    class Falso:
        def __init__(self, endereco, handler):
            criados.append(endereco)

        def serve_forever(self):
            pass

        def server_close(self):
            pass

    monkeypatch.setattr(servidor_frontend, "Servidor", Falso)
    monkeypatch.setattr(servidor_frontend, "porta_ocupada", lambda porta: False)
    monkeypatch.setattr(sys, "argv", ["servidor_frontend.py"])

    servidor_frontend.main()

    assert criados == [("127.0.0.1", 5500)]


def test_responde_sem_cache():
    handler = functools.partial(servidor_frontend.SemCache, directory=str(servidor_frontend.PASTA_FRONTEND))
    servidor = servidor_frontend.Servidor(("127.0.0.1", 0), handler)  # porta livre qualquer
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{servidor.server_address[1]}/manifest.json"
        with urllib.request.urlopen(url, timeout=10) as resposta:
            assert resposta.status == 200
            assert resposta.headers["Cache-Control"] == "no-store"
    finally:
        servidor.shutdown()
        servidor.server_close()
        thread.join(timeout=10)
