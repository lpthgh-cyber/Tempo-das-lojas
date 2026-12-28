"""Constrói o executável "Tempo das Lojas.exe" nesta pasta.

Roda o PyInstaller sobre app_exe.py com o ícone embutido
(web/icone.ico), a página e o banco de respostas empacotados.
Uso: python construir_exe.py  (ou pelo gerar-app.bat).
O .exe sai nesta mesma pasta, junto do config.json.
"""
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent


def rodar(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=str(BASE))
    if r.returncode != 0:
        print(f"FALHOU ({r.returncode}): {cmd[1:3]}")
        sys.exit(1)


def main() -> None:
    rodar([sys.executable, "-m", "pip", "install",
           "pyinstaller", "playwright"])
    rodar([
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--windowed",
        "--name", "Tempo das Lojas",
        "--icon", str(BASE / "web" / "icone.ico"),
        "--add-data", f"{BASE / 'web' / 'pagina.html'};.",
        "--add-data", f"{BASE / 'respostas_chamados.json'};.",
        "--paths", str(BASE / "web"),
        "--hidden-import", "interface_web",
        "--hidden-import", "app_tempo",
        "--hidden-import", "atualizador",
        "--collect-all", "playwright",
        "--distpath", str(BASE),
        "--workpath", str(BASE / "build-exe"),
        "--specpath", str(BASE / "build-exe"),
        "--noconfirm",
        str(BASE / "app_exe.py"),
    ])
    exe = BASE / "Tempo das Lojas.exe"
    if exe.exists():
        mb = exe.stat().st_size / (1024 * 1024)
        print(f"CONCLUIDO: {exe} ({mb:.0f} MB)")
    else:
        print("O executável não apareceu na pasta — ver erros acima.")
        sys.exit(1)


if __name__ == "__main__":
    main()
