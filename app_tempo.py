#!/usr/bin/env python3
"""Hora do Pastel — Tempo das Lojas (programa com interface).

Modo AGENTE (PC de cada loja): lê os pedidos no DRE a cada 30 s,
mantém o tempo exibido do iFood na regra da loja, vigia a sessão
do Portal (pop-up se deslogar) e grava o status da loja numa
pasta sincronizada.

Modo MASTER (PC do Gustavo, --master ou botão na tela): lê os
status de todas as lojas da pasta sincronizada e mostra a
operação inteira, com os chamados por atraso de cada loja
(chamados.json, alimentado da consolidação do Portal iFood).

Configuração: config.json ao lado do programa:
  {"loja": "nh", "pasta_status": "C:\\caminho\\pasta", "modo": "seco"}
Lojas: nh, caxias (agente); o master mostra as 6.
"""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time as time_mod
from collections import deque
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

PASTA = (Path(sys.executable).resolve().parent
         if getattr(sys, "frozen", False)
         else Path(__file__).resolve().parent)
BASE = PASTA / "config.json"
sys.path.insert(0, str(PASTA))

import nucleo_status as ns  # noqa: E402
import seguranca  # noqa: E402
import tempo_lojas as tl  # noqa: E402
import usuarios as us  # noqa: E402

ARQ_USUARIOS = PASTA / "usuarios.json"

AZUL = "#1f3864"
FUNDO = "#eef1f6"
OURO = "#e8a33d"
VERDE = "#1e7d32"
VERMELHO = "#c00000"
LARANJA = "#e65100"
CINZA = "#607d8b"

FAQ_TEXTO = """\
POR QUE O TEMPO SUBIU?
Rajada de pedidos. Não é só contagem: pedido grande e de valor
alto pesa mais, então poucos pedidos grandes também disparam.
O programa soma +15 min. É automático, temporário, e o ponto
da subida é aprendido por loja com o tempo.

WHATSAPP DA LOJA
É o integrado ao PDV Mistercheff. O botão verde "WhatsApp
(no PDV)" traz o PDV pra frente; nada de WhatsApp Web aqui.

POR QUE NÃO BAIXA QUANDO O PEDIDO SAI PRA ENTREGA?
Despachar não libera o motoboy, ele continua na rua. O tempo
baixa quando as entregas FINALIZAM, em até 30 segundos.

APARECEU O POP-UP "IFOOD DESLOGADO". O QUE EU FAÇO?
Clique OK, abra o Portal iFood no Chrome deste PC e entre de
novo. O programa percebe e volta a ajustar sozinho. Enquanto
estiver deslogado, ele não consegue mudar o tempo.

PRECISA DEIXAR ALGO ABERTO?
Sim: este programa, o Chrome (DRE + Portal logados), o PDV e o
Gestor de Pedidos. Podem ficar MINIMIZADOS. Não feche nenhum.

POSSO DESLIGAR O PC OU FECHAR O PROGRAMA?
Não durante o expediente. Sem ele, o tempo fica parado no
último valor. Feche só depois do fechamento da loja.

MODO SECO x APLICAR DE VERDADE
Seco = só observa e registra (teste). Aplicar = muda o tempo
no iFood sozinho. Quem liga o Aplicar é o gestor.

O TEMPO ESTÁ ERRADO E TEM MUITO PEDIDO. O QUE EU FAÇO?
Não mude o tempo na mão sem avisar: o programa corrige na
próxima leitura e os dois brigam. Avise o gestor (Gustavo).
Se o programa fechou, abra de novo e clique em Iniciar.

O PROGRAMA MEXE EM PREÇO, CARDÁPIO OU PEDIDO?
Não. Só lê pedidos e ajusta o tempo de entrega exibido.

CAIU A INTERNET OU A LUZ. E AGORA?
Ele para de ler/ajustar e retoma sozinho quando voltar, no
próximo ciclo de 30 s. Os registros ficam salvos no PC.

ERRO QUE NÃO ESTÁ AQUI?
Anote o que a tela de registro mostrou e avise o gestor.
Não reinstale nem apague arquivos da pasta do programa.
"""


def ler_config() -> dict:
    cfg = {"loja": "nh", "pasta_status": "", "modo": "seco"}
    if BASE.exists():
        try:
            cfg.update(json.loads(BASE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


# ------------- descoberta de executáveis (botões Abrir) -------------

VERSAO = "1.1"


def escolher_pdv(nomes: list[str],
                 preferido: str = "pdv mistercheff.exe") -> str | None:
    """Escolhe o executável principal numa pasta: prefere o nome
    exato pedido; senão, o primeiro .exe que não seja
    desinstalador nem atualizador."""
    for nome in nomes:
        if nome.lower() == preferido:
            return nome
    for nome in nomes:
        baixo = nome.lower()
        if (baixo.endswith(".exe") and "ninstall" not in baixo
                and "pdate" not in baixo):
            return nome
    return None


def procurar_gestor(bases: list[Path]) -> Path | None:
    """Procura o Gestor de Pedidos do iFood nas bases dadas:
    qualquer subpasta com 'gestor' no nome que tenha o exe."""
    for base in bases:
        if not base.exists():
            continue
        for pasta in sorted(base.iterdir()):
            if pasta.is_dir() and "gestor" in pasta.name.lower():
                nome = escolher_pdv(
                    [p.name for p in pasta.glob("*.exe")],
                    preferido="gestor de pedidos.exe")
                if nome:
                    return pasta / nome
    return None


def achar_chrome() -> Path | None:
    candidatos = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application"
             r"\chrome.exe"),
        Path.home() / "AppData/Local/Google/Chrome/Application"
                      "/chrome.exe",
    ]
    return next((p for p in candidatos if p.exists()), None)


def achar_pdv() -> Path | None:
    pasta = Path.home() / "AppData/Local/Programs/PDV-Mistercheff"
    if not pasta.exists():
        return None
    nome = escolher_pdv([p.name for p in pasta.glob("*.exe")])
    return pasta / nome if nome else None


def achar_gestor() -> Path | None:
    """Gestor de Pedidos do iFood. Em NH ele fica em
    C:\\Program Files (x86)\\Gestor de Pedidos — por isso a
    busca cobre Program Files (x86), Program Files e a pasta
    de programas do usuário."""
    return procurar_gestor([
        Path(r"C:\Program Files (x86)"),
        Path(r"C:\Program Files"),
        Path.home() / "AppData/Local/Programs",
    ])


def focar_pdv() -> bool:
    """Traz a janela do PDV Mistercheff pra frente (é dentro
    dele que fica o WhatsApp integrado). True se achou a janela."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        achados: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                            wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            if not ctypes.windll.user32.IsWindowVisible(hwnd):
                return True
            tamanho = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if tamanho:
                buf = ctypes.create_unicode_buffer(tamanho + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf,
                                                    tamanho + 1)
                titulo = buf.value.lower()
                if "mistercheff" in titulo or titulo.startswith("pdv"):
                    achados.append(hwnd)
                    return False
            return True

        ctypes.windll.user32.EnumWindows(_enum, 0)
        if not achados:
            return False
        hwnd = achados[0]
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def cdp_no_ar(porta: int) -> bool:
    """True se já tem algo respondendo na porta de leitura
    (Chrome 9222, PDV 9223, Gestor 9224)."""
    import urllib.request
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{porta}/json/version", timeout=2):
            return True
    except Exception:
        return False


# ------------------------- agente (thread) -------------------------

class Agente(threading.Thread):
    def __init__(self, cfg: dict, eventos: queue.Queue):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.eventos = eventos
        self.pausado = threading.Event()
        self.aplicar = cfg.get("modo") == "aplicar"

    def emit(self, tipo: str, **dados):
        self.eventos.put({"tipo": tipo, **dados})

    def run(self) -> None:
        loja = self.cfg["loja"]
        nome = tl.NOME_LOJA[loja]
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.emit("erro", texto="Falta o Playwright neste PC.")
            return
        with sync_playwright() as pw:
            nav = None
            for tentativa in range(6):
                try:
                    nav = pw.chromium.connect_over_cdp(tl.CDP)
                    break
                except Exception:
                    if tentativa == 0:
                        self.emit("log", texto="Procurando o Chrome "
                                               "do programa… use o "
                                               "botão Abrir Chrome.")
                    time_mod.sleep(5)
            if nav is None:
                self.emit("erro", texto="Não conectei no Chrome. Use o "
                                        "botão Abrir Chrome e tente de "
                                        "novo.")
                return

            def paginas():
                return [p for ctx in nav.contexts for p in ctx.pages]

            dre = next((p for p in paginas()
                        if "kpishoradopastel" in p.url), None)
            avisos = 0
            while not dre:
                if self.pausado.is_set():
                    return
                if avisos % 4 == 0:
                    self.emit("log", texto="Esperando a aba do DRE "
                                           "ao vivo abrir no Chrome "
                                           "do programa…")
                time_mod.sleep(5)
                avisos += 1
                dre = next((p for p in paginas()
                            if "kpishoradopastel" in p.url), None)
            self.emit("log", texto=f"Agente iniciado — {nome}.")
            controlador = tl.ControladorLoja(loja)
            historico: deque = deque()
            aplicado = None
            vigia = tl.VigiaSessao()
            while True:
                if self.pausado.is_set():
                    time_mod.sleep(1)
                    continue
                agora = datetime.now()
                vigia.verificar(paginas(), agora)
                texto = tl.texto_da_pagina(dre)
                pedidos = (tl.ler_pedidos_texto(texto, loja)
                           if texto else None)
                if pedidos is not None:
                    tl.registrar(historico, agora, pedidos)
                novos = tl.novos_na_janela(historico, agora)
                estado = controlador.atualizar(agora, novos)
                extra = controlador.extra
                valores = tl.valores_para(loja, estado, extra)
                if (estado, extra) != aplicado:
                    abas = tl.achar_abas_portal(paginas())
                    ok = tl.aplicar_no_portal(
                        abas.get(loja), loja, valores, self.aplicar)
                    if ok:
                        aplicado = (estado, extra)
                        self.emit("log", texto=(
                            f"{nome}: tempo -> {valores[0]} min "
                            f"(estado {estado}, extra +{extra})."))
                sessao = ("deslogado" if vigia.deslogado else "logado")
                status = ns.montar_status(
                    loja, pedidos_hoje=pedidos,
                    tempo_exibido=valores[0], extra_rajada=extra,
                    sessao_ifood=sessao,
                    modo="aplicar" if self.aplicar else "seco",
                    agora=agora)
                if self.cfg.get("pasta_status"):
                    try:
                        chave = seguranca.segredo_config(
                            self.cfg, "chave_loja")
                        if chave:
                            ns.assinar_status(status, chave)
                        ns.salvar_status(
                            Path(self.cfg["pasta_status"]), status)
                    except Exception:
                        pass
                fontes = {
                    "dre": True,
                    "portal": any("portal.ifood" in p.url
                                  for p in paginas()),
                    "pdv": cdp_no_ar(9223),
                    "gestor": cdp_no_ar(9224),
                }
                self.emit("status", status=status, novos=novos,
                          fontes=fontes, estado=estado)
                time_mod.sleep(tl.POLL_SEG)


def enviar_codigo_email(cfg: dict, destinatario: str,
                        codigo: str) -> bool:
    """Envia o código de redefinição pelo e-mail remetente
    configurado em config.json ("smtp": {"usuario", "senha_app",
    "host", "porta"} — Gmail com senha de app, por exemplo).
    Sem essa configuração, retorna False e a tela avisa pra
    falar com o gestor."""
    smtp = (cfg or {}).get("smtp") or {}
    senha_app = seguranca.segredo_config(cfg, "smtp", "senha_app")
    if not smtp.get("usuario") or not senha_app:
        return False
    import smtplib
    from email.message import EmailMessage
    msg = EmailMessage()
    msg["Subject"] = "Tempo das Lojas — código pra redefinir a senha"
    msg["From"] = smtp["usuario"]
    msg["To"] = destinatario
    msg.set_content(
        f"Seu código pra redefinir a senha do programa Tempo das "
        f"Lojas é: {codigo}\n\nEle vale 30 minutos e só pode ser "
        f"usado uma vez.\nSe você não pediu isso, ignore este "
        f"e-mail.")
    try:
        with smtplib.SMTP_SSL(smtp.get("host", "smtp.gmail.com"),
                              int(smtp.get("porta", 465)),
                              timeout=20) as servidor:
            servidor.login(smtp["usuario"], senha_app)
            servidor.send_message(msg)
        return True
    except Exception:
        return False


def lancar_exe(caminho: str, args: list[str]) -> str:
    """Lança um executável e retorna "ok" ou "elevacao".

    Alguns programas (o PDV, por exemplo) exigem administrador
    no manifesto: o Popen comum falha com WinError 740. Nesse
    caso, o ShellExecute mostra o aviso do Windows (UAC) pra
    pessoa aceitar no PC e o programa abre elevado.
    """
    try:
        subprocess.Popen([caminho, *args])
        return "ok"
    except OSError as erro:
        if getattr(erro, "winerror", None) != 740:
            raise
        import ctypes
        params = " ".join(f'"{a}"' if " " in a else a
                          for a in args) or None
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "open", caminho, params, None, 1)
        if ret <= 32:
            raise OSError(
                f"o Windows recusou a abertura (código {ret})")
        return "elevacao"


def aplicar_tema(janela: tk.Misc) -> None:
    """Tema visual moderno (ttk 'clam', botões chapados)."""
    estilo = ttk.Style(janela)
    try:
        estilo.theme_use("clam")
    except tk.TclError:
        pass
    estilo.configure("TButton", font=("Segoe UI", 10), padding=6,
                     relief="flat", borderwidth=0,
                     background="#e4e9f2", foreground="#1f3864")
    estilo.map("TButton", background=[("active", "#cfdaf0")])
    estilo.configure("Accent.TButton", font=("Segoe UI", 11, "bold"),
                     padding=8, relief="flat", borderwidth=0,
                     background="#1e7d32", foreground="white")
    estilo.map("Accent.TButton", background=[("active", "#166a29")])
    estilo.configure("Side.TButton", font=("Segoe UI", 10),
                     padding=(12, 7), relief="flat", borderwidth=0,
                     background="#1f3864", foreground="white",
                     anchor="w")
    estilo.map("Side.TButton", background=[("active", "#2a4d8f")])
    estilo.configure("Whats.TButton", font=("Segoe UI", 10, "bold"),
                     padding=(12, 7), relief="flat", borderwidth=0,
                     background="#25d366", foreground="white",
                     anchor="w")
    estilo.map("Whats.TButton", background=[("active", "#1eb856")])
    estilo.configure("Side.TCheckbutton", background="#1f3864",
                     foreground="white", font=("Segoe UI", 10))
    estilo.map("Side.TCheckbutton", background=[("active", "#1f3864")],
               foreground=[("active", "white")])
    estilo.configure("TEntry", padding=6, font=("Segoe UI", 10))
    estilo.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
    estilo.configure("Treeview", font=("Segoe UI", 10), rowheight=24)
    estilo.configure("Primary.TButton", font=("Segoe UI", 11, "bold"),
                     padding=(18, 8), relief="flat", borderwidth=0,
                     background="#1f3864", foreground="white")
    estilo.map("Primary.TButton", background=[("active", "#2a4d8f")])
    estilo.configure("TNotebook", background="#eef1f6",
                     borderwidth=0)
    estilo.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"),
                     padding=(16, 7), background="#d7deeb",
                     foreground="#1f3864", borderwidth=0)
    estilo.map("TNotebook.Tab",
               background=[("selected", "white")],
               foreground=[("selected", "#1f3864")])
    estilo.configure("TRadiobutton", background="white",
                     font=("Segoe UI", 10))
    estilo.map("TRadiobutton", background=[("active", "white")])
    estilo.configure("TCombobox", padding=5)


# ------------------------- interface -------------------------

class Login(tk.Toplevel):
    """Entrada do programa: cada usuário entra com o próprio
    login ou cria o seu na hora (auto-cadastro).

    - Quem é da loja: cria o login escolhendo a própria loja e
      só enxerga a tela daquela loja.
    - Gestor (Master): a opção só aparece enquanto ainda não
      existe um master nesta instalação.
    Senhas ficam só como hash (usuarios.py); ninguém vê a senha
    de ninguém, nem o gestor.
    """

    def __init__(self, pai):
        super().__init__(pai)
        self.title("Tempo das Lojas — Entrar")
        self.configure(bg=FUNDO)
        self.resizable(False, False)
        self.resultado: dict | None = None
        self.usuarios = us.carregar(ARQ_USUARIOS)
        topo = tk.Frame(self, bg=AZUL)
        topo.pack(fill="x")
        tk.Label(topo, text="🥟  HORA DO PASTEL", bg=AZUL,
                 fg="white", font=("Segoe UI", 15, "bold")).pack(
                     pady=(14, 0))
        tk.Label(topo, text="Tempo das Lojas", bg=AZUL, fg=OURO,
                 font=("Segoe UI", 11, "bold")).pack()
        tk.Label(topo, text="gestão do tempo de entrega · iFood",
                 bg=AZUL, fg="#cdd8ee", font=("Segoe UI", 8)).pack(
                     pady=(0, 12))
        tk.Frame(self, bg=OURO, height=4).pack(fill="x")
        cartao = tk.Frame(self, bg="white", bd=0,
                          highlightthickness=1,
                          highlightbackground="#dde3ee")
        cartao.pack(padx=16, pady=14)
        abas = ttk.Notebook(cartao)
        abas.pack(padx=10, pady=10)
        self._aba_entrar(abas)
        self._aba_criar(abas)
        tk.Label(self, text="Desenvolvido por GhmC", bg=FUNDO,
                 fg="#a8823a", font=("Segoe UI", 8, "bold")).pack(
                     pady=(0, 10))
        self.protocol("WM_DELETE_WINDOW", self._fechar)
        self.grab_set()

    # ----- aba entrar -----
    def _aba_entrar(self, abas):
        aba = tk.Frame(abas, bg="white")
        abas.add(aba, text="  Entrar  ")
        self.e_user = self._campo(aba, "Usuário")
        self.e_senha = self._campo(aba, "Senha", senha=True)
        ttk.Button(aba, text="Entrar", style="Primary.TButton",
                   command=self._entrar).pack(pady=(14, 6))
        ttk.Button(aba, text="Esqueci minha senha",
                   command=self._redefinir).pack()
        self.lbl_entrar = tk.Label(aba, text="", bg="white",
                                   fg="#c00000",
                                   font=("Segoe UI", 9),
                                   wraplength=280)
        self.lbl_entrar.pack(pady=(6, 8))

    # ----- aba criar login -----
    def _aba_criar(self, abas):
        aba = tk.Frame(abas, bg="white")
        abas.add(aba, text="  Criar meu login  ")
        self.c_user = self._campo(aba, "Escolha um usuário")
        self.c_email = self._campo(aba, "Seu e-mail (pra redefinir "
                                        "a senha)")
        self.c_senha = self._campo(aba, "Escolha uma senha", senha=True)
        self.c_conf = self._campo(aba, "Repita a senha", senha=True)
        self.var_papel = tk.StringVar(value="loja")
        ttk.Radiobutton(aba, text="Sou da loja:",
                        variable=self.var_papel,
                        value="loja").pack(anchor="w", padx=14,
                                           pady=(8, 2))
        self.c_loja = ttk.Combobox(
            aba, values=[ns.NOMES[l] for l in ns.LOJAS],
            state="readonly", width=30)
        self.c_loja.current(0)
        self.c_loja.pack(padx=14, anchor="w")
        if not us.tem_master(self.usuarios):
            ttk.Radiobutton(aba, text="Sou o gestor (Master)",
                            variable=self.var_papel, value="master"
                            ).pack(anchor="w", padx=14, pady=(4, 0))
        ttk.Button(aba, text="Criar meu login",
                   style="Primary.TButton",
                   command=self._criar).pack(pady=(14, 6))
        self.lbl_criar = tk.Label(aba, text="", bg="white",
                                  fg="#c00000", font=("Segoe UI", 9),
                                  wraplength=280)
        self.lbl_criar.pack(pady=(0, 8))

    @staticmethod
    def _campo(pai, rotulo, senha=False):
        tk.Label(pai, text=rotulo, bg="white", fg="#5a6a86",
                 font=("Segoe UI", 9, "bold")).pack(
                     anchor="w", padx=14, pady=(8, 2))
        e = ttk.Entry(pai, show="*" if senha else "", width=34)
        e.pack(padx=14, fill="x")
        return e

    def _entrar(self):
        nome = self.e_user.get().strip().lower()
        reg = us.verificar(self.usuarios, nome, self.e_senha.get())
        us.salvar(ARQ_USUARIOS, self.usuarios)  # persiste bloqueio
        if not reg:
            if us.estado_login(self.usuarios, nome) == "bloqueado":
                self.lbl_entrar.configure(
                    text="Conta bloqueada por tentativas erradas. "
                         "Espere 10 minutos ou redefina a senha.")
                seguranca.registrar_evento(str(PASTA), "LOGIN_BLOQUEADO",
                                           nome)
            else:
                self.lbl_entrar.configure(
                    text="Usuário ou senha errados.")
                seguranca.registrar_evento(str(PASTA), "LOGIN_FALHA",
                                           nome)
            return
        seguranca.registrar_evento(str(PASTA), "LOGIN_OK", nome)
        self.resultado = {"nome": nome, **reg}
        self.destroy()

    def _criar(self):
        if self.c_senha.get() != self.c_conf.get():
            self.lbl_criar.configure(text="As senhas não conferem.")
            return
        papel = self.var_papel.get()
        loja = None
        if papel == "loja":
            loja = ns.LOJAS[self.c_loja.current()]
        try:
            reg = us.criar_usuario(self.usuarios, self.c_user.get(),
                                   self.c_senha.get(), papel, loja,
                                   email=self.c_email.get())
        except ValueError as erro:
            self.lbl_criar.configure(text=str(erro))
            return
        us.salvar(ARQ_USUARIOS, self.usuarios)
        seguranca.registrar_evento(
            str(PASTA), "CADASTRO",
            f"{self.c_user.get().strip().lower()} ({papel})")
        self.resultado = {"nome": self.c_user.get().strip().lower(),
                          **reg}
        self.destroy()

    def _redefinir(self):
        """Esqueci minha senha: pede o e-mail, envia o código e
        troca a senha. A resposta é a mesma tenha ou não conta
        naquele e-mail."""
        janela = tk.Toplevel(self)
        janela.title("Redefinir senha")
        janela.configure(bg=FUNDO)
        tk.Label(janela, text="E-mail do seu login", bg=FUNDO).pack(
            anchor="w", padx=12, pady=(10, 0))
        e_email = tk.Entry(janela, width=32)
        e_email.pack(padx=12)
        lbl = tk.Label(janela, text="", bg=FUNDO, fg=AZUL, wraplength=280)
        lbl.pack(padx=12, pady=6)
        estado = {}

        def enviar():
            pedido = us.solicitar_redefinicao(self.usuarios,
                                              e_email.get())
            if pedido:
                us.salvar(ARQ_USUARIOS, self.usuarios)
                estado["nome"], codigo = pedido
                if enviar_codigo_email(self.master_cfg(), e_email.get(),
                                       codigo):
                    lbl.configure(text="Código enviado pro seu "
                                       "e-mail. Vale 30 min.")
                else:
                    lbl.configure(text="O envio de e-mail não está "
                                       "configurado neste PC. Fale "
                                       "com o gestor pelo WhatsApp.")
            else:
                lbl.configure(text="Se este e-mail tiver um login, "
                                   "o código foi enviado.")

        tk.Button(janela, text="Enviar código", bg=AZUL, fg="white",
                  command=enviar).pack(pady=4)
        tk.Label(janela, text="Código recebido", bg=FUNDO).pack(
            anchor="w", padx=12)
        e_cod = tk.Entry(janela, width=32)
        e_cod.pack(padx=12)
        tk.Label(janela, text="Nova senha", bg=FUNDO).pack(
            anchor="w", padx=12)
        e_nova = tk.Entry(janela, width=32, show="*")
        e_nova.pack(padx=12)

        def trocar():
            nome = estado.get("nome")
            if not nome:
                lbl.configure(text="Peça o código primeiro.")
                return
            if us.redefinir_senha(self.usuarios, nome, e_cod.get(),
                                  e_nova.get()):
                us.salvar(ARQ_USUARIOS, self.usuarios)
                seguranca.registrar_evento(str(PASTA),
                                           "SENHA_REDEFINIDA", nome)
                messagebox.showinfo("Senha redefinida",
                                    "Senha nova salva. Entre com "
                                    "ela na tela de login.")
                janela.destroy()
            else:
                lbl.configure(text="Código errado, vencido ou "
                                   "senha curta demais.")

        tk.Button(janela, text="Trocar a senha", bg=AZUL, fg="white",
                  command=trocar).pack(pady=10)

    def master_cfg(self):
        try:
            return ler_config()
        except Exception:
            return {}

    def _fechar(self):
        self.resultado = None
        self.destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        aplicar_tema(self)
        self.cfg = ler_config()
        # Segurança: segredos do config (chave da loja, senha de
        # app do e-mail, chaves da Visão Master) são cifrados com
        # DPAPI do Windows na primeira abertura e regravados.
        try:
            if seguranca.proteger_config(self.cfg):
                BASE.write_text(json.dumps(self.cfg,
                                           ensure_ascii=False,
                                           indent=2),
                                encoding="utf-8")
        except Exception:
            pass
        # Login obrigatório: cada usuário com o seu.
        self.withdraw()
        login = Login(self)
        self.wait_window(login)
        if not login.resultado:
            self.destroy()
            raise SystemExit(0)
        self.usuario = login.resultado
        if self.usuario["papel"] == "loja" and self.usuario.get("loja"):
            self.cfg["loja"] = self.usuario["loja"]
        self.deiconify()
        self.title("Hora do Pastel — Tempo das Lojas")
        self.configure(bg=FUNDO)
        self.geometry("920x760")
        self.eventos: queue.Queue = queue.Queue()
        self.agente: Agente | None = None
        self._montar()
        self.after(300, self._drenar)
        # Bloqueio por inatividade: 15 min sem mexer → encerra a
        # sessão e volta pra tela de login (PC da loja é coletivo).
        self._ultima_atividade = time_mod.monotonic()
        self.bloqueou_por_inatividade = False
        self.bind_all("<Any-KeyPress>", self._atividade)
        self.bind_all("<ButtonPress>", self._atividade)
        self.after(30_000, self._vigiar_inatividade)

    def _atividade(self, _evento=None):
        self._ultima_atividade = time_mod.monotonic()

    def _vigiar_inatividade(self):
        if time_mod.monotonic() - self._ultima_atividade > 900:
            seguranca.registrar_evento(str(PASTA),
                                       "BLOQUEIO_INATIVIDADE",
                                       self.usuario["nome"])
            self.bloqueou_por_inatividade = True
            try:
                if self.agente:
                    self.agente.parar()
            except Exception:
                pass
            self.destroy()
            return
        self.after(30_000, self._vigiar_inatividade)

    def _montar(self):
        loja = self.cfg["loja"]
        # rodapé (embaixo de tudo): status à esquerda, crédito
        # do desenvolvedor à direita
        barra = tk.Frame(self, bg=AZUL)
        barra.pack(fill="x", side="bottom")
        self.var_barra = tk.StringVar(
            value=f"Tempo das Lojas v{VERSAO} · "
                  f"{'APLICAR' if self.cfg.get('modo') == 'aplicar' else 'SECO'}"
                  " · aguardando primeira leitura")
        tk.Label(barra, textvariable=self.var_barra, bg=AZUL,
                 fg="#cdd8ee", font=("Segoe UI", 8)).pack(
                     side="left", padx=10, pady=3)
        tk.Label(barra, text="Desenvolvido por GhmC", bg=AZUL,
                 fg=OURO, font=("Segoe UI", 8, "bold")).pack(
                     side="right", padx=10, pady=3)
        # barra lateral: navegação e comandos
        lateral = tk.Frame(self, bg=AZUL, width=216)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        tk.Label(lateral, text="HORA DO PASTEL", bg=AZUL,
                 fg="white", font=("Segoe UI", 13, "bold")).pack(
                     anchor="w", padx=16, pady=(16, 0))
        tk.Label(lateral, text=ns.NOMES[loja], bg=AZUL, fg=OURO,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w",
                                                     padx=16)
        tk.Label(lateral,
                 text=f"{self.usuario['nome']} · "
                      f"{self.usuario['papel']}",
                 bg=AZUL, fg="#cdd8ee",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=16,
                                             pady=(2, 0))
        tk.Frame(lateral, bg=OURO, height=2).pack(fill="x", padx=16,
                                                  pady=12)
        self.btn_iniciar = ttk.Button(
            lateral, text="▶  Iniciar", style="Accent.TButton",
            command=self._iniciar)
        self.btn_iniciar.pack(fill="x", padx=12, pady=3)
        self.btn_pausar = ttk.Button(
            lateral, text="❚❚  Pausar", style="Side.TButton",
            command=self._pausar, state="disabled")
        self.btn_pausar.pack(fill="x", padx=12, pady=3)
        self.var_aplicar = tk.BooleanVar(
            value=self.cfg.get("modo") == "aplicar")
        ttk.Checkbutton(lateral, text="Aplicar de verdade",
                        variable=self.var_aplicar,
                        style="Side.TCheckbutton",
                        command=self._trocar_modo).pack(
                            anchor="w", padx=12, pady=(4, 0))
        tk.Label(lateral, text="PROGRAMAS", bg=AZUL, fg="#8fa5cc",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w",
                                                    padx=16,
                                                    pady=(16, 4))
        for texto, comando in [
                ("🌐  Abrir Chrome", self._abrir_chrome),
                ("🖥  Abrir PDV", self._abrir_pdv),
                ("📦  Abrir Gestor iFood", self._abrir_gestor)]:
            ttk.Button(lateral, text=texto, style="Side.TButton",
                       command=comando).pack(fill="x", padx=12,
                                             pady=3)
        ttk.Button(lateral, text="💬  WhatsApp (no PDV)",
                   style="Whats.TButton",
                   command=self._whatsapp_pdv).pack(fill="x",
                                                    padx=12, pady=3)
        tk.Label(lateral, text="GERAL", bg=AZUL, fg="#8fa5cc",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w",
                                                    padx=16,
                                                    pady=(16, 4))
        if self.usuario["papel"] == "master":
            ttk.Button(
                lateral, text="👑  Visão Master",
                style="Side.TButton",
                command=lambda: Master(
                    self, Path(self.cfg.get("pasta_status") or "."),
                    {k: seguranca.desproteger_valor(v)
                     for k, v in (self.cfg.get("chaves_lojas")
                                  or {}).items()})
                ).pack(fill="x", padx=12, pady=3)
        ttk.Button(lateral, text="❓  Ajuda / FAQ",
                   style="Side.TButton",
                   command=self._ajuda).pack(fill="x", padx=12,
                                             pady=3)
        ttk.Button(lateral, text="🔔  Testar alerta",
                   style="Side.TButton",
                   command=lambda: tl.disparar_alerta(
                       "iFood deslogado — Hora do Pastel (TESTE)",
                       "Teste do aviso de sessão caída.")
                   ).pack(fill="x", padx=12, pady=3)
        tk.Label(lateral, text=f"versão {VERSAO}", bg=AZUL,
                 fg="#8fa5cc", font=("Segoe UI", 8)).pack(
                     side="bottom", anchor="w", padx=16, pady=10)
        tk.Frame(self, bg=OURO, width=3).pack(side="left", fill="y")
        # conteúdo
        corpo = tk.Frame(self, bg=FUNDO)
        corpo.pack(side="left", fill="both", expand=True, padx=14,
                   pady=12)
        heroi = tk.Frame(corpo, bg="white", bd=0,
                         highlightthickness=1,
                         highlightbackground="#dde3ee")
        heroi.pack(fill="x")
        esq = tk.Frame(heroi, bg="white")
        esq.pack(side="left", padx=18, pady=10)
        tk.Label(esq, text="TEMPO EXIBIDO NO IFOOD", bg="white",
                 fg="#888", font=("Segoe UI", 9, "bold")).pack(
                     anchor="w")
        self.var_tempo = tk.StringVar(value="— min")
        tk.Label(esq, textvariable=self.var_tempo, bg="white",
                 fg=AZUL, font=("Segoe UI", 48, "bold")).pack(
                     anchor="w")
        dir_ = tk.Frame(heroi, bg="white")
        dir_.pack(side="left", padx=6, pady=10, fill="y")
        self.chip_estado = tk.Label(
            dir_, text="AGUARDANDO", bg=CINZA, fg="white",
            font=("Segoe UI", 11, "bold"))
        self.chip_estado.pack(anchor="w", ipadx=12, ipady=3)
        self.var_motivo = tk.StringVar(
            value="aguardando o programa iniciar")
        tk.Label(dir_, textvariable=self.var_motivo, bg="white",
                 fg=AZUL, font=("Segoe UI", 10, "italic"),
                 wraplength=320, justify="left").pack(anchor="w",
                                                      pady=(8, 0))
        grade = tk.Frame(corpo, bg=FUNDO)
        grade.pack(fill="x", pady=(10, 0))
        self.vars = {}
        self.lbl_vars = {}
        for i, (chave, rotulo) in enumerate([
                ("pedidos", "Pedidos hoje"),
                ("novos", "Novos em 5 min"),
                ("extra", "Extra de rajada"),
                ("sessao", "Sessão iFood"),
                ("transito", "Em trânsito (PDV)"),
                ("finalizados", "Finalizados (PDV)"),
                ("volta", "Volta típica (aprendido)"),
                ("fontes", "Fontes ligadas")]):
            caixa = tk.Frame(grade, bg="white", bd=0,
                             highlightthickness=1,
                             highlightbackground="#dde3ee")
            caixa.grid(row=i // 4, column=i % 4, padx=4, pady=4,
                       sticky="nsew")
            grade.columnconfigure(i % 4, weight=1)
            tk.Label(caixa, text=rotulo, bg="white", fg="#666",
                     font=("Segoe UI", 8)).pack(padx=10, pady=(5, 0))
            var = tk.StringVar(value="—")
            self.vars[chave] = var
            rotulo_valor = tk.Label(caixa, textvariable=var,
                                    bg="white",
                                    font=("Segoe UI", 13, "bold"))
            rotulo_valor.pack(padx=10, pady=(0, 5))
            self.lbl_vars[chave] = rotulo_valor
        tk.Label(corpo, text="REGISTRO", bg=FUNDO, fg="#666",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w",
                                                    pady=(10, 4))
        self.log_txt = tk.Text(corpo, height=9, font=("Consolas", 9),
                               bg="#101828", fg="#d0d7e4",
                               insertbackground="white", bd=0)
        self.log_txt.pack(fill="both", expand=True)

    def _ajuda(self):
        janela = tk.Toplevel(self)
        janela.title("Ajuda — Tempo das Lojas")
        janela.geometry("520x480")
        texto = tk.Text(janela, wrap="word", font=("Segoe UI", 10))
        texto.insert("1.0", FAQ_TEXTO)
        texto.configure(state="disabled")
        texto.pack(fill="both", expand=True, padx=10, pady=10)

    # ----- ações -----
    def _iniciar(self):
        if self.agente and self.agente.is_alive():
            self.agente.pausado.clear()
        else:
            self.agente = Agente(self.cfg, self.eventos)
            self.agente.aplicar = self.var_aplicar.get()
            self.agente.start()
        self.btn_iniciar.configure(state="disabled")
        self.btn_pausar.configure(state="normal")
        self._log("Rodando.")

    def _pausar(self):
        if self.agente:
            self.agente.pausado.set()
        self.btn_iniciar.configure(state="normal")
        self.btn_pausar.configure(state="disabled")
        self._log("Pausado.")

    def _trocar_modo(self):
        if self.var_aplicar.get() and not messagebox.askyesno(
                "Aplicar de verdade",
                "O programa vai ALTERAR o tempo no Portal iFood "
                "sozinho. Confirmar?"):
            self.var_aplicar.set(False)
            return
        if self.agente:
            self.agente.aplicar = self.var_aplicar.get()
        self._log("Modo: " + ("APLICAR" if self.var_aplicar.get()
                              else "SECO (só registra)"))

    def _abrir_chrome(self):
        if cdp_no_ar(9222):
            self._log("Chrome do programa já está aberto.")
            return
        chrome = achar_chrome()
        if not chrome:
            messagebox.showwarning(
                "Chrome", "Google Chrome não encontrado neste PC.")
            self._log("ERRO: Chrome não encontrado neste PC.")
            return
        perfil = Path.home() / "chrome-tempo-lojas"
        try:
            lancar_exe(str(chrome), [
                "--remote-debugging-port=9222",
                f"--user-data-dir={perfil}",
                "https://dre.kpishoradopastel.com/ao-vivo",
                "https://portal.ifood.com.br/"])
            self._log("Chrome do programa abrindo (DRE + Portal). "
                      "Entre nos dois e clique em Iniciar.")
        except Exception as erro:
            self._log(f"ERRO ao abrir o Chrome: {erro}")

    def _abrir_pdv(self):
        if cdp_no_ar(9223):
            self._log("PDV já está aberto com leitura.")
            return
        exe = achar_pdv()
        if not exe:
            messagebox.showwarning("PDV", "Executável do PDV não "
                                          "encontrado neste PC.")
            self._log("ERRO: PDV não encontrado neste PC.")
            return
        try:
            resultado = lancar_exe(
                str(exe), ["--remote-debugging-port=9223",
                           "--force-renderer-accessibility"])
            if resultado == "elevacao":
                self._log("O PDV exige administrador: aceite o "
                          "aviso do Windows (UAC) que apareceu "
                          "na tela pra ele abrir.")
            else:
                self._log("PDV abrindo com leitura. Se ele JÁ "
                          "estava aberto sem leitura, feche o "
                          "PDV e abra por este botão, senão a "
                          "leitura não liga.")
        except Exception as erro:
            self._log(f"ERRO ao abrir o PDV: {erro}")

    def _abrir_gestor(self):
        if cdp_no_ar(9224):
            self._log("Gestor de Pedidos já está aberto com leitura.")
            return
        exe = achar_gestor()
        if not exe:
            messagebox.showwarning(
                "Gestor", "Gestor de Pedidos do iFood não "
                          "encontrado neste PC.")
            self._log("ERRO: Gestor de Pedidos não encontrado.")
            return
        try:
            resultado = lancar_exe(
                str(exe), ["--remote-debugging-port=9224"])
            if resultado == "elevacao":
                self._log("O Gestor exige administrador: aceite "
                          "o aviso do Windows (UAC) que apareceu "
                          "na tela pra ele abrir.")
            else:
                self._log("Gestor de Pedidos abrindo com leitura. "
                          "Se ele JÁ estava aberto sem leitura, "
                          "feche e abra por este botão.")
        except Exception as erro:
            self._log(f"ERRO ao abrir o Gestor: {erro}")

    def _whatsapp_pdv(self):
        """O WhatsApp da loja é o integrado ao PDV Mistercheff:
        este botão traz o PDV pra frente (nada de WhatsApp Web).
        Se o PDV estiver fechado, abre ele com leitura."""
        if focar_pdv():
            self._log("PDV trazido pra frente — o WhatsApp da "
                      "loja fica dentro dele.")
        else:
            self._log("PDV não estava aberto; abrindo o PDV — o "
                      "WhatsApp da loja fica dentro dele.")
            self._abrir_pdv()

    # ----- eventos do agente -----
    def _log(self, texto: str):
        self.log_txt.insert("end", f"{datetime.now():%H:%M:%S} "
                                   f"{texto}\n")
        self.log_txt.see("end")

    def _drenar(self):
        try:
            while True:
                ev = self.eventos.get_nowait()
                if ev["tipo"] == "status":
                    st = ev["status"]
                    self.var_tempo.set(f"{st['tempo_exibido_min']} min")
                    self.vars["pedidos"].set(st["pedidos_hoje"])
                    self.vars["novos"].set(ev["novos"])
                    self.vars["extra"].set(f"+{st['extra_rajada_min']}")
                    self.vars["sessao"].set(st["sessao_ifood"])
                    self.vars["transito"].set(
                        st["em_transito"] if st["em_transito"]
                        is not None else "—")
                    self.vars["finalizados"].set(
                        st["finalizados"] if st["finalizados"]
                        is not None else "—")
                    self.vars["volta"].set(
                        f"{st['tempo_motoboy_min']} min"
                        if st.get("tempo_motoboy_min") else "aprendendo")
                    self.lbl_vars["sessao"].configure(
                        fg="#c00000" if st["sessao_ifood"]
                        == "deslogado" else "#1e7d32")
                    fontes = ev.get("fontes") or {}
                    if fontes:
                        marca = {True: "✓", False: "—"}
                        self.vars["fontes"].set(
                            f"DRE {marca[bool(fontes.get('dre'))]} · "
                            f"Portal "
                            f"{marca[bool(fontes.get('portal'))]} · "
                            f"PDV {marca[bool(fontes.get('pdv'))]} · "
                            f"Gestor "
                            f"{marca[bool(fontes.get('gestor'))]}")
                    else:
                        self.vars["fontes"].set("DRE · PDV · Gestor")
                    extra = st["extra_rajada_min"]
                    self.var_motivo.set(
                        f"rajada +{extra} ativa — segura até as "
                        "entregas finalizarem" if extra > 0 else
                        "tempo na base da loja")
                    self.lbl_vars["extra"].configure(
                        fg=LARANJA if extra > 0 else "black")
                    estado = ev.get("estado") or (
                        "rajada" if extra > 0 else "base")
                    chips = {
                        "abertura": ("ABERTURA", AZUL),
                        "base": ("BASE", VERDE),
                        "rajada": (f"RAJADA +{extra}", LARANJA),
                        "preajuste": ("PRÉ-AJUSTE", CINZA),
                    }
                    texto_chip, cor_chip = chips.get(
                        estado, ("BASE", VERDE))
                    self.chip_estado.configure(text=texto_chip,
                                               bg=cor_chip)
                    self.var_barra.set(
                        f"Tempo das Lojas v{VERSAO} · atualizado às "
                        f"{datetime.now():%H:%M:%S} · "
                        f"{'APLICAR' if st.get('modo') == 'aplicar' else 'SECO'}")
                elif ev["tipo"] in ("log", "erro"):
                    self._log(ev["texto"])
        except queue.Empty:
            pass
        self.after(300, self._drenar)


class Master(tk.Toplevel):
    """Visão do Gustavo: todas as lojas + chamados por atraso."""

    def __init__(self, pai, pasta: Path, chaves: dict | None = None):
        super().__init__(pai)
        self.pasta = pasta
        self.chaves = chaves
        self.title("Master — Hora do Pastel (todas as lojas)")
        self.geometry("760x520")
        self.configure(bg=FUNDO)
        colunas = ("loja", "tempo", "pedidos", "transito",
                   "finalizados", "sessao", "atualizado")
        self.tabela = ttk.Treeview(self, columns=colunas,
                                   show="headings", height=7)
        for col, rotulo in zip(colunas, (
                "Loja", "Tempo iFood", "Pedidos hoje", "Em trânsito",
                "Finalizados", "Sessão", "Atualizado")):
            self.tabela.heading(col, text=rotulo)
            self.tabela.column(col, width=105)
        self.tabela.pack(fill="x", padx=10, pady=8)
        self.tabela.bind("<<TreeviewSelect>>", self._selecionou)
        tk.Label(self, text="Chamados por atraso da loja "
                            "selecionada:", bg=FUNDO,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w",
                                                     padx=10)
        self.chamados_txt = tk.Text(self, height=12,
                                    font=("Consolas", 9))
        self.chamados_txt.pack(fill="both", expand=True, padx=10,
                               pady=6)
        tk.Button(self, text="Atualizar agora",
                  command=self._atualizar).pack(pady=4)
        self._atualizar()
        self.after(60000, self._auto)

    def _auto(self):
        self._atualizar()
        self.after(60000, self._auto)

    def _atualizar(self):
        for item in self.tabela.get_children():
            self.tabela.delete(item)
        self.status = ns.carregar_status(self.pasta, self.chaves)
        for st in self.status:
            sessao = st.get("sessao_ifood", "—")
            if st.get("assinatura_ok") is False:
                sessao = "⚠ ASSINATURA INVÁLIDA"
            elif not ns.status_fresco(st):
                sessao = "⚠ DESATUALIZADO"
            self.tabela.insert("", "end", iid=st["loja"], values=(
                st["nome"],
                f"{st.get('tempo_exibido_min', '—')} min",
                st.get("pedidos_hoje", "—"),
                st.get("em_transito", "—") or "—",
                st.get("finalizados", "—") or "—",
                sessao,
                (st.get("atualizado_em") or "—").replace("T", " ")))

    def _selecionou(self, _evento):
        sel = self.tabela.selection()
        if not sel:
            return
        loja = sel[0]
        chamados = ns.carregar_chamados(self.pasta).get(loja, [])
        self.chamados_txt.delete("1.0", "end")
        if not chamados:
            self.chamados_txt.insert(
                "end", "Nenhum chamado por atraso registrado para "
                       "esta loja no arquivo atual.\n"
                       "(O Portal iFood consolida os chamados com "
                       "atraso de dias; arquivo alimentado na "
                       "coleta diária.)")
            return
        for c in chamados:
            self.chamados_txt.insert(
                "end", f"{c.get('data', '')} {c.get('hora', '')} — "
                       f"pedido {c.get('pedido', '')} — "
                       f"{c.get('motivo', 'atraso')}\n")


if __name__ == "__main__":
    while True:
        app = App()
        app.mainloop()
        if not app.bloqueou_por_inatividade:
            break
