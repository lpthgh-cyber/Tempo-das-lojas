#!/usr/bin/env python3
"""Testes do respondedor de chamados: modos, níveis do banco,
deduplicação, bloqueio por contexto incompleto e parada
segura quando a fonte falha."""
import tempfile
import unittest
from pathlib import Path

from respondedor import Respondedor


def chamado(cid, tipo, contexto=None, cliente="Maria"):
    return {"id": cid, "tipo": tipo, "cliente": cliente,
            "contexto": contexto or {}}


class EnviadorFalso:
    def __init__(self, resultado=True):
        self.enviados = []
        self.resultado = resultado

    def __call__(self, ch, texto):
        self.enviados.append((ch["id"], texto))
        return self.resultado


class TestRespondedor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _resp(self, modo, chamados, enviador=None):
        return Respondedor(
            "nh", modo=modo, provedor=lambda: chamados,
            enviador=enviador or EnviadorFalso(),
            pasta=self.pasta)

    def test_desligado_nem_consulta_fonte(self):
        chamou = []
        r = Respondedor(
            "nh", modo="desligado",
            provedor=lambda: chamou.append(1) or [],
            pasta=self.pasta)
        resumo = r.ciclo()
        self.assertEqual(chamou, [])
        self.assertEqual(resumo["enviados"], 0)

    def test_seco_rascunha_automatico_sem_enviar(self):
        env = EnviadorFalso()
        r = self._resp("seco", [chamado(
            "1", "atraso_transito",
            {"hora_saida": "20:41", "minutos": "10"})], env)
        resumo = r.ciclo()
        self.assertEqual(env.enviados, [])
        self.assertEqual(resumo["rascunhos"], 1)
        self.assertIn("20:41", r.estado["1"]["texto"])

    def test_ativo_envia_automatico(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado(
            "1", "atraso_preparo", {"minutos": "15"})], env)
        resumo = r.ciclo()
        self.assertEqual(len(env.enviados), 1)
        self.assertEqual(resumo["enviados"], 1)
        self.assertEqual(r.estado["1"]["acao"], "enviado")

    def test_ativo_envia_inicial_e_marca(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado(
            "2", "item_faltando", {"item": "o refrigerante"})],
            env)
        resumo = r.ciclo()
        self.assertEqual(len(env.enviados), 1)
        self.assertEqual(resumo["iniciais"], 1)
        self.assertEqual(r.estado["2"]["acao"],
                         "inicial_enviado")

    def test_humano_nunca_envia(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado(
            "3", "cliente_irritado",
            {"fato_e_solucao": "vamos reenviar o pedido"})], env)
        resumo = r.ciclo()
        self.assertEqual(env.enviados, [])
        self.assertEqual(resumo["manuais"], 1)
        self.assertEqual(r.pendentes_humanos(), ["3"])

    def test_cancelamento_demora_sistema_responde(self):
        # Regra do Gustavo (2026-12-28): quem responde ao
        # cancelamento por demora é o sistema, na janela de
        # 5 min, propondo o novo prazo calculado.
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado(
            "5", "cancelamento_demora",
            {"status_real": "está sendo finalizado na cozinha",
             "minutos": "15"})], env)
        resumo = r.ciclo()
        self.assertEqual(len(env.enviados), 1)
        self.assertEqual(resumo["enviados"], 1)
        self.assertIn("15 minutos", env.enviados[0][1])

    def test_propor_novo_prazo(self):
        from respondedor import propor_novo_prazo
        # Não saiu pra entrega: piso > 10 min.
        self.assertEqual(propor_novo_prazo(False, 6), 11)
        self.assertEqual(propor_novo_prazo(False, 10), 11)
        self.assertEqual(propor_novo_prazo(False, 18), 18)
        self.assertEqual(propor_novo_prazo(False, None), 11)
        # Já em rota: vale a estimativa real da rota do motoboy.
        self.assertEqual(propor_novo_prazo(True, 7), 7)
        self.assertEqual(propor_novo_prazo(True, 22), 22)

    def test_tipo_desconhecido_vai_para_humano(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado("4", "tipo_novo")], env)
        r.ciclo()
        self.assertEqual(env.enviados, [])
        self.assertEqual(r.estado["4"]["acao"], "manual")

    def test_dedup_segundo_ciclo_nao_repete(self):
        env = EnviadorFalso()
        ch = chamado("5", "elogio")
        r = self._resp("ativo", [ch], env)
        r.ciclo()
        r.ciclo()
        self.assertEqual(len(env.enviados), 1)

    def test_fonte_falhando_nao_envia_nada(self):
        def fonte_ruim():
            raise RuntimeError("tela não reconhecida")
        env = EnviadorFalso()
        r = Respondedor("nh", modo="ativo", provedor=fonte_ruim,
                        enviador=env, pasta=self.pasta)
        resumo = r.ciclo()
        self.assertIn("erro", resumo)
        self.assertEqual(env.enviados, [])
        self.assertTrue(any("ERRO" in e for e in r.eventos))

    def test_contexto_incompleto_bloqueia_envio(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [chamado(
            "6", "atraso_transito", {"hora_saida": "20:41"})],
            env)  # falta {minutos}
        resumo = r.ciclo()
        self.assertEqual(env.enviados, [])
        self.assertEqual(resumo["rascunhos"], 1)
        self.assertEqual(r.estado["6"]["acao"], "rascunho")

    def test_envio_falho_fica_para_proximo_ciclo(self):
        env = EnviadorFalso(resultado=False)
        r = self._resp("ativo", [chamado("7", "elogio")], env)
        r.ciclo()
        self.assertNotIn("7", r.estado)
        env.resultado = True
        r.ciclo()
        self.assertEqual(r.estado["7"]["acao"], "enviado")

    def test_resumo_total(self):
        env = EnviadorFalso()
        r = self._resp("ativo", [
            chamado("8", "elogio"),
            chamado("9", "cliente_irritado",
                    {"fato_e_solucao": "vamos reenviar"}),
        ], env)
        r.ciclo()
        total = r.resumo_total()
        self.assertEqual(total["enviados"], 1)
        self.assertEqual(total["manuais"], 1)


    def test_janela_maxima_resposta_2_min(self):
        # Regra do Gustavo (2026-12-28): teto de 2 min pra
        # responder chamado; 5 min é estimativa gorda.
        from respondedor import JANELA_MAX_RESPOSTA_SEG
        self.assertEqual(JANELA_MAX_RESPOSTA_SEG, 120)

    def test_aprendizado_primeiro_chamado(self):
        # Ordem do Gustavo (2026-12-28): o primeiro chamado
        # lido na tela roda um aprendizado — registra a tela
        # real e a ação proposta, sem enviar nada.
        import tempfile, json
        from respondedor import registrar_aprendizado
        with tempfile.TemporaryDirectory() as d:
            caminho = Path(d) / "aprendizado.json"
            reg = registrar_aprendizado(
                {"id": "c1", "tipo": "cancelamento_demora",
                 "contexto": {"saiu_para_entrega": "não",
                              "estimativa_min": 8}},
                {"botoes": ["Preciso de mais tempo",
                            "Pedido não será mais entregue"],
                 "faixa_minutos": [10, 30],
                 "motivos": ["loja com muito movimento",
                             "pedido já saiu para entrega"]},
                caminho)
            self.assertEqual(reg["acao_proposta"]["botao"],
                             "Preciso de mais tempo")
            # estimativa 8 sem saída -> piso > 10 = 11
            self.assertEqual(reg["acao_proposta"]["minutos"], 11)
            conf = {c["item"]: c["ok"]
                    for c in reg["conferencias"]}
            self.assertTrue(conf["motivo_na_lista_da_tela"])
            self.assertTrue(
                conf["minutos_dentro_da_faixa_da_tela"])
            gravado = json.loads(
                caminho.read_text(encoding="utf-8"))
            self.assertEqual(len(gravado), 1)


if __name__ == "__main__":
    unittest.main()
