#!/usr/bin/env python3
"""Usuários e login do programa Tempo das Lojas.

Cada pessoa que usa o programa tem o seu login:
- papel "master": o gestor (Gustavo). Vê todas as lojas, a
  Visão Master e gerencia os usuários.
- papel "loja": um usuário por loja. Abre direto na tela da
  própria loja, sem Visão Master e sem trocar de loja.

As senhas NUNCA ficam gravadas em texto: ficam como hash
PBKDF2-HMAC-SHA256 com sal individual (padrão de mercado).
Arquivo: usuarios.json ao lado do programa.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta
from pathlib import Path

ITERACOES = 600_000          # padrão atual recomendado (OWASP)
ITERACOES_ANTIGO = 200_000   # hashes criados antes desta versão
PAPEIS = ("master", "loja")
RESET_VALIDADE_MIN = 30
SENHA_MIN = 8
MAX_FALHAS_LOGIN = 5         # tentativas erradas até bloquear
BLOQUEIO_MIN = 10            # minutos de bloqueio
MAX_TENTATIVAS_CODIGO = 5    # erros de código até invalidar
RESET_INTERVALO_MIN = 2      # intervalo mínimo entre códigos


def _hash(senha: str, sal_hex: str,
          iteracoes: int = ITERACOES) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", senha.encode("utf-8"),
        bytes.fromhex(sal_hex), iteracoes).hex()


def _iter_do(reg: dict) -> int:
    return int(reg.get("iter") or ITERACOES_ANTIGO)


def carregar(arquivo: Path) -> dict:
    arquivo = Path(arquivo)
    if not arquivo.exists():
        return {}
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except Exception:
        return {}


def salvar(arquivo: Path, usuarios: dict) -> None:
    Path(arquivo).write_text(
        json.dumps(usuarios, ensure_ascii=False, indent=2),
        encoding="utf-8")


def email_valido(email: str | None) -> bool:
    e = (email or "").strip()
    return "@" in e and "." in e.split("@")[-1] and len(e) >= 6


def criar_usuario(usuarios: dict, nome: str, senha: str,
                  papel: str, loja: str | None = None,
                  email: str | None = None) -> dict:
    nome = (nome or "").strip().lower()
    if not nome:
        raise ValueError("informe o nome de usuário")
    if not (3 <= len(nome) <= 30) or not all(
            c.isalnum() or c in "._-" for c in nome):
        raise ValueError("usuário: 3 a 30 caracteres, só letras, "
                         "números, ponto, hífen ou sublinhado")
    if nome in usuarios:
        raise ValueError(f"usuário já existe: {nome}")
    if len(senha or "") < SENHA_MIN:
        raise ValueError(
            f"a senha precisa de ao menos {SENHA_MIN} caracteres")
    if papel not in PAPEIS:
        raise ValueError(f"papel inválido: {papel}")
    if papel == "loja" and not loja:
        raise ValueError("usuário de loja precisa da loja dele")
    if not email_valido(email):
        raise ValueError("informe um e-mail válido (é por ele que "
                         "você redefine a senha)")
    if any(u.get("email") == email.strip().lower()
           for u in usuarios.values()):
        raise ValueError("este e-mail já tem um login")
    sal = secrets.token_hex(16)
    usuarios[nome] = {
        "sal": sal,
        "hash": _hash(senha, sal),
        "iter": ITERACOES,
        "papel": papel,
        "loja": loja if papel == "loja" else None,
        "email": email.strip().lower(),
        "falhas": 0,
        "bloqueado_ate": None,
    }
    return usuarios[nome]


def solicitar_redefinicao(usuarios: dict, email: str,
                          agora: datetime | None = None):
    """Gera um código de redefinição (6 dígitos) pro dono do
    e-mail. Retorna (nome, codigo) ou None se o e-mail não tem
    login — a tela responde sempre igual, pra não revelar quais
    e-mails têm conta. O código fica guardado como hash, vale
    RESET_VALIDADE_MIN minutos e só pode ser usado uma vez."""
    agora = agora or datetime.now()
    alvo = (email or "").strip().lower()
    for nome, reg in usuarios.items():
        if reg.get("email") == alvo:
            anterior = reg.get("reset") or {}
            gerado = anterior.get("gerado_em")
            if gerado and agora < datetime.fromisoformat(
                    gerado) + timedelta(minutes=RESET_INTERVALO_MIN):
                return None  # intervalo entre códigos: silêncio igual
            codigo = f"{secrets.randbelow(1_000_000):06d}"
            reg["reset"] = {
                "hash": _hash(codigo, reg["sal"], _iter_do(reg)),
                "expira": (agora + timedelta(
                    minutes=RESET_VALIDADE_MIN)).isoformat(),
                "gerado_em": agora.isoformat(),
                "tentativas": 0,
            }
            return nome, codigo
    return None


def redefinir_senha(usuarios: dict, nome: str, codigo: str,
                    nova_senha: str,
                    agora: datetime | None = None) -> bool:
    """Troca a senha usando o código enviado por e-mail."""
    agora = agora or datetime.now()
    reg = usuarios.get((nome or "").strip().lower())
    if not reg or "reset" not in reg:
        return False
    if agora > datetime.fromisoformat(reg["reset"]["expira"]):
        reg.pop("reset", None)
        return False
    if not secrets.compare_digest(
            _hash(codigo or "", reg["sal"], _iter_do(reg)),
            reg["reset"]["hash"]):
        reg["reset"]["tentativas"] = (
            reg["reset"].get("tentativas", 0) + 1)
        if reg["reset"]["tentativas"] >= MAX_TENTATIVAS_CODIGO:
            reg.pop("reset", None)  # código invalidado por tentativas
        return False
    if len(nova_senha or "") < SENHA_MIN:
        return False
    sal = secrets.token_hex(16)
    reg["sal"] = sal
    reg["hash"] = _hash(nova_senha, sal)
    reg["iter"] = ITERACOES
    reg["falhas"] = 0
    reg["bloqueado_ate"] = None
    reg.pop("reset", None)
    return True


def estado_login(usuarios: dict, nome: str,
                 agora: datetime | None = None) -> str:
    """"bloqueado" se a conta está em bloqueio temporário."""
    agora = agora or datetime.now()
    reg = usuarios.get((nome or "").strip().lower())
    if reg and reg.get("bloqueado_ate"):
        if agora < datetime.fromisoformat(reg["bloqueado_ate"]):
            return "bloqueado"
    return "livre"


def verificar(usuarios: dict, nome: str, senha: str,
              agora: datetime | None = None) -> dict | None:
    """Retorna o registro do usuário se a senha confere.

    Conta as falhas: MAX_FALHAS_LOGIN erros seguidos bloqueiam a
    conta por BLOQUEIO_MIN minutos (nem a senha certa entra).
    Sucesso zera o contador. Quem chama deve salvar o dicionário
    depois, pra persistir contador e bloqueio.
    """
    agora = agora or datetime.now()
    reg = usuarios.get((nome or "").strip().lower())
    if not reg:
        return None
    if estado_login(usuarios, nome, agora) == "bloqueado":
        return None
    candidato = _hash(senha or "", reg["sal"], _iter_do(reg))
    if secrets.compare_digest(candidato, reg["hash"]):
        reg["falhas"] = 0
        reg["bloqueado_ate"] = None
        return reg
    reg["falhas"] = reg.get("falhas", 0) + 1
    if reg["falhas"] >= MAX_FALHAS_LOGIN:
        reg["bloqueado_ate"] = (
            agora + timedelta(minutes=BLOQUEIO_MIN)).isoformat()
        reg["falhas"] = 0
    return None


def tem_master(usuarios: dict) -> bool:
    return any(u.get("papel") == "master" for u in usuarios.values())
