#!/usr/bin/env python3
"""Testes da interface web: sobe o servidor numa porta
temporária e bate nas rotas com urllib (login, estado,
comando, master), usando um usuarios.json de teste."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE.parent))

import nucleo_status as ns  # noqa: E402
import usuarios as us  # noqa: E402
from interface_web import (PonteAgente, Servidor,  # noqa: E402
                           fazer_handler, provedor_status_arquivo)
from http.server import ThreadingHTTPServer  # noqa: E402


class TestInterfaceWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        arq = Path(cls.tmp.name) / "usuarios.json"
        usuarios = {}
        us.criar_usuario(usuarios, "gustavo", "senha-forte-1",
                         "master", email="g@exemplo.com")
        us.criar_usuario(usuarios, "loja_nh", "senha-forte-2",
                         "loja", loja="nh", email="l@exemplo.com")
        us.salvar(arq, usuarios)
        banco = Path(cls.tmp.name) / "respostas.json"
        banco.write_text(json.dumps({
            "nota": "banco de teste",
            "tipos": [{"id": "atraso_transito",
                       "titulo": "Atraso em trânsito",
                       "nivel": "automatico",
                       "texto": "Olá, {nome}! Já saiu."}]},
            ensure_ascii=False), encoding="utf-8")
        cls.arq_banco = banco
        cls.srv = Servidor(
            cfg={"loja": "nh", "modo": "seco"},
            arq_usuarios=arq,
            arq_config=Path(cls.tmp.name) / "config.json",
            arq_banco=banco)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                        fazer_handler(cls.srv))
        cls.porta = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever,
                         daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.tmp.cleanup()

    def _req(self, caminho, metodo="GET", corpo=None, jar=None):
        url = f"http://127.0.0.1:{self.porta}{caminho}"
        dados = (json.dumps(corpo).encode("utf-8")
                 if corpo is not None else None)
        req = urllib.request.Request(url, data=dados, method=metodo)
        if dados:
            req.add_header("Content-Type", "application/json")
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(
                jar if jar is not None else CookieJar()))
        try:
            with opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(
                    resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(
                e.read().decode("utf-8") or "{}")

    def _login(self, usuario, senha):
        jar = CookieJar()
        status, _ = self._req("/api/login", "POST",
                              {"usuario": usuario, "senha": senha},
                              jar)
        return status, jar

    def test_pagina_inicial_carrega(self):
        url = f"http://127.0.0.1:{self.porta}/"
        with urllib.request.urlopen(url, timeout=5) as resp:
            html = resp.read().decode("utf-8")
        self.assertIn("Tempo das Lojas", html)
        self.assertIn("Desenvolvido por GhmC", html)

    def test_estado_sem_login_401(self):
        status, _ = self._req("/api/estado")
        self.assertEqual(status, 401)

    def test_login_errado_401(self):
        status, _ = self._login("gustavo", "senha-errada")
        self.assertEqual(status, 401)

    def test_login_e_estado_demo(self):
        status, jar = self._login("gustavo", "senha-forte-1")
        self.assertEqual(status, 200)
        status, estado = self._req("/api/estado", jar=jar)
        self.assertEqual(status, 200)
        self.assertTrue(estado["demo"])
        self.assertEqual(estado["nome_loja"], "Novo Hamburgo")

    def test_comando_registra(self):
        _, jar = self._login("gustavo", "senha-forte-1")
        status, resp = self._req("/api/comando", "POST",
                                 {"comando": "iniciar"}, jar)
        self.assertEqual(status, 200)
        self.assertTrue(resp["ok"])
        status, resp = self._req("/api/comando", "POST",
                                 {"comando": "explodir"}, jar)
        self.assertEqual(status, 400)

    def test_comando_respondedor_troca_modo(self):
        _, jar = self._login("gustavo", "senha-forte-1")
        status, resp = self._req(
            "/api/comando", "POST",
            {"comando": "respondedor", "modo": "seco"}, jar)
        self.assertEqual(status, 200)
        self.assertTrue(resp["ok"])
        status, estado = self._req("/api/estado", jar=jar)
        self.assertEqual(estado["respondedor"], "seco")
        status, _ = self._req(
            "/api/comando", "POST",
            {"comando": "respondedor", "modo": "turbo"}, jar)
        self.assertEqual(status, 400)
        # volta ao padrão de fábrica para não vazar p/ outros testes
        self._req("/api/comando", "POST",
                  {"comando": "respondedor", "modo": "desligado"},
                  jar)

    def test_ponte_agente_funcional(self):
        import queue as _q
        import time as _t

        class AgenteFalso:
            def __init__(self, cfg, fila):
                self.cfg, self.fila = cfg, fila
                self.pausado = threading.Event()
                self.aplicar = cfg.get("modo") == "aplicar"
                self.vivo = False

            def start(self):
                self.vivo = True

            def is_alive(self):
                return self.vivo

        arq_cfg = Path(self.tmp.name) / "config-ponte.json"
        srv = Servidor(cfg={"loja": "nh", "modo": "seco"},
                       arq_usuarios=self.srv.arq_usuarios,
                       arq_config=arq_cfg)
        ponte = PonteAgente(
            srv, fabrica_agente=lambda c, f: AgenteFalso(c, f))
        estado = ponte.estado()
        self.assertFalse(estado["demo"])
        self.assertEqual(estado["estado"], "—")
        self.assertFalse(estado["rodando"])
        ok, _ = ponte.comando("iniciar")
        self.assertTrue(ok)
        self.assertTrue(ponte.estado()["rodando"])
        status = ns.montar_status(
            "nh", pedidos_hoje=10, tempo_exibido=35,
            extra_rajada=15, sessao_ifood="logado")
        ponte._fila.put({"tipo": "status", "status": status,
                         "novos": 8, "estado": "rajada",
                         "fontes": {"dre": True}})
        limite = _t.time() + 3
        while _t.time() < limite:
            if ponte.estado()["tempo_exibido"] == 35:
                break
            _t.sleep(0.05)
        estado = ponte.estado()
        self.assertEqual(estado["tempo_exibido"], 35)
        self.assertEqual(estado["estado"], "RAJADA")
        self.assertEqual(estado["novos"], 8)
        self.assertEqual(estado["fontes"], {"dre": True})
        ok, _ = ponte.comando("aplicar", {"aplicar": True})
        self.assertTrue(ok)
        self.assertEqual(ponte.estado()["modo"], "aplicar")
        self.assertEqual(json.loads(arq_cfg.read_text(
            encoding="utf-8"))["modo"], "aplicar")
        ok, _ = ponte.comando("pausar")
        self.assertTrue(ok)
        self.assertFalse(ponte.estado()["rodando"])

    def test_respostas_lista_e_edicao(self):
        jar = CookieJar()
        self._req("/api/login", "POST",
                  {"usuario": "gustavo", "senha": "senha-forte-1"},
                  jar)
        status, dados = self._req("/api/respostas", jar=jar)
        self.assertEqual(status, 200)
        self.assertEqual(dados["tipos"][0]["id"], "atraso_transito")
        status, dados = self._req(
            "/api/respostas", "POST",
            {"id": "atraso_transito",
             "texto": "Olá, {nome}! Novo texto."}, jar)
        self.assertEqual(status, 200)
        self.assertTrue(dados["ok"])
        gravado = json.loads(self.arq_banco.read_text(
            encoding="utf-8"))
        self.assertEqual(gravado["tipos"][0]["texto"],
                         "Olá, {nome}! Novo texto.")
        status, _ = self._req(
            "/api/respostas", "POST",
            {"id": "nao_existe", "texto": "x"}, jar)
        self.assertEqual(status, 400)
        status, _ = self._req(
            "/api/respostas", "POST",
            {"id": "atraso_transito", "texto": "  "}, jar)
        self.assertEqual(status, 400)

    def test_respostas_exige_login(self):
        status, _ = self._req("/api/respostas")
        self.assertEqual(status, 401)

    def test_provedor_status_real(self):
        pasta = Path(self.tmp.name)
        status = ns.montar_status(
            "nh", pedidos_hoje=42, tempo_exibido=35,
            extra_rajada=15, sessao_ifood="logado",
            em_transito=3, finalizados=10, tempo_motoboy_min=18)
        ns.salvar_status(pasta, status)
        provedor = provedor_status_arquivo(
            {"loja": "nh", "pasta_status": str(pasta)})
        estado = provedor()
        self.assertFalse(estado["demo"])
        self.assertEqual(estado["tempo_exibido"], 35)
        self.assertEqual(estado["estado"], "RAJADA")
        self.assertEqual(estado["pedidos"], 42)
        self.assertEqual(estado["transito"], 3)
        self.assertTrue(estado["rodando"])

    def test_provedor_sem_status_cai_na_demo(self):
        provedor = provedor_status_arquivo(
            {"loja": "nh",
             "pasta_status": str(Path(self.tmp.name) / "vazia")})
        self.assertTrue(provedor()["demo"])

    def test_master_so_para_master(self):
        _, jar_loja = self._login("loja_nh", "senha-forte-2")
        status, _ = self._req("/api/master", jar=jar_loja)
        self.assertEqual(status, 403)
        _, jar_master = self._login("gustavo", "senha-forte-1")
        status, dados = self._req("/api/master", jar=jar_master)
        self.assertEqual(status, 200)
        self.assertIn("lojas", dados)


    def test_redefinicao_por_email(self):
        # A v2 web tem o "esqueci minha senha" que a v1.1 tinha
        # na janela: solicitar gera o código e "envia" (app_tempo
        # falso captura), confirmar troca a senha. Usa arquivo
        # de usuários próprio pra não tocar nos demais testes.
        import sys, types, tempfile
        from pathlib import Path as _P
        capturado = {}
        falso = types.ModuleType("app_tempo")
        def enviar(cfg, destinatario, codigo):
            capturado["destinatario"] = destinatario
            capturado["codigo"] = codigo
            return True
        falso.enviar_codigo_email = enviar
        anterior = sys.modules.get("app_tempo")
        sys.modules["app_tempo"] = falso
        try:
            with tempfile.TemporaryDirectory() as d:
                arq = _P(d) / "usuarios.json"
                usuarios = {}
                us.criar_usuario(usuarios, "gustavo",
                                 "senha-forte-1", "master",
                                 email="g@exemplo.com")
                us.salvar(arq, usuarios)
                srv = Servidor(cfg={"loja": "nh"},
                                  arq_usuarios=arq,
                                  arq_config=None,
                                  arq_banco=self.arq_banco)
                self.assertTrue(
                    srv.solicitar_redefinicao("ninguem@exemplo.com"))
                self.assertEqual(capturado, {})
                self.assertTrue(
                    srv.solicitar_redefinicao("g@exemplo.com"))
                self.assertEqual(capturado["destinatario"],
                                 "g@exemplo.com")
                self.assertEqual(len(capturado["codigo"]), 6)
                ok, _ = srv.confirmar_redefinicao(
                    "g@exemplo.com", "000000", "nova-senha-1")
                self.assertFalse(ok)
                ok, _ = srv.confirmar_redefinicao(
                    "g@exemplo.com", capturado["codigo"],
                    "nova-senha-1")
                self.assertTrue(ok)
                self.assertIsNotNone(
                    srv.login("gustavo", "nova-senha-1"))
        finally:
            if anterior is None:
                sys.modules.pop("app_tempo", None)
            else:
                sys.modules["app_tempo"] = anterior

    def test_registro_de_usuario_pela_tela(self):
        # PC novo não tem nenhum usuário: a tela de login cria
        # o primeiro (master); depois disso master fecha, e
        # usuário de loja exige loja válida. E-mail é único.
        import tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory() as d:
            arq = _P(d) / "usuarios.json"
            srv = Servidor(cfg={"loja": "nh"}, arq_usuarios=arq,
                           arq_config=None,
                           arq_banco=self.arq_banco)
            info = srv.registro_info()
            self.assertFalse(info["tem_usuarios"])
            self.assertTrue(info["pode_master"])
            self.assertEqual(len(info["lojas"]), 6)
            ok, _ = srv.registrar("chefe", "senha-forte-1",
                                  "c@exemplo.com", "master", None)
            self.assertTrue(ok)
            self.assertIsNotNone(
                srv.login("chefe", "senha-forte-1"))
            ok, msg = srv.registrar("outro", "senha-forte-1",
                                    "o@exemplo.com", "master", None)
            self.assertFalse(ok)
            self.assertIn("master", msg)
            ok, msg = srv.registrar("caixa", "senha-forte-1",
                                    "x@exemplo.com", "loja", None)
            self.assertFalse(ok)
            ok, _ = srv.registrar("caixa", "senha-forte-1",
                                  "x@exemplo.com", "loja", "nh")
            self.assertTrue(ok)
            ok, msg = srv.registrar("caixa2", "senha-forte-1",
                                    "x@exemplo.com", "loja", "nh")
            self.assertFalse(ok)
            self.assertIn("e-mail", msg)
            info = srv.registro_info()
            self.assertTrue(info["tem_usuarios"])
            self.assertFalse(info["pode_master"])

if __name__ == "__main__":
    unittest.main()
