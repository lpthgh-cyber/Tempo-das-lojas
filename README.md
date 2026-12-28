# Hora do Pastel — Tempo das Lojas (programa) — v1.1

## O que mudou na v1.1 (refino pós-teste, 28/12/2026)
- Botão **Abrir PDV** corrigido e reforçado: acha o executável
  pelo nome exato ("PDV Mistercheff.exe"), ignora o
  desinstalador, avisa no registro se o PDV já estiver aberto
  com leitura e orienta fechar/reabrir quando ele foi aberto
  sem leitura (senão a porta de leitura não liga).
- Botões **Abrir Chrome / Abrir PDV / Abrir Gestor** agora dão
  retorno no registro em qualquer falha, nada falha em silêncio.
- Novo botão **Abrir Gestor iFood** (abre o Gestor de Pedidos
  com leitura, porta 9224).
- Botão **WhatsApp (no PDV)**: o WhatsApp da loja é o integrado
  ao PDV Mistercheff, então o botão traz a janela do PDV pra
  frente (nada de WhatsApp Web). Se o PDV estiver fechado,
  abre ele.
- Card **Fontes ligadas** agora mostra o estado real de cada
  fonte (DRE ✓/—, Portal, PDV, Gestor), lido a cada ciclo.
- Card **Sessão iFood** fica verde (logado) ou vermelho
  (deslogado).
- Agente mais paciente: se o Chrome do programa ou a aba do
  DRE ainda não abriram, ele espera e tenta de novo em vez de
  encerrar com erro.
- Botão **Abrir pasta do programa** e selo de versão na tela.
- **Aparência nova:** faixa dourada da marca, tempo maior, selo
  colorido do estado (ABERTURA/BASE/RAJADA/PRÉ-AJUSTE), extra
  de rajada em laranja, registro em fundo escuro legível e
  barra inferior com versão, modo e hora da última leitura.
- **Banco de respostas de chamados** incluído no pacote
  (`respostas_chamados.json`): 12 tipos de mensagem do cliente
  com texto pronto e nível de automação (automático / inicial /
  humano), base do futuro módulo respondedor no Gestor iFood.
- **Segurança reforçada:** senhas com hash PBKDF2 de 600 mil
  iterações e mínimo de 8 caracteres; bloqueio de 10 minutos
  após 5 erros de login; código de redefinição com limite de
  tentativas e intervalo entre pedidos; segredos do config
  (chave da loja, senha de app do e-mail, chaves Master)
  cifrados com DPAPI do Windows na primeira abertura; bloqueio
  automático da sessão após 15 minutos sem uso; Visão Master
  marca status desatualizado (anti-replay); registro de eventos
  de segurança em `seguranca.log`.
- 57 testes automáticos passando.

Programa com interface que roda **dentro do PC de cada loja** e
cuida sozinho do tempo exibido no iFood. O Gustavo acompanha tudo
pela **Visão Master**, com as 6 lojas e os chamados por atraso.

## Como funciona

- **Agente (PC da loja):** lê os pedidos no DRE a cada 30 s, aplica
  a regra de tempo da loja no Portal iFood (abertura/base/rajada
  +15, descida conforme as entregas finalizam e os motoboys
  liberam), vigia a sessão do Portal (pop-up com som se o iFood
  deslogar) e grava `status-<loja>.json` numa pasta sincronizada.
- **Master (PC do Gustavo):** botão "Visão Master" (ou o mesmo
  programa no PC dele) lê os `status-*.json` da pasta sincronizada
  e mostra todas as lojas: tempo exibido, pedidos, em trânsito,
  finalizados, sessão e última atualização. Clicando numa loja,
  aparecem os **chamados por atraso** dela, lidos de
  `chamados.json` na mesma pasta.
- **Chamados:** o Portal iFood consolida os chamados com atraso de
  dias (não existe chamado ao vivo em fonte nenhuma). O
  `chamados.json` é alimentado na coleta diária a partir do Portal
  (horários da lista de chamados corrigidos +3h, conforme a regra
  já conhecida).

## Tela do agente (didática)

- Tempo exibido gigante no topo.
- Cartões: pedidos hoje, novos em 5 min, extra de rajada, sessão
  iFood, em trânsito (PDV), finalizados (PDV).
- Botões: Iniciar/Pausar, Aplicar de verdade (pede confirmação),
  Abrir Chrome (já com a leitura liberada), Abrir PDV c/ leitura,
  Testar alerta, Visão Master.
- Log de tudo que o programa faz, na própria tela.

## Instalação num PC de loja

1. Python instalado (na loja de NH já foi, via Microsoft Store).
2. Copie esta pasta pro PC e edite `config.json` (use o
   `config.exemplo.json`): `loja` (`nh` ou `caxias`),
   `pasta_status` (pasta sincronizada, ex.: OneDrive) e `modo`
   (`seco` no começo).
3. Rode `gerar-executavel.bat` (gera `dist\HoraDoPastelTempo.exe`)
   ou rode direto: `python app_tempo.py` (precisa
   `pip install playwright`).
4. Deixe o `config.json` junto do executável.
5. No programa: Abrir Chrome → logar no DRE e no Portal (uma aba
   por loja) → Abrir PDV c/ leitura → Iniciar no modo seco,
   validar, e só então marcar Aplicar.

## Descida rápida e autoaprendizado

- O pico é vigiado a cada **30 s** e a descida é avaliada em todo
  ciclo — nada de esperar 5/10 min de relógio.
- Descer exige entrega **finalizada** (despacho não libera
  motoboy): finalizou e o trânsito caiu pra metade do pico da
  rajada, desce −5 no ciclo seguinte; trânsito zerou, volta
  direto pra base.
- Cada entrega finalizada alimenta `historico-entregas.json`; o
  programa aprende o **tempo típico de volta do motoboy por dia
  da semana e faixa de hora** (mediana) e usa isso pra antecipar
  a descida. Módulo `aprendizado.py`, com testes.

## Estado atual / o que falta

- Regra de tempo, vigia de sessão e pop-up: prontos e testados
  (herdados do script `tempo_lojas.py`, 20 testes).
- Status/Master/chamados: prontos e testados (3 testes).
- **Em trânsito/finalizados do PDV:** os cartões existem, mas a
  leitura da tela do PDV depende do mapeamento que sai do
  `leitor_pdv.py` (pasta leitor-pdv). Até lá os cartões mostram "—".
- A pasta sincronizada precisa ser a mesma conta/pasta nos PCs
  das lojas e no PC do Gustavo (OneDrive compartilhado serve).
