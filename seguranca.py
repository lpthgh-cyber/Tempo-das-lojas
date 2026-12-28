"""Segurança do Tempo das Lojas.

- Proteção de segredos do config (chave da loja e senha de app do
  e-mail) com DPAPI do Windows: o valor gravado no config.json fica
  cifrado para o usuário do Windows daquele PC; outro PC ou outro
  usuário não consegue ler. Fora do Windows, o valor fica como está
  (ambiente de desenvolvimento/teste).
- Registro de eventos de segurança em seguranca.log (sem segredos):
  login ok/falho, cadastro, redefinição de senha, bloqueio.
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys
from datetime import datetime

PREFIXO = "dpapi:"


def _dpapi_disponivel() -> bool:
    return sys.platform == "win32"


def proteger_valor(valor: str) -> str:
    """Cifra com DPAPI (Windows). Retorna 'dpapi:<base64>'.

    Fora do Windows ou em caso de erro, devolve o valor original —
    a proteção nunca pode travar o uso do programa.
    """
    if not valor or valor.startswith(PREFIXO):
        return valor
    if not _dpapi_disponivel():
        return valor
    try:
        class Blob(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_ulong),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        dados = valor.encode("utf-8")
        buf = ctypes.create_string_buffer(dados, len(dados))
        entrada = Blob(len(dados), ctypes.cast(buf,
                                               ctypes.POINTER(
                                                   ctypes.c_char)))
        saida = Blob()
        crypt = ctypes.windll.crypt32.CryptProtectData
        if not crypt(ctypes.byref(entrada), None, None, None, None,
                     0, ctypes.byref(saida)):
            return valor
        try:
            cifrado = ctypes.string_at(saida.pbData, saida.cbData)
            return PREFIXO + base64.b64encode(cifrado).decode()
        finally:
            ctypes.windll.kernel32.LocalFree(saida.pbData)
    except Exception:
        return valor


def desproteger_valor(valor: str) -> str:
    """Reverte proteger_valor. Valor sem prefixo volta como está."""
    if not valor or not valor.startswith(PREFIXO):
        return valor
    if not _dpapi_disponivel():
        return valor
    try:
        class Blob(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_ulong),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        bruto = base64.b64decode(valor[len(PREFIXO):])
        buf = ctypes.create_string_buffer(bruto, len(bruto))
        entrada = Blob(len(bruto), ctypes.cast(buf,
                                               ctypes.POINTER(
                                                   ctypes.c_char)))
        saida = Blob()
        if not ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(entrada), None, None, None, None, 0,
                ctypes.byref(saida)):
            return valor
        try:
            return ctypes.string_at(
                saida.pbData, saida.cbData).decode("utf-8")
        finally:
            ctypes.windll.kernel32.LocalFree(saida.pbData)
    except Exception:
        return valor


def eh_protegido(valor: str) -> bool:
    return bool(valor) and valor.startswith(PREFIXO)


def proteger_config(cfg: dict) -> bool:
    """Protege os segredos conhecidos de um config (no lugar).

    Retorna True se algo mudou (e o config deve ser regravado).
    """
    mudou = False
    for chave in ("chave_loja",):
        v = cfg.get(chave)
        if isinstance(v, str) and v and not eh_protegido(v):
            cfg[chave] = proteger_valor(v)
            mudou = mudou or eh_protegido(cfg[chave])
    smtp = cfg.get("smtp")
    if isinstance(smtp, dict):
        v = smtp.get("senha_app")
        if isinstance(v, str) and v and not eh_protegido(v):
            smtp["senha_app"] = proteger_valor(v)
            mudou = mudou or eh_protegido(smtp["senha_app"])
    chaves = cfg.get("chaves_lojas")
    if isinstance(chaves, dict):
        for loja, v in list(chaves.items()):
            if isinstance(v, str) and v and not eh_protegido(v):
                chaves[loja] = proteger_valor(v)
                mudou = mudou or eh_protegido(chaves[loja])
    return mudou


def segredo_config(cfg: dict, *caminho: str) -> str:
    """Lê um valor do config já desprotegido (ex.: smtp/senha_app)."""
    atual = cfg
    for parte in caminho:
        if not isinstance(atual, dict):
            return ""
        atual = atual.get(parte)
    if not isinstance(atual, str):
        return ""
    return desproteger_valor(atual)


def registrar_evento(pasta: str, evento: str, detalhe: str = "") -> None:
    """Acrescenta uma linha em seguranca.log (nunca grava segredos)."""
    linha = (f"{datetime.now().isoformat(timespec='seconds')} "
             f"{evento} {detalhe}\n")
    try:
        with open(os.path.join(pasta, "seguranca.log"), "a",
                  encoding="utf-8") as f:
            f.write(linha)
    except OSError:
        pass
