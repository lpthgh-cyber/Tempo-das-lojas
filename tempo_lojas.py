#!/usr/bin/env python3
"""Tempo exibido iFood — Novo Hamburgo + Caxias do Sul.

Roda no PC do Gustavo, no Chrome dele já logado. A cada 30 s lê os
pedidos do dia das duas lojas na aba do DRE ao vivo e mantém o tempo
exibido de cada loja na sua regra, ajustando no Portal iFood quando o
degrau muda (salva e relê para confirmar).

Regras
------
NH: abertura 40 (10:30–11:00, pré-ajuste às 23:00), base 20.
12 anéis iguais.

Caxias: base é a escada verificada no Portal em 26/12/2026 19:36
(20 até 2,5 km; 25 de 3 a 5 km; 30 em 6–7 km; 35 de 7 a 20 km —
13 anéis). Abertura
(primeiros 30 min) = escada + ABERTURA_EXTRA_CAXIAS; pré-ajuste às
23:00 deixa a abertura pronta. Domingo Caxias abre 17:00, então a
abertura dela no domingo é 17:00–17:30; fora do horário dela não há
rajada, só pré-ajuste/abertura.

Rajada (regra do Gustavo em 27/12/2026, vale pras duas lojas):
>=8 pedidos novos em 5 min soma +15 min sobre o tempo vigente
(base/escada + extra já acumulado), no máximo um disparo a cada
5 min e teto de +30 sobre a base/escada. Sem nova rajada, desce
gradualmente: -5 min a cada 5 min até voltar à base/escada
(ex.: NH 20 -> 35 -> 30 -> 25 -> 20).

Segurança
---------
- Por padrão roda em MODO SECO (só registra o que faria).
- Uma aba do Portal por loja. Antes de aplicar, o script confere o
  nome da loja no topo da aba; se não confirmar que é a loja certa,
  NÃO aplica e registra o erro no log.
- O script não digita senha nem código. Se o Portal deslogar, ele
  registra e tenta de novo no ciclo seguinte.

Uso
---
  python tempo_lojas.py                          (modo seco)
  python tempo_lojas.py --aplicar                (aplica de verdade)
  python tempo_lojas.py --aplicar --forcar nh:20 (teste manual NH)
  python tempo_lojas.py --aplicar --forcar caxias:rajada
  python tempo_lojas.py --lojas caxias           (só uma loja)
  python tempo_lojas.py --testar-alerta          (dispara o pop-up
                         de teste do aviso de sessão caída do iFood)

Aviso de sessão caída: a cada ciclo o script confere as abas do
Portal; se o iFood deslogar sozinho (tela de login), ele dispara
um POP-UP na tela do PC da loja com som, registra no log e repete
a cada 15 min enquanto seguir deslogado. O script não reloga:
alguém precisa entrar de novo no Portal.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time as time_mod
from collections import deque
from datetime import datetime, time, timedelta
from pathlib import Path

try:
    from aprendizado import LimiarRajada, peso_pedido
except Exception:  # pragma: no cover
    LimiarRajada = None
    def peso_pedido(valor=0.0, itens=None):
        return 1.0

CDP = "http://127.0.0.1:9222"
URL_TEMPO_TAXA = "https://portal.ifood.com.br/merchant-delivery-core-portal-experience"
RAIZ = (Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent)
LOG = RAIZ / "tempo_lojas.log"
ESTADO = RAIZ / "estado.json"

# ---------------- parâmetros (ajustáveis) ----------------
RAJADA_PEDIDOS, JANELA_MIN = 8, 5     # >=8 pedidos novos em 5 min = rajada
RAJADA_EXTRA = 15                     # rajada soma +15 sobre o vigente
EXTRA_MAX = 30                        # teto do extra sobre base/escada
DESCIDA_PASSO = 5                     # desce 5 min por vez...
DESCIDA_CADA_MIN = 5                  # ...a cada 5 min sem nova rajada
POLL_SEG = 30
ALERTA_REPETE_MIN = 15   # pop-up de sessão caída repete a cada 15 min

# NH: 12 anéis iguais
NH_ABERTURA, NH_BASE = 40, 20
NH_RAJADA = NH_BASE + RAJADA_EXTRA    # 35 (primeiro degrau de rajada)
NH_ANEIS = 12

# Caxias: escada base por anel (0,5 / 1 / 1,5 / 2 / 2,5 / 3 / 3,5 / 4 /
# 5 / 6 / 7 / 7–10 / 10–20 km), verificada no Portal em 26/12/2026.
CAXIAS_ESCADA = [20, 20, 20, 20, 20, 25, 25, 25, 25, 30, 30, 35, 35]
CAXIAS_RAJADA_EXTRA = RAJADA_EXTRA
# Abertura de Caxias = escada + este extra. NÃO foi confirmado pelo
# Gustavo: é um parâmetro conservador (NH abre +20 sobre a base porque
# os motoboys chegam às 11:00; em Caxias +15 leva a abertura a
# 35–50 min). Mude aqui se quiser outro valor (0 = sem extra).
ABERTURA_EXTRA_CAXIAS = 15

LOJAS = ("nh", "caxias")
ROTULO_DRE = {"nh": "Novo Hamburgo", "caxias": "Caxias"}
NOME_LOJA = {"nh": "Novo Hamburgo", "caxias": "Caxias"}


def log(msg: str) -> None:
    linha = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(linha, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(linha + "\n")


# ---------------- lógica pura (testável) ----------------

def periodo_loja(loja: str, agora: datetime) -> str:
    """'abertura' (primeiros 30 min), 'base' (operando) ou
    'preajuste' (fechada; deixa o tempo de abertura pronto)."""
    h = agora.time()
    domingo = agora.weekday() == 6
    if loja == "nh":
        # NH abre 10:30 todos os dias, inclusive domingo.
        if time(10, 30) <= h < time(11, 0):
            return "abertura"
        if time(11, 0) <= h < time(23, 0):
            return "base"
        return "preajuste"
    # Caxias: seg–sáb 10:30–23:00; domingo 17:00–23:00.
    abre = time(17, 0) if domingo else time(10, 30)
    abertura_fim = (datetime.combine(agora.date(), abre)
                    + timedelta(minutes=30)).time()
    if abre <= h < abertura_fim:
        return "abertura"
    if abertura_fim <= h < time(23, 0):
        return "base"
    return "preajuste"


def valores_para(loja: str, estado: str,
                 extra: int | None = None) -> list[int]:
    """Tempo de cada anel para a loja no estado dado. Em 'rajada',
    `extra` é o extra acumulado sobre a base/escada (padrão: o
    primeiro degrau, +15)."""
    if extra is None:
        extra = RAJADA_EXTRA
    if loja == "nh":
        valor = {"abertura": NH_ABERTURA, "preajuste": NH_ABERTURA,
                 "base": NH_BASE, "rajada": NH_BASE + extra}[estado]
        return [valor] * NH_ANEIS
    if estado == "base":
        return list(CAXIAS_ESCADA)
    if estado == "rajada":
        return [v + extra for v in CAXIAS_ESCADA]
    # abertura e preajuste: escada + extra de abertura
    return [v + ABERTURA_EXTRA_CAXIAS for v in CAXIAS_ESCADA]


class ControladorLoja:
    """Máquina de estados de uma loja: abertura/base/rajada/preajuste.

    Rajada: >=RAJADA_PEDIDOS novos na janela soma +RAJADA_EXTRA sobre
    o extra vigente, no máximo um disparo a cada JANELA_MIN minutos
    (senão a mesma rajada, visível por vários ciclos de 30 s,
    empilharia +15 a cada leitura) e com teto EXTRA_MAX. Sem nova
    rajada, o extra desce DESCIDA_PASSO a cada DESCIDA_CADA_MIN
    minutos desde o último disparo, até zerar."""

    def __init__(self, loja: str):
        self.loja = loja
        self.estado: str | None = None
        self.extra = 0                    # extra vigente sobre a base
        self._extra_pico = 0              # extra no último disparo
        self._ultimo_disparo: datetime | None = None
        # Estopim aprendido: nem sempre 8 pedidos. Pedidos grandes
        # e de valor alto pesam mais (ver aprendizado.py); o limiar
        # começa em 8 pedidos simples e se calibra por loja.
        self.arquivo_limiar = RAIZ / f"aprendizado-{loja}.json"
        self.limiar = (LimiarRajada.carregar(self.arquivo_limiar)
                       if LimiarRajada else None)

    def _extra_agora(self, agora: datetime) -> int:
        """Extra vigente após aplicar a descida gradual."""
        if self._ultimo_disparo is None or self._extra_pico == 0:
            return 0
        decorrido = (agora - self._ultimo_disparo).total_seconds()
        passos = int(decorrido // (DESCIDA_CADA_MIN * 60))
        return max(0, self._extra_pico - passos * DESCIDA_PASSO)

    def atualizar(self, agora: datetime, novos_5min: int,
                  pontos_5min: float | None = None) -> str:
        """`pontos_5min`: soma dos pesos dos pedidos da janela
        (tamanho/valor). Quando presente, o disparo é por pontos
        contra o limiar aprendido — uma rajada de poucos pedidos
        grandes dispara igual. Sem pontos, vale a contagem."""
        periodo = periodo_loja(self.loja, agora)
        if periodo != "base":
            self.estado = periodo
            self.extra = 0
            self._extra_pico = 0
            self._ultimo_disparo = None
            return self.estado
        self.extra = self._extra_agora(agora)
        pode_disparar = (
            self._ultimo_disparo is None
            or agora - self._ultimo_disparo
            >= timedelta(minutes=JANELA_MIN))
        if self.limiar is not None and pontos_5min is not None:
            dispara = pontos_5min >= self.limiar.limiar
        else:
            dispara = novos_5min >= RAJADA_PEDIDOS
        if dispara and pode_disparar:
            self.extra = min(EXTRA_MAX, self.extra + RAJADA_EXTRA)
            self._extra_pico = self.extra
            self._ultimo_disparo = agora
        self.estado = "rajada" if self.extra > 0 else "base"
        return self.estado


def novos_na_janela(historico, agora: datetime) -> int:
    """Pedidos novos nos últimos JANELA_MIN minutos, pelo histórico
    de (instante, pedidos_do_dia)."""
    if len(historico) < 2:
        return 0
    alvo = agora - timedelta(minutes=JANELA_MIN)
    base = min(historico, key=lambda x: abs((alvo - x[0]).total_seconds()))
    return max(0, historico[-1][1] - base[1])


def registrar(historico: deque, agora: datetime, pedidos: int) -> None:
    """Acrescenta leitura; se o contador caiu (virada do dia ou
    correção), recomeça o histórico para não inventar rajada."""
    if historico and pedidos < historico[-1][1]:
        historico.clear()
    historico.append((agora, pedidos))
    while historico and historico[0][0] < agora - timedelta(minutes=JANELA_MIN + 1):
        historico.popleft()


def ler_pedidos_texto(texto: str, loja: str) -> int | None:
    """Extrai pedidos do dia da loja do texto do DRE. None se não achar."""
    m = re.search(re.escape(ROTULO_DRE[loja]) + r"(.{0,400})",
                  texto, re.S | re.I)
    if not m:
        return None
    nums = re.findall(r"(\d+)\s*(?:pedidos?|orders?)", m.group(1), re.I)
    if nums:
        return int(nums[0])
    nums = re.findall(r"\b(\d{1,4})\b", m.group(1))
    return int(nums[0]) if nums else None


def identificar_loja(texto_pagina: str) -> str | None:
    """Qual loja está selecionada nesta aba do Portal, pelo nome no
    topo da página. Se os dois nomes aparecerem (ou nenhum), retorna
    None: ambíguo demais para aplicar."""
    topo = texto_pagina[:1500].lower()
    tem_nh = "novo hamburgo" in topo
    tem_caxias = "caxias" in topo
    if tem_nh and not tem_caxias:
        return "nh"
    if tem_caxias and not tem_nh:
        return "caxias"
    return None


def interpretar_forcar(texto: str) -> tuple[str, str]:
    """'nh:20' -> ('nh','base'); 'caxias:rajada' -> ('caxias','rajada');
    '20' (compatível com o script antigo) -> ('nh','base')."""
    texto = texto.strip().lower()
    if ":" not in texto:
        texto = f"nh:{texto}"
    loja, valor = texto.split(":", 1)
    if loja not in LOJAS:
        raise ValueError(f"loja desconhecida: {loja} (use nh ou caxias)")
    if valor in ("abertura", "base", "rajada", "preajuste"):
        return loja, valor
    if loja == "nh" and valor.isdigit():
        estado = {NH_ABERTURA: "abertura", NH_BASE: "base",
                  NH_RAJADA: "rajada"}.get(int(valor))
        if estado:
            return loja, estado
    raise ValueError(
        f"valor inválido: {texto} (use nh:20/35/40 ou "
        "loja:abertura/base/rajada)")


# ---------------- aviso de sessão caída do iFood ----------------

MARCADORES_LOGIN = ("esqueci minha senha", "acessar minha conta",
                    "entrar com e-mail", "entrar com email",
                    "faça seu login", "fazer login")


def eh_tela_de_login(url: str, texto: str) -> bool:
    """True se a aba do Portal está na tela de login (sessão caída)."""
    u = (url or "").lower()
    if "/login" in u or "autenticacao" in u or "auth." in u:
        return True
    t = (texto or "").lower()
    return any(m in t for m in MARCADORES_LOGIN)


def disparar_alerta(titulo: str, mensagem: str) -> None:
    """Pop-up na tela do PC da loja + som + registro em arquivo.

    O pop-up roda numa thread própria: ele fica na tela até alguém
    clicar OK, sem travar o script."""
    log(f"ALERTA: {titulo} — {mensagem}")
    try:
        (RAIZ / "alerta-sessao.txt").write_text(
            f"{datetime.now().isoformat()}\n{titulo}\n{mensagem}\n",
            encoding="utf-8")
    except Exception:
        pass
    if sys.platform != "win32":
        return

    def _popup() -> None:
        try:
            import winsound
            for _ in range(3):
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass
        try:
            import ctypes
            # MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL
            ctypes.windll.user32.MessageBoxW(
                None, mensagem, titulo, 0x0000 | 0x0030 | 0x1000)
        except Exception:
            pass

    import threading
    threading.Thread(target=_popup, daemon=True).start()


class VigiaSessao:
    """Detecta o iFood deslogado e dispara o pop-up (com repetição)."""

    def __init__(self) -> None:
        self.deslogado = False
        self.ultimo_alerta: datetime | None = None

    def verificar(self, paginas, agora: datetime) -> None:
        portais = [p for p in paginas if "portal.ifood" in p.url]
        if not portais:
            return
        caiu = any(eh_tela_de_login(p.url, texto_da_pagina(p))
                   for p in portais)
        if caiu:
            repetir = (self.ultimo_alerta is None or agora -
                       self.ultimo_alerta >=
                       timedelta(minutes=ALERTA_REPETE_MIN))
            if not self.deslogado or repetir:
                disparar_alerta(
                    "iFood deslogado — Hora do Pastel",
                    "O Portal iFood deslogou sozinho neste PC.\n"
                    "O script de tempo NÃO consegue ajustar o tempo "
                    "de entrega enquanto estiver deslogado.\n\n"
                    "Entre de novo no Portal iFood nesta máquina.")
                self.ultimo_alerta = agora
            self.deslogado = True
        elif self.deslogado:
            self.deslogado = False
            self.ultimo_alerta = None
            log("Sessão do Portal iFood voltou (logada de novo).")


# ---------------- navegador / Portal ----------------

def texto_da_pagina(pagina) -> str:
    try:
        return pagina.inner_text("body", timeout=5000)
    except Exception:
        return ""


def achar_abas_portal(paginas) -> dict[str, object]:
    """Mapa loja -> aba do Portal, só com identificação confirmada."""
    abas: dict[str, object] = {}
    for pagina in paginas:
        if "portal.ifood" not in pagina.url:
            continue
        loja = identificar_loja(texto_da_pagina(pagina))
        if loja and loja not in abas:
            abas[loja] = pagina
    return abas


def aplicar_no_portal(pagina, loja: str, valores: list[int],
                      aplicar: bool) -> bool:
    """Ajusta os anéis da loja para `valores`, salva e confirma relendo.
    Não aplica se a aba não confirmar a loja certa."""
    nome = NOME_LOJA[loja]
    if not aplicar:
        log(f"[MODO SECO] {nome}: aplicaria anéis={valores}.")
        return True
    pagina.goto(URL_TEMPO_TAXA, wait_until="domcontentloaded")
    pagina.wait_for_timeout(4000)
    if identificar_loja(texto_da_pagina(pagina)) != loja:
        log(f"ERRO {nome}: a aba não confirma a loja {nome} no topo "
            "da página. Nada foi aplicado — confira a aba do Portal "
            f"(uma aba por loja, selecionada em {nome}).")
        return False
    campos = pagina.locator(
        "input[type='number'], input[inputmode='numeric']")
    total = campos.count()
    if total < len(valores):
        log(f"ERRO {nome}: achei {total} campos numéricos, esperava "
            f">={len(valores)}. Confira se a tela é Tempo e taxa.")
        return False
    atuais = [campos.nth(i).input_value().strip()
              for i in range(len(valores))]
    if atuais == [str(v) for v in valores]:
        log(f"{nome}: Portal já está em anéis={valores}. Nada a salvar.")
        return True
    # Os primeiros campos numéricos são os tempos dos anéis, na ordem;
    # as taxas ficam intactas (validar no primeiro teste, ver README).
    for i, valor in enumerate(valores):
        campo = campos.nth(i)
        campo.click()
        campo.fill(str(valor))
        campo.press("Tab")
    botao = pagina.get_by_role(
        "button", name=re.compile(r"salvar|save", re.I))
    if botao.count() == 0 or not botao.first.is_enabled():
        log(f"ERRO {nome}: botão Salvar ausente/desabilitado. "
            "Nada foi salvo.")
        return False
    botao.first.click()
    pagina.wait_for_timeout(3000)
    pagina.reload(wait_until="domcontentloaded")
    pagina.wait_for_timeout(4000)
    if identificar_loja(texto_da_pagina(pagina)) != loja:
        log(f"ERRO {nome}: após salvar, a aba não confirma mais a "
            "loja. Confira manualmente no Portal.")
        return False
    relidos = [campos.nth(i).input_value().strip()
               for i in range(len(valores))]
    ok = relidos == [str(v) for v in valores]
    log(f"{nome}: Portal após salvar anéis={relidos} -> "
        f"{'CONFIRMADO' if ok else 'DIVERGENTE'}")
    return ok


def salvar_estado(estados: dict) -> None:
    ESTADO.write_text(json.dumps(estados, ensure_ascii=False, indent=2),
                      encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true",
                    help="aplica de verdade (sem isso, modo seco)")
    ap.add_argument("--forcar",
                    help="aplica um degrau agora e sai (teste): "
                         "nh:20, nh:35, nh:40, caxias:base, "
                         "caxias:rajada, caxias:abertura")
    ap.add_argument("--lojas", default="nh,caxias",
                    help="lojas controladas (padrão: nh,caxias)")
    ap.add_argument("--testar-alerta", action="store_true",
                    help="dispara o pop-up de teste do aviso de "
                         "sessão caída e sai")
    args = ap.parse_args()
    if args.testar_alerta:
        disparar_alerta(
            "iFood deslogado — Hora do Pastel (TESTE)",
            "Isto é um TESTE do aviso de sessão caída.\n"
            "Quando o Portal iFood deslogar sozinho, um pop-up "
            "igual a este aparece neste PC.")
        time_mod.sleep(2)
        return
    lojas = [l.strip().lower() for l in args.lojas.split(",") if l.strip()]
    for loja in lojas:
        if loja not in LOJAS:
            sys.exit(f"Loja desconhecida: {loja} (use nh,caxias)")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Falta o Playwright. Rode:  pip install playwright")

    with sync_playwright() as pw:
        try:
            navegador = pw.chromium.connect_over_cdp(CDP)
        except Exception:
            sys.exit("Não conectei no Chrome. Abra pelo abrir-chrome.bat "
                     "(porta 9222) e deixe abertas as abas do DRE e do "
                     "Portal (uma por loja).")

        def paginas():
            return [p for ctx in navegador.contexts for p in ctx.pages]

        if args.forcar:
            try:
                loja, estado = interpretar_forcar(args.forcar)
            except ValueError as e:
                sys.exit(str(e))
            abas = achar_abas_portal(paginas())
            if loja not in abas and args.aplicar:
                sys.exit(f"Não achei aba do Portal confirmada em "
                         f"{NOME_LOJA[loja]}. Abra uma aba do Portal, "
                         f"selecione a loja {NOME_LOJA[loja]} e tente "
                         "de novo.")
            pagina = abas.get(loja)
            aplicar_no_portal(pagina, loja, valores_para(loja, estado),
                              args.aplicar)
            return

        dre = next((p for p in paginas()
                    if "kpishoradopastel" in p.url), None)
        if not dre:
            sys.exit("Abra uma aba do DRE ao vivo "
                     "(dre.kpishoradopastel.com/ao-vivo).")

        log(f"Iniciando. Modo: {'APLICAR' if args.aplicar else 'SECO'}. "
            f"Lojas: {', '.join(NOME_LOJA[l] for l in lojas)}. "
            f"Rajada >={RAJADA_PEDIDOS}/{JANELA_MIN}min soma "
            f"+{RAJADA_EXTRA} sobre o vigente (teto +{EXTRA_MAX}), "
            f"desce {DESCIDA_PASSO} a cada {DESCIDA_CADA_MIN} min sem "
            f"nova rajada. NH abertura {NH_ABERTURA}/base {NH_BASE}; "
            f"Caxias escada {CAXIAS_ESCADA}, abertura "
            f"+{ABERTURA_EXTRA_CAXIAS}.")
        vigia = VigiaSessao()
        controladores = {l: ControladorLoja(l) for l in lojas}
        historicos = {l: deque() for l in lojas}
        aplicados: dict[str, tuple | None] = {l: None for l in lojas}
        estados: dict = {}

        while True:
            agora = datetime.now()
            vigia.verificar(paginas(), agora)
            texto_dre = texto_da_pagina(dre)
            if not texto_dre:
                log("DRE ilegível neste ciclo (aba fechou/recarregando?).")
            for loja in lojas:
                nome = NOME_LOJA[loja]
                pedidos = (ler_pedidos_texto(texto_dre, loja)
                           if texto_dre else None)
                if pedidos is not None:
                    registrar(historicos[loja], agora, pedidos)
                elif texto_dre:
                    log(f"Bloco '{ROTULO_DRE[loja]}' não encontrado no "
                        "DRE — conferir a aba.")
                novos = novos_na_janela(historicos[loja], agora)
                estado = controladores[loja].atualizar(agora, novos)
                extra = controladores[loja].extra
                if (estado, extra) != aplicados[loja]:
                    valores = valores_para(loja, estado, extra)
                    log(f"{nome}: degrau {aplicados[loja]} -> "
                        f"{estado}+{extra} "
                        f"| pedidos hoje={pedidos} | novos/5min={novos} "
                        f"| anéis={valores}")
                    abas = achar_abas_portal(paginas())
                    if loja not in abas and args.aplicar:
                        log(f"ERRO {nome}: nenhuma aba do Portal "
                            f"confirmada em {nome}. Nada aplicado; "
                            "tento de novo no próximo ciclo.")
                        continue
                    if aplicar_no_portal(abas.get(loja), loja, valores,
                                         args.aplicar):
                        aplicados[loja] = (estado, extra)
                        estados[loja] = {
                            "estado": estado, "extra": extra,
                            "aneis": valores,
                            "em": agora.isoformat(),
                            "pedidos_hoje": pedidos}
                        salvar_estado(estados)
                    else:
                        log(f"{nome}: aplicação falhou; tento de novo "
                            "no próximo ciclo.")
            time_mod.sleep(POLL_SEG)


if __name__ == "__main__":
    main()
