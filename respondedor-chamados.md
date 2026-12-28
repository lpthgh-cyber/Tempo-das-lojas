# Respondedor de chamados por atraso — estado e próximos passos

Documento de 28/12/2026. O núcleo está construído e testado; a ligação
com a tela real do Gestor ainda não existe. Nenhum chamado real foi
respondido por este módulo.

## O que já está construído: `respondedor.py`

Módulo núcleo, sem tela, no pacote do Tempo das Lojas:

- **Modos por loja** (config `respondedor_chamados`, padrão `desligado`):
  - `desligado`: nem consulta a fonte de chamados.
  - `seco`: monta a resposta e registra como rascunho; nunca envia.
  - `ativo`: envia sozinho apenas os tipos de nível `automatico`.
- **Banco**: `respostas_chamados.json` — 12 tipos com nível de automação
  (`automatico` / `inicial` / `humano`), o mesmo banco descrito em
  `banco-de-respostas-chamados.md`.
  - `automatico`: pode enviar sozinho no modo ativo.
  - `inicial`: no modo ativo envia só o acolhimento e marca para
    decisão humana.
  - `humano`: nunca respondido pelo robô; só entra na lista de
    pendências humanas.
  - **Cancelamento por demora é `automatico` por ordem do
    Gustavo (2026-12-28)**: quem responde é o sistema,
    propondo novo prazo. **Teto de resposta: 2 minutos** para
    qualquer chamado (`JANELA_MAX_RESPOSTA_SEG = 120` em
    `respondedor.py`) — a janela oficial de 5 min do iFood é
    estimativa gorda, não prazo de trabalho; o hospedeiro
    chama `ciclo()` a cada 30 s no máximo. O prazo
    sai de `propor_novo_prazo(saiu, estimativa)`: pedido que
    NÃO saiu pra entrega tem piso maior que 10 min (11);
    pedido em rota usa a estimativa real da rota do motoboy
    (status no sistema + volta típica aprendida).
- **Travas de segurança**:
  - Nenhum texto promete reembolso, desconto ou cortesia (o banco já é
    escrito assim; o módulo não altera o texto).
  - Se faltar dado que o texto exige (ex.: `{minutos}`, `{hora_saida}`),
    o envio é bloqueado e vira rascunho, com o campo faltante no log.
  - Cada chamado é tratado uma única vez: estado persistido em
    `respondedor-estado-<loja>.json` (deduplicação).
  - Se a fonte falhar ou vier tela não reconhecida, o ciclo para e
    nada é enviado.
  - Falha do enviador não marca o chamado: ele tenta de novo no
    próximo ciclo.
- **Registro**: tudo em `respondedor-<loja>.log`; `resumo_total()` e
  `pendentes_humanos()` expõem contadores e a fila humana.
- **Testes**: `test_respondedor.py` — inclui a regra do novo
  prazo e o envio do cancelamento por demora; suíte completa
  verificada em 2026-12-28: 74 do pacote + 12 da web.
- **Fluxo real do acordo de atraso**: ver
  `fluxo-acordo-atraso-ifood.md` (pesquisa 2026-12-28). O
  cancelamento por demora é ação estruturada no Gestor
  ("Preciso de mais tempo" → minutos + motivo em lista),
  não texto livre; o texto do banco serve ao chat paralelo
  e aos demais tipos.
- **Aprendizado no 1º chamado (ordem do Gustavo,
  2026-12-28)**: o primeiro chamado lido na tela roda
  `registrar_aprendizado()` — grava os elementos reais da
  tela (botões, faixa de minutos, motivos), a classificação,
  o contexto e a ação proposta, conferindo motivo e minutos
  contra a tela, **sem enviar nada**. Esse registro
  (`aprendizado-chamados-<loja>.json`) é a base; o que não
  bater com a tela real é corrigido a partir dele antes de
  qualquer envio.
- **Interface web v2**: cartão do respondedor em `web/pagina.html` com
  seletor de modo (desligado/seco/ativo) que grava na config via
  `/api/comando` (comando `respondedor` em `web/interface_web.py`).
  A troca vale na sessão mesmo se a gravação em disco falhar.

## Como ele se ligará à fonte real

Correção do Gustavo (28/12, 01:14): chamados são tratados em tempo
real no **app Gestor de Pedidos em cada PC da loja**, não na lista
consolidada do Portal (que atrasa dias).

O código já prevê a ligação por injeção, sem reescrever o núcleo:

- `provedor`: função que devolve os chamados aguardando resposta
  (id, tipo, cliente, contexto). Na ligação real, lê a tela de
  chamados do Gestor via CDP na porta **9224**.
- `enviador`: função que recebe (chamado, texto) e efetiva o envio
  na tela do Gestor, devolvendo verdadeiro/falso.

Enquanto provedor/enviador reais não existirem, o módulo roda com
fontes de teste/demonstração — é assim que os 11 testes passam sem
tocar em nenhum chamado de verdade.

## O que falta (bloqueante, nesta ordem)

1. **Mapeamento somente-leitura das telas de chamado do Gestor** —
   a fazer durante o teste de hoje (28/12) em NH, com o Gestor aberto:
   onde fica a lista de chamados aguardando, como abrir um chamado,
   onde está o campo de resposta e o botão enviar, e como reconhecer
   cada tela com segurança. Sem esse mapa, a parte que lê a tela e
   clica em enviar **não é construída**.
2. Com o mapa: construir provedor/enviador reais atrás das mesmas
   interfaces injetáveis, mantendo parada segura em tela desconhecida.
3. Dry-run em NH: 1–2 dias em modo `seco` (só rascunhos + log),
   conferindo os rascunhos contra os chamados reais.
4. Só então, com aprovação explícita do Gustavo por loja, cogitar
   modo `ativo` — e apenas para os tipos `automatico`.

## Refinamento documentado (ainda não feito)

- A Visão Master mostrar o modo do robô por loja: hoje o
  `status-<loja>.json` ainda não carrega esse campo. Para implementar:
  o agente passa a gravar `respondedor_chamados` no status, e a
  tabela Master (Tkinter e web) ganha a coluna. Não foi feito nesta
  run para não mexer no formato do status sem o teste de NH validar.
