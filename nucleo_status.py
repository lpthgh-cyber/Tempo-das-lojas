#!/usr/bin/env python3
"""Núcleo de status do programa Hora do Pastel — Tempo das Lojas.

Cada PC de loja roda o programa no modo AGENTE e grava um arquivo
status-<loja>.json numa pasta sincronizada (OneDrive/Drive). O
programa no modo MASTER (PC do Gustavo) lê esses arquivos e mostra
todas as lojas, junto dos chamados por atraso gravados em
chamados.json na mesma pasta (arquivo alimentado a partir da
consolidação do Portal iFood).
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime
from pathlib import Path

LOJAS = ("nh", "caxias", "protasio", "floresta", "canoas",
         "saoleopoldo")
NOMES = {
    "nh": "Novo Hamburgo",
    "caxias": "Caxias do Sul",
    "protasio": "Protásio Alves",
    "floresta": "Floresta",
    "canoas": "Canoas",
    "saoleopoldo": "São Leopoldo",
}


def montar_status(loja: str, *, pedidos_hoje, tempo_exibido,
                  extra_rajada: int, sessao_ifood: str,
                  em_transito=None, finalizados=None,
                  tempo_motoboy_min=None, modo: str = "seco",
                  agora: datetime | None = None) -> dict:
    """Monta o dicionário de status de uma loja (serializável)."""
    if loja not in LOJAS:
        raise ValueError(f"loja desconhecida: {loja}")
    agora = agora or datetime.now()
    return {
        "loja": loja,
        "nome": NOMES[loja],
        "atualizado_em": agora.isoformat(timespec="seconds"),
        "pedidos_hoje": pedidos_hoje,
        "tempo_exibido_min": tempo_exibido,
        "extra_rajada_min": extra_rajada,
        "em_transito": em_transito,
        "finalizados": finalizados,
        "tempo_motoboy_min": tempo_motoboy_min,
        "sessao_ifood": sessao_ifood,
        "modo": modo,
    }


def status_fresco(status: dict, agora: datetime | None = None,
                  max_idade_s: int = 900) -> bool:
    """True se o status foi atualizado dentro da janela.

    Proteção contra replay: um arquivo de status antigo (ou de
    outro dia) copiado pra pasta não passa por atual.
    """
    agora = agora or datetime.now()
    try:
        ts = datetime.fromisoformat(status["atualizado_em"])
    except Exception:
        return False
    idade = (agora - ts).total_seconds()
    return -60 <= idade <= max_idade_s


def _canonico(status: dict) -> bytes:
    base = {k: v for k, v in status.items() if k != "assinatura"}
    return json.dumps(base, ensure_ascii=False, sort_keys=True).encode(
        "utf-8")


def assinar_status(status: dict, chave: str) -> dict:
    """Assina o status com a chave exclusiva da loja (HMAC).

    Segurança entre lojas: cada loja tem uma chave diferente no
    seu config. Sem a chave da NH, ninguém produz um status que o
    Master aceite como sendo da NH — e o mesmo vale pra Caxias
    não se passar por outra loja nem forjar números."""
    status["assinatura"] = hmac.new(
        chave.encode("utf-8"), _canonico(status),
        hashlib.sha256).hexdigest()
    return status


def assinatura_valida(status: dict, chave: str | None) -> bool | None:
    """True/False se há chave pra conferir; None se não há chave
    configurada (nada a conferir) ou o status não foi assinado."""
    if not chave or "assinatura" not in status:
        return None
    esperado = hmac.new(chave.encode("utf-8"), _canonico(status),
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, status["assinatura"])


def salvar_status(pasta: Path, status: dict) -> Path:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"status-{status['loja']}.json"
    destino.write_text(json.dumps(status, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    return destino


def carregar_status(pasta: Path,
                    chaves: dict | None = None) -> list[dict]:
    """Lê status-<loja>.json de todas as lojas; ignora arquivo ruim.

    Se `chaves` (loja -> chave) for passado, cada status ganha o
    campo "assinatura_ok" (True/False/None): o Master usa isso
    pra rejeitar status forjado por outra loja."""
    pasta = Path(pasta)
    saida: list[dict] = []
    for loja in LOJAS:
        arquivo = pasta / f"status-{loja}.json"
        if not arquivo.exists():
            saida.append({"loja": loja, "nome": NOMES[loja],
                          "atualizado_em": None,
                          "sessao_ifood": "sem dados"})
            continue
        try:
            status = json.loads(arquivo.read_text(encoding="utf-8"))
        except Exception:
            saida.append({"loja": loja, "nome": NOMES[loja],
                          "atualizado_em": None,
                          "sessao_ifood": "arquivo inválido"})
            continue
        if chaves is not None:
            status["assinatura_ok"] = assinatura_valida(
                status, chaves.get(loja))
        saida.append(status)
    return saida


def carregar_chamados(pasta: Path) -> dict[str, list[dict]]:
    """chamados.json: {loja: [{data, hora, motivo, pedido}, ...]}.

    Só entram chamados por atraso na visão do master; a filtragem
    por motivo é de quem alimenta o arquivo. Arquivo ausente = {}.
    """
    arquivo = Path(pasta) / "chamados.json"
    if not arquivo.exists():
        return {}
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {loja: list(dados.get(loja, [])) for loja in LOJAS}
