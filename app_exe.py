"""Ponto de entrada do executável "Tempo das Lojas".

É o app de verdade, num arquivo só com o ícone embutido:
sobe o servidor web funcional (agente real, modo --agente)
e abre a janela do app no Chrome. Se o app já estiver
rodando, só abre a janela. Config, usuários e o banco de
respostas moram na pasta do executável.
"""
import json
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

if getattr(sys, "frozen", False):
    PASTA = Path(sys.executable).resolve().parent
else:
    PASTA = Path(__file__).resolve().parent
# A pasta web/ (interface_web) e a raiz (módulos do agente)
# entram no caminho SEMPRE — inclusive no executável, onde
# elas existem de verdade ao lado do .exe.
sys.path.insert(0, str(PASTA / "web"))
sys.path.insert(0, str(PASTA))

URL = "http://127.0.0.1:8765/"
CHROME_CANDIDATOS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def respondendo() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 8765),
                                      timeout=0.5):
            return True
    except OSError:
        return False


def abrir_janela() -> None:
    for _ in range(60):
        if respondendo():
            break
        time.sleep(0.5)
    chrome = next((c for c in CHROME_CANDIDATOS
                   if Path(c).exists()), None)
    if chrome:
        subprocess.Popen([chrome, f"--app={URL}"])
    else:
        webbrowser.open(URL)


def _carregar_interface():
    """No executável, carrega a interface do ARQUIVO da pasta
    (web/interface_web.py), não da cópia empacotada — é esse
    arquivo que a atualização automática troca."""
    alvo = PASTA / "web" / "interface_web.py"
    if getattr(sys, "frozen", False) and alvo.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "interface_web", alvo)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["interface_web"] = mod
        spec.loader.exec_module(mod)
        return mod
    import interface_web as iw
    return iw


def _auto_atualizar() -> bool:
    """No executável: confere a atualização antes de subir o
    servidor (espera no máximo ~6 s; sem internet, segue a
    vida). Se atualizou, relança o app e devolve True."""
    if not getattr(sys, "frozen", False):
        return False
    resultado: dict = {}

    def conferir() -> None:
        try:
            import atualizador as atz
            resultado.update(atz.verificar_e_atualizar(PASTA))
        except Exception:
            pass

    fio = threading.Thread(target=conferir, daemon=True)
    fio.start()
    fio.join(timeout=6)
    if resultado.get("atualizou"):
        subprocess.Popen([sys.executable] + sys.argv[1:])
        return True
    return False


def main() -> None:
    if respondendo():
        abrir_janela()
        return
    if _auto_atualizar():
        return
    iw = _carregar_interface()
    arq_cfg = PASTA / "config.json"
    cfg: dict = {}
    if arq_cfg.exists():
        try:
            cfg = json.loads(arq_cfg.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    srv = iw.Servidor(
        cfg=cfg,
        arq_usuarios=PASTA / "usuarios.json",
        arq_config=arq_cfg,
        arq_banco=PASTA / "respostas_chamados.json")
    ponte = iw.PonteAgente(srv)
    srv.provedor_estado = ponte.estado
    srv.executar_comando = ponte.comando
    srv.log("Tempo das Lojas (executável): agente real ligado.")
    httpd = ThreadingHTTPServer(("127.0.0.1", 8765),
                                iw.fazer_handler(srv))
    threading.Thread(target=abrir_janela, daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        try:
            (PASTA / "erro-app.log").write_text(
                traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None,
                "O Tempo das Lojas encontrou um erro e fechou.\n"
                "Detalhes no arquivo erro-app.log, nesta pasta.",
                "Tempo das Lojas", 0x10)
        except Exception:
            pass
        raise SystemExit(1)
