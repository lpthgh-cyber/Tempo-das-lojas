#!/usr/bin/env python3
"""Autoaprendizado da loja — descida rápida do tempo exibido.

Princípio (Gustavo, 27/12/2026): o pico é vigiado a cada 30 s e
NÃO dá pra esperar muito pra baixar o tempo. Despachar não libera
motoboy: quem libera é a entrega FINALIZADA. Então a descida:

- é avaliada a cada ciclo de 30 s (não em relógio de 5/10 min);
- desce um passo (−5) assim que entregas finalizam e o trânsito
  cai pra metade ou menos do pico da rajada;
- desce direto ao nível base quando o trânsito zera;
- aprende o tempo típico de volta do motoboy por dia da semana e
  faixa de hora, e usa isso pra antecipar: quando as entregas em
  trânsito já passaram do tempo típico de volta, a próxima
  finalização destrava a descida sem espera extra.

Os eventos de entrega finalizada (com duração da volta) ficam em
historico-entregas.json ao lado do programa e alimentam o
aprendizado dia após dia.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime
from pathlib import Path

PASSO = 5            # desce 5 min por passo
COOLDOWN_SEG = 30    # no mínimo um ciclo entre passos


def registrar_entrega(arquivo: Path, quando: datetime,
                      duracao_min: float) -> None:
    """Acrescenta uma entrega finalizada ao histórico da loja."""
    dados = []
    if Path(arquivo).exists():
        try:
            dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        except Exception:
            dados = []
    dados.append({"em": quando.isoformat(timespec="seconds"),
                  "dia_semana": quando.weekday(),
                  "hora": quando.hour,
                  "duracao_min": duracao_min})
    Path(arquivo).write_text(json.dumps(dados, ensure_ascii=False),
                             encoding="utf-8")


def tempo_volta_tipico(arquivo: Path, dia_semana: int, hora: int,
                       padrao: float = 20.0) -> float:
    """Mediana da volta do motoboy naquela faixa (dia/hora).

    Usa a faixa exata se houver >=5 entregas nela; senão a mediana
    geral; sem histórico, o padrão."""
    if not Path(arquivo).exists():
        return padrao
    try:
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except Exception:
        return padrao
    faixa = [d["duracao_min"] for d in dados
             if d.get("dia_semana") == dia_semana
             and abs(d.get("hora", -9) - hora) <= 1]
    if len(faixa) >= 5:
        return float(statistics.median(faixa))
    todas = [d["duracao_min"] for d in dados if "duracao_min" in d]
    if todas:
        return float(statistics.median(todas))
    return padrao


def peso_pedido(valor: float = 0.0, itens: int | None = None) -> float:
    """Quanto um pedido 'pesa' na operação.

    Pedido simples vale 1. Pedido grande (muitos itens) e pedido
    de valor alto pesam mais: ocupam mais bancada e mais tempo de
    motoboy. É por isso que nem sempre 8 pedidos são o estopim:
    5 pedidos grandes podem pesar mais que 8 simples."""
    peso = 1.0
    if itens is not None and itens > 2:
        peso += min(1.0, 0.25 * (itens - 2))
    if valor >= 120:
        peso += 1.0
    elif valor >= 80:
        peso += 0.5
    return peso


def pontuacao_janela(pedidos) -> float:
    """Soma dos pesos dos pedidos que entraram na janela."""
    return sum(peso_pedido(v, i) for v, i in pedidos)


class LimiarRajada:
    """O estopim da rajada, aprendido por loja.

    Começa no equivalente a 8 pedidos simples e se calibra pelo
    resultado real: se o tempo médio passou do alvo SEM disparar,
    o limiar desce (a loja sofre com menos volume do que se
    pensava); se disparou e mesmo assim sobrou folga, sobe um
    pouco. Fica entre 5 e 10."""

    def __init__(self, limiar: float = 8.0) -> None:
        self.limiar = limiar

    def dispara(self, pedidos) -> bool:
        return pontuacao_janela(pedidos) >= self.limiar

    def registrar_resultado(self, disparou: bool,
                            tempo_medio_real: float,
                            alvo: float = 40.0) -> float:
        if tempo_medio_real > alvo and not disparou:
            self.limiar = max(5.0, self.limiar - 0.5)
        elif disparou and tempo_medio_real <= alvo - 5:
            self.limiar = min(10.0, self.limiar + 0.25)
        return self.limiar

    def salvar(self, arquivo: Path) -> None:
        Path(arquivo).write_text(
            json.dumps({"limiar_rajada": self.limiar}),
            encoding="utf-8")

    @classmethod
    def carregar(cls, arquivo: Path) -> "LimiarRajada":
        try:
            dados = json.loads(Path(arquivo).read_text(
                encoding="utf-8"))
            return cls(float(dados["limiar_rajada"]))
        except Exception:
            return cls()


class DecisorDescida:
    """Decide o extra vigente a cada ciclo de 30 s."""

    def __init__(self, extra: int = 0) -> None:
        self.extra = extra
        self.pico_transito = 0
        self.finalizados_ref = 0
        self.ultima_descida: datetime | None = None

    def ao_subir(self, em_transito: int, finalizados: int) -> None:
        """Chamar quando uma rajada sobe o tempo."""
        self.pico_transito = max(self.pico_transito, em_transito)
        self.finalizados_ref = finalizados

    def atualizar(self, agora: datetime, em_transito: int,
                  finalizados: int) -> int:
        """Retorna o novo extra (0 = base). Desce rápido, sem
        esperar relógio: basta finalizar e o trânsito aliviar."""
        if self.extra <= 0:
            self.pico_transito = em_transito
            self.finalizados_ref = finalizados
            return 0
        self.pico_transito = max(self.pico_transito, em_transito)
        finalizou = finalizados > self.finalizados_ref
        if em_transito == 0 and finalizou:
            self.extra = 0
            self.finalizados_ref = finalizados
            self.ultima_descida = agora
            return self.extra
        cooldown_ok = (self.ultima_descida is None or
                       (agora - self.ultima_descida).total_seconds()
                       >= COOLDOWN_SEG)
        metade = max(1, self.pico_transito // 2)
        if finalizou and em_transito <= metade and cooldown_ok:
            self.extra = max(0, self.extra - PASSO)
            self.finalizados_ref = finalizados
            self.ultima_descida = agora
        return self.extra
