import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import nucleo_status as ns
from nucleo_status import (carregar_chamados, carregar_status,
                           montar_status, salvar_status)


class TestStatus(unittest.TestCase):
    def test_montar_e_salvar_e_carregar(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            st = montar_status(
                "nh", pedidos_hoje=81, tempo_exibido=20,
                extra_rajada=0, sessao_ifood="logado",
                em_transito=3, finalizados=70, tempo_motoboy_min=18,
                modo="aplicar", agora=datetime(2026, 12, 27, 22, 0))
            salvar_status(pasta, st)
            lista = carregar_status(pasta)
            self.assertEqual(len(lista), 6)
            nh = next(s for s in lista if s["loja"] == "nh")
            self.assertEqual(nh["pedidos_hoje"], 81)
            self.assertEqual(nh["em_transito"], 3)
            cx = next(s for s in lista if s["loja"] == "caxias")
            self.assertEqual(cx["sessao_ifood"], "sem dados")

    def test_assinatura_isola_lojas(self):
        st = ns.montar_status("nh", pedidos_hoje=10, tempo_exibido=20,
                              extra_rajada=0, sessao_ifood="logado")
        ns.assinar_status(st, "chave-da-nh")
        # a chave da NH valida; a de Caxias, não
        self.assertTrue(ns.assinatura_valida(st, "chave-da-nh"))
        self.assertFalse(ns.assinatura_valida(st, "chave-de-caxias"))
        # adulterar qualquer número quebra a assinatura
        st["pedidos_hoje"] = 999
        self.assertFalse(ns.assinatura_valida(st, "chave-da-nh"))

    def test_loja_desconhecida(self):
        with self.assertRaises(ValueError):
            montar_status("xyz", pedidos_hoje=0, tempo_exibido=20,
                          extra_rajada=0, sessao_ifood="logado")

    def test_chamados(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            self.assertEqual(carregar_chamados(pasta), {})
            (pasta / "chamados.json").write_text(json.dumps({
                "nh": [{"data": "2026-12-27", "hora": "20:15",
                        "motivo": "atraso", "pedido": "#123"}]}),
                encoding="utf-8")
            dados = carregar_chamados(pasta)
            self.assertEqual(len(dados["nh"]), 1)
            self.assertEqual(dados["caxias"], [])


if __name__ == "__main__":
    unittest.main()


class TestFrescor(unittest.TestCase):
    def test_status_recente_e_fresco(self):
        st = ns.montar_status("nh", pedidos_hoje=1, tempo_exibido=20,
                              extra_rajada=0, sessao_ifood="logado")
        self.assertTrue(ns.status_fresco(st))

    def test_status_antigo_nao_e_fresco(self):
        st = ns.montar_status(
            "nh", pedidos_hoje=1, tempo_exibido=20, extra_rajada=0,
            sessao_ifood="logado",
            agora=datetime(2026, 12, 27, 10, 0))
        self.assertFalse(ns.status_fresco(
            st, agora=datetime(2026, 12, 28, 10, 0)))

    def test_status_sem_data_nao_e_fresco(self):
        self.assertFalse(ns.status_fresco({"loja": "nh"}))
