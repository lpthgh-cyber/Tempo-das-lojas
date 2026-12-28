#!/usr/bin/env python3
"""Testes das funções puras do app_tempo (descoberta de
executáveis). O resto do app_tempo é interface (Tkinter)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app_tempo as app_mod
from app_tempo import escolher_pdv, lancar_exe  # noqa: E402


class TestEscolherPdv(unittest.TestCase):
    def test_prefere_nome_exato(self):
        nomes = ["Uninstall PDV Mistercheff.exe",
                 "PDV Mistercheff.exe"]
        self.assertEqual(escolher_pdv(nomes), "PDV Mistercheff.exe")

    def test_ignora_desinstalador(self):
        self.assertIsNone(
            escolher_pdv(["Uninstall PDV Mistercheff.exe"]))

    def test_ignora_atualizador(self):
        self.assertIsNone(escolher_pdv(["Update.exe"]))

    def test_aceita_outro_exe_limpo(self):
        self.assertEqual(escolher_pdv(["PDV.exe"]), "PDV.exe")

    def test_lista_vazia(self):
        self.assertIsNone(escolher_pdv([]))


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestLancarExe(unittest.TestCase):
    def test_programa_inexistente_levanta_erro(self):
        with self.assertRaises(OSError):
            lancar_exe("/caminho/que/nao/existe.exe", [])

    def test_lanca_programa_comum(self):
        if sys.platform == "win32":
            self.skipTest("teste usa /bin/true")
        self.assertEqual(lancar_exe("/bin/true", []), "ok")


class TestProcurarGestor(unittest.TestCase):
    def test_acha_em_program_files_x86(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            pasta = base / "Gestor de Pedidos"
            pasta.mkdir()
            (pasta / "Gestor de Pedidos.exe").touch()
            (pasta / "Uninstall Gestor de Pedidos.exe").touch()
            achado = app_mod.procurar_gestor([base])
            self.assertEqual(achado, pasta / "Gestor de Pedidos.exe")

    def test_sem_gestor_retorna_none(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(app_mod.procurar_gestor([Path(tmp)]))
