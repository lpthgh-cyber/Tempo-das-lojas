import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import seguranca  # noqa: E402


class TestSeguranca(unittest.TestCase):
    def test_valor_sem_protecao_passa(self):
        self.assertEqual(seguranca.desproteger_valor("abc"), "abc")
        self.assertFalse(seguranca.eh_protegido("abc"))

    def test_proteger_fora_do_windows_mantem_valor(self):
        if sys.platform == "win32":
            self.skipTest("no Windows a proteção é real (DPAPI)")
        self.assertEqual(seguranca.proteger_valor("segredo"),
                         "segredo")

    def test_proteger_config_ignora_vazios(self):
        cfg = {"chave_loja": "", "smtp": {"senha_app": "x"},
               "chaves_lojas": {"nh": "k1", "caxias": ""}}
        seguranca.proteger_config(cfg)  # não pode quebrar
        self.assertEqual(cfg["chave_loja"], "")

    def test_segredo_config_le_aninhado(self):
        cfg = {"smtp": {"senha_app": "abc"}}
        self.assertEqual(
            seguranca.segredo_config(cfg, "smtp", "senha_app"),
            "abc")
        self.assertEqual(seguranca.segredo_config(cfg, "nada"), "")
        self.assertEqual(seguranca.segredo_config({}, "smtp"), "")

    def test_registrar_evento_escreve_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            seguranca.registrar_evento(tmp, "LOGIN_OK", "gustavo")
            texto = (Path(tmp) / "seguranca.log").read_text(
                encoding="utf-8")
            self.assertIn("LOGIN_OK gustavo", texto)


if __name__ == "__main__":
    unittest.main()
