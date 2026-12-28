"""Testes do atualizador automático: confere versão no
repositório, baixa o pacote e troca os arquivos SEM tocar
em config, usuários e dados vivos da loja."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import atualizador as atz


def _zip_remoto() -> bytes:
    buf = io.BytesIO()
    raiz = "Tempo-das-lojas-main/"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(raiz + "app_tempo.py", "# versao nova\n")
        z.writestr(raiz + "web/pagina.html", "<html>nova</html>")
        z.writestr(raiz + "config.json", '{"loja": "OUTRA"}')
        z.writestr(raiz + "usuarios.json", '{"intruso": {}}')
        z.writestr(raiz + "status-nh.json", '{"falso": true}')
        z.writestr(raiz + "aprendizado-nh.json", '{"falso": 1}')
        z.writestr(raiz + "versao.json", '{"versao": "9.9.9"}')
    return buf.getvalue()


def _baixar_falso(url, timeout=20.0):
    if url == atz.URL_VERSAO:
        return json.dumps({"versao": "1.1.0"}).encode()
    if url == atz.URL_PACOTE:
        return _zip_remoto()
    raise AssertionError(f"url inesperada: {url}")


class TestAtualizador(unittest.TestCase):
    def test_compara_versoes(self):
        self.assertTrue(atz.mais_nova("1.1.0", "1.0.0"))
        self.assertTrue(atz.mais_nova("2.0", "1.9.9"))
        self.assertFalse(atz.mais_nova("1.0.0", "1.0.0"))
        self.assertFalse(atz.mais_nova("1.0.0", "1.1.0"))

    def test_atualiza_preservando_a_loja(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / "versao.json").write_text(
                '{"versao": "1.0.0"}', encoding="utf-8")
            (pasta / "config.json").write_text(
                '{"loja": "nh"}', encoding="utf-8")
            (pasta / "usuarios.json").write_text(
                '{"gustavo": {}}', encoding="utf-8")
            (pasta / "app_tempo.py").write_text(
                "# versao velha\n", encoding="utf-8")
            res = atz.verificar_e_atualizar(pasta, _baixar_falso)
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["atualizou"])
            self.assertEqual(
                (pasta / "app_tempo.py").read_text("utf-8"),
                "# versao nova\n")
            self.assertEqual(
                (pasta / "web" / "pagina.html").read_text("utf-8"),
                "<html>nova</html>")
            # Protegidos: intocados.
            self.assertEqual(
                (pasta / "config.json").read_text("utf-8"),
                '{"loja": "nh"}')
            self.assertEqual(
                (pasta / "usuarios.json").read_text("utf-8"),
                '{"gustavo": {}}')
            self.assertFalse((pasta / "status-nh.json").exists())
            self.assertFalse(
                (pasta / "aprendizado-nh.json").exists())
            # Versão local sobe pra remota (não pra do zip).
            self.assertEqual(atz.versao_local(pasta), "1.1.0")
            # Segunda conferência: já está atual.
            res2 = atz.verificar_e_atualizar(pasta, _baixar_falso)
            self.assertTrue(res2["ok"])
            self.assertFalse(res2["atualizou"])

    def test_sem_internet_nao_quebra(self):
        def baixar_ruim(url, timeout=20.0):
            raise OSError("sem rede")
        with tempfile.TemporaryDirectory() as d:
            res = atz.verificar_e_atualizar(Path(d), baixar_ruim)
            self.assertFalse(res["ok"])
            self.assertFalse(res["atualizou"])


if __name__ == "__main__":
    unittest.main()
