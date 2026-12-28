import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from aprendizado import (DecisorDescida, LimiarRajada, peso_pedido,
                         pontuacao_janela, registrar_entrega,
                         tempo_volta_tipico)

T0 = datetime(2026, 12, 27, 21, 0, 0)


def seg(n):
    return T0 + timedelta(seconds=n)


class TestDecisorDescida(unittest.TestCase):
    def test_nao_desce_sem_finalizar(self):
        d = DecisorDescida(extra=15)
        d.ao_subir(em_transito=6, finalizados=50)
        # despachou mais (trânsito igual), nada finalizou: segura
        self.assertEqual(d.atualizar(seg(30), 6, 50), 15)
        self.assertEqual(d.atualizar(seg(60), 5, 50), 15)

    def test_desce_um_passo_por_ciclo_ao_finalizar(self):
        d = DecisorDescida(extra=15)
        d.ao_subir(em_transito=6, finalizados=50)
        self.assertEqual(d.atualizar(seg(30), 3, 52), 10)
        self.assertEqual(d.atualizar(seg(60), 2, 53), 5)
        self.assertEqual(d.atualizar(seg(90), 1, 54), 0)

    def test_transito_zerado_volta_pra_base(self):
        d = DecisorDescida(extra=15)
        d.ao_subir(em_transito=4, finalizados=10)
        self.assertEqual(d.atualizar(seg(30), 0, 14), 0)

    def test_sem_extra_nao_faz_nada(self):
        d = DecisorDescida(extra=0)
        self.assertEqual(d.atualizar(seg(30), 9, 99), 0)


class TestTempoVolta(unittest.TestCase):
    def test_mediana_da_faixa(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "historico-entregas.json"
            base = datetime(2026, 12, 25, 21, 0)  # sexta
            for dur in (14, 16, 18, 20, 22, 40):
                registrar_entrega(arq, base, dur)
            self.assertEqual(
                tempo_volta_tipico(arq, base.weekday(), 21), 19.0)

    def test_sem_historico_usa_padrao(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "nada.json"
            self.assertEqual(tempo_volta_tipico(arq, 5, 21), 20.0)
            dados = json.loads("[]")
            arq.write_text(json.dumps(dados), encoding="utf-8")
            self.assertEqual(tempo_volta_tipico(arq, 5, 21), 20.0)


class TestGatilhoPorPeso(unittest.TestCase):
    def test_pedido_simples_vale_um(self):
        self.assertEqual(peso_pedido(40, 2), 1.0)

    def test_pedido_grande_pesa_mais(self):
        self.assertGreater(peso_pedido(130, 6), 2.0)

    def test_rajada_de_poucos_pedidos_grandes(self):
        limiar = LimiarRajada()
        poucos_grandes = [(130, 6)] * 4  # 4 pedidos pesados
        self.assertTrue(limiar.dispara(poucos_grandes))

    def test_sete_simples_nao_dispara_oito_sim(self):
        limiar = LimiarRajada()
        self.assertFalse(limiar.dispara([(40, 2)] * 7))
        self.assertTrue(limiar.dispara([(40, 2)] * 8))

    def test_limiar_aprende_pra_baixo(self):
        limiar = LimiarRajada()
        # sofreu (tempo 47) sem disparar: limiar desce
        limiar.registrar_resultado(False, 47)
        self.assertEqual(limiar.limiar, 7.5)
        # disparou e sobrou folga: sobe um pouco
        limiar.registrar_resultado(True, 30)
        self.assertEqual(limiar.limiar, 7.75)
        self.assertEqual(pontuacao_janela([(50, 3)]), 1.25)


if __name__ == "__main__":
    unittest.main()
