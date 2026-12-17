"""
Abre uma cópia do backup numa pasta SEPARADA e confere o conteúdo (teste de restauração).

    python scripts/restaurar_backup.py CAMINHO\\financas-AAAA-MM-DD-HHMMSS.zip
    python scripts/restaurar_backup.py CAMINHO\\financas.zip --destino OUTRA\\PASTA

Pede a senha pelo teclado (sem mostrar): digite a do PAPEL, não a do cofre do Windows.
Assim o teste prova que o papel abre a cópia.

O que faz: extrai o banco para uma pasta nova (por padrão, "restaurado-<data>" ao lado
do zip), roda o PRAGMA integrity_check e mostra a contagem de linhas por tabela, ao
lado da do banco atual (aberto só para leitura, para você comparar).

O que NUNCA faz: escrever no banco real, extrair para a pasta dele ou sobrescrever um
arquivo que já exista. Trocar o banco real é um passo MANUAL (veja docs/RESTAURAR.md).
"""

import argparse
import getpass
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pyzipper

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import backup  # noqa: E402  (precisa do backend no sys.path)
from app.db import inicializar  # noqa: E402


def destino_permitido(destino: Path, banco_real: Path) -> str | None:
    """Motivo de recusar o destino, ou None. Nunca a pasta do banco real nem pasta com arquivos."""
    destino, pasta_banco = destino.resolve(), banco_real.resolve().parent
    if destino == pasta_banco or pasta_banco in destino.parents or destino in pasta_banco.parents:
        return "O destino não pode ser a pasta do banco real (nem uma pasta que a contenha)."
    if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
        return "O destino já existe e não está vazio. Escolha uma pasta nova."
    return None


def restaurar(arquivo_zip: Path, destino: Path, senha: str) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    with pyzipper.AESZipFile(arquivo_zip) as zip_:
        zip_.setpassword(senha.encode("utf-8"))
        if zip_.namelist() != [backup.NOME_NO_ZIP]:
            raise ValueError("conteúdo inesperado")
        zip_.extract(backup.NOME_NO_ZIP, destino)
    return destino / backup.NOME_NO_ZIP


def main(argv=None, pedir=getpass.getpass, imprimir=print) -> int:
    parser = argparse.ArgumentParser(description="Restauração de teste do backup (nunca toca no banco real)")
    parser.add_argument("zip", type=Path, help="a cópia .zip (baixada do Drive ou da pasta local)")
    parser.add_argument("--destino", type=Path, help="pasta nova para extrair (padrão: ao lado do zip)")
    args = parser.parse_args(argv)

    if not args.zip.is_file():
        imprimir("Arquivo não encontrado.")
        return 1
    banco_real = inicializar.CAMINHO_BANCO
    destino = args.destino or args.zip.resolve().parent / f"restaurado-{datetime.now():%Y-%m-%d-%H%M%S}"
    motivo = destino_permitido(destino, banco_real)
    if motivo:
        imprimir(motivo)
        return 1

    senha = pedir("Senha do backup (a do papel; não aparece ao digitar): ")
    destino_existia = destino.exists()
    try:
        restaurado = restaurar(args.zip, destino, senha)
        integro, contagens = backup._analisar_banco(restaurado)
    except Exception:
        if not destino_existia:
            shutil.rmtree(destino, ignore_errors=True)  # não deixa pasta vazia ou pela metade
        imprimir("Não abriu: senha errada ou cópia corrompida.")
        return 1

    atual = None
    if banco_real.is_file():
        try:
            _, atual = backup._analisar_banco(banco_real)  # só leitura
        except Exception:
            atual = None

    imprimir(f"Banco extraído para uma pasta nova: {restaurado.parent}")
    imprimir(f"Integridade (PRAGMA integrity_check): {'ok' if integro else 'FALHOU'}")
    imprimir("")
    imprimir(f"{'tabela':<20}{'cópia':>10}{'banco atual':>14}")
    for tabela, quantidade in contagens.items():
        outra = "-" if atual is None else str(atual.get(tabela, "-"))
        imprimir(f"{tabela:<20}{quantidade:>10}{outra:>14}")
    imprimir("")
    imprimir("O banco real NÃO foi alterado. Para trocá-lo, siga o passo a passo de docs/RESTAURAR.md.")
    return 0 if integro else 1


if __name__ == "__main__":
    sys.exit(main())
