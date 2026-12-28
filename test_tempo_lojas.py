#!/usr/bin/env python3
"""Testes da lógica pura do tempo_lojas.py (sem navegador).
Rodar:  python -m unittest test_tempo_lojas -v
"""
import unittest
import unittest.mock
from collections import deque
from datetime import datetime, timedelta

from tempo_lojas import (
    ABERTURA_EXTRA_CAXIAS, CAXIAS_ESCADA, ControladorLoja,
    VigiaSessao, eh_tela_de_login, identificar_loja,
    interpretar_forcar, ler_pedidos_texto, novos_na_janela,
    periodo_loja, registrar, valores_para,
)

SAB = datetime(2026, 12, 26)   # sábado
DOM = datetime(2026, 12, 27)   # domingo


def em(dia, h, m=0):
    return dia.replace(hour=h, minute=m)


class TestNH(unittest.TestCase):
    def test_periodos_sabado_e_domingo(self):
        for dia in (SAB, DOM):  # NH abre 10:30 também no domingo
            self.assertEqual(periodo_loja("nh", em(dia, 10, 30)), "abertura")
            self.assertEqual(periodo_loja("nh", em(dia, 10, 59)), "abertura")
            self.assertEqual(periodo_loja("nh", em(dia, 11, 0)), "base")
            self.assertEqual(periodo_loja("nh", em(dia, 22, 59)), "base")
            self.assertEqual(periodo_loja("nh", em(dia, 23, 0)), "preajuste")
            self.assertEqual(periodo_loja("nh", em(dia, 9, 0)), "preajuste")

    def test_valores(self):
        self.assertEqual(valores_para("nh", "abertura"), [40] * 12)
        self.assertEqual(valores_para("nh", "preajuste"), [40] * 12)
        self.assertEqual(valores_para("nh", "base"), [20] * 12)
        self.assertEqual(valores_para("nh", "rajada"), [35] * 12)
        self.assertEqual(valores_para("nh", "rajada", 10), [30] * 12)

    def test_rajada_e_descida_gradual(self):
        c = ControladorLoja("nh")
        self.assertEqual(c.atualizar(em(SAB, 19, 0), 7), "base")
        # 8 em 5 min: +15 sobre a base (20 -> 35)
        self.assertEqual(c.atualizar(em(SAB, 19, 5), 8), "rajada")
        self.assertEqual(c.extra, 15)
        # mesma rajada ainda visível 1 min depois: não empilha
        self.assertEqual(c.atualizar(em(SAB, 19, 6), 9), "rajada")
        self.assertEqual(c.extra, 15)
        # sem nova rajada: -5 a cada 5 min (35 -> 30 -> 25 -> 20)
        c.atualizar(em(SAB, 19, 10), 2); self.assertEqual(c.extra, 10)
        c.atualizar(em(SAB, 19, 15), 1); self.assertEqual(c.extra, 5)
        self.assertEqual(c.atualizar(em(SAB, 19, 20), 0), "base")
        self.assertEqual(c.extra, 0)

    def test_rajada_empilha_sobre_o_vigente_com_teto(self):
        c = ControladorLoja("nh")
        c.atualizar(em(SAB, 19, 0), 8)
        self.assertEqual(c.extra, 15)
        # nova rajada 5 min depois: +15 sobre os 30 vigentes (extra 10)
        c.atualizar(em(SAB, 19, 5), 8)
        self.assertEqual(c.extra, 25)
        # outra rajada: teto de +30 sobre a base (NH máx. 50)
        c.atualizar(em(SAB, 19, 10), 8)
        self.assertEqual(c.extra, 30)

    def test_sem_rajada_na_abertura(self):
        c = ControladorLoja("nh")
        self.assertEqual(c.atualizar(em(SAB, 10, 45), 20), "abertura")
        # às 11:00 com rajada vigente vai direto pra base+15
        self.assertEqual(c.atualizar(em(SAB, 11, 0), 8), "rajada")
        self.assertEqual(c.extra, 15)


class TestCaxias(unittest.TestCase):
    def test_escada_base(self):
        self.assertEqual(
            valores_para("caxias", "base"),
            [20, 20, 20, 20, 20, 25, 25, 25, 25, 30, 30, 35, 35])
        self.assertEqual(len(CAXIAS_ESCADA), 13)

    def test_rajada_soma_15_em_todos(self):
        self.assertEqual(
            valores_para("caxias", "rajada"),
            [v + 15 for v in valores_para("caxias", "base")])
        self.assertEqual(
            valores_para("caxias", "rajada", 10),
            [v + 10 for v in valores_para("caxias", "base")])

    def test_abertura_e_preajuste(self):
        esperado = [v + ABERTURA_EXTRA_CAXIAS for v in CAXIAS_ESCADA]
        self.assertEqual(valores_para("caxias", "abertura"), esperado)
        self.assertEqual(valores_para("caxias", "preajuste"), esperado)

    def test_periodos_sabado(self):
        self.assertEqual(periodo_loja("caxias", em(SAB, 10, 30)), "abertura")
        self.assertEqual(periodo_loja("caxias", em(SAB, 10, 59)), "abertura")
        self.assertEqual(periodo_loja("caxias", em(SAB, 11, 0)), "base")
        self.assertEqual(periodo_loja("caxias", em(SAB, 23, 0)), "preajuste")
        self.assertEqual(periodo_loja("caxias", em(SAB, 9, 0)), "preajuste")

    def test_domingo_abre_17h(self):
        # domingo de manhã/tarde Caxias fechada: só pré-ajuste, sem rajada
        self.assertEqual(periodo_loja("caxias", em(DOM, 10, 45)), "preajuste")
        self.assertEqual(periodo_loja("caxias", em(DOM, 16, 59)), "preajuste")
        self.assertEqual(periodo_loja("caxias", em(DOM, 17, 0)), "abertura")
        self.assertEqual(periodo_loja("caxias", em(DOM, 17, 29)), "abertura")
        self.assertEqual(periodo_loja("caxias", em(DOM, 17, 30)), "base")
        c = ControladorLoja("caxias")
        self.assertEqual(c.atualizar(em(DOM, 12, 0), 30), "preajuste")
        self.assertEqual(c.atualizar(em(DOM, 17, 15), 30), "abertura")
        self.assertEqual(c.atualizar(em(DOM, 17, 30), 30), "rajada")
        self.assertEqual(c.extra, 15)

    def test_rajada_e_descida_gradual(self):
        c = ControladorLoja("caxias")
        self.assertEqual(c.atualizar(em(SAB, 19, 0), 7), "base")
        self.assertEqual(c.atualizar(em(SAB, 19, 5), 8), "rajada")
        self.assertEqual(c.extra, 15)
        c.atualizar(em(SAB, 19, 10), 0); self.assertEqual(c.extra, 10)
        c.atualizar(em(SAB, 19, 15), 0); self.assertEqual(c.extra, 5)
        self.assertEqual(c.atualizar(em(SAB, 19, 20), 0), "base")


class TestLeituraEHistorico(unittest.TestCase):
    def test_ler_pedidos_das_duas_lojas(self):
        texto = ("Novo Hamburgo\n50 pedidos\nR$ 2.472,19\n"
                 "Caxias do Sul\n89 pedidos\nR$ 4.442,88\n")
        self.assertEqual(ler_pedidos_texto(texto, "nh"), 50)
        self.assertEqual(ler_pedidos_texto(texto, "caxias"), 89)
        self.assertIsNone(ler_pedidos_texto("sem lojas aqui", "nh"))

    def test_novos_na_janela(self):
        hist = deque()
        t0 = em(SAB, 19, 0)
        registrar(hist, t0, 100)
        registrar(hist, t0 + timedelta(minutes=5), 108)
        self.assertEqual(
            novos_na_janela(hist, t0 + timedelta(minutes=5)), 8)

    def test_virada_do_dia_nao_inventa_rajada(self):
        hist = deque()
        registrar(hist, em(SAB, 23, 55), 140)
        registrar(hist, em(DOM, 0, 5), 2)  # contador zerou
        self.assertEqual(novos_na_janela(hist, em(DOM, 0, 5)), 0)


class TestIdentificacaoEForcar(unittest.TestCase):
    def test_identificar_loja(self):
        self.assertEqual(
            identificar_loja("Hora do Pastel Novo Hamburgo\nCardápio"),
            "nh")
        self.assertEqual(
            identificar_loja("Hora do Pastel Caxias do Sul\nCardápio"),
            "caxias")
        # os dois nomes no topo = ambíguo, não aplica
        self.assertIsNone(identificar_loja(
            "Novo Hamburgo | Caxias do Sul | Floresta"))
        self.assertIsNone(identificar_loja("Portal do Parceiro"))

    def test_interpretar_forcar(self):
        self.assertEqual(interpretar_forcar("nh:20"), ("nh", "base"))
        self.assertEqual(interpretar_forcar("nh:35"), ("nh", "rajada"))
        self.assertEqual(interpretar_forcar("nh:40"), ("nh", "abertura"))
        self.assertEqual(interpretar_forcar("20"), ("nh", "base"))
        self.assertEqual(interpretar_forcar("caxias:base"),
                         ("caxias", "base"))
        self.assertEqual(interpretar_forcar("caxias:rajada"),
                         ("caxias", "rajada"))
        with self.assertRaises(ValueError):
            interpretar_forcar("floresta:base")
        with self.assertRaises(ValueError):
            interpretar_forcar("caxias:99")


class TestAlertaSessao(unittest.TestCase):
    def test_detecta_login_por_url(self):
        self.assertTrue(eh_tela_de_login(
            "https://portal.ifood.com.br/login", ""))
        self.assertTrue(eh_tela_de_login(
            "https://auth.ifood.com.br/autenticacao", ""))

    def test_detecta_login_por_texto(self):
        self.assertTrue(eh_tela_de_login(
            "https://portal.ifood.com.br/",
            "Acesse sua conta\nEsqueci minha senha"))

    def test_pagina_logada_nao_e_login(self):
        self.assertFalse(eh_tela_de_login(
            "https://portal.ifood.com.br/merchant-delivery-core-portal"
            "-experience",
            "Hora do Pastel Novo Hamburgo\nTempo e taxa"))

    def test_vigia_dispara_uma_vez_e_repete_apos_15min(self):
        import tempo_lojas
        disparos = []
        original = tempo_lojas.disparar_alerta
        tempo_lojas.disparar_alerta = (
            lambda t, m: disparos.append(t))
        try:
            class Aba:
                url = "https://portal.ifood.com.br/login"
            vigia = VigiaSessao()
            t0 = datetime(2026, 12, 27, 21, 0)
            with unittest.mock.patch.object(
                    tempo_lojas, "texto_da_pagina", return_value=""):
                vigia.verificar([Aba()], t0)
                vigia.verificar([Aba()], t0 + timedelta(minutes=5))
                self.assertEqual(len(disparos), 1)
                vigia.verificar([Aba()], t0 + timedelta(minutes=16))
                self.assertEqual(len(disparos), 2)
                # sessão voltou: zera e pode disparar de novo
                class AbaLogada:
                    url = ("https://portal.ifood.com.br/merchant"
                           "-delivery-core-portal-experience")
                vigia.verificar([AbaLogada()], t0 + timedelta(minutes=17))
                self.assertFalse(vigia.deslogado)
                vigia.verificar([Aba()], t0 + timedelta(minutes=18))
                self.assertEqual(len(disparos), 3)
        finally:
            tempo_lojas.disparar_alerta = original


if __name__ == "__main__":
    unittest.main()
