import unittest
from datetime import datetime, timedelta

import usuarios as us


class TestUsuarios(unittest.TestCase):
    def test_criar_e_verificar(self):
        usuarios = {}
        us.criar_usuario(usuarios, "Gustavo", "segredo1", "master",
                         email="gustavo@exemplo.com")
        self.assertIsNotNone(us.verificar(usuarios, "gustavo",
                                          "segredo1"))
        self.assertIsNone(us.verificar(usuarios, "gustavo", "errada"))
        self.assertIsNone(us.verificar(usuarios, "ninguem", "x"))

    def test_senha_nao_fica_em_texto(self):
        usuarios = {}
        reg = us.criar_usuario(usuarios, "ana", "minhasenha", "loja",
                               "nh", email="ana@exemplo.com")
        self.assertNotIn("minhasenha", str(reg))
        self.assertEqual(reg["loja"], "nh")
        self.assertIsNone(reg.get("senha"))

    def test_regras(self):
        usuarios = {}
        with self.assertRaises(ValueError):
            us.criar_usuario(usuarios, "bob", "123", "loja", "nh",
                             email="bob@exemplo.com")
        with self.assertRaises(ValueError):
            us.criar_usuario(usuarios, "bob", "12345678", "loja",
                             email="bob@exemplo.com")
        with self.assertRaises(ValueError):
            us.criar_usuario(usuarios, "bob", "12345678", "loja",
                             "canoas")  # sem e-mail não cadastra
        us.criar_usuario(usuarios, "bob", "12345678", "loja", "canoas",
                         email="bob@exemplo.com")
        with self.assertRaises(ValueError):
            us.criar_usuario(usuarios, "bob", "abcdef", "master",
                             email="outro@exemplo.com")
        self.assertTrue(us.tem_master({}) is False)

    def test_redefinicao_por_email(self):
        usuarios = {}
        us.criar_usuario(usuarios, "ana", "senhaantiga", "loja",
                         "nh", email="ana@exemplo.com")
        pedido = us.solicitar_redefinicao(usuarios, "ana@exemplo.com")
        self.assertIsNotNone(pedido)
        nome, codigo = pedido
        self.assertEqual(nome, "ana")
        self.assertEqual(len(codigo), 6)
        # código errado não redefine
        self.assertFalse(us.redefinir_senha(
            usuarios, "ana", "000000" if codigo != "000000"
            else "111111", "novasenha1"))
        # código certo redefine uma única vez
        self.assertTrue(us.redefinir_senha(usuarios, "ana", codigo,
                                           "novasenha1"))
        self.assertIsNotNone(us.verificar(usuarios, "ana",
                                          "novasenha1"))
        self.assertFalse(us.redefinir_senha(usuarios, "ana", codigo,
                                            "outrasenha"))
        # e-mail sem conta não revela nada
        self.assertIsNone(us.solicitar_redefinicao(
            usuarios, "fantasma@exemplo.com"))


if __name__ == "__main__":
    unittest.main()


class TestBloqueioECodigo(unittest.TestCase):
    def setUp(self):
        self.u = {}
        us.criar_usuario(self.u, "loja1", "senha-forte-1", "loja",
                         "nh", email="loja1@loja.com")
        self.agora = datetime(2026, 12, 28, 12, 0)

    def test_cinco_falhas_bloqueiam(self):
        for _ in range(us.MAX_FALHAS_LOGIN):
            self.assertIsNone(us.verificar(
                self.u, "loja1", "errada", agora=self.agora))
        self.assertEqual(us.estado_login(self.u, "loja1",
                                         self.agora), "bloqueado")
        # nem a senha certa entra durante o bloqueio
        self.assertIsNone(us.verificar(
            self.u, "loja1", "senha-forte-1", agora=self.agora))
        depois = self.agora + timedelta(minutes=11)
        self.assertIsNotNone(us.verificar(
            self.u, "loja1", "senha-forte-1", agora=depois))

    def test_senha_minima_oito(self):
        with self.assertRaises(ValueError):
            us.criar_usuario(self.u, "outro", "curta", "loja",
                             "nh", email="o@loja.com")

    def test_codigo_invalida_apos_tentativas(self):
        nome, codigo = us.solicitar_redefinicao(
            self.u, "loja1@loja.com", agora=self.agora)
        for _ in range(us.MAX_TENTATIVAS_CODIGO):
            self.assertFalse(us.redefinir_senha(
                self.u, nome, "000000", "nova-senha-1",
                agora=self.agora))
        # código certo já não vale mais
        self.assertFalse(us.redefinir_senha(
            self.u, nome, codigo, "nova-senha-1", agora=self.agora))

    def test_intervalo_entre_codigos(self):
        self.assertIsNotNone(us.solicitar_redefinicao(
            self.u, "loja1@loja.com", agora=self.agora))
        self.assertIsNone(us.solicitar_redefinicao(
            self.u, "loja1@loja.com", agora=self.agora))

    def test_hash_antigo_continua_valendo(self):
        # usuário criado com 200 mil iterações (versão anterior)
        sal = "ab" * 16
        self.u["antigo"] = {
            "sal": sal,
            "hash": us._hash("senha-antiga", sal,
                             us.ITERACOES_ANTIGO),
            "papel": "loja", "loja": "nh",
            "email": "a@loja.com", "falhas": 0,
            "bloqueado_ate": None}
        self.assertIsNotNone(us.verificar(
            self.u, "antigo", "senha-antiga", agora=self.agora))
