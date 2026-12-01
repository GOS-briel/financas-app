"""
Carimbo da casca do PWA (ADR-033): registra a versão do cache e o hash dos
arquivos guardados pelo Service Worker em tests/casca_versao.json.

    python scripts/carimbar_casca.py

Fluxo quando muda um arquivo do frontend que está no PRE_CACHE do sw.js:
  1. aumente VERSAO_CACHE no frontend/sw.js (formato AAAA.MM.DD-N);
  2. rode este script.
O teste tests/unit/test_casca_pwa.py (no CI) falha se os arquivos mudaram e a
versão não, ou se a versão mudou e o registro não foi atualizado.

O hash normaliza finais de linha (CRLF -> LF) dos arquivos de texto: o checkout
no Windows usa CRLF e o do CI (Linux) usa LF; sem isso, os hashes não bateriam.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FRONTEND = RAIZ / "frontend"
REGISTRO = RAIZ / "tests" / "casca_versao.json"

EXTENSOES_TEXTO = {".html", ".css", ".js", ".json", ".md", ".svg", ".txt"}
RE_VERSAO = re.compile(r"^const VERSAO_CACHE = '([^']+)';", re.MULTILINE)
RE_LISTA = re.compile(r"^const PRE_CACHE = \[(.*?)^\];", re.MULTILINE | re.DOTALL)
RE_ITEM = re.compile(r"'([^']+)'")
RE_FORMATO_VERSAO = re.compile(r"^\d{4}\.\d{2}\.\d{2}-\d+$")


def ler_versao(texto_sw: str) -> str:
    achado = RE_VERSAO.search(texto_sw)
    if achado is None:
        raise ValueError("VERSAO_CACHE não encontrada no sw.js")
    return achado.group(1)


def ler_pre_cache(texto_sw: str) -> list[str]:
    achado = RE_LISTA.search(texto_sw)
    if achado is None:
        raise ValueError("PRE_CACHE não encontrada no sw.js")
    return RE_ITEM.findall(achado.group(1))


def arquivo_do_caminho(frontend: Path, caminho: str) -> Path:
    """'./' é o index.html; o resto é relativo à pasta frontend/."""
    return frontend / ("index.html" if caminho in ("./", "") else caminho)


def conteudo_normalizado(arquivo: Path) -> bytes:
    dados = arquivo.read_bytes()
    if arquivo.suffix.lower() in EXTENSOES_TEXTO:
        dados = dados.replace(b"\r\n", b"\n")
    return dados


def hash_casca(frontend: Path, caminhos: list[str]) -> str:
    """SHA-256 dos arquivos do pré-cache, em ordem fixa, com o nome de cada um."""
    resumo = hashlib.sha256()
    arquivos = sorted({arquivo_do_caminho(frontend, c).relative_to(frontend).as_posix() for c in caminhos})
    for nome in arquivos:
        resumo.update(nome.encode("utf-8") + b"\0")
        resumo.update(conteudo_normalizado(frontend / nome) + b"\0")
    return resumo.hexdigest()


def estado_atual(frontend: Path = FRONTEND) -> dict:
    texto = (frontend / "sw.js").read_text(encoding="utf-8")
    return {"versao": ler_versao(texto), "hash": hash_casca(frontend, ler_pre_cache(texto))}


def verificar(registro: dict, atual: dict) -> str | None:
    """None se está em dia; senão, a mensagem que explica o que fazer."""
    if atual["versao"] == registro["versao"]:
        if atual["hash"] != registro["hash"]:
            return (f"Arquivos da casca do PWA mudaram, mas VERSAO_CACHE continua "
                    f"'{atual['versao']}'. Aumente VERSAO_CACHE no frontend/sw.js e rode "
                    f"python scripts/carimbar_casca.py.")
        return None
    return (f"VERSAO_CACHE mudou ('{registro['versao']}' -> '{atual['versao']}'), mas o registro "
            f"não. Rode python scripts/carimbar_casca.py.")


def carimbar(frontend: Path = FRONTEND, registro: Path = REGISTRO) -> dict:
    atual = estado_atual(frontend)
    if not RE_FORMATO_VERSAO.match(atual["versao"]):
        raise ValueError(f"VERSAO_CACHE '{atual['versao']}' fora do formato AAAA.MM.DD-N")
    if registro.exists():
        anterior = json.loads(registro.read_text(encoding="utf-8"))
        # Recusa gravar hash novo com a versão antiga: isso esconderia a mudança
        if anterior["versao"] == atual["versao"] and anterior["hash"] != atual["hash"]:
            raise ValueError(f"Os arquivos mudaram e VERSAO_CACHE continua '{atual['versao']}'. "
                             f"Aumente a versão no sw.js antes de carimbar.")
    conteudo = {
        "versao": atual["versao"],
        "hash": atual["hash"],
        "gerado_por": "scripts/carimbar_casca.py — não edite à mão (ADR-033)",
    }
    registro.write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return conteudo


if __name__ == "__main__":
    try:
        resultado = carimbar()
    except ValueError as erro:
        sys.exit(f"ERRO: {erro}")
    print(f"Carimbo gravado em {REGISTRO.relative_to(RAIZ).as_posix()}: "
          f"versão {resultado['versao']}, hash {resultado['hash'][:12]}…")
