#!/usr/bin/env python3
"""Interface web local do Tempo das Lojas (v2, protótipo).

Serve a página do programa em 127.0.0.1 (só no próprio PC da
loja) e conversa com o mesmo motor do programa Tkinter:

- login com o MESMO usuarios.py (hash PBKDF2, bloqueio) e
  sessão por cookie HttpOnly;
- /api/estado devolve o estado atual da loja (o mesmo
  dicionário que o agente monta e grava em status-<loja>.json);
- /api/comando recebe os comandos dos botões (iniciar,
  pausar, aplicar, abrir Chrome/PDV/Gestor, WhatsApp);
- /api/master (só papel master) lê os status-*.json da pasta
  de status, como a Visão Master do Tkinter.

Sem o agente ligado, roda em MODO DEMONSTRAÇÃO com dados
simulados e o campo "demo": true no estado — nada aqui finge
ser dado real. A integração com o agente real é ligar o
provedor de estado e os comandos às mesmas funções que os
botões do Tkinter chamam (app_tempo.py).

Uso:  python interface_web.py [--porta 8765] [--sem-navegador]
"""
from __future__ import annotations

import json
import secrets
import sys
import threading
import webbrowser
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    # Executável (PyInstaller): config/usuários moram junto do
    # .exe; a página vem empacotada na raiz da extração.
    PASTA_PROGRAMA = Path(sys.executable).resolve().parent
    _MEIPASS = Path(getattr(sys, "_MEIPASS", BASE))
else:
    PASTA_PROGRAMA = BASE.parent
    _MEIPASS = BASE
sys.path.insert(0, str(PASTA_PROGRAMA))

import atualizador as atz  # noqa: E402
import nucleo_status as ns  # noqa: E402
import respondedor as resp  # noqa: E402
import usuarios as us  # noqa: E402

if getattr(sys, "frozen", False):
    # A página da pasta (web/pagina.html junto do .exe) manda:
    # é ela que a atualização automática troca. A empacotada
    # é só a reserva, pra um .exe solto sem a pasta ao lado.
    _pagina_disco = PASTA_PROGRAMA / "web" / "pagina.html"
    PAGINA = (_pagina_disco if _pagina_disco.exists()
              else _MEIPASS / "pagina.html")
else:
    PAGINA = BASE / "pagina.html"
ARQ_USUARIOS = PASTA_PROGRAMA / "usuarios.json"
ARQ_CONFIG = PASTA_PROGRAMA / "config.json"
PORTA_PADRAO = 8765

def _reiniciar() -> None:
    """Relança o executável e encerra este processo (usado
    depois de uma atualização aplicada)."""
    import os
    import subprocess
    try:
        subprocess.Popen([sys.executable] + sys.argv[1:])
    except Exception:
        return
    os._exit(0)


COMANDOS = ("iniciar", "pausar", "aplicar", "chrome", "pdv",
            "gestor", "whatsapp", "respondedor")
MODOS_RESPONDEDOR = ("desligado", "seco", "ativo")


def ler_config() -> dict:
    try:
        return json.loads(ARQ_CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {"loja": "nh", "modo": "seco"}


def estado_demo(cfg: dict) -> dict:
    """Estado simulado, claramente marcado como demonstração."""
    agora = datetime.now()
    return {
        "demo": True,
        "loja": cfg.get("loja", "nh"),
        "nome_loja": ns.NOMES.get(cfg.get("loja", "nh"), "—"),
        "tempo_exibido": 20,
        "estado": "BASE",
        "motivo": "tempo na base da loja · operação normal "
                  "(demonstração)",
        "pedidos": 81,
        "novos": 2,
        "extra": 0,
        "sessao": "logado",
        "transito": None,
        "finalizados": None,
        "volta": "—",
        "fontes": {"DRE": True, "Portal": True, "PDV": False,
                   "Gestor": False},
        "modo": cfg.get("modo", "seco"),
        "rodando": False,
        "atualizado": agora.strftime("%H:%M:%S"),
        "respondedor": cfg.get("respondedor_chamados",
                               "desligado"),
    }


def provedor_status_arquivo(cfg: dict):
    """Provedor de estado SOMENTE LEITURA: lê o status-<loja>.json
    que o agente (v1.1) grava na pasta de status e traduz pros
    campos da página. Sem arquivo de status ainda, cai na
    demonstração marcada. Os comandos da página NÃO chegam ao
    agente por este caminho — quem executa continua sendo o
    agente; a tela web só mostra o que ele grava."""
    loja = cfg.get("loja", "nh")
    pasta = Path(cfg.get("pasta_status") or ".")

    def prover() -> dict:
        status = None
        for item in ns.carregar_status(pasta):
            if item.get("loja") == loja:
                status = item
                break
        if (not status or status.get("atualizado_em") is None
                or "tempo_exibido_min" not in status):
            return estado_demo(cfg)
        fresco = ns.status_fresco(status)
        extra = status.get("extra_rajada_min") or 0
        volta = status.get("tempo_motoboy_min")
        return {
            "demo": False,
            "loja": loja,
            "nome_loja": status.get("nome")
            or ns.NOMES.get(loja, "—"),
            "tempo_exibido": status.get("tempo_exibido_min"),
            "estado": "RAJADA" if extra > 0 else "BASE",
            "motivo": ("status do agente v1.1 (somente leitura)"
                       if fresco else
                       "⚠ status do agente desatualizado"),
            "pedidos": status.get("pedidos_hoje"),
            "novos": None,
            "extra": extra,
            "sessao": status.get("sessao_ifood") or "—",
            "transito": status.get("em_transito"),
            "finalizados": status.get("finalizados"),
            "volta": f"{volta} min" if volta else "—",
            "modo": status.get("modo", cfg.get("modo", "seco")),
            "rodando": fresco,
            "atualizado": (status.get("atualizado_em")
                           or "")[11:19],
            "respondedor": cfg.get("respondedor_chamados",
                                   "desligado"),
        }

    return prover


class PonteAgente:
    """Liga a interface web ao Agente REAL — o mesmo de
    app_tempo.py que a janela Tkinter usa. Com a ponte, a web
    mostra o estado de verdade (nada de demonstração) e os
    botões comandam o agente: iniciar, pausar, seco/aplicar e
    abrir Chrome/PDV/Gestor/WhatsApp.

    UM SÓ ESCRITOR: com a ponte ligada, NÃO inicie o agente
    pela janela Tkinter — dois agentes aplicando no Portal ao
    mesmo tempo quebram a regra de tempo da loja."""

    _MOTIVOS = {
        "ABERTURA": "janela de abertura — motoboys chegam "
                    "às 11:00",
        "BASE": "tempo na base da loja · operação normal",
        "RAJADA": "rajada de pedidos — extra ativo",
        "PRE": "pré-ajuste do fechamento (23:00)",
    }

    def __init__(self, srv: "Servidor", fabrica_agente=None):
        self.srv = srv
        self.cfg = srv.cfg
        self._fabrica = fabrica_agente
        self._fila = None
        self._agente = None
        self._ultimo: dict | None = None
        self._drenando = False

    # ----- agente e eventos -----
    def _novo_agente(self):
        if self._fabrica is not None:
            return self._fabrica(self.cfg, self._fila)
        import app_tempo as at  # importa tkinter junto; ok no PC
        return at.Agente(self.cfg, self._fila)

    def _garantir(self) -> None:
        if self._fila is None:
            import queue as _q
            self._fila = _q.Queue()
        if not self._drenando:
            self._drenando = True
            threading.Thread(target=self._drenar,
                             daemon=True).start()

    def _drenar(self) -> None:
        while True:
            evento = self._fila.get()
            tipo = evento.get("tipo")
            if tipo == "status":
                self._ultimo = evento
            elif tipo in ("log", "erro"):
                self.srv.log(evento.get("texto", ""))

    # ----- estado pra página -----
    def estado(self) -> dict:
        agente = self._agente
        rodando = bool(agente is not None and agente.is_alive()
                       and not agente.pausado.is_set())
        aplicar = (bool(agente.aplicar) if agente is not None
                   else self.cfg.get("modo") == "aplicar")
        base = {
            "demo": False,
            "loja": self.cfg.get("loja", "nh"),
            "modo": "aplicar" if aplicar else "seco",
            "rodando": rodando,
            "respondedor": self.cfg.get("respondedor_chamados",
                                        "desligado"),
        }
        if self._ultimo is None:
            base.update({
                "nome_loja": ns.NOMES.get(base["loja"], "—"),
                "tempo_exibido": None, "estado": "—",
                "motivo": "agente real ligado — aguardando o "
                          "primeiro ciclo (abra o Chrome do "
                          "programa com DRE e Portal)",
                "pedidos": None, "novos": None, "extra": 0,
                "sessao": "—", "transito": None,
                "finalizados": None, "volta": "—",
                "fontes": {}, "atualizado": "—"})
            return base
        status = self._ultimo.get("status") or {}
        bruto = (self._ultimo.get("estado") or "").upper()
        estado = "PRE" if bruto.startswith("PRE") else bruto
        extra = status.get("extra_rajada_min") or 0
        motivo = self._MOTIVOS.get(estado, "")
        if estado == "RAJADA":
            motivo = f"rajada de pedidos — extra de +{extra} min"
        volta = status.get("tempo_motoboy_min")
        base.update({
            "nome_loja": status.get("nome") or "—",
            "tempo_exibido": status.get("tempo_exibido_min"),
            "estado": estado or "—",
            "motivo": motivo,
            "pedidos": status.get("pedidos_hoje"),
            "novos": self._ultimo.get("novos"),
            "extra": extra,
            "sessao": status.get("sessao_ifood") or "—",
            "transito": status.get("em_transito"),
            "finalizados": status.get("finalizados"),
            "volta": f"{volta} min" if volta else "—",
            "fontes": self._ultimo.get("fontes") or {},
            "atualizado": (status.get("atualizado_em")
                           or "")[11:19]})
        return base

    # ----- comandos da página -----
    def comando(self, nome: str,
                dados: dict | None = None) -> tuple[bool, str]:
        dados = dados or {}
        if nome == "iniciar":
            self._garantir()
            if self._agente is not None and self._agente.is_alive():
                self._agente.pausado.clear()
            else:
                self._agente = self._novo_agente()
                self._agente.start()
            self.srv.log("Agente real: rodando (pela web).")
            return True, "agente rodando"
        if nome == "pausar":
            if self._agente is not None:
                self._agente.pausado.set()
            self.srv.log("Agente real: pausado (pela web).")
            return True, "agente pausado"
        if nome == "aplicar":
            alvo = dados.get("aplicar")
            if alvo is None:
                atual = (bool(self._agente.aplicar)
                         if self._agente is not None
                         else self.cfg.get("modo") == "aplicar")
                alvo = not atual
            if self._agente is not None:
                self._agente.aplicar = bool(alvo)
            self.cfg["modo"] = "aplicar" if alvo else "seco"
            self._persistir_modo()
            self.srv.log("Modo do agente: "
                         + ("APLICAR" if alvo else "SECO"))
            return True, "modo atualizado"
        if nome in ("chrome", "pdv", "gestor", "whatsapp"):
            return self._abrir(nome)
        return False, "comando desconhecido"

    def _persistir_modo(self) -> None:
        arq = self.srv.arq_config
        if arq is None:
            return
        try:
            gravado = {}
            if arq.exists():
                gravado = json.loads(arq.read_text(
                    encoding="utf-8"))
            gravado["modo"] = self.cfg["modo"]
            arq.write_text(json.dumps(gravado, ensure_ascii=False,
                                      indent=2), encoding="utf-8")
        except Exception:
            pass

    def _abrir(self, nome: str) -> tuple[bool, str]:
        """Mesmos abridores da janela Tkinter, sem messagebox:
        devolve a mensagem pro registro da web."""
        import app_tempo as at
        try:
            if nome == "chrome":
                if at.cdp_no_ar(9222):
                    msg = "Chrome do programa já está aberto."
                else:
                    chrome = at.achar_chrome()
                    if not chrome:
                        return False, "Chrome não encontrado"
                    perfil = Path.home() / "chrome-tempo-lojas"
                    at.lancar_exe(str(chrome), [
                        "--remote-debugging-port=9222",
                        f"--user-data-dir={perfil}",
                        "https://dre.kpishoradopastel.com/ao-vivo",
                        "https://portal.ifood.com.br/"])
                    msg = ("Chrome do programa abrindo (DRE + "
                           "Portal). Entre nos dois e clique em "
                           "Iniciar.")
            elif nome == "pdv":
                if at.cdp_no_ar(9223):
                    msg = "PDV já está aberto com leitura."
                else:
                    exe = at.achar_pdv()
                    if not exe:
                        return False, "PDV não encontrado"
                    r = at.lancar_exe(str(exe), [
                        "--remote-debugging-port=9223",
                        "--force-renderer-accessibility"])
                    msg = ("O PDV exige administrador: aceite o "
                           "aviso do Windows (UAC)."
                           if r == "elevacao" else
                           "PDV abrindo com leitura.")
            elif nome == "gestor":
                if at.cdp_no_ar(9224):
                    msg = "Gestor já está aberto com leitura."
                else:
                    exe = at.achar_gestor()
                    if not exe:
                        return False, "Gestor não encontrado"
                    r = at.lancar_exe(
                        str(exe), ["--remote-debugging-port=9224"])
                    msg = ("O Gestor exige administrador: aceite "
                           "o aviso do Windows (UAC)."
                           if r == "elevacao" else
                           "Gestor de Pedidos abrindo com leitura.")
            else:  # whatsapp
                if at.focar_pdv():
                    msg = ("PDV trazido pra frente — o WhatsApp "
                           "da loja fica dentro dele.")
                else:
                    return self._abrir("pdv")
        except Exception as erro:
            return False, f"erro ao abrir {nome}: {erro}"
        self.srv.log(msg)
        return True, msg


class Servidor:
    """Estado da aplicação web: sessões, registro e comandos.

    `provedor_estado` e `executar_comando` são os pontos de
    integração com o agente real; sem eles, demonstração.
    """

    def __init__(self, cfg: dict | None = None,
                 arq_usuarios: Path = ARQ_USUARIOS,
                 provedor_estado=None, executar_comando=None,
                 arq_config: Path | None = ARQ_CONFIG,
                 arq_banco: Path | None = None):
        self.cfg = cfg if cfg is not None else ler_config()
        self.arq_usuarios = arq_usuarios
        self.arq_config = arq_config
        self.arq_banco = (Path(arq_banco) if arq_banco
                          else resp.BANCO_PADRAO)
        self.usuarios = us.carregar(arq_usuarios)
        self.sessoes: dict[str, str] = {}
        self.registro: list[str] = []
        self._trava = threading.Lock()
        self.provedor_estado = provedor_estado
        self.executar_comando = executar_comando

    # ----- registro -----
    def log(self, texto: str) -> None:
        linha = f"{datetime.now():%H:%M:%S} {texto}"
        with self._trava:
            self.registro.append(linha)
            self.registro = self.registro[-200:]

    # ----- autenticação -----
    def login(self, nome: str, senha: str) -> str | None:
        nome = (nome or "").strip().lower()
        reg = us.verificar(self.usuarios, nome, senha or "")
        us.salvar(self.arq_usuarios, self.usuarios)
        if not reg:
            return None
        token = secrets.token_hex(32)
        self.sessoes[token] = nome
        self.log(f"Login web: {nome} ({reg['papel']})")
        return token

    def usuario_da_sessao(self, token: str | None) -> dict | None:
        if not token or token not in self.sessoes:
            return None
        nome = self.sessoes[token]
        reg = self.usuarios.get(nome)
        if not reg:
            return None
        return {"nome": nome, "papel": reg["papel"],
                "loja": reg.get("loja")}

    def logout(self, token: str | None) -> None:
        if token:
            self.sessoes.pop(token, None)

    # ----- redefinição de senha por e-mail -----
    def solicitar_redefinicao(self, email: str) -> bool:
        """Gera o código de redefinição e envia por e-mail.

        Responde sempre True, tenha ou não conta naquele
        e-mail, pra não revelar quais e-mails têm login. O
        envio usa a mesma função do app de janela, que lê a
        senha de app do config já decifrada."""
        pedido = us.solicitar_redefinicao(self.usuarios,
                                          email or "")
        if not pedido:
            return True
        us.salvar(self.arq_usuarios, self.usuarios)
        _nome, codigo = pedido
        enviado = False
        try:
            import app_tempo
            enviado = app_tempo.enviar_codigo_email(
                self.cfg, (email or "").strip(), codigo)
        except Exception:
            enviado = False
        self.log("Redefinição de senha: código "
                 + ("enviado por e-mail" if enviado
                    else "NÃO enviado (falha no envio)"))
        return True

    def confirmar_redefinicao(self, email: str, codigo: str,
                              nova_senha: str):
        """Confirma pelo E-MAIL (a tela não pede usuário: quem
        pediu o código é o dono do e-mail cadastrado)."""
        alvo = (email or "").strip().lower()
        nome = next((n for n, reg in self.usuarios.items()
                     if reg.get("email") == alvo), None)
        if not nome:
            return False, "código inválido ou expirado"
        if len(nova_senha or "") < us.SENHA_MIN:
            return False, (f"a nova senha precisa de ao menos "
                           f"{us.SENHA_MIN} caracteres")
        ok = us.redefinir_senha(self.usuarios, nome,
                                codigo or "", nova_senha or "")
        us.salvar(self.arq_usuarios, self.usuarios)
        if ok:
            self.log(f"Senha redefinida pela web: {nome}")
            return True, "Senha redefinida. Entre com a nova."
        return False, "código inválido ou expirado"

    # ----- banco de respostas dos chamados -----
    # ----- criação de usuário (tela de login) -----
    def registro_info(self) -> dict:
        """O que a tela de criação precisa saber: se já existe
        alguém, se ainda cabe um master e a lista de lojas."""
        return {
            "tem_usuarios": bool(self.usuarios),
            "pode_master": not us.tem_master(self.usuarios),
            "lojas": [{"id": l, "nome": ns.NOMES[l]}
                      for l in ns.LOJAS],
        }

    def registrar(self, nome: str, senha: str, email: str,
                  papel: str, loja: str | None):
        """Cria usuário pela tela de login (o mesmo cadastro
        da v1.1). Master só enquanto não existir nenhum."""
        papel = (papel or "loja").strip().lower()
        loja = (loja or "").strip().lower() or None
        if papel == "master" and us.tem_master(self.usuarios):
            return False, "já existe um usuário master neste app"
        if papel == "loja" and loja not in ns.LOJAS:
            return False, "escolha a loja do usuário"
        try:
            us.criar_usuario(self.usuarios, nome or "",
                             senha or "", papel, loja,
                             email or "")
        except ValueError as e:
            return False, str(e)
        us.salvar(self.arq_usuarios, self.usuarios)
        self.log(f"Usuário criado pela tela de login: "
                 f"{(nome or '').strip().lower()} ({papel})")
        return True, "Usuário criado. Entre com ele."

    def banco_respostas(self) -> dict:
        """Lê o banco de respostas (o mesmo arquivo que o
        respondedor usa) pra tela de edição."""
        dados = json.loads(self.arq_banco.read_text(
            encoding="utf-8"))
        return {"nota": dados.get("nota", ""),
                "tipos": dados.get("tipos", [])}

    def editar_resposta(self, tipo_id, texto,
                        autor: str = "") -> tuple[bool, str]:
        """Edita o texto de um tipo do banco e grava no arquivo.

        Vale pros próximos chamados: o respondedor lê o banco
        a cada ciclo. Campos entre chaves ({nome}, {minutos})
        são preenchidos na hora do envio."""
        texto = (texto or "").strip()
        if not texto:
            return False, "o texto não pode ficar vazio"
        if len(texto) > 1000:
            return False, "texto muito longo (máx. 1000 letras)"
        with self._trava:
            dados = json.loads(self.arq_banco.read_text(
                encoding="utf-8"))
            alvo = None
            for tipo in dados.get("tipos", []):
                if tipo.get("id") == tipo_id:
                    alvo = tipo
                    break
            if alvo is None:
                return False, "tipo de resposta desconhecido"
            alvo["texto"] = texto
            self.arq_banco.write_text(
                json.dumps(dados, ensure_ascii=False, indent=2),
                encoding="utf-8")
        self.log(f"Resposta '{tipo_id}' editada por {autor}"
                 .rstrip())
        return True, "resposta salva"

    # ----- estado e comandos -----
    def estado(self) -> dict:
        if self.provedor_estado is not None:
            estado = dict(self.provedor_estado())
            estado.setdefault("demo", False)
        else:
            estado = estado_demo(self.cfg)
        estado["registro"] = list(self.registro[-30:])
        estado["versao"] = atz.versao_local(PASTA_PROGRAMA)
        return estado

    def atualizar(self) -> dict:
        """Confere e aplica a atualização automática. No
        executável, reinicia o app sozinho pra valer a troca;
        rodando do código, pede pra fechar e abrir de novo."""
        res = atz.verificar_e_atualizar(PASTA_PROGRAMA)
        if res.get("atualizou"):
            self.log(res["mensagem"])
            if getattr(sys, "frozen", False):
                res["mensagem"] += " — reiniciando o app…"
                threading.Timer(1.5, _reiniciar).start()
            else:
                res["mensagem"] += (" — feche e abra o app "
                                    "de novo pra valer.")
        return res

    def comando(self, nome: str,
                dados: dict | None = None) -> tuple[bool, str]:
        if nome not in COMANDOS:
            return False, "comando desconhecido"
        if nome == "respondedor":
            return self._comando_respondedor(
                (dados or {}).get("modo"))
        if self.executar_comando is not None:
            return self.executar_comando(nome, dados or {})
        self.log(f"Comando (demonstração): {nome}")
        return True, "registrado (demonstração)"

    def _comando_respondedor(self, modo) -> tuple[bool, str]:
        """Liga/desliga o respondedor de chamados desta loja e
        grava a escolha no config.json (vale no próximo ciclo
        do agente e na próxima abertura do programa)."""
        if modo not in MODOS_RESPONDEDOR:
            return False, "modo do respondedor inválido"
        anterior = self.cfg.get("respondedor_chamados",
                                "desligado")
        self.cfg["respondedor_chamados"] = modo
        if self.arq_config is not None:
            try:
                gravado = dict(self.cfg)
                if self.arq_config.exists():
                    gravado = json.loads(self.arq_config.read_text(
                        encoding="utf-8"))
                gravado["respondedor_chamados"] = modo
                self.arq_config.write_text(
                    json.dumps(gravado, ensure_ascii=False,
                               indent=1),
                    encoding="utf-8")
            except Exception:
                pass  # a troca vale na sessão mesmo sem gravar
        self.log(f"Respondedor de chamados: {anterior} → {modo}")
        return True, f"respondedor em modo {modo}"

    def master(self) -> dict:
        pasta = Path(self.cfg.get("pasta_status") or ".")
        lojas = ns.carregar_status(pasta)
        return {"lojas": lojas,
                "demo": not lojas}


def fazer_handler(srv: Servidor):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silencia o console
            pass

        # ----- utilidades -----
        def _json(self, codigo: int, dados: dict) -> None:
            corpo = json.dumps(dados, ensure_ascii=False).encode(
                "utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type",
                             "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _token(self) -> str | None:
            bruto = self.headers.get("Cookie") or ""
            jar = cookies.SimpleCookie(bruto)
            morsel = jar.get("sessao")
            return morsel.value if morsel else None

        def _sessao(self) -> dict | None:
            return srv.usuario_da_sessao(self._token())

        def _corpo_json(self) -> dict:
            try:
                tam = int(self.headers.get("Content-Length") or 0)
                return json.loads(
                    self.rfile.read(tam) or b"{}")
            except Exception:
                return {}

        # ----- rotas -----
        def do_GET(self):
            if self.path in ("/", "/index.html"):
                corpo = PAGINA.read_bytes()
                self.send_response(200)
                self.send_header(
                    "Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)
                return
            if self.path == "/api/registro-info":
                return self._json(200, srv.registro_info())
            if self.path == "/api/estado":
                if not self._sessao():
                    return self._json(401, {"erro": "sem sessão"})
                return self._json(200, srv.estado())
            if self.path == "/api/master":
                sessao = self._sessao()
                if not sessao:
                    return self._json(401, {"erro": "sem sessão"})
                if sessao["papel"] != "master":
                    return self._json(403, {"erro": "só o master"})
                return self._json(200, srv.master())
            if self.path == "/api/quem":
                sessao = self._sessao()
                if not sessao:
                    return self._json(401, {"erro": "sem sessão"})
                return self._json(200, sessao)
            if self.path == "/api/respostas":
                if not self._sessao():
                    return self._json(401, {"erro": "sem sessão"})
                try:
                    return self._json(200, srv.banco_respostas())
                except Exception:
                    return self._json(
                        500, {"erro": "banco de respostas "
                                      "ilegível"})
            self._json(404, {"erro": "não encontrado"})

        def do_POST(self):
            if self.path == "/api/login":
                dados = self._corpo_json()
                token = srv.login(dados.get("usuario", ""),
                                  dados.get("senha", ""))
                if not token:
                    return self._json(
                        401, {"erro": "usuário ou senha errados"})
                corpo = json.dumps({"ok": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/json; charset=utf-8")
                self.send_header(
                    "Set-Cookie",
                    f"sessao={token}; HttpOnly; SameSite=Strict; "
                    "Path=/")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)
                return
            if self.path == "/api/registrar":
                dados = self._corpo_json()
                ok, msg = srv.registrar(
                    dados.get("usuario", ""),
                    dados.get("senha", ""),
                    dados.get("email", ""),
                    dados.get("papel", "loja"),
                    dados.get("loja"))
                return self._json(200 if ok else 400,
                                  {"ok": ok, "mensagem": msg})
            if self.path == "/api/logout":
                srv.logout(self._token())
                return self._json(200, {"ok": True})
            if self.path == "/api/atualizar":
                if not self._sessao():
                    return self._json(401, {"erro": "sem sessão"})
                res = srv.atualizar()
                return self._json(200 if res.get("ok") else 502,
                                  res)
            if self.path == "/api/redefinir/solicitar":
                dados = self._corpo_json()
                srv.solicitar_redefinicao(dados.get("email", ""))
                return self._json(200, {"ok": True})
            if self.path == "/api/redefinir/confirmar":
                dados = self._corpo_json()
                ok, msg = srv.confirmar_redefinicao(
                    dados.get("email", ""), dados.get("codigo", ""),
                    dados.get("nova_senha", ""))
                return self._json(200 if ok else 400,
                                  {"ok": ok, "mensagem": msg})
            if self.path == "/api/comando":
                if not self._sessao():
                    return self._json(401, {"erro": "sem sessão"})
                dados = self._corpo_json()
                ok, msg = srv.comando(dados.get("comando", ""),
                                      dados)
                return self._json(200 if ok else 400,
                                  {"ok": ok, "mensagem": msg})
            if self.path == "/api/respostas":
                sessao = self._sessao()
                if not sessao:
                    return self._json(401, {"erro": "sem sessão"})
                dados = self._corpo_json()
                ok, msg = srv.editar_resposta(
                    dados.get("id"), dados.get("texto"),
                    sessao["nome"])
                return self._json(200 if ok else 400,
                                  {"ok": ok, "mensagem": msg})
            self._json(404, {"erro": "não encontrado"})

    return Handler


def main() -> None:
    porta = PORTA_PADRAO
    abrir = True
    args = sys.argv[1:]
    if "--porta" in args:
        porta = int(args[args.index("--porta") + 1])
    if "--sem-navegador" in args:
        abrir = False
    srv = Servidor()
    if "--agente" in args:
        # FUNCIONAL: a web hospeda o agente real (app_tempo).
        # Não inicie o agente pela janela Tkinter junto.
        ponte = PonteAgente(srv)
        srv.provedor_estado = ponte.estado
        srv.executar_comando = ponte.comando
        srv.log("Interface web FUNCIONAL: agente real ligado "
                "nesta janela (modo --agente).")
    elif "--status" in args:
        # Tela web em somente leitura, ligada no status real
        # que o agente v1.1 grava (teste lado a lado).
        srv.provedor_estado = provedor_status_arquivo(srv.cfg)

        def _comando_leitura(nome: str,
                             dados: dict | None = None
                             ) -> tuple[bool, str]:
            srv.log(f"Comando web '{nome}' recebido — tela em "
                    "somente leitura: quem executa é o agente.")
            return True, "tela em somente leitura"

        srv.executar_comando = _comando_leitura
    httpd = ThreadingHTTPServer(("127.0.0.1", porta),
                                fazer_handler(srv))
    url = f"http://127.0.0.1:{porta}/"
    print(f"Tempo das Lojas (web) em {url}")
    if abrir:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
