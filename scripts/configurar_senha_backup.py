"""
Guarda a senha do backup no Gerenciador de Credenciais do Windows.

    python scripts/configurar_senha_backup.py

Pede a senha DUAS vezes, sem mostrar o que você digita. Exige no mínimo 20 caracteres.
A senha nunca é um argumento, nunca vai para arquivo, variável de ambiente, log ou
tela: só do teclado direto para o cofre do Windows.

IMPORTANTE: anote a senha NO PAPEL e guarde em lugar seguro. Se o PC se perder, é o
papel que abre as cópias do Google Drive. Sem a senha, as cópias não abrem.
"""

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import backup  # noqa: E402  (precisa do backend no sys.path)


def validar(senha: str) -> str | None:
    """Motivo de recusar a senha, ou None se estiver boa."""
    if len(senha) < backup.SENHA_MINIMA:
        return f"A senha precisa ter pelo menos {backup.SENHA_MINIMA} caracteres (frase longa é melhor)."
    if len(senha) > backup.SENHA_MAXIMA:
        return f"A senha pode ter no máximo {backup.SENHA_MAXIMA} caracteres."
    return None


def main(pedir=getpass.getpass, perguntar=input, imprimir=print) -> int:
    if backup.senha_configurada():
        imprimir("Já existe uma senha de backup guardada neste PC.")
        imprimir("Trocar NÃO muda as cópias antigas: elas continuam pedindo a senha de quando foram feitas.")
        if perguntar("Trocar mesmo? Digite SIM para trocar: ").strip().upper() != "SIM":
            imprimir("Nada foi alterado.")
            return 1
    senha = pedir("Senha do backup (não aparece ao digitar): ")
    motivo = validar(senha)
    if motivo:
        imprimir(motivo)
        return 1
    if pedir("Repita a senha: ") != senha:
        imprimir("As duas senhas não são iguais. Nada foi gravado.")
        return 1
    try:
        backup.gravar_senha(senha)
        conferido = backup.obter_senha() == senha
    except Exception:
        imprimir("Não foi possível gravar no Gerenciador de Credenciais do Windows.")
        return 1
    if not conferido:
        imprimir("A senha gravada não bate com a digitada. Tente de novo.")
        return 1
    imprimir("Senha gravada no Gerenciador de Credenciais do Windows.")
    imprimir("AGORA: anote a senha no papel e guarde em lugar seguro. Sem ela as cópias não abrem.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
