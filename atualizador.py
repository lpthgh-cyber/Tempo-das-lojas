"""Atualização automática do Tempo das Lojas.

O app confere a versão publicada no repositório GitHub
(lpthgh-cyber/Tempo-das-lojas, público por decisão do
Gustavo em 28/12/2026) e, havendo versão nova, baixa o
pacote e troca os arquivos do programa — preservando a
configuração, os usuários e os dados vivos de cada loja.
Quem publica versão nova é a Muse, subindo o versao.json
da raiz do repositório junto das mudanças.
"""
import io
import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

REPO = "lpthgh-cyber/Tempo-das-lojas"
URL_VERSAO = (f"https://raw.githubusercontent.com/{REPO}"
              "/main/versao.json")
URL_PACOTE = (f"https://github.com/{REPO}"
              "/archive/refs/heads/main.zip")
ARQ_VERSAO = "versao.json"

# Nunca sobrescrever na atualização: configuração, usuários
# e os dados que cada loja gera rodando.
PROTEGIDOS = {
    "config.json", "usuarios.json", "versao.json",
    "chamados.json", "seguranca.log", "erro-app.log",
}
PADROES_PROTEGIDOS = ("status-", "aprendizado-", "historico-",
                      "respondedor-")
PASTAS_IGNORADAS = {"build-exe", "__pycache__", ".git"}


def _tupla(versao: str) -> tuple:
    partes = []
    for p in str(versao).replace("-", ".").split("."):
        partes.append(int(p) if p.isdigit() else 0)
    return tuple(partes)


def mais_nova(remota: str, local: str) -> bool:
    return _tupla(remota) > _tupla(local)


def versao_local(pasta: Path) -> str:
    try:
        dados = json.loads(
            (Path(pasta) / ARQ_VERSAO).read_text(encoding="utf-8"))
        return str(dados.get("versao", "0.0.0"))
    except Exception:
        return "0.0.0"


def _baixar(url: str, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(
        url, headers={"User-Agent": "TempoDasLojas/Atualizador"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def versao_remota(baixar=_baixar) -> str | None:
    try:
        dados = json.loads(baixar(URL_VERSAO).decode("utf-8"))
        return str(dados.get("versao"))
    except Exception:
        return None


def _protegido(rel: Path) -> bool:
    if rel.name in PROTEGIDOS:
        return True
    if any(rel.name.startswith(p) for p in PADROES_PROTEGIDOS):
        return True
    return any(parte in PASTAS_IGNORADAS for parte in rel.parts)


def aplicar_pacote(conteudo_zip: bytes, destino: Path) -> int:
    """Extrai o zip do repositório sobre a pasta do programa,
    pulando os arquivos protegidos. Devolve quantos arquivos
    foram trocados."""
    destino = Path(destino)
    trocados = 0
    with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as z:
        for info in z.infolist():
            partes = Path(info.filename).parts
            if len(partes) < 2 or info.is_dir():
                continue
            rel = Path(*partes[1:])  # tira a pasta-raiz do zip
            if _protegido(rel):
                continue
            alvo = destino / rel
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as origem, open(alvo, "wb") as f:
                shutil.copyfileobj(origem, f)
            trocados += 1
    return trocados


def verificar_e_atualizar(pasta: Path,
                          baixar=_baixar) -> dict:
    """Confere a versão e, se houver nova, atualiza a pasta.
    Nunca levanta exceção: devolve o que aconteceu."""
    pasta = Path(pasta)
    local = versao_local(pasta)
    remota = versao_remota(baixar)
    if remota is None:
        return {"ok": False, "atualizou": False, "versao": local,
                "mensagem": "não consegui conferir a versão "
                            "(sem internet ou repositório "
                            "indisponível)"}
    if not mais_nova(remota, local):
        return {"ok": True, "atualizou": False, "versao": local,
                "mensagem": f"o app já está na versão atual "
                            f"({local})"}
    try:
        pacote = baixar(URL_PACOTE, timeout=60.0)
        trocados = aplicar_pacote(pacote, pasta)
        (pasta / ARQ_VERSAO).write_text(
            json.dumps({"versao": remota}, ensure_ascii=False),
            encoding="utf-8")
    except Exception as e:
        return {"ok": False, "atualizou": False, "versao": local,
                "mensagem": f"falha ao baixar ou aplicar a "
                            f"atualização: {e}"}
    return {"ok": True, "atualizou": True, "versao": remota,
            "arquivos": trocados,
            "mensagem": f"atualizado para a versão {remota} "
                        f"({trocados} arquivos)"}
