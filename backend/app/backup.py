"""
Backup do banco real (etapa de backup, ADR-035).

Como funciona, de ponta a ponta:
1. Uma cópia consistente do banco é tirada com a API de backup do SQLite
   (sqlite3.Connection.backup), mesmo com o app usando o banco. O arquivo .db
   original nunca é copiado "no braço" e nunca é alterado.
2. O SHA-256 da cópia diz se o banco mudou desde a última cópia guardada.
   A tarefa diária só gera arquivo novo se mudou; o botão manual sempre gera.
3. A cópia vira um zip com AES-256 (pyzipper), com a senha do Gerenciador de
   Credenciais do Windows (keyring). A senha nunca passa por argumento, arquivo,
   variável de ambiente, log ou mensagem de erro.
4. Teste F1, a cada cópia: destranca numa pasta temporária, roda o
   PRAGMA integrity_check e compara a contagem de linhas por tabela com a do
   banco de origem naquele instante. Se falhar, a cópia é descartada.
5. O zip é gravado com nome ".parcial" e só ganha o nome definitivo depois de
   pronto, na pasta local e na do Drive: o Drive nunca sobe um arquivo pela
   metade com nome válido.
6. A limpeza (retenção) só roda depois do passo 4 e nunca apaga a cópia mais
   recente.

Os caminhos vêm de variáveis de ambiente de usuário (FINANCAS_BACKUP_LOCAL e
FINANCAS_BACKUP_DRIVE), nunca do código. O estado fica em logs/ (fora do Git),
sem valores nem descrições de lançamentos.
"""

import ctypes
import errno
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
import zlib
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import keyring
import pyzipper

from app import registro
from app.db import inicializar

RAIZ = Path(__file__).resolve().parents[2]
PASTA_LOGS = RAIZ / "logs"
ARQUIVO_STATUS = PASTA_LOGS / "backup-status.json"
ARQUIVO_TRAVA = PASTA_LOGS / "backup.lock"
ARQUIVO_LOG = PASTA_LOGS / "backup.log"

VAR_LOCAL = "FINANCAS_BACKUP_LOCAL"
VAR_DRIVE = "FINANCAS_BACKUP_DRIVE"

# Onde a senha mora no Gerenciador de Credenciais (nome do "serviço" e do "usuário")
SERVICO_COFRE = "financas-backup"
USUARIO_COFRE = "zip-do-banco"
SENHA_MINIMA = 20
SENHA_MAXIMA = 128  # o cofre do Windows guarda ~1280 caracteres; folga de sobra

NOME_NO_ZIP = "financas.db"
PADRAO_NOME = re.compile(r"^financas-(\d{4})-(\d{2})-(\d{2})-(\d{6})\.zip$")

DIARIAS = 30  # últimas cópias diárias (uma por dia, a mais recente do dia)
MESES = 12  # mais uma por mês (a mais recente do mês) nos últimos 12 meses
VALIDADE_TRAVA = 600  # segundos: trava mais velha que isto é considerada abandonada
DIAS_ATRASO = 3  # sem tentativa há mais que isto: alerta na tela
PARCIAL_ANTIGO = 600  # segundos: ".parcial" mais velho que isto é sobra e é removido


class ErroBackup(Exception):
    """Falha do backup. A mensagem já é para o usuário ler: sem caminhos, senha nem dados."""


class BackupEmAndamento(ErroBackup):
    """Já existe outro backup rodando (a trava está presa a um processo vivo)."""


class DriveIndisponivel(ErroBackup):
    """A cópia local está boa, mas não deu para guardar no Drive."""


@dataclass
class Configuracao:
    banco: Path
    local: Path | None
    drive: Path | None
    arquivo_status: Path = ARQUIVO_STATUS
    arquivo_trava: Path = ARQUIVO_TRAVA
    arquivo_log: Path = ARQUIVO_LOG

    @classmethod
    def do_ambiente(cls) -> "Configuracao":
        """Lê as variáveis de usuário NA HORA (o banco também: o demo e os testes o trocam)."""

        def caminho(variavel: str) -> Path | None:
            valor = os.environ.get(variavel, "").strip()
            return Path(valor) if valor else None

        # Os arquivos de estado também são lidos na hora: os testes os apontam para pastas temporárias
        return cls(banco=inicializar.CAMINHO_BANCO, local=caminho(VAR_LOCAL), drive=caminho(VAR_DRIVE),
                   arquivo_status=ARQUIVO_STATUS, arquivo_trava=ARQUIVO_TRAVA, arquivo_log=ARQUIVO_LOG)


def _agora() -> datetime:
    """Hora local com fuso. Os testes trocam esta função."""
    return datetime.now().astimezone()


_registros: dict[str, logging.Logger] = {}


def _log(config: Configuracao) -> logging.Logger:
    chave = str(config.arquivo_log)
    if chave not in _registros:
        _registros[chave] = registro.abrir(f"financas.backup.{len(_registros)}", config.arquivo_log)
    return _registros[chave]


# ---------- Senha (Gerenciador de Credenciais do Windows) ----------

def obter_senha() -> str:
    try:
        senha = keyring.get_password(SERVICO_COFRE, USUARIO_COFRE)
    except Exception:
        # Sem a mensagem original: poderia citar algo que não queremos no log
        raise ErroBackup(
            "Não foi possível abrir o Gerenciador de Credenciais do Windows "
            "(a tarefa só funciona com o usuário logado)."
        ) from None
    if not senha:
        raise ErroBackup(
            "A senha do backup não está configurada. Rode scripts\\configurar_senha_backup.py."
        )
    return senha


def gravar_senha(senha: str) -> None:
    keyring.set_password(SERVICO_COFRE, USUARIO_COFRE, senha)


def senha_configurada() -> bool:
    try:
        return bool(keyring.get_password(SERVICO_COFRE, USUARIO_COFRE))
    except Exception:
        return False


# ---------- Trava (impede dois backups ao mesmo tempo) ----------

def processo_existe(pid: int) -> bool:
    """Atenção: no Windows, os.kill(pid, 0) ENCERRARIA o processo. Por isso a API do Windows."""
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ACESSO_NEGADO = 5
        manipulador = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not manipulador:
            return ctypes.get_last_error() == ACESSO_NEGADO  # existe, mas é de outro usuário
        try:
            codigo = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(manipulador, ctypes.byref(codigo))) and codigo.value == STILL_ACTIVE
        finally:
            kernel.CloseHandle(manipulador)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _ler_trava(arquivo: Path) -> dict | None:
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def _trava_abandonada(arquivo: Path, validade: float) -> bool:
    """Mais velha que a validade, ou o processo dono não existe mais."""
    dados = _ler_trava(arquivo)
    if dados is None:
        # Vazia ou ilegível: ou outro processo está escrevendo agora, ou sobrou lixo.
        # Só vale como abandonada depois de a validade passar.
        try:
            return time.time() - arquivo.stat().st_mtime > validade
        except OSError:
            return False  # sumiu: quem chamou tenta de novo
    try:
        idade = time.time() - float(dados["inicio"])
        pid = int(dados["pid"])
    except (KeyError, TypeError, ValueError):
        return True
    return idade > validade or not processo_existe(pid)


class Trava:
    """Arquivo-trava exclusivo (O_EXCL). Presa só enquanto o processo dono vive, até a validade."""

    def __init__(self, arquivo: Path, validade: float = VALIDADE_TRAVA, log: logging.Logger | None = None):
        self.arquivo = Path(arquivo)
        self.validade = validade
        self.log = log
        self.token = uuid.uuid4().hex

    @staticmethod
    def ativa(arquivo: Path, validade: float = VALIDADE_TRAVA) -> bool:
        """Só olha (não remove nada): há um backup rodando agora?"""
        return Path(arquivo).exists() and not _trava_abandonada(Path(arquivo), validade)

    def adquirir(self) -> "Trava":
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            try:
                descritor = os.open(self.arquivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if not _trava_abandonada(self.arquivo, self.validade):
                    raise BackupEmAndamento("Já existe um backup em andamento.") from None
                antiga = _ler_trava(self.arquivo)
                if antiga is not None and antiga.get("token") not in (None, ""):
                    # Confere de novo antes de apagar: outro processo pode ter trocado a trava
                    atual = _ler_trava(self.arquivo)
                    if atual is None or atual.get("token") != antiga.get("token"):
                        continue
                try:
                    self.arquivo.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    raise BackupEmAndamento("Já existe um backup em andamento.") from None
                if self.log:
                    self.log.warning("trava abandonada removida (backup anterior não terminou)")
                continue
            with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
                json.dump({"pid": os.getpid(), "inicio": time.time(), "token": self.token}, arquivo)
            return self
        raise BackupEmAndamento("Já existe um backup em andamento.")

    def liberar(self) -> None:
        dados = _ler_trava(self.arquivo)
        if dados is not None and dados.get("token") == self.token:
            try:
                self.arquivo.unlink()
            except OSError:
                pass


# ---------- Arquivo de status ----------

def ler_status(arquivo: Path) -> dict:
    try:
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def gravar_status(arquivo: Path, dados: dict) -> None:
    """Grava em arquivo temporário e troca (os.replace): quem lê nunca vê o arquivo pela metade."""
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_name(f"{arquivo.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(temporario, "w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.flush()
            os.fsync(saida.fileno())
        for tentativa in range(10):
            try:
                os.replace(temporario, arquivo)
                return
            except PermissionError:  # Windows: alguém está lendo neste instante
                if tentativa == 9:
                    raise
                time.sleep(0.05)
    finally:
        temporario.unlink(missing_ok=True)


def _registrar_sucesso(config, quando: datetime, sem_mudancas: bool, manual: bool,
                       aviso: str | None, copia: dict | None) -> None:
    status = ler_status(config.arquivo_status)
    status["versao"] = 1
    status["ultima_tentativa"] = {
        "quando": quando.isoformat(timespec="seconds"), "ok": True, "erro": aviso,
        "so_local": aviso is not None, "sem_mudancas": sem_mudancas, "manual": manual,
    }
    status["ultimo_sucesso"] = {"quando": quando.isoformat(timespec="seconds"), "sem_mudancas": sem_mudancas}
    if copia is not None:
        status["ultima_copia"] = copia
    gravar_status(config.arquivo_status, status)


def _registrar_falha(config, quando: datetime, mensagem: str, manual: bool) -> None:
    status = ler_status(config.arquivo_status)
    status["versao"] = 1
    status["ultima_tentativa"] = {
        "quando": quando.isoformat(timespec="seconds"), "ok": False, "erro": mensagem,
        "so_local": False, "sem_mudancas": False, "manual": manual,
    }
    gravar_status(config.arquivo_status, status)


def status_para_tela(config: Configuracao) -> dict:
    """O que a tela de Configurações mostra. O frontend exibe, não recalcula (ADR-027)."""
    status = ler_status(config.arquivo_status)
    tentativa = status.get("ultima_tentativa") or None
    sucesso = status.get("ultimo_sucesso") or None
    copia = status.get("ultima_copia") or None

    alerta, mensagem, detalhe = False, None, None
    if tentativa is None:
        situacao = "nunca"
    elif not tentativa.get("ok"):
        situacao, alerta, mensagem = "falhou", True, tentativa.get("erro") or "O backup falhou."
    elif tentativa.get("so_local"):
        situacao, alerta = "so_local", True
        mensagem, detalhe = "Backup só local: Drive indisponível", tentativa.get("erro")
    else:
        situacao = "ok"
        try:
            quando = datetime.fromisoformat(tentativa["quando"])
            if _agora() - quando > timedelta(days=DIAS_ATRASO):
                situacao, alerta = "atrasado", True
                mensagem = f"O backup não roda há mais de {DIAS_ATRASO} dias."
        except (KeyError, TypeError, ValueError):
            situacao, alerta, mensagem = "falhou", True, "O arquivo de status do backup está ilegível."

    return {
        "estado": "em_andamento" if Trava.ativa(config.arquivo_trava) else "parado",
        "situacao": situacao,
        "alerta": alerta,
        "mensagem": mensagem,
        "detalhe": detalhe,
        "ultima_verificacao": sucesso.get("quando") if sucesso else None,
        "sem_mudancas": bool(sucesso and sucesso.get("sem_mudancas")),
        "ultima_copia": copia.get("quando") if copia else None,
    }


# ---------- Cópia, conferência e zip ----------

@contextmanager
def _traduzir_erros_de_disco(onde: str, classe=ErroBackup):
    try:
        yield
    except OSError as erro:
        if erro.errno == errno.ENOSPC:
            raise classe(f"Sem espaço em disco {onde}.") from None
        raise classe(f"Não foi possível gravar {onde}: {erro.strerror or 'erro de disco'}.") from None


def _remover(arquivo: Path) -> None:
    """Apaga sem estragar o erro original (ex.: o Drive sumiu no meio)."""
    try:
        arquivo.unlink(missing_ok=True)
    except OSError:
        pass


def _sha256(arquivo: Path) -> str:
    resumo = hashlib.sha256()
    with open(arquivo, "rb") as entrada:
        for bloco in iter(lambda: entrada.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def _copiar_banco(origem: Path, destino: Path) -> None:
    """Cópia consistente pela API de backup do SQLite. A origem é aberta SÓ para leitura."""
    with closing(sqlite3.connect(Path(origem).resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as de:
        with closing(sqlite3.connect(destino)) as para:
            de.backup(para)


def _integridade_ok(conexao: sqlite3.Connection) -> bool:
    return [linha[0] for linha in conexao.execute("PRAGMA integrity_check")] == ["ok"]


def _contar_linhas(conexao: sqlite3.Connection) -> dict[str, int]:
    tabelas = [linha[0] for linha in conexao.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    return {nome: conexao.execute('SELECT count(*) FROM "{}"'.format(nome.replace('"', '""'))).fetchone()[0]
            for nome in tabelas}


def _analisar_banco(arquivo: Path) -> tuple[bool, dict[str, int]]:
    with closing(sqlite3.connect(Path(arquivo).resolve().as_uri() + "?mode=ro", uri=True)) as conexao:
        return _integridade_ok(conexao), _contar_linhas(conexao)


def _criar_zip(banco: Path, destino: Path, senha: str) -> None:
    with pyzipper.AESZipFile(destino, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zip_:
        zip_.setpassword(senha.encode("utf-8"))
        zip_.setencryption(pyzipper.WZ_AES, nbits=256)
        zip_.write(banco, arcname=NOME_NO_ZIP)


def verificar_zip(arquivo_zip: Path, senha: str, esperado: dict[str, int]) -> None:
    """Teste F1: destranca numa pasta temporária, confere a integridade e as contagens, e apaga a pasta."""
    pasta = Path(tempfile.mkdtemp(prefix="financas_verificacao_"))
    falha = "A cópia não abriu com a senha, está corrompida ou não confere com o banco."
    try:
        try:
            with pyzipper.AESZipFile(arquivo_zip) as zip_:
                zip_.setpassword(senha.encode("utf-8"))
                if zip_.namelist() != [NOME_NO_ZIP]:
                    raise ErroBackup(falha)
                zip_.extract(NOME_NO_ZIP, pasta)
            integro, contagens = _analisar_banco(pasta / NOME_NO_ZIP)
        except ErroBackup:
            raise
        except (RuntimeError, pyzipper.BadZipFile, zlib.error, EOFError, sqlite3.DatabaseError, OSError):
            raise ErroBackup(falha) from None
        if not integro or contagens != esperado:
            raise ErroBackup(falha)
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def _pasta_local(config: Configuracao) -> Path:
    if config.local is None:
        raise ErroBackup(f"A pasta local de backup não está definida (variável {VAR_LOCAL}).")
    with _traduzir_erros_de_disco("na pasta local de backup"):
        config.local.mkdir(parents=True, exist_ok=True)
    return config.local


def _copia_anterior(pasta_local: Path, ultima: dict | None) -> Path | None:
    nome = (ultima or {}).get("arquivo")
    if not isinstance(nome, str) or not PADRAO_NOME.match(nome):
        return None
    arquivo = pasta_local / nome
    return arquivo if arquivo.is_file() else None


def _criar_copia_local(pasta_local: Path, nome: str, snapshot: Path, senha: str,
                       contagens: dict[str, int]) -> Path:
    final = pasta_local / nome
    parcial = pasta_local / f"{nome}.parcial"
    try:
        with _traduzir_erros_de_disco("na pasta local de backup"):
            _criar_zip(snapshot, parcial, senha)
        verificar_zip(parcial, senha, contagens)  # F1, ainda com nome .parcial
        with _traduzir_erros_de_disco("na pasta local de backup"):
            os.replace(parcial, final)
    finally:
        _remover(parcial)
    return final


def _enviar_ao_drive(config: Configuracao, copia_local: Path, hoje: date, log: logging.Logger) -> None:
    if config.drive is None:
        raise DriveIndisponivel(f"A pasta do Drive não está definida (variável {VAR_DRIVE}).")
    pasta = config.drive
    if not pasta.exists():
        if not pasta.parent.exists():
            raise DriveIndisponivel("Pasta do Drive não encontrada (o Google Drive para computador está aberto?).")
        with _traduzir_erros_de_disco("no Drive", DriveIndisponivel):
            pasta.mkdir()
    destino = pasta / copia_local.name
    parcial = pasta / f"{copia_local.name}.parcial"
    try:
        with _traduzir_erros_de_disco("no Drive", DriveIndisponivel):
            if not (destino.is_file() and destino.stat().st_size == copia_local.stat().st_size
                    and _sha256(destino) == _sha256(copia_local)):
                shutil.copyfile(copia_local, parcial)
                if _sha256(parcial) != _sha256(copia_local):
                    raise DriveIndisponivel("A cópia no Drive não confere com a local.")
                os.replace(parcial, destino)
                log.info("copia enviada ao Drive: %s", copia_local.name)
    finally:
        _remover(parcial)
    # A cópia já está no Drive: falha só na limpeza não vira "Drive indisponível"
    try:
        aplicar_retencao(pasta, hoje, log)
    except OSError:
        log.warning("não foi possível limpar a pasta do Drive")


# ---------- Retenção ----------

def _data_do_nome(nome: str) -> datetime | None:
    achou = PADRAO_NOME.match(nome)
    if not achou:
        return None
    ano, mes, dia, hms = achou.groups()
    try:
        return datetime(int(ano), int(mes), int(dia), int(hms[:2]), int(hms[2:4]), int(hms[4:]))
    except ValueError:
        return None


def aplicar_retencao(pasta: Path, hoje: date, log: logging.Logger | None = None) -> list[str]:
    """
    Mantém: a cópia mais recente de cada um dos últimos DIARIAS dias com cópia, mais a mais
    recente de cada um dos últimos MESES meses. Remove ".parcial" antigos. Só toca em arquivos
    com o nome das cópias; nunca apaga a mais recente. Devolve os nomes removidos.
    """
    pasta = Path(pasta)
    copias: list[tuple[datetime, Path]] = []
    for arquivo in pasta.iterdir():
        if arquivo.name.endswith(".parcial"):
            try:
                if time.time() - arquivo.stat().st_mtime > PARCIAL_ANTIGO:
                    arquivo.unlink()
                    if log:
                        log.info("sobra .parcial removida: %s", arquivo.name)
            except OSError:
                pass
            continue
        data = _data_do_nome(arquivo.name)
        if data is not None and arquivo.is_file():
            copias.append((data, arquivo))
    if not copias:
        return []
    copias.sort(key=lambda item: item[0], reverse=True)

    por_dia: dict[date, Path] = {}
    por_mes: dict[tuple[int, int], Path] = {}
    for data, arquivo in copias:  # da mais nova para a mais velha: a primeira de cada grupo é a mais nova
        por_dia.setdefault(data.date(), arquivo)
        por_mes.setdefault((data.year, data.month), arquivo)

    manter = {por_dia[dia] for dia in sorted(por_dia, reverse=True)[:DIARIAS]}
    indice_hoje = hoje.year * 12 + hoje.month - 1
    for deslocamento in range(MESES):
        indice = indice_hoje - deslocamento
        arquivo = por_mes.get((indice // 12, indice % 12 + 1))
        if arquivo is not None:
            manter.add(arquivo)
    manter.add(copias[0][1])  # a mais recente nunca sai

    removidas = []
    for _, arquivo in copias:
        if arquivo not in manter:
            try:
                arquivo.unlink()
                removidas.append(arquivo.name)
            except OSError:
                if log:
                    log.warning("não foi possível remover a cópia antiga %s", arquivo.name)
    if removidas and log:
        log.info("retenção removeu %d cópia(s) antiga(s)", len(removidas))
    return removidas


# ---------- Orquestração ----------

def _fazer_backup(config: Configuracao, forcar: bool, log: logging.Logger) -> dict:
    senha = obter_senha()
    pasta_local = _pasta_local(config)
    if not Path(config.banco).is_file():
        raise ErroBackup("O banco de dados não foi encontrado.")

    temporaria = Path(tempfile.mkdtemp(prefix="financas_backup_"))
    try:
        snapshot = temporaria / NOME_NO_ZIP
        try:
            _copiar_banco(config.banco, snapshot)
            integro, contagens = _analisar_banco(snapshot)
        except sqlite3.Error:
            raise ErroBackup("Não foi possível ler o banco de dados.") from None
        if not integro:
            raise ErroBackup("O banco de dados não passou na verificação de integridade.")
        hash_banco = _sha256(snapshot)

        status = ler_status(config.arquivo_status)
        ultima = status.get("ultima_copia")
        anterior = _copia_anterior(pasta_local, ultima)
        sem_mudancas = (not forcar and anterior is not None and ultima.get("hash_banco") == hash_banco)

        agora = _agora()
        if sem_mudancas:
            verificar_zip(anterior, senha, contagens)
            copia_local, nova_copia = anterior, None
            log.info("banco sem mudanças; a última cópia foi conferida")
        else:
            nome = f"financas-{agora:%Y-%m-%d-%H%M%S}.zip"
            copia_local = _criar_copia_local(pasta_local, nome, snapshot, senha, contagens)
            nova_copia = {
                "quando": agora.isoformat(timespec="seconds"), "arquivo": nome,
                "tamanho": copia_local.stat().st_size, "hash_banco": hash_banco,
            }
            log.info("copia local criada e conferida: %s (%d bytes)", nome, nova_copia["tamanho"])
    finally:
        shutil.rmtree(temporaria, ignore_errors=True)

    # Só agora (cópia nova já conferida) a limpeza e o Drive
    aviso = None
    try:
        _enviar_ao_drive(config, copia_local, agora.date(), log)
    except DriveIndisponivel as erro:
        aviso = str(erro)
        log.warning("Drive indisponível: %s", aviso)
    try:
        aplicar_retencao(pasta_local, agora.date(), log)
    except OSError:
        log.warning("não foi possível limpar a pasta local")

    return {"sem_mudancas": sem_mudancas, "aviso": aviso, "copia": nova_copia, "arquivo": copia_local.name}


def executar_backup(config: Configuracao, forcar: bool = False, trava: Trava | None = None) -> dict:
    """
    Faz um backup. forcar=True (botão manual) sempre gera cópia nova; a tarefa diária só gera
    se o banco mudou. Levanta BackupEmAndamento se já houver outro e ErroBackup nas falhas (o
    status e o log já foram escritos). Devolve {"ok", "sem_mudancas", "so_local", "arquivo", "mensagem"}.
    """
    log = _log(config)
    if trava is None:
        trava = Trava(config.arquivo_trava, log=log).adquirir()
    try:
        log.info("backup iniciado (%s)", "manual" if forcar else "diario")
        try:
            resultado = _fazer_backup(config, forcar, log)
        except ErroBackup as erro:
            log.error("backup falhou: %s", erro)
            _registrar_falha(config, _agora(), str(erro), forcar)
            raise
        except Exception:
            log.exception("erro inesperado no backup")
            mensagem = "Erro inesperado no backup. Veja logs\\backup.log."
            _registrar_falha(config, _agora(), mensagem, forcar)
            raise ErroBackup(mensagem) from None
        _registrar_sucesso(config, _agora(), resultado["sem_mudancas"], forcar,
                           resultado["aviso"], resultado["copia"])
        so_local = resultado["aviso"] is not None
        log.info("backup terminou (%s)", "so local" if so_local else
                 "sem mudancas" if resultado["sem_mudancas"] else "ok")
        return {
            "ok": True, "sem_mudancas": resultado["sem_mudancas"], "so_local": so_local,
            "arquivo": resultado["arquivo"],
            "mensagem": ("Backup só local: " + resultado["aviso"]) if so_local else
                        "Backup feito (sem mudanças)" if resultado["sem_mudancas"] else "Backup feito",
        }
    finally:
        trava.liberar()


def iniciar_em_segundo_plano(config: Configuracao, forcar: bool = True) -> None:
    """Para o botão: pega a trava AGORA (409 se ocupada) e roda o backup numa thread."""
    log = _log(config)
    trava = Trava(config.arquivo_trava, log=log).adquirir()

    def tarefa():
        try:
            executar_backup(config, forcar=forcar, trava=trava)
        except Exception:
            pass  # já registrado no status e no log

    try:
        threading.Thread(target=tarefa, name="backup", daemon=True).start()
    except Exception:
        trava.liberar()
        raise
