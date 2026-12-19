"""
Servidor de DEMONSTRAÇÃO da API, com dados fictícios.

    python scripts/demo_dashboard.py            # porta 5000 (a que o frontend usa)
    python scripts/demo_dashboard.py --porta 5001

O QUE ELE FAZ
- Cria um banco SQLite NOVO num diretório temporário (nunca abre nem copia o
  backend/app/db/financas.db real) e o preenche com dados fictícios: lojas e
  valores inventados, seguros para demonstrar o app no portfólio.
- Sobe a API na porta 5000 apontando para esse banco (troca
  inicializar.CAMINHO_BANCO, a mesma técnica dos testes; o backend não muda).
- Ao parar (Ctrl+C), apaga o banco temporário.

Use no lugar de "python backend/main.py" — os dois usam a porta 5000, então
rode um de cada vez. O frontend (porta 5500) não muda. Se a porta já estiver
ocupada, o script para com aviso: no Windows o Flask não acusa a porta em uso
e as requisições iriam para o outro servidor (com o banco real).

CENÁRIOS (relativos ao mês de hoje)
- Mês ANTERIOR ("Mês encerrado"), com tetos parciais:
    Esporte      estourado (gasto acima do teto)
    Educação     estourado com teto R$ 0 (percentual null)
    Compras      quase no teto (85%)
    Alimentação  folgado
    Lazer        folgado, com teto herdado do mês retrasado
    Saúde        teto R$ 0 sem gasto (folgado, 0%)
    Transporte   gasto sem teto
    Outros       sem gasto e sem teto (recolhida)
    Sem categoria  3 lançamentos para categorizar; "LOJA ONLINE MARKETPLACE"
                   com sugestão (aprendizado semeado -> Roupas)
- Mês RETRASADO: alguns lançamentos para o Histórico (critério 4), entre eles
  "APP DE TRANSPORTE" sem categoria, igual ao do mês anterior: categorizar um
  deles (importado, ensina) faz a sugestão aparecer no outro. Só lançamentos:
  os números do mês anterior não mudam (ADR-027).
- Mês ATUAL: vazio, herdando os tetos -> "R$ 0,00 de R$ Y" e "Nenhum gasto".

OPÇÕES PARA OS TESTES DE TELA (tests/telas/, ADR-036)
    --hoje AAAA-MM-DD   congela o "hoje" da API (dashboard, janela de 90 dias) e semeia
                        os meses relativos a essa data — o mesmo relógio fixo do navegador
    --banco CAMINHO     usa este arquivo (novo) como banco e NÃO apaga nada ao sair: quem
                        chamou cuida dele. Sem essa opção, o script também não mexe nas
                        pastas de outros demos que estejam rodando.

BACKUP SEMPRE ISOLADO (ADR-035 e ADR-036)
O demo NUNCA usa o backup de verdade, nem no uso manual: as rotas /backup/* do
main.py passam a usar um cofre falso na memória (com SENHA_DEMO), logs/, pasta
local e "Drive" dentro de uma pasta temporária, e as variáveis
FINANCAS_BACKUP_* da máquina são substituídas. Uma trava recusa subir se a pasta
não estiver dentro da pasta temporária do sistema ou se algum caminho do backup
sair dela. O monkeypatch do tests/conftest.py não chega aqui (é outro processo).
    --pasta-backup CAMINHO  pasta (dentro da temporária do sistema) para o backup
                            isolado; não é apagada ao sair. Os testes de tela
                            preparam o logs/backup-status.json nela antes de subir.
    --backup-sem-drive      a pasta "Meu Drive" não existe: Drive indisponível
    --backup-sem-senha      cofre falso vazio: o backup falha por falta de senha
Com --hoje, o relógio do backup fica no meio-dia de Brasília desse dia (o mesmo
do navegador nos testes), andando junto com o tempo real.

Não é coletado pelo pytest (testpaths = ["tests"]) nem entra na cobertura
(source = ["backend"]).
"""

import argparse
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))

import main  # noqa: E402  (precisa do backend no sys.path)
from app import backup  # noqa: E402
from app.db import aprendizados, inicializar  # noqa: E402

BANCO_REAL = (RAIZ / "backend" / "app" / "db" / "financas.db").resolve()

# Senha do zip do backup do demo: pública de propósito (só protege dados fictícios)
SENHA_DEMO = "senha-do-demo-nao-e-segredo-123"
BRASILIA = timezone(timedelta(hours=-3))

SUBCATEGORIAS = [  # (nome, macro)
    ("Mercado", 1), ("Restaurante", 1), ("Cinema", 2), ("Roupas", 3),
    ("Farmácia", 4), ("Curso", 5), ("Equipamento", 6), ("Combustível", 7),
]


def mes_relativo(hoje: date, deslocamento: int) -> tuple[int, int]:
    """(mes, ano) a 'deslocamento' meses de hoje (-1 = mês anterior)."""
    indice = hoje.year * 12 + (hoje.month - 1) + deslocamento
    return indice % 12 + 1, indice // 12


def semear(conexao: sqlite3.Connection, hoje: date) -> dict:
    sub = {}
    for nome, macro in SUBCATEGORIAS:
        sub[nome] = conexao.execute(
            "INSERT INTO subcategorias (nome, categoria_macro_id) VALUES (?, ?)", (nome, macro)
        ).lastrowid

    mes, ano = mes_relativo(hoje, -1)
    mes_retrasado, ano_retrasado = mes_relativo(hoje, -2)
    dia = lambda d: f"{ano:04d}-{mes:02d}-{d:02d}"  # noqa: E731
    criado = f"{ano:04d}-{mes:02d}-28T12:00:00"

    # (data, descricao, valor, subcategoria, origem, parcela_atual, parcela_total)
    lancamentos = [
        (dia(1), "LOJA DE ESPORTES CENTRO - Parcela 2/4", 49.90, "Equipamento", "fatura", 2, 4),
        (dia(14), "Tênis de corrida", 129.90, "Equipamento", "manual", None, None),
        (dia(1), "CURSO ONLINE PYTHON", 39.90, "Curso", "fatura", None, None),
        (dia(1), "MODA CASUAL SHOPPING - Parcela 1/3", 120.00, "Roupas", "fatura", 1, 3),
        (dia(9), "Camisa social", 135.00, "Roupas", "manual", None, None),
        (dia(1), "SUPERMERCADO BOM PRECO", 286.45, "Mercado", "fatura", None, None),
        (dia(12), "Feira do bairro", 64.30, "Mercado", "manual", None, None),
        (dia(18), "Pizzaria Forno a Lenha", 92.00, "Restaurante", "manual", None, None),
        (dia(20), "Cinema Centro", 46.00, "Cinema", "manual", None, None),
        (dia(1), "POSTO AVENIDA", 180.00, "Combustível", "fatura", None, None),
        (dia(1), "APP DE TRANSPORTE", 38.70, None, "fatura", None, None),
        (dia(1), "LOJA ONLINE MARKETPLACE", 57.80, None, "fatura", None, None),
        (dia(22), "Presente de aniversário", 75.00, None, "manual", None, None),
    ]
    # Mês retrasado: só para o Histórico; não mexe nos números do mês anterior
    dia2 = lambda d: f"{ano_retrasado:04d}-{mes_retrasado:02d}-{d:02d}"  # noqa: E731
    criado2 = f"{ano_retrasado:04d}-{mes_retrasado:02d}-28T12:00:00"
    lancamentos_retrasado = [
        (dia2(1), "SUPERMERCADO BOM PRECO", 251.30, "Mercado", "fatura", None, None),
        (dia2(1), "APP DE TRANSPORTE", 24.90, None, "fatura", None, None),
        (dia2(1), "LOJA DE ESPORTES CENTRO - Parcela 1/4", 49.90, "Equipamento", "fatura", 1, 4),
        (dia2(8), "Padaria do bairro", 18.50, "Mercado", "manual", None, None),
        (dia2(15), "Cinema Centro", 38.00, "Cinema", "manual", None, None),
        (dia2(21), "Farmácia Saúde", 42.70, "Farmácia", "manual", None, None),
    ]

    for lista, criado_em in ((lancamentos, criado), (lancamentos_retrasado, criado2)):
        for data, descricao, valor, subcategoria, origem, p_atual, p_total in lista:
            conexao.execute(
                "INSERT INTO lancamentos (data, descricao, valor, subcategoria_id, parcela_atual, "
                "parcela_total, origem, nota, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)",
                (data, descricao, valor, sub.get(subcategoria), p_atual, p_total, origem, criado_em),
            )

    # Aprendizado para "LOJA ONLINE MARKETPLACE" (mês anterior, sem categoria)
    # aparecer com sugestão. Padrão gerado pela mesma função do backend (ADR-019).
    conexao.execute(
        "INSERT INTO aprendizados (padrao_descricao, subcategoria_id, confianca, criado_em, "
        "atualizado_em) VALUES (?, ?, 1, ?, ?)",
        (aprendizados.normalizar_padrao("LOJA ONLINE MARKETPLACE"), sub["Roupas"], criado, criado),
    )

    # (macro, mes, ano, valor)
    tetos = [
        (6, mes, ano, 100.00),     # Esporte: 179,80 -> estourado
        (5, mes, ano, 0.00),       # Educação: teto 0 com gasto -> estourado, percentual null
        (3, mes, ano, 300.00),     # Compras: 255,00 -> 85%, quase no teto
        (1, mes, ano, 800.00),     # Alimentação: 442,75 -> folgado
        (4, mes, ano, 0.00),       # Saúde: teto 0 sem gasto -> folgado 0%
        (2, mes_retrasado, ano_retrasado, 150.00),  # Lazer: herdado no mês anterior
    ]
    conexao.executemany("INSERT INTO tetos (categoria_macro_id, mes, ano, valor) VALUES (?, ?, ?, ?)", tetos)
    return {"mes": mes, "ano": ano, "lancamentos": len(lancamentos) + len(lancamentos_retrasado),
            "tetos": len(tetos)}


def porta_ocupada(porta: int) -> bool:
    """True se já há um servidor aceitando conexões em 127.0.0.1:porta."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.settimeout(0.5)
        return sonda.connect_ex(("127.0.0.1", porta)) == 0


def congelar_hoje(hoje: date) -> None:
    """date.today() do main.py passa a devolver `hoje` (mesma técnica do tests/conftest.py)."""

    class DataFixa(date):
        @classmethod
        def today(cls):
            return cls(hoje.year, hoje.month, hoje.day)

    main.date = DataFixa


class CofreFalso:
    """Substituto do keyring, na memória (a mesma ideia do tests/conftest.py)."""

    def __init__(self, senha: str | None):
        self.senhas = {}
        if senha:
            self.senhas[(backup.SERVICO_COFRE, backup.USUARIO_COFRE)] = senha

    def get_password(self, servico, usuario):
        return self.senhas.get((servico, usuario))

    def set_password(self, servico, usuario, senha):
        self.senhas[(servico, usuario)] = senha


def _dentro(caminho: Path, pasta: Path) -> bool:
    return Path(caminho).resolve().is_relative_to(pasta.resolve())


def isolar_backup(pasta: Path, sem_drive: bool = False, sem_senha: bool = False) -> backup.Configuracao:
    """Aponta TODO o backup do main.py para `pasta` e devolve a configuração que as rotas vão usar.

    Trava: `pasta` precisa estar dentro da pasta temporária do sistema (nunca o repositório,
    o logs/ real ou o Drive), e todos os caminhos do backup precisam ficar dentro dela.
    Levanta SystemExit se não estiverem (o demo não sobe).
    """
    pasta = Path(pasta).resolve()
    temporaria = Path(tempfile.gettempdir()).resolve()
    if not _dentro(pasta, temporaria) or pasta == temporaria:
        raise SystemExit(f"Backup do demo recusado: {pasta} não está dentro da pasta temporária {temporaria}.")
    if _dentro(pasta, RAIZ):
        raise SystemExit(f"Backup do demo recusado: {pasta} está dentro do repositório.")

    logs = pasta / "logs"
    backup.ARQUIVO_STATUS = logs / "backup-status.json"
    backup.ARQUIVO_TRAVA = logs / "backup.lock"
    backup.ARQUIVO_LOG = logs / "backup.log"
    backup.keyring = CofreFalso(None if sem_senha else SENHA_DEMO)
    # As variáveis da máquina (FINANCAS_BACKUP_*) são substituídas, nunca usadas
    os.environ[backup.VAR_LOCAL] = str(pasta / "local")
    os.environ[backup.VAR_DRIVE] = str(pasta / "Meu Drive" / "financas-backups")
    pasta.mkdir(parents=True, exist_ok=True)
    if not sem_drive:
        (pasta / "Meu Drive").mkdir(exist_ok=True)

    # Confere o que as rotas vão realmente usar (Configuracao.do_ambiente lê tudo na hora)
    config = backup.Configuracao.do_ambiente()
    caminhos = [config.local, config.drive, config.arquivo_status, config.arquivo_trava, config.arquivo_log]
    fora = [str(c) for c in caminhos if c is None or not _dentro(c, pasta)]
    if fora or not isinstance(backup.keyring, CofreFalso):
        raise SystemExit(f"Backup do demo recusado: caminhos fora de {pasta}: {fora}")
    return config


def congelar_relogio_do_backup(hoje: date) -> None:
    """Relógio do backup no meio-dia de Brasília de `hoje`, andando com o tempo real."""
    inicio = time.monotonic()
    base = datetime(hoje.year, hoje.month, hoje.day, 12, 0, tzinfo=BRASILIA)
    backup._agora = lambda: base + timedelta(seconds=time.monotonic() - inicio)


def main_demo() -> None:
    parser = argparse.ArgumentParser(description="API de demonstração com dados fictícios")
    parser.add_argument("--porta", type=int, default=5000, help="porta da API (padrão: 5000)")
    parser.add_argument("--hoje", type=date.fromisoformat, default=None,
                        help="congela o 'hoje' da API (AAAA-MM-DD), para os testes de tela")
    parser.add_argument("--banco", type=Path, default=None,
                        help="arquivo NOVO para o banco; não é apagado ao sair (testes de tela)")
    parser.add_argument("--pasta-backup", type=Path, default=None,
                        help="pasta do backup isolado, dentro da temporária do sistema; não é apagada ao sair")
    parser.add_argument("--backup-sem-drive", action="store_true", help="simula o Drive indisponível")
    parser.add_argument("--backup-sem-senha", action="store_true", help="simula a senha não configurada")
    argumentos = parser.parse_args()
    porta = argumentos.porta
    if porta_ocupada(porta):
        sys.exit(f"Já existe um servidor na porta {porta} (o backend normal?). "
                 f"Pare-o antes de subir a demonstração, ou use --porta.")

    hoje = argumentos.hoje or date.today()
    if argumentos.hoje:
        congelar_hoje(argumentos.hoje)
        congelar_relogio_do_backup(argumentos.hoje)

    if argumentos.banco:
        pasta = None
        banco = argumentos.banco.resolve()
        if banco.exists():
            sys.exit(f"O banco {banco} já existe: o demo só semeia um banco novo.")
        banco.parent.mkdir(parents=True, exist_ok=True)
    else:
        # Se uma execução anterior foi encerrada à força (sem passar pelo finally),
        # sobrou a pasta dela: só dados fictícios, pode apagar. Só as com mais de
        # 1 dia: uma pasta recente pode ser de outro demo rodando agora.
        limite = time.time() - 24 * 3600
        for sobra in Path(tempfile.gettempdir()).glob("financas_demo_*"):
            if sobra.stat().st_mtime < limite:
                shutil.rmtree(sobra, ignore_errors=True)
        pasta = Path(tempfile.mkdtemp(prefix="financas_demo_"))
        banco = (pasta / "demo.db").resolve()
    # Trava de segurança: este script nunca pode escrever no banco real
    assert banco != BANCO_REAL, "o banco de demonstração não pode ser o financas.db real"
    inicializar.CAMINHO_BANCO = banco

    # Backup isolado ANTES de qualquer rota existir; sem --pasta-backup, uma temporária
    # própria (dentro da do banco, ou nova com --banco), apagada ao sair
    pasta_backup_temporaria = None
    if argumentos.pasta_backup:
        pasta_backup = argumentos.pasta_backup
    elif pasta is not None:
        pasta_backup = pasta / "backup"
    else:
        pasta_backup = pasta_backup_temporaria = Path(tempfile.mkdtemp(prefix="financas_demo_backup_"))
    try:
        isolar_backup(pasta_backup, sem_drive=argumentos.backup_sem_drive, sem_senha=argumentos.backup_sem_senha)
    except SystemExit:
        if pasta is not None:
            shutil.rmtree(pasta, ignore_errors=True)
        raise
    try:
        inicializar.main()
        conexao = inicializar.conectar()
        with conexao:
            resumo = semear(conexao, hoje)
        conexao.close()
        print(f"\nBanco de DEMONSTRAÇÃO: {banco}")
        print(f"Mês principal: {resumo['mes']:02d}/{resumo['ano']} (mais alguns lançamentos no "
              f"retrasado; {resumo['lancamentos']} lançamentos e {resumo['tetos']} tetos no total). "
              f"Mês atual: vazio.")
        print(f"API em http://127.0.0.1:{porta} — Ctrl+C para parar e apagar o banco.\n")
        # Sem debug/reloader: o reloader reiniciaria o processo sem a troca do banco
        main.app.run(port=porta, debug=False, use_reloader=False)
    finally:
        if pasta_backup_temporaria is not None:
            shutil.rmtree(pasta_backup_temporaria, ignore_errors=True)
        if pasta is not None:
            shutil.rmtree(pasta, ignore_errors=True)
            print("Banco de demonstração apagado.")


if __name__ == "__main__":
    main_demo()
