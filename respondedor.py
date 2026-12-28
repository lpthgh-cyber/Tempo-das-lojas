#!/usr/bin/env python3
"""Respondedor automático de chamados de atraso — Tempo das Lojas.

Módulo NÚCLEO (sem tela): lê os chamados que aguardam resposta
da loja, escolhe o texto do banco de respostas
(respostas_chamados.json) e age conforme o modo da loja:

- "desligado": nem consulta a fonte. É o padrão de fábrica.
- "seco": monta a resposta e REGISTRA (rascunho), nunca envia.
- "ativo": envia sozinho só os tipos de nível "automatico";
  tipos "inicial" recebem o acolhimento e ficam marcados para
  decisão humana; tipos "humano" nunca são respondidos pelo
  robô — só entram na lista de pendências.

A leitura da tela do Gestor de Pedidos (fonte real) e o clique
de enviar entram depois, pelo mapa de telas do Gestor — este
módulo recebe `provedor` (devolve os chamados aguardando
resposta) e `enviador` (envia o texto de um chamado) como
funções injetadas. Se a fonte falhar ou vier tela não
reconhecida, o ciclo para e NADA é enviado.

Regras de segurança:
- nenhum texto promete reembolso, desconto ou cortesia (o
  banco já é escrito assim; o módulo não altera o texto);
- se faltar dado do contexto que o texto exige (ex.: minutos
  de previsão), o envio é bloqueado e vira rascunho;
- cada chamado é tratado uma única vez (estado persistido em
  respondedor-estado-<loja>.json);
- tudo fica registrado em respondedor-<loja>.log.
"""
from __future__ import annotations

import json
import string
from datetime import datetime
from pathlib import Path

MODOS = ("desligado", "seco", "ativo")
BANCO_PADRAO = Path(__file__).resolve().parent / (
    "respostas_chamados.json")

# Regra do Gustavo (2026-12-28): a resposta ao cancelamento por
# demora é do SISTEMA (não espera humano), propondo um novo
# prazo. Pedido que ainda NÃO saiu pra entrega: o prazo
# proposto é sempre MAIOR que 10 min.
PRAZO_MINIMO_NOVO_MIN = 11

# Teto de resposta a QUALQUER chamado: 2 minutos (regra do
# Gustavo, 2026-12-28 — a janela oficial de 5 min do iFood é
# "estimativa gorda", não é prazo de trabalho). O programa
# hospedeiro deve chamar ciclo() a cada 30 s no máximo, pra
# detecção + envio caberem neste teto com folga.
JANELA_MAX_RESPOSTA_SEG = 120


def motivo_sugerido(saiu_para_entrega: bool,
                    motoboy_no_endereco: bool = False) -> str:
    """Motivo do atraso a selecionar na lista do Gestor
    (rótulos vistos nas fontes oficiais/integradores; a lista
    real da tela é confirmada no aprendizado do 1º chamado)."""
    if motoboy_no_endereco:
        return "Entregador já está no endereço"
    if saiu_para_entrega:
        return "pedido já saiu para entrega"
    return "loja com muito movimento"


def registrar_aprendizado(chamado: dict, elementos_tela: dict,
                          caminho) -> dict:
    """Aprendizado do PRIMEIRO chamado lido na tela (ordem do
    Gustavo, 2026-12-28): registra a tela real encontrada
    (botões, faixa de minutos, lista de motivos), a
    classificação, o contexto e a ação que o sistema tomaria
    — SEM enviar nada. Esse registro é a base: os rótulos
    sugeridos são conferidos contra a lista real da tela e o
    que não bater fica marcado para correção."""
    ctx = chamado.get("contexto") or {}
    saiu = str(ctx.get("saiu_para_entrega", "")).lower() in (
        "sim", "s", "true", "1")
    registro = {
        "quando": datetime.now().isoformat(timespec="seconds"),
        "chamado_id": chamado.get("id"),
        "tipo_detectado": chamado.get("tipo"),
        "contexto": ctx,
        "elementos_tela": elementos_tela or {},
        "acao_proposta": None,
        "conferencias": [],
    }
    if chamado.get("tipo") == "cancelamento_demora":
        minutos = propor_novo_prazo(
            saiu, ctx.get("estimativa_min"))
        motivo = motivo_sugerido(
            saiu, bool(ctx.get("motoboy_no_endereco")))
        registro["acao_proposta"] = {
            "botao": "Preciso de mais tempo",
            "minutos": minutos,
            "motivo": motivo}
        motivos_tela = (elementos_tela or {}).get("motivos") or []
        if motivos_tela:
            registro["conferencias"].append({
                "item": "motivo_na_lista_da_tela",
                "ok": motivo in motivos_tela,
                "sugerido": motivo})
        faixa = (elementos_tela or {}).get("faixa_minutos") or []
        if len(faixa) == 2:
            registro["conferencias"].append({
                "item": "minutos_dentro_da_faixa_da_tela",
                "ok": faixa[0] <= minutos <= faixa[1],
                "proposto": minutos, "faixa": faixa})
    destino = Path(caminho)
    historico = []
    if destino.exists():
        try:
            historico = json.loads(
                destino.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            historico = []
    historico.append(registro)
    destino.write_text(json.dumps(
        historico, ensure_ascii=False, indent=2), encoding="utf-8")
    return registro


def propor_novo_prazo(saiu_para_entrega: bool,
                      estimativa_min) -> int:
    """Calcula o novo prazo (min) a propor ao cliente.

    A estimativa vem do sistema: status do pedido (PDV/Gestor)
    e a rota/volta típica do motoboy. Se o pedido já saiu, vale
    a estimativa real da rota. Se NÃO saiu, aplica o piso da
    regra (>10 min): nunca propor prazo sem lastro, porque
    prazo proposto e descumprido vira segundo chamado."""
    est = int(estimativa_min or 0)
    if saiu_para_entrega:
        return max(est, 1)
    return max(est, PRAZO_MINIMO_NOVO_MIN)


def carregar_banco(caminho: Path = BANCO_PADRAO) -> dict:
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    return {t["id"]: t for t in dados.get("tipos", [])}


def _campos_do_texto(texto: str) -> set[str]:
    campos = set()
    for _, campo, _, _ in string.Formatter().parse(texto):
        if campo:
            campos.add(campo.split(".")[0].split("[")[0])
    return campos


class _Contexto(dict):
    """dict que devolve '' para campo ausente na formatação."""

    def __missing__(self, chave):
        return ""


class Respondedor:
    """Um respondedor por loja/PC, dirigido por ciclo()."""

    def __init__(self, loja: str, modo: str = "desligado",
                 provedor=None, enviador=None,
                 banco: dict | None = None,
                 pasta: Path | None = None, agora=None):
        self.loja = loja
        self.modo = modo if modo in MODOS else "desligado"
        self.provedor = provedor
        self.enviador = enviador
        self.banco = banco if banco is not None else (
            carregar_banco())
        pasta = Path(pasta) if pasta else Path(".")
        self.arq_estado = pasta / f"respondedor-estado-{loja}.json"
        self.arq_log = pasta / f"respondedor-{loja}.log"
        self._agora = agora or datetime.now
        self.estado: dict = self._ler_estado()
        self.eventos: list[str] = []

    # ----- persistência e registro -----
    def _ler_estado(self) -> dict:
        try:
            return json.loads(
                self.arq_estado.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _salvar_estado(self) -> None:
        try:
            self.arq_estado.write_text(
                json.dumps(self.estado, ensure_ascii=False,
                           indent=1),
                encoding="utf-8")
        except Exception:
            pass

    def registrar(self, texto: str) -> None:
        linha = f"{self._agora():%Y-%m-%d %H:%M:%S} {texto}"
        self.eventos.append(linha)
        self.eventos = self.eventos[-100:]
        try:
            with self.arq_log.open("a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except Exception:
            pass

    # ----- montagem da resposta -----
    def montar_resposta(self, chamado: dict) -> tuple[str | None,
                                                      list[str]]:
        """Devolve (texto, campos_faltando). Texto None quando o
        tipo não está no banco."""
        tipo = self.banco.get(chamado.get("tipo") or "")
        if tipo is None:
            return None, []
        contexto = _Contexto(chamado.get("contexto") or {})
        contexto.setdefault("nome", chamado.get("cliente") or "")
        faltando = sorted(
            c for c in _campos_do_texto(tipo["texto"])
            if not str(contexto.get(c, "")).strip())
        texto = tipo["texto"].format_map(contexto)
        return " ".join(texto.split()), faltando

    # ----- ciclo principal -----
    def ciclo(self) -> dict:
        """Um ciclo de leitura/resposta. Devolve o resumo do
        ciclo; em erro de fonte, devolve {'erro': ...} e nada
        foi enviado."""
        resumo = {"enviados": 0, "rascunhos": 0, "iniciais": 0,
                  "manuais": 0, "ignorados": 0}
        if self.modo == "desligado":
            return resumo
        if self.provedor is None:
            return {"erro": "sem fonte de chamados configurada"}
        try:
            chamados = self.provedor() or []
        except Exception as exc:  # tela não reconhecida etc.
            self.registrar(
                f"ERRO na fonte de chamados ({exc}); ciclo "
                "interrompido, nada enviado.")
            return {"erro": str(exc)}
        for chamado in chamados:
            cid = str(chamado.get("id") or "")
            if not cid or cid in self.estado:
                resumo["ignorados"] += 1
                continue
            self._tratar(chamado, cid, resumo)
        self._salvar_estado()
        return resumo

    def _tratar(self, chamado: dict, cid: str,
                resumo: dict) -> None:
        tipo_id = chamado.get("tipo") or ""
        tipo = self.banco.get(tipo_id)
        nivel = tipo["nivel"] if tipo else "humano"
        texto, faltando = self.montar_resposta(chamado)
        base = {"tipo": tipo_id,
                "em": self._agora().isoformat(timespec="seconds")}
        if nivel == "humano" or texto is None:
            self.estado[cid] = {**base, "acao": "manual"}
            motivo = ("tipo fora do banco"
                      if texto is None else "nível humano")
            self.registrar(
                f"Chamado {cid} ({tipo_id}) aguardando humano "
                f"— {motivo}.")
            resumo["manuais"] += 1
            return
        if self.modo == "ativo" and not faltando:
            if self.enviador is None:
                self.registrar(
                    f"Chamado {cid} ({tipo_id}): modo ativo sem "
                    "enviador configurado; virou rascunho.")
            else:
                try:
                    ok = self.enviador(chamado, texto)
                except Exception as exc:
                    self.registrar(
                        f"Chamado {cid} ({tipo_id}): envio "
                        f"falhou ({exc}); fica para o próximo "
                        "ciclo.")
                    return  # sem marcar: tenta de novo depois
                if ok:
                    acao = ("inicial_enviado"
                            if nivel == "inicial" else "enviado")
                    self.estado[cid] = {**base, "acao": acao,
                                        "texto": texto}
                    self.registrar(
                        f"Chamado {cid} ({tipo_id}): resposta "
                        f"{'inicial ' if nivel == 'inicial' else ''}"
                        "enviada.")
                    resumo["iniciais" if nivel == "inicial"
                           else "enviados"] += 1
                    return
                self.registrar(
                    f"Chamado {cid} ({tipo_id}): enviador "
                    "recusou; fica para o próximo ciclo.")
                return
        # seco, ou ativo com contexto incompleto: só rascunho
        self.estado[cid] = {**base, "acao": "rascunho",
                            "texto": texto}
        extra = (f" (faltando: {', '.join(faltando)})"
                 if faltando else "")
        self.registrar(
            f"Chamado {cid} ({tipo_id}): rascunho pronto, "
            f"não enviado{extra}.")
        resumo["rascunhos"] += 1

    # ----- consultas -----
    def pendentes_humanos(self) -> list[str]:
        return [cid for cid, reg in self.estado.items()
                if reg.get("acao") == "manual"]

    def resumo_total(self) -> dict:
        total = {"enviados": 0, "iniciais": 0, "rascunhos": 0,
                 "manuais": 0}
        mapa = {"enviado": "enviados",
                "inicial_enviado": "iniciais",
                "rascunho": "rascunhos", "manual": "manuais"}
        for reg in self.estado.values():
            chave = mapa.get(reg.get("acao"))
            if chave:
                total[chave] += 1
        return total


if __name__ == "__main__":  # demonstração rápida, sem envio
    demo = Respondedor(
        "nh", modo="seco",
        provedor=lambda: [{
            "id": "demo-1", "tipo": "atraso_transito",
            "cliente": "Maria",
            "contexto": {"hora_saida": "20:41", "minutos": "10"}}],
        pasta=Path("."))
    print(demo.ciclo())
    print(demo.eventos[-1] if demo.eventos else "")
