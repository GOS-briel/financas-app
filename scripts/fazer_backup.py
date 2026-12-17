"""
Faz o backup do banco real (a tarefa agendada roda este arquivo; também serve à mão).

    python scripts/fazer_backup.py            # diário: só gera cópia nova se o banco mudou
    python scripts/fazer_backup.py --forcar   # sempre gera cópia nova (como o botão do app)

Código de saída (aparece como "resultado" na tarefa agendada):
    0  backup feito (ou banco sem mudanças e a última cópia conferida)
    1  falhou (a mensagem está em logs/backup.log e em logs/backup-status.json)
    2  cópia local feita, mas o Drive estava indisponível
    3  já existia outro backup rodando

Não depende de janela aberta nem do "Iniciar Finanças": lê o banco direto, pela API de
backup do SQLite. Os caminhos vêm das variáveis de usuário FINANCAS_BACKUP_LOCAL e
FINANCAS_BACKUP_DRIVE; a senha, do Gerenciador de Credenciais do Windows.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import backup  # noqa: E402  (precisa do backend no sys.path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Backup criptografado do banco")
    parser.add_argument("--forcar", action="store_true", help="gera cópia nova mesmo sem mudanças")
    forcar = parser.parse_args(argv).forcar
    try:
        resultado = backup.executar_backup(backup.Configuracao.do_ambiente(), forcar=forcar)
    except backup.BackupEmAndamento as erro:
        print(erro)
        return 3
    except backup.ErroBackup as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return 1
    print(resultado["mensagem"])
    return 2 if resultado["so_local"] else 0


if __name__ == "__main__":
    sys.exit(main())
